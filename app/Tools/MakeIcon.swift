import AppKit
let destination = CommandLine.arguments[1]
let image = NSImage(size: NSSize(width: 1024, height: 1024))
image.lockFocus()
let bounds = NSRect(x: 52, y: 52, width: 920, height: 920)
NSColor(calibratedRed: 0.12, green: 0.43, blue: 0.41, alpha: 1).setFill()
NSBezierPath(roundedRect: bounds, xRadius: 210, yRadius: 210).fill()
if let symbol = NSImage(systemSymbolName: "externaldrive.fill.badge.checkmark", accessibilityDescription: nil) {
    let configured = symbol.withSymbolConfiguration(.init(pointSize: 480, weight: .light)) ?? symbol
    let white = NSImage(size: configured.size)
    white.lockFocus()
    configured.draw(at: .zero, from: .zero, operation: .sourceOver, fraction: 1)
    NSColor.white.setFill(); NSRect(origin: .zero, size: configured.size).fill(using: .sourceAtop)
    white.unlockFocus()
    white.draw(in: NSRect(x: 220, y: 250, width: 584, height: 524))
}
image.unlockFocus()
if let tiff = image.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff), let png = rep.representation(using: .png, properties: [:]) {
    try png.write(to: URL(fileURLWithPath: destination))
} else { exit(2) }
// ICNS container with standard PNG representations, including Retina sizes.
if CommandLine.arguments.count > 2 {
    var chunks = Data()
    for (tag, size) in [("icp4",16),("icp5",32),("icp6",64),("ic07",128),("ic08",256),("ic09",512),("ic10",1024),("ic11",32),("ic12",64),("ic13",256),("ic14",512)] {
        guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0), let context = NSGraphicsContext(bitmapImageRep: rep) else { exit(2) }
        NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = context
        image.draw(in: NSRect(x: 0, y: 0, width: size, height: size))
        NSGraphicsContext.restoreGraphicsState()
        guard let data = rep.representation(using: .png, properties: [:]) else { exit(2) }
        chunks.append(Data(tag.utf8))
        var length = UInt32(data.count + 8).bigEndian
        withUnsafeBytes(of: &length) { chunks.append(contentsOf: $0) }
        chunks.append(data)
    }
    var result = Data("icns".utf8)
    var length = UInt32(chunks.count + 8).bigEndian
    withUnsafeBytes(of: &length) { result.append(contentsOf: $0) }
    result.append(chunks)
    try result.write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
}
