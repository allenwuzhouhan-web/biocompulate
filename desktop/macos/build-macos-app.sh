#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
FRONTEND_DIST="${FRONTEND_DIST:-$PROJECT_ROOT/frontend/dist}"
SEALED_RUN="${SEALED_RUN:-$PROJECT_ROOT/runs/paper-draft-v1/benchmark_run.json}"
BUILD_DIR="$SCRIPT_DIR/build"
OUT_DIR="$PROJECT_ROOT/desktop/dist/macos"

APP_NAME="Biocompulate Studio"
EXEC_NAME="BiocompulateStudio"
APP_BUNDLE="$OUT_DIR/$APP_NAME.app"
DMG_PATH="$OUT_DIR/Biocompulate-Studio-macOS-arm64.dmg"

echo "==> Building $APP_NAME (macOS arm64 native WKWebView + Network.framework)"

if [[ ! -f "$FRONTEND_DIST/index.html" ]]; then
  echo "ERROR: $FRONTEND_DIST/index.html not found. Run 'cd frontend && npm run build' first." >&2
  exit 1
fi

if [[ ! -f "$SEALED_RUN" ]]; then
  echo "ERROR: $SEALED_RUN not found. Run 'cd backend && uv run python scripts/run_paper_suite.py' first." >&2
  exit 1
fi

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR" "$OUT_DIR"

echo "==> [1/6] Generating AppIcon.icns..."
ICONSET_DIR="$BUILD_DIR/AppIcon.iconset"
ICNS_PATH="$BUILD_DIR/AppIcon.icns"
swift "$SCRIPT_DIR/Scripts/generate-icon.swift" "$ICONSET_DIR"
iconutil -c icns "$ICONSET_DIR" -o "$ICNS_PATH"

echo "==> [2/6] Compiling arm64 Swift binary ($EXEC_NAME)..."
swiftc -O \
  -target arm64-apple-macos13.0 \
  -framework Cocoa \
  -framework WebKit \
  -framework Network \
  -framework UniformTypeIdentifiers \
  "$SCRIPT_DIR/Sources/main.swift" \
  -o "$BUILD_DIR/$EXEC_NAME"

ARCH_INFO="$(file "$BUILD_DIR/$EXEC_NAME")"
echo "    Binary: $ARCH_INFO"
if [[ "$ARCH_INFO" != *"Mach-O 64-bit executable arm64"* ]]; then
  echo "ERROR: Expected arm64 Mach-O binary, got: $ARCH_INFO" >&2
  exit 1
fi

echo "==> [3/6] Assembling $APP_NAME.app bundle..."
rm -rf "$APP_BUNDLE"
mkdir -p \
  "$APP_BUNDLE/Contents/MacOS" \
  "$APP_BUNDLE/Contents/Resources/web/bundled-runs/paper-draft-v1"

cp "$BUILD_DIR/$EXEC_NAME" "$APP_BUNDLE/Contents/MacOS/$EXEC_NAME"
chmod 755 "$APP_BUNDLE/Contents/MacOS/$EXEC_NAME"
cp "$SCRIPT_DIR/Resources/Info.plist" "$APP_BUNDLE/Contents/Info.plist"
printf 'APPLBIOC' > "$APP_BUNDLE/Contents/PkgInfo"
cp "$ICNS_PATH" "$APP_BUNDLE/Contents/Resources/AppIcon.icns"

rsync -a --delete --exclude '.DS_Store' "$FRONTEND_DIST/" "$APP_BUNDLE/Contents/Resources/web/"
mkdir -p "$APP_BUNDLE/Contents/Resources/web/bundled-runs/paper-draft-v1"
cp "$SEALED_RUN" "$APP_BUNDLE/Contents/Resources/web/bundled-runs/paper-draft-v1/benchmark_run.json"

xattr -cr "$APP_BUNDLE"

echo "==> [4/6] Validating Info.plist & ad-hoc signing bundle..."
plutil -lint "$APP_BUNDLE/Contents/Info.plist"
codesign --force --deep --sign - "$APP_BUNDLE"
codesign --verify --deep --strict --verbose=2 "$APP_BUNDLE"

echo "==> [5/6] Running headless loopback, sealed-run & path-traversal self-test..."
"$APP_BUNDLE/Contents/MacOS/$EXEC_NAME" --self-test

echo "==> [6/6] Packaging $DMG_PATH..."
rm -f "$DMG_PATH"
DMG_STAGE="$BUILD_DIR/dmg-root"
mkdir -p "$DMG_STAGE"
ditto "$APP_BUNDLE" "$DMG_STAGE/$APP_NAME.app"
ln -s /Applications "$DMG_STAGE/Applications"

hdiutil create \
  -volname "$APP_NAME" \
  -srcfolder "$DMG_STAGE" \
  -ov \
  -format UDZO \
  "$DMG_PATH" >/dev/null

rm -rf "$BUILD_DIR"

echo "==> Build complete:"
ls -lh "$DMG_PATH"
du -sh "$APP_BUNDLE"
