#!/usr/bin/env swift
import AppKit
import CoreGraphics
import Foundation

guard CommandLine.arguments.count >= 2 else {
    fputs("Usage: generate-icon.swift <output.iconset>\n", stderr)
    exit(1)
}

let iconsetPath = CommandLine.arguments[1]
try FileManager.default.createDirectory(atPath: iconsetPath, withIntermediateDirectories: true)

struct IconSpec {
    let filename: String
    let pixels: Int
}

let specs: [IconSpec] = [
    IconSpec(filename: "icon_16x16.png", pixels: 16),
    IconSpec(filename: "icon_16x16@2x.png", pixels: 32),
    IconSpec(filename: "icon_32x32.png", pixels: 32),
    IconSpec(filename: "icon_32x32@2x.png", pixels: 64),
    IconSpec(filename: "icon_128x128.png", pixels: 128),
    IconSpec(filename: "icon_128x128@2x.png", pixels: 256),
    IconSpec(filename: "icon_256x256.png", pixels: 256),
    IconSpec(filename: "icon_256x256@2x.png", pixels: 512),
    IconSpec(filename: "icon_512x512.png", pixels: 512),
    IconSpec(filename: "icon_512x512@2x.png", pixels: 1024),
]

func rgba(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1.0) -> CGColor {
    CGColor(srgbRed: r / 255.0, green: g / 255.0, blue: b / 255.0, alpha: a)
}

func renderIcon(size: Int) -> Data? {
    let colorSpace = CGColorSpace(name: CGColorSpace.sRGB)!
    guard let ctx = CGContext(
        data: nil,
        width: size,
        height: size,
        bitsPerComponent: 8,
        bytesPerRow: 0,
        space: colorSpace,
        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
    ) else { return nil }

    ctx.interpolationQuality = .high
    ctx.setAllowsAntialiasing(true)
    ctx.setShouldAntialias(true)

    let scale = CGFloat(size) / 1024.0
    ctx.translateBy(x: 0, y: CGFloat(size))
    ctx.scaleBy(x: scale, y: -scale)

    let tile = CGRect(x: 100, y: 100, width: 824, height: 824)
    let squircle = CGPath(roundedRect: tile, cornerWidth: 186, cornerHeight: 186, transform: nil)

    // Elevation shadow
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: 22), blur: 36, color: rgba(15, 32, 58, 0.24))
    ctx.addPath(squircle)
    ctx.setFillColor(rgba(255, 255, 255))
    ctx.fillPath()
    ctx.restoreGState()

    // Clipped surface
    ctx.saveGState()
    ctx.addPath(squircle)
    ctx.clip()

    let bg = CGGradient(
        colorsSpace: colorSpace,
        colors: [rgba(255, 255, 255), rgba(244, 249, 253), rgba(235, 244, 252)] as CFArray,
        locations: [0.0, 0.65, 1.0]
    )!
    ctx.drawLinearGradient(bg, start: CGPoint(x: 512, y: 100), end: CGPoint(x: 512, y: 924), options: [])

    // Subtle scientific grid
    if size >= 64 {
        ctx.setStrokeColor(rgba(0, 148, 225, 0.08))
        ctx.setLineWidth(3.0)
        stride(from: 180, through: 860, by: 68).forEach { pos in
            let p = CGFloat(pos)
            ctx.move(to: CGPoint(x: p, y: 100))
            ctx.addLine(to: CGPoint(x: p, y: 924))
            ctx.move(to: CGPoint(x: 100, y: p))
            ctx.addLine(to: CGPoint(x: 924, y: p))
        }
        ctx.strokePath()
    }

    // SnapGene cyan top bar
    ctx.setFillColor(rgba(0, 192, 255, 0.25))
    ctx.fill(CGRect(x: 100, y: 100, width: 824, height: 28))
    ctx.setFillColor(rgba(0, 192, 255, 0.95))
    ctx.fill(CGRect(x: 100, y: 128, width: 824, height: 5))

    // Center SnapGene cyan comparator divider
    ctx.setStrokeColor(rgba(0, 192, 255, 0.65))
    ctx.setLineWidth(size <= 32 ? 10 : 6)
    ctx.setLineDash(phase: 0, lengths: [18, 14])
    ctx.move(to: CGPoint(x: 512, y: 210))
    ctx.addLine(to: CGPoint(x: 512, y: 830))
    ctx.strokePath()
    ctx.setLineDash(phase: 0, lengths: [])

    // LEFT HALF: Biological DNA Double Helix (BCMT green #1d8a35)
    let helixStroke: CGFloat = size <= 32 ? 32 : 24
    ctx.setLineCap(.round)
    ctx.setLineJoin(.round)

    // Base-pair rungs
    let rungYs: [CGFloat] = [285, 365, 445, 525, 605, 685, 765]
    for (idx, y) in rungYs.enumerated() {
        let phase = CGFloat(idx) * 0.95
        let offset = sin(phase) * 86
        let x1 = 316 - offset
        let x2 = 316 + offset
        if abs(x2 - x1) > 26 {
            ctx.setStrokeColor(rgba(29, 138, 53, 0.38))
            ctx.setLineWidth(size <= 32 ? 16 : 12)
            ctx.move(to: CGPoint(x: x1, y: y))
            ctx.addLine(to: CGPoint(x: x2, y: y))
            ctx.strokePath()
        }
    }

    // Two intertwined helix strands
    for strandSign in [-1.0, 1.0] as [CGFloat] {
        ctx.beginPath()
        let steps = 48
        for i in 0...steps {
            let t = CGFloat(i) / CGFloat(steps)
            let y: CGFloat = 240 + t * 560
            let x: CGFloat = 316 + strandSign * sin(t * CGFloat.pi * 2.15) * 92
            if i == 0 {
                ctx.move(to: CGPoint(x: x, y: y))
            } else {
                ctx.addLine(to: CGPoint(x: x, y: y))
            }
        }
        ctx.setStrokeColor(strandSign > 0 ? rgba(29, 138, 53, 0.96) : rgba(15, 118, 110, 0.85))
        ctx.setLineWidth(helixStroke)
        ctx.strokePath()
    }

    // RIGHT HALF: Silicon CMOS Die & Pins (SnapGene blue #0068f5)
    let die = CGRect(x: 616, y: 388, width: 196, height: 248)
    let diePath = CGPath(roundedRect: die, cornerWidth: 28, cornerHeight: 28, transform: nil)
    // Pins
    ctx.setStrokeColor(rgba(0, 104, 245, 0.88))
    ctx.setLineWidth(size <= 32 ? 22 : 16)
    for py in [432, 488, 544, 600] as [CGFloat] {
        ctx.move(to: CGPoint(x: 564, y: py))
        ctx.addLine(to: CGPoint(x: 616, y: py))
        ctx.move(to: CGPoint(x: 812, y: py))
        ctx.addLine(to: CGPoint(x: 864, y: py))
    }
    for px in [666, 714, 762] as [CGFloat] {
        ctx.move(to: CGPoint(x: px, y: 336))
        ctx.addLine(to: CGPoint(x: px, y: 388))
        ctx.move(to: CGPoint(x: px, y: 636))
        ctx.addLine(to: CGPoint(x: px, y: 688))
    }
    ctx.strokePath()

    // Die body
    ctx.addPath(diePath)
    ctx.setFillColor(rgba(238, 245, 255, 1.0))
    ctx.fillPath()
    ctx.addPath(diePath)
    ctx.setStrokeColor(rgba(0, 104, 245, 0.96))
    ctx.setLineWidth(size <= 32 ? 22 : 16)
    ctx.strokePath()

    // Inner silicon logic core square
    let core = CGRect(x: 662, y: 452, width: 104, height: 120)
    let corePath = CGPath(roundedRect: core, cornerWidth: 14, cornerHeight: 14, transform: nil)
    ctx.addPath(corePath)
    ctx.setFillColor(rgba(0, 104, 245, 0.92))
    ctx.fillPath()

    // Subtle crisp inner border
    ctx.addPath(squircle)
    ctx.setStrokeColor(rgba(184, 205, 222, 0.85))
    ctx.setLineWidth(8)
    ctx.strokePath()

    ctx.restoreGState()

    guard let cgImage = ctx.makeImage() else { return nil }
    let rep = NSBitmapImageRep(cgImage: cgImage)
    rep.size = NSSize(width: size, height: size)
    return rep.representation(using: .png, properties: [:])
}

for spec in specs {
    guard let png = renderIcon(size: spec.pixels) else {
        fputs("Failed to render \(spec.filename)\n", stderr)
        exit(1)
    }
    try png.write(to: URL(fileURLWithPath: iconsetPath).appendingPathComponent(spec.filename))
}
