// Run from the project root. With no arguments, reuse the app's saved recipe.
import AppKit

struct Recipe: Codable {
    let symbol: String
    let color: String
}

struct Catalog: Decodable {
    struct Palette: Decodable {
        let field, top, darkField, darkTop, darkSymbol: String
        let accentLight, accentDark: String
    }
    let palette: [String: Palette]
    let symbols: [String: String]
}

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data("make-icon: \(message)\n".utf8))
    exit(1)
}

func png(_ svg: String) -> Data {
    // A fixed bitmap avoids Retina scaling and keeps the PNG opaque, including at the corners.
    guard let image = NSImage(data: Data(svg.utf8)),
          let space = CGColorSpace(name: CGColorSpace.sRGB),
          let context = CGContext(
            data: nil, width: 1024, height: 1024, bitsPerComponent: 8, bytesPerRow: 0,
            space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    else { fail("Could not load the icon artwork.") }
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
    image.draw(in: CGRect(x: 0, y: 0, width: 1024, height: 1024))
    guard let bitmap = context.makeImage(),
          let data = NSBitmapImageRep(cgImage: bitmap).representation(using: .png, properties: [:])
    else { fail("Could not encode the icon as PNG.") }
    return data
}

func accent(_ hex: String, dark: Bool = false) -> [String: Any] {
    guard hex.count == 7, hex.hasPrefix("#"), let rgb = UInt32(hex.dropFirst(), radix: 16) else {
        fail("Invalid accent color: \(hex)")
    }
    func component(_ shift: Int) -> String {
        String(format: "%.6f", Double((rgb >> shift) & 255) / 255)
    }
    let components = ["red": component(16), "green": component(8), "blue": component(0), "alpha": "1.000"]
    var entry: [String: Any] = ["idiom": "universal", "color": ["color-space": "srgb", "components": components]]
    if dark { entry["appearances"] = [["appearance": "luminosity", "value": "dark"]] }
    return entry
}

do {
    let brand = URL(filePath: "brand")
    let recipeURL = brand.appending(path: "icon.json")
    let args = Array(CommandLine.arguments.dropFirst())
    let recipe: Recipe
    if args.isEmpty {
        recipe = try JSONDecoder().decode(Recipe.self, from: Data(contentsOf: recipeURL))
    } else if args.count == 4, args[0] == "--symbol", args[2] == "--color" {
        recipe = Recipe(symbol: args[1], color: args[3])
    } else {
        fail("Usage: swift scripts/make-icon.swift [--symbol Check --color Clover]")
    }

    let catalog = try JSONDecoder().decode(Catalog.self, from: Data(contentsOf: brand.appending(path: "FreeDog.json")))
    guard let symbol = catalog.symbols[recipe.symbol] else {
        fail("Unknown symbol \(recipe.symbol). Choose from: \(catalog.symbols.keys.sorted().joined(separator: ", "))")
    }
    guard let color = catalog.palette[recipe.color] else {
        fail("Unknown color \(recipe.color). Choose from: \(catalog.palette.keys.sorted().joined(separator: ", "))")
    }

    let template = try String(contentsOf: brand.appending(path: "icon.svg.in"), encoding: .utf8)
        .replacingOccurrences(of: "@SYMBOL@", with: symbol)
    func icon(_ top: String, _ field: String, _ ink: String, tongue: String = "#FF765B") -> Data {
        png(template.replacingOccurrences(of: "@TOP@", with: top)
            .replacingOccurrences(of: "@FIELD@", with: field)
            .replacingOccurrences(of: "@INK@", with: ink)
            .replacingOccurrences(of: "@TONGUE@", with: tongue))
    }
    let icons = [
        "icon-light.png": icon(color.top, color.field, "#FFFFFF"),
        "icon-dark.png": icon(color.darkTop, color.darkField, color.darkSymbol),
        "icon-tinted.png": icon("#242424", "#000000", "#FFFFFF", tongue: "#999999"),
    ]
    let accentData = try JSONSerialization.data(withJSONObject: [
        "colors": [accent(color.accentLight), accent(color.accentDark, dark: true)],
        "info": ["author": "xcode", "version": 1],
    ], options: [.prettyPrinted, .sortedKeys])

    let assets = URL(filePath: "App/Assets.xcassets")
    let accents = assets.appending(path: "AccentColor.colorset")
    try FileManager.default.createDirectory(at: accents, withIntermediateDirectories: true)
    for (name, data) in icons {
        try data.write(to: assets.appending(path: "AppIcon.appiconset/\(name)"), options: .atomic)
    }
    try (accentData + Data("\n".utf8)).write(to: accents.appending(path: "Contents.json"), options: .atomic)
    if !args.isEmpty {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        try (encoder.encode(recipe) + Data("\n".utf8)).write(to: recipeURL, options: .atomic)
    }
    print("FreeDog icon and accent: \(recipe.symbol) / \(recipe.color)")
} catch {
    fail(String(describing: error))
}
