import AppKit
import LiveWallpaperCore

/// Keep top-level code synchronous (no `await`): async top-level code runs inside a main-queue block,
/// where a nested run loop can't deliver other main-queue work such as FolderWatcher events.
func spinMainRunLoop(seconds: TimeInterval, until done: () -> Bool) {
    let end = Date().addingTimeInterval(seconds)
    while !done() && Date() < end { RunLoop.main.run(until: Date().addingTimeInterval(0.1)) }
}

func check(_ ok: Bool, _ msg: String) {
    if !ok { print("FAIL: \(msg)"); exit(1) }
}

let fm = FileManager.default
let dir = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
try! fm.createDirectory(at: dir, withIntermediateDirectories: true)
defer { try? fm.removeItem(at: dir) }
for name in ["rooftop 10.mp4", "rooftop 2.mp4", "Đêm mưa.mov", ".DS_Store", ".hidden.mp4",
             "notes.txt", "render.mp4.part", "clip.crdownload"] {
    fm.createFile(atPath: dir.appendingPathComponent(name).path, contents: Data())
}

// VideoLibrary
check(VideoLibrary.videos(in: dir).map(\.lastPathComponent) == ["Đêm mưa.mov", "rooftop 2.mp4", "rooftop 10.mp4"],
      "scan: filter + natural sort, got \(VideoLibrary.videos(in: dir).map(\.lastPathComponent))")
check(VideoLibrary.videos(in: dir.appendingPathComponent("missing")) == [], "scan: missing folder -> []")
let names = ["girl-cel-swordswoman.mp4", "girl-rainy-window.mp4", "Đêm mưa.mov"].map { dir.appendingPathComponent($0) }
check(VideoLibrary.search(names, for: "") == names, "search: empty query -> all")
check(VideoLibrary.search(names, for: " GIRL  cel") == [names[0]], "search: every word, any case")
check(VideoLibrary.search(names, for: "dem mua") == [names[2]] && VideoLibrary.search(names, for: "đêm") == [names[2]], "search: accents optional")
check(VideoLibrary.search(names, for: "mp4") == [], "search: ignores the extension")
let garbage = dir.appendingPathComponent("garbage.mp4")
fm.createFile(atPath: garbage.path, contents: Data((0..<4096).map { _ in UInt8.random(in: 0...255) }))
var playable: Bool?
Task { playable = await VideoLibrary.isPlayable(garbage) }
spinMainRunLoop(seconds: 10) { playable != nil }
check(playable == false, "isPlayable: garbage -> false")
check(VideoLibrary.defaultFolder.path.hasSuffix("Movies/LiveWallpaper"), "default folder")

// Thumbnails
let fixture = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures/red-2s.mp4")
var thumb: CGImage??, garbageThumb: CGImage??
Task { thumb = .some(await VideoLibrary.thumbnail(for: fixture, maxPixelWidth: 32)) }
Task { garbageThumb = .some(await VideoLibrary.thumbnail(for: garbage, maxPixelWidth: 32)) }
spinMainRunLoop(seconds: 10) { thumb != nil && garbageThumb != nil }
if case let .some(.some(img)) = thumb {
    check(img.width <= 32 && img.width > 0, "thumbnail: width capped at 32, got \(img.width)")
    let rgb = NSBitmapImageRep(cgImage: img).colorAt(x: img.width / 2, y: img.height / 2)!.usingColorSpace(.sRGB)!
    check(rgb.redComponent > 0.8 && rgb.greenComponent < 0.3, "thumbnail: red frame, got \(rgb)")
} else { check(false, "thumbnail: fixture -> image") }
check(garbageThumb == .some(nil), "thumbnail: garbage -> nil")

// Still image for the system wallpaper / lock screen
let stillDir = dir.appendingPathComponent("stills")
var still: URL??, garbageStill: URL??
Task { still = .some(await VideoLibrary.stillImage(for: fixture, in: stillDir)) }
Task { garbageStill = .some(await VideoLibrary.stillImage(for: garbage, in: stillDir)) }
spinMainRunLoop(seconds: 10) { still != nil && garbageStill != nil }
if case let .some(.some(file)) = still {
    check(file.pathExtension == "jpg" && file.lastPathComponent.hasPrefix("red-2s"), "still: named after video, got \(file.lastPathComponent)")
    check(NSImage(contentsOf: file) != nil, "still: readable image")
} else { check(false, "still: fixture -> file") }
check(garbageStill == .some(nil), "still: garbage -> nil")

// FolderWatcher
var fired = false, firedOnMain = false
let watcher = FolderWatcher(url: dir) { fired = true; firedOnMain = Thread.isMainThread }
fm.createFile(atPath: dir.appendingPathComponent("new.mp4").path, contents: Data())
spinMainRunLoop(seconds: 2) { fired }
check(watcher != nil && fired && firedOnMain, "watcher: fires on main after write (watcher=\(watcher != nil) fired=\(fired) main=\(firedOnMain))")
check(FolderWatcher(url: dir.appendingPathComponent("missing"), onChange: {}) == nil, "watcher: missing folder -> nil")

print("SelfCheck OK")
