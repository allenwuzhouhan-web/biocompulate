import Cocoa
import Darwin
import Network
import UniformTypeIdentifiers
import WebKit

// MARK: - App Configuration

private enum AppConfig {
    static let appName = "Biocompulate Studio"
    static let version = "0.1.0"
    static let bundleID = "std.biocompulate.studio"
    static let backendHost = "127.0.0.1"
    static let backendPort = 8010
    static let maxHeaderBytes = 64 * 1024
    static let maxBodyBytes = 32 * 1024 * 1024
    static let messageHandlerName = "biocompNative"
}

// MARK: - Embedded Loopback HTTP Server + /api/* Reverse Proxy

final class LoopbackHTTPServer {
    let webRootURL: URL
    let backendBaseURL: URL

    private let listenerQueue = DispatchQueue(label: "std.biocompulate.http.listener", qos: .userInitiated)
    private let connectionQueue = DispatchQueue(label: "std.biocompulate.http.conn", qos: .userInitiated, attributes: .concurrent)
    private let stateLock = NSLock()
    private var listener: NWListener?
    private(set) var port: UInt16 = 0
    private let proxySession: URLSession
    private let standardizedRoot: String

    init(webRootURL: URL, backendHost: String = AppConfig.backendHost, backendPort: Int = AppConfig.backendPort) {
        self.webRootURL = webRootURL.standardizedFileURL
        self.standardizedRoot = self.webRootURL.path
        self.backendBaseURL = URL(string: "http://\(backendHost):\(backendPort)")!

        let cfg = URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest = 300
        cfg.timeoutIntervalForResource = 300
        cfg.waitsForConnectivity = false
        cfg.urlCache = nil
        cfg.requestCachePolicy = .reloadIgnoringLocalCacheData
        cfg.httpCookieStorage = nil
        self.proxySession = URLSession(configuration: cfg)
    }

    var baseURL: URL {
        stateLock.lock()
        let p = port
        stateLock.unlock()
        return URL(string: "http://127.0.0.1:\(p)/")!
    }

    func start() throws {
        let tcp = NWProtocolTCP.Options()
        tcp.noDelay = true
        let params = NWParameters(tls: nil, tcp: tcp)
        params.allowLocalEndpointReuse = true
        params.requiredLocalEndpoint = .hostPort(host: .ipv4(.loopback), port: .any)

        let nwListener = try NWListener(using: params)
        let ready = DispatchSemaphore(value: 0)
        var startError: NWError?
        var done = false

        nwListener.stateUpdateHandler = { [weak self] state in
            guard let self else { return }
            switch state {
            case .ready:
                if let p = nwListener.port?.rawValue, p > 0 {
                    self.stateLock.lock()
                    self.port = p
                    self.stateLock.unlock()
                }
                if !done { done = true; ready.signal() }
            case .failed(let err):
                startError = err
                if !done { done = true; ready.signal() }
            case .cancelled:
                if !done { done = true; ready.signal() }
            default:
                break
            }
        }

        nwListener.newConnectionHandler = { [weak self] conn in
            self?.handleConnection(conn)
        }

        self.listener = nwListener
        nwListener.start(queue: listenerQueue)

        if ready.wait(timeout: .now() + 5.0) == .timedOut {
            nwListener.cancel()
            throw NSError(domain: "LoopbackHTTPServer", code: 1, userInfo: [NSLocalizedDescriptionKey: "Timed out binding 127.0.0.1:0"])
        }
        if let startError {
            nwListener.cancel()
            throw NSError(domain: "LoopbackHTTPServer", code: 2, userInfo: [NSLocalizedDescriptionKey: "Listener failed: \(startError)"])
        }
        if port == 0 {
            nwListener.cancel()
            throw NSError(domain: "LoopbackHTTPServer", code: 3, userInfo: [NSLocalizedDescriptionKey: "Listener bound to port 0"])
        }
    }

    func stop() {
        listener?.cancel()
        listener = nil
        proxySession.invalidateAndCancel()
    }

    private struct RequestHead {
        let method: String
        let target: String
        let headers: [String: String]
    }

    private func handleConnection(_ connection: NWConnection) {
        connection.start(queue: connectionQueue)
        receiveLoop(connection, buffer: Data(), headEnd: nil, contentLen: nil, head: nil)
    }

    private func receiveLoop(
        _ connection: NWConnection,
        buffer: Data,
        headEnd: Int?,
        contentLen: Int?,
        head: RequestHead?
    ) {
        connection.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] chunk, _, isComplete, err in
            guard let self, err == nil else {
                connection.cancel()
                return
            }
            var data = buffer
            if let chunk, !chunk.isEmpty { data.append(chunk) }

            var curHeadEnd = headEnd
            var curLen = contentLen
            var curHead = head

            if curHeadEnd == nil {
                let delim = Data([13, 10, 13, 10])
                if let range = data.range(of: delim) {
                    curHeadEnd = range.upperBound
                    guard let parsed = self.parseHead(data.subdata(in: 0..<range.lowerBound)) else {
                        self.sendResponse(connection, status: 400, reason: "Bad Request", contentType: "application/json", body: Data("{\"detail\":\"Malformed HTTP header\"}".utf8))
                        return
                    }
                    curHead = parsed
                    if let clStr = parsed.headers["content-length"], let cl = Int(clStr.trimmingCharacters(in: .whitespaces)), cl >= 0 {
                        if cl > AppConfig.maxBodyBytes {
                            self.sendResponse(connection, status: 413, reason: "Payload Too Large", contentType: "application/json", body: Data("{\"detail\":\"Body exceeds limit\"}".utf8))
                            return
                        }
                        curLen = cl
                    } else {
                        curLen = 0
                    }
                } else {
                    if data.count > AppConfig.maxHeaderBytes || isComplete {
                        connection.cancel()
                        return
                    }
                    self.receiveLoop(connection, buffer: data, headEnd: nil, contentLen: nil, head: nil)
                    return
                }
            }

            guard let bodyStart = curHeadEnd, let reqHead = curHead, let expected = curLen else {
                connection.cancel()
                return
            }

            if data.count - bodyStart < expected {
                if isComplete {
                    connection.cancel()
                    return
                }
                self.receiveLoop(connection, buffer: data, headEnd: bodyStart, contentLen: expected, head: reqHead)
                return
            }

            let body = expected > 0 ? data.subdata(in: bodyStart..<(bodyStart + expected)) : Data()
            self.route(connection, method: reqHead.method, target: reqHead.target, headers: reqHead.headers, body: body)
        }
    }

    private func parseHead(_ raw: Data) -> RequestHead? {
        guard let text = String(data: raw, encoding: .utf8) else { return nil }
        let lines = text.components(separatedBy: "\r\n")
        guard let first = lines.first else { return nil }
        let parts = first.split(separator: " ", maxSplits: 2)
        guard parts.count >= 2 else { return nil }
        var hdrs: [String: String] = [:]
        for line in lines.dropFirst() {
            guard let idx = line.firstIndex(of: ":") else { continue }
            let k = line[..<idx].trimmingCharacters(in: .whitespaces).lowercased()
            let v = line[line.index(after: idx)...].trimmingCharacters(in: .whitespaces)
            hdrs[k] = v
        }
        return RequestHead(method: String(parts[0]).uppercased(), target: String(parts[1]), headers: hdrs)
    }

    private func route(_ connection: NWConnection, method: String, target: String, headers: [String: String], body: Data) {
        let pathOnly = target.split(separator: "?", maxSplits: 1).first.map(String.init) ?? "/"

        // Reverse-proxy /api/* to optional local Python backend (:8010)
        if pathOnly == "/api" || pathOnly.hasPrefix("/api/") {
            proxyToBackend(connection, method: method, target: target, headers: headers, body: body)
            return
        }

        guard method == "GET" || method == "HEAD" else {
            sendResponse(connection, status: 405, reason: "Method Not Allowed", contentType: "text/plain; charset=utf-8", body: Data("Method Not Allowed".utf8))
            return
        }

        // Strict path traversal guard on raw and decoded paths
        let decoded = pathOnly.removingPercentEncoding ?? pathOnly
        if decoded.contains("..") || pathOnly.contains("..") || decoded.contains("\\") {
            sendResponse(connection, status: 403, reason: "Forbidden", contentType: "text/plain; charset=utf-8", body: Data("Forbidden".utf8))
            return
        }

        let relPath = decoded == "/" ? "index.html" : String(decoded.dropFirst())
        let candidate = webRootURL.appendingPathComponent(relPath).standardizedFileURL

        guard candidate.path == standardizedRoot || candidate.path.hasPrefix(standardizedRoot + "/") else {
            sendResponse(connection, status: 403, reason: "Forbidden", contentType: "text/plain; charset=utf-8", body: Data("Forbidden".utf8))
            return
        }

        var isDir: ObjCBool = false
        let fm = FileManager.default
        let resolved: URL
        if fm.fileExists(atPath: candidate.path, isDirectory: &isDir), !isDir.boolValue {
            resolved = candidate
        } else if !relPath.contains(".") {
            resolved = webRootURL.appendingPathComponent("index.html")
        } else {
            sendResponse(connection, status: 404, reason: "Not Found", contentType: "text/plain; charset=utf-8", body: Data("Not Found".utf8))
            return
        }

        guard let fileData = try? Data(contentsOf: resolved) else {
            sendResponse(connection, status: 404, reason: "Not Found", contentType: "text/plain; charset=utf-8", body: Data("Not Found".utf8))
            return
        }

        let mime = mimeType(for: resolved.pathExtension.lowercased())
        sendResponse(connection, status: 200, reason: "OK", contentType: mime, body: method == "HEAD" ? Data() : fileData, headLength: fileData.count)
    }

    private func proxyToBackend(_ connection: NWConnection, method: String, target: String, headers: [String: String], body: Data) {
        guard let url = URL(string: target, relativeTo: backendBaseURL)?.absoluteURL else {
            sendResponse(connection, status: 400, reason: "Bad Request", contentType: "application/json", body: Data("{\"detail\":\"Invalid API target\"}".utf8))
            return
        }
        var req = URLRequest(url: url)
        req.httpMethod = method
        if let ct = headers["content-type"] { req.setValue(ct, forHTTPHeaderField: "Content-Type") }
        if !body.isEmpty { req.httpBody = body }

        let task = proxySession.dataTask(with: req) { [weak self] data, resp, err in
            guard let self else { connection.cancel(); return }
            if err != nil {
                self.sendResponse(
                    connection,
                    status: 503,
                    reason: "Service Unavailable",
                    contentType: "application/json; charset=utf-8",
                    body: Data("{\"ok\":false,\"detail\":\"Python backend (:8010) is not running; offline bundled mode active.\"}".utf8)
                )
                return
            }
            let http = resp as? HTTPURLResponse
            let status = http?.statusCode ?? 200
            let ct = http?.value(forHTTPHeaderField: "Content-Type") ?? "application/json; charset=utf-8"
            self.sendResponse(connection, status: status, reason: HTTPURLResponse.localizedString(forStatusCode: status), contentType: ct, body: data ?? Data())
        }
        task.resume()
    }

    private func sendResponse(_ connection: NWConnection, status: Int, reason: String, contentType: String, body: Data, headLength: Int? = nil) {
        let len = headLength ?? body.count
        var header = "HTTP/1.1 \(status) \(reason)\r\n"
        header += "Content-Type: \(contentType)\r\n"
        header += "Content-Length: \(len)\r\n"
        header += "X-Content-Type-Options: nosniff\r\n"
        header += "X-Frame-Options: DENY\r\n"
        header += "Referrer-Policy: no-referrer\r\n"
        header += "Cache-Control: no-store\r\n"
        header += "Connection: close\r\n\r\n"

        var out = Data(header.utf8)
        out.append(body)
        connection.send(content: out, completion: .contentProcessed { _ in
            connection.cancel()
        })
    }

    private func mimeType(for ext: String) -> String {
        switch ext {
        case "html", "htm": return "text/html; charset=utf-8"
        case "js", "mjs": return "application/javascript; charset=utf-8"
        case "css": return "text/css; charset=utf-8"
        case "json": return "application/json; charset=utf-8"
        case "svg": return "image/svg+xml"
        case "png": return "image/png"
        case "ico": return "image/x-icon"
        case "csv": return "text/csv; charset=utf-8"
        default: return "application/octet-stream"
        }
    }
}

// MARK: - Hardened Native WKWebView (Hidden Browser)

final class StudioWebView: WKWebView {
    override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) {
        let blocked = Set([
            "WKMenuItemIdentifierInspectElement",
            "WKMenuItemIdentifierReload",
            "WKMenuItemIdentifierGoBack",
            "WKMenuItemIdentifierGoForward",
            "WKMenuItemIdentifierOpenLinkInNewWindow",
            "WKMenuItemIdentifierDownloadLinkedFile",
        ])
        for item in menu.items.reversed() {
            if let id = item.identifier?.rawValue, blocked.contains(id) {
                menu.removeItem(item)
            }
        }
        super.willOpenMenu(menu, with: event)
    }
}

// MARK: - Window Controller

final class StudioWindowController: NSWindowController, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    private let server: LoopbackHTTPServer
    private(set) var webView: WKWebView!

    init(server: LoopbackHTTPServer) {
        self.server = server

        let rect = NSRect(x: 0, y: 0, width: 1420, height: 880)
        let style: NSWindow.StyleMask = [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView]
        let win = NSWindow(contentRect: rect, styleMask: style, backing: .buffered, defer: false)
        win.title = AppConfig.appName
        win.titleVisibility = .hidden
        win.titlebarAppearsTransparent = true
        win.appearance = NSAppearance(named: .aqua)
        win.backgroundColor = .white
        win.minSize = NSSize(width: 1024, height: 660)
        win.collectionBehavior = [.fullScreenPrimary]
        win.setFrameAutosaveName("BiocompulateStudioMainWindow")
        if !win.setFrameUsingName("BiocompulateStudioMainWindow") {
            win.center()
        }

        super.init(window: win)
        win.delegate = self
        setupWebView(in: win)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("init(coder:) not supported") }

    private func setupWebView(in win: NSWindow) {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.preferences.setValue(false, forKey: "developerExtrasEnabled")
        config.defaultWebpagePreferences.allowsContentJavaScript = true

        let ucc = WKUserContentController()
        let desktopFlag = WKUserScript(
            source: "document.documentElement.classList.add('bc-native-macos');",
            injectionTime: .atDocumentStart,
            forMainFrameOnly: true
        )
        ucc.addUserScript(desktopFlag)
        ucc.add(self, name: AppConfig.messageHandlerName)
        config.userContentController = ucc

        let wv = StudioWebView(frame: win.contentView?.bounds ?? .zero, configuration: config)
        wv.autoresizingMask = [.width, .height]
        wv.navigationDelegate = self
        wv.uiDelegate = self
        wv.allowsMagnification = false
        wv.allowsBackForwardNavigationGestures = false
        wv.allowsLinkPreview = false
        if #available(macOS 13.3, *) {
            wv.isInspectable = false
        }

        win.contentView = wv
        self.webView = wv
    }

    func loadStudio() {
        let req = URLRequest(url: server.baseURL, cachePolicy: .reloadIgnoringLocalCacheData)
        webView.load(req)
    }

    func triggerOpenRun() {
        webView.evaluateJavaScript("document.querySelector('input[type=\"file\"]')?.click();", completionHandler: nil)
    }

    func switchTab(index: Int) {
        webView.evaluateJavaScript("document.querySelectorAll('.bc-viewtab')[\(index)]?.click();", completionHandler: nil)
    }

    // Native file save via NSSavePanel (JSON / CSV / LaTeX exports)
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == AppConfig.messageHandlerName,
              let dict = message.body as? [String: Any],
              let type = dict["type"] as? String,
              type == "saveFile",
              let filename = dict["filename"] as? String,
              let content = dict["content"] as? String
        else { return }

        DispatchQueue.main.async { [weak self] in
            let panel = NSSavePanel()
            panel.nameFieldStringValue = filename
            panel.canCreateDirectories = true
            let handler: (NSApplication.ModalResponse) -> Void = { resp in
                guard resp == .OK, let dest = panel.url else { return }
                try? content.write(to: dest, atomically: true, encoding: .utf8)
            }
            if let win = self?.window {
                panel.beginSheetModal(for: win, completionHandler: handler)
            } else {
                handler(panel.runModal())
            }
        }
    }

    // Native <input type="file"> picker for "Open Run…"
    func webView(
        _ webView: WKWebView,
        runOpenPanelWith parameters: WKOpenPanelParameters,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping ([URL]?) -> Void
    ) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.allowedContentTypes = [.json]
        if let win = self.window {
            panel.beginSheetModal(for: win) { resp in
                completionHandler(resp == .OK ? panel.urls : nil)
            }
        } else {
            completionHandler(panel.runModal() == .OK ? panel.urls : nil)
        }
    }

    // Block external navigation away from embedded loopback origin
    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        guard let url = navigationAction.request.url else {
            decisionHandler(.cancel)
            return
        }
        if url.host == "127.0.0.1" && url.port == Int(server.port) {
            decisionHandler(.allow)
        } else {
            decisionHandler(.cancel)
        }
    }
}

// MARK: - App Delegate & Menus

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var server: LoopbackHTTPServer?
    private var windowController: StudioWindowController?

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard let webDir = Bundle.main.resourceURL?.appendingPathComponent("web") else {
            NSApp.terminate(nil)
            return
        }
        let srv = LoopbackHTTPServer(webRootURL: webDir)
        do {
            try srv.start()
        } catch {
            let alert = NSAlert()
            alert.messageText = "Failed to start \(AppConfig.appName)"
            alert.informativeText = error.localizedDescription
            alert.runModal()
            NSApp.terminate(nil)
            return
        }
        self.server = srv
        buildMenus()

        let wc = StudioWindowController(server: srv)
        self.windowController = wc
        wc.showWindow(nil)
        wc.loadStudio()
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationWillTerminate(_ notification: Notification) {
        server?.stop()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    @objc private func openRunAction() { windowController?.triggerOpenRun() }
    @objc private func reloadAction() { windowController?.loadStudio() }
    @objc private func tab0Action() { windowController?.switchTab(index: 0) }
    @objc private func tab1Action() { windowController?.switchTab(index: 1) }
    @objc private func tab2Action() { windowController?.switchTab(index: 2) }
    @objc private func tab3Action() { windowController?.switchTab(index: 3) }
    @objc private func tab4Action() { windowController?.switchTab(index: 4) }

    private func buildMenus() {
        let mainMenu = NSMenu()

        // App menu
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About \(AppConfig.appName)", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Hide \(AppConfig.appName)", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit \(AppConfig.appName)", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu

        // File menu
        let fileItem = NSMenuItem()
        mainMenu.addItem(fileItem)
        let fileMenu = NSMenu(title: "File")
        let openItem = NSMenuItem(title: "Open Sealed Run…", action: #selector(openRunAction), keyEquivalent: "o")
        openItem.target = self
        fileMenu.addItem(openItem)
        fileMenu.addItem(.separator())
        fileMenu.addItem(withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        fileItem.submenu = fileMenu

        // Edit menu (enables native Cmd+C / Cmd+V / Cmd+A)
        let editItem = NSMenuItem()
        mainMenu.addItem(editItem)
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = editMenu

        // View menu
        let viewItem = NSMenuItem()
        mainMenu.addItem(viewItem)
        let viewMenu = NSMenu(title: "View")
        let tabs: [(String, Selector, String)] = [
            ("Overview", #selector(tab0Action), "1"),
            ("Circuits (Task 1)", #selector(tab1Action), "2"),
            ("Energy Matrix", #selector(tab2Action), "3"),
            ("Crossover (Task 2)", #selector(tab3Action), "4"),
            ("Safety & Export", #selector(tab4Action), "5"),
        ]
        for (title, sel, key) in tabs {
            let item = NSMenuItem(title: title, action: sel, keyEquivalent: key)
            item.target = self
            viewMenu.addItem(item)
        }
        viewMenu.addItem(.separator())
        let rel = NSMenuItem(title: "Reload Studio", action: #selector(reloadAction), keyEquivalent: "r")
        rel.target = self
        viewMenu.addItem(rel)
        viewItem.submenu = viewMenu

        // Window menu
        let winItem = NSMenuItem()
        mainMenu.addItem(winItem)
        let winMenu = NSMenu(title: "Window")
        winMenu.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        winMenu.addItem(withTitle: "Zoom", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        winItem.submenu = winMenu

        NSApp.mainMenu = mainMenu
        NSApp.windowsMenu = winMenu
    }
}

// MARK: - Self-Test & Entrypoint

func runSelfTest() -> Int32 {
    guard let webDir = Bundle.main.resourceURL?.appendingPathComponent("web") else {
        fputs("SELF-TEST FAIL: missing Resources/web\n", stderr)
        return 1
    }
    let srv = LoopbackHTTPServer(webRootURL: webDir)
    do {
        try srv.start()
    } catch {
        fputs("SELF-TEST FAIL: \(error.localizedDescription)\n", stderr)
        return 1
    }
    defer { srv.stop() }

    func fetch(_ path: String) -> (Int, Data) {
        let sem = DispatchSemaphore(value: 0)
        var status = 0
        var body = Data()
        let url = URL(string: "http://127.0.0.1:\(srv.port)\(path)")!
        let task = URLSession.shared.dataTask(with: url) { d, r, _ in
            status = (r as? HTTPURLResponse)?.statusCode ?? 0
            body = d ?? Data()
            sem.signal()
        }
        task.resume()
        _ = sem.wait(timeout: .now() + 5.0)
        return (status, body)
    }

    let (sIndex, bIndex) = fetch("/")
    guard sIndex == 200, String(data: bIndex, encoding: .utf8)?.contains("Biocompulate Studio") == true else {
        fputs("SELF-TEST FAIL: GET / returned \(sIndex)\n", stderr)
        return 1
    }
    let (sRun, bRun) = fetch("/bundled-runs/paper-draft-v1/benchmark_run.json")
    guard sRun == 200,
          let obj = try? JSONSerialization.jsonObject(with: bRun) as? [String: Any],
          (obj["schema_version"] as? String) == "biocompulate-v0.1",
          (obj["content_sha256"] as? String)?.hasPrefix("sha256:") == true
    else {
        fputs("SELF-TEST FAIL: bundled sealed run returned \(sRun)\n", stderr)
        return 1
    }
    let (sTrav, _) = fetch("/..%2F..%2Fetc%2Fpasswd")
    guard sTrav == 403 || sTrav == 404 else {
        fputs("SELF-TEST FAIL: traversal returned \(sTrav)\n", stderr)
        return 1
    }
    print("SELF-TEST PASS: loopback http://127.0.0.1:\(srv.port)/, bundled sealed run OK, traversal blocked (\(sTrav)).")
    return 0
}

if CommandLine.arguments.contains("--self-test") {
    exit(runSelfTest())
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let delegate = AppDelegate()
app.delegate = delegate
app.run()
