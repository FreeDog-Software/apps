// Draws the app icon. Change `draw`, then run: swift scripts/make-icon.swift
import AppKit

struct Look {
    var file: String
    var background: UInt32
    var foreground: UInt32
}

let looks = [
    Look(file: "icon-light.png", background: 0x3D5A73, foreground: 0xFFFFFF),
    Look(file: "icon-dark.png", background: 0x16202A, foreground: 0x8FB3D1),
    Look(file: "icon-tinted.png", background: 0x000000, foreground: 0xFFFFFF),
]

/// Draws on a 1024 by 1024 canvas with the origin at the bottom left. Keep it to one simple, bold shape.
func draw(_ look: Look, in context: CGContext) {
    context.setFillColor(color(look.foreground))
    context.addPath(CGPath(
        roundedRect: CGRect(x: 312, y: 312, width: 400, height: 400), cornerWidth: 96, cornerHeight: 96, transform: nil))
    context.fillPath()
}

func color(_ hex: UInt32, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(
        srgbRed: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
        blue: CGFloat(hex & 0xFF) / 255, alpha: alpha)
}

let folder = URL(filePath: "App/Assets.xcassets/AppIcon.appiconset")
let size = 1024
for look in looks {
    let context = CGContext(
        data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0,
        space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    context.setFillColor(color(look.background))
    context.fill(CGRect(x: 0, y: 0, width: size, height: size))
    draw(look, in: context)
    let image = NSBitmapImageRep(cgImage: context.makeImage()!)
    try image.representation(using: .png, properties: [:])!.write(to: folder.appending(path: look.file))
}
