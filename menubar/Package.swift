// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "FactoryStatus",
    platforms: [.macOS(.v15)],
    targets: [
        .target(name: "FactoryKit"),
        .executableTarget(name: "FactoryStatus", dependencies: ["FactoryKit"]),
        .testTarget(name: "FactoryKitTests", dependencies: ["FactoryKit"]),
    ]
)
