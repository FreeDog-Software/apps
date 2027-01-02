// Puts screenshots side by side with rounded corners on a clear background.
// Usage: swift scripts/join-screens.swift out.png 1.png 2.png ...
import AppKit

let arguments = CommandLine.arguments
let screens = arguments.dropFirst(2).map { path in
    guard let image = NSImage(contentsOfFile: path)?.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        fatalError("Can't open \(path)")
    }
    return image
}
guard let first = screens.first else { fatalError("No pictures given") }

let width = 480.0, gap = 32.0, edge = 2.0
let height = (width * Double(first.height) / Double(first.width)).rounded()
let size = CGSize(width: width * Double(screens.count) + gap * Double(screens.count - 1) + edge * 2, height: height + edge * 2)
let context = CGContext(
    data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8, bytesPerRow: 0,
    space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
context.interpolationQuality = .high
for (index, screen) in screens.enumerated() {
    let box = CGRect(x: edge + Double(index) * (width + gap), y: edge, width: width, height: height)
    let shape = CGPath(roundedRect: box, cornerWidth: 56, cornerHeight: 56, transform: nil)
    context.saveGState()
    context.addPath(shape)
    context.clip()
    context.draw(screen, in: box)
    context.restoreGState()
    // Without an edge, a white screen disappears on a white page.
    context.addPath(shape)
    context.setStrokeColor(CGColor(srgbRed: 0.5, green: 0.5, blue: 0.5, alpha: 0.5))
    context.setLineWidth(edge)
    context.strokePath()
}
let picture = context.makeImage()!

/// Whether the saved picture looks the same. Tiny differences between runs would otherwise add a new copy to every change.
func looksTheSame(as path: String) -> Bool {
    guard let old = NSImage(contentsOfFile: path)?.cgImage(forProposedRect: nil, context: nil, hints: nil),
          old.width == picture.width, old.height == picture.height else { return false }
    func pixels(_ image: CGImage) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: image.width * image.height * 4)
        CGContext(
            data: &bytes, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width * 4,
            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
            .draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        return bytes
    }
    return zip(pixels(old), pixels(picture)).count { abs(Int($0) - Int($1)) > 12 } < 40
}

if looksTheSame(as: arguments[1]) { exit(0) }
let data = NSBitmapImageRep(cgImage: picture).representation(using: .png, properties: [:])!
try data.write(to: URL(filePath: arguments[1]))
