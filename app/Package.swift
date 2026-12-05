// swift-tools-version: 6.0
import PackageDescription
let package = Package(
    name: "MacBorgBackup",
    platforms: [.macOS(.v14)],
    products: [.executable(name: "MacBorgBackup", targets: ["MacBorgBackup"])],
    targets: [.executableTarget(name: "MacBorgBackup", path: "Sources/MacBorgBackup")]
)
