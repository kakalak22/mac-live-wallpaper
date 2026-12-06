// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "LiveWallpaper",
    platforms: [.macOS(.v13)],
    targets: [
        .target(name: "LiveWallpaperCore"),
        .executableTarget(name: "LiveWallpaper", dependencies: ["LiveWallpaperCore"]),
        // No Xcode on this machine, so no XCTest/swift-testing: checks run as `swift run SelfCheck`.
        .executableTarget(name: "SelfCheck", dependencies: ["LiveWallpaperCore"], exclude: ["Fixtures"]),
    ]
)
