import Foundation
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
let garbage = dir.appendingPathComponent("garbage.mp4")
fm.createFile(atPath: garbage.path, contents: Data((0..<4096).map { _ in UInt8.random(in: 0...255) }))
var playable: Bool?
Task { playable = await VideoLibrary.isPlayable(garbage) }
spinMainRunLoop(seconds: 10) { playable != nil }
check(playable == false, "isPlayable: garbage -> false")
check(VideoLibrary.defaultFolder.path.hasSuffix("Movies/LiveWallpaper"), "default folder")

// FolderWatcher
var fired = false, firedOnMain = false
let watcher = FolderWatcher(url: dir) { fired = true; firedOnMain = Thread.isMainThread }
fm.createFile(atPath: dir.appendingPathComponent("new.mp4").path, contents: Data())
spinMainRunLoop(seconds: 2) { fired }
check(watcher != nil && fired && firedOnMain, "watcher: fires on main after write (watcher=\(watcher != nil) fired=\(fired) main=\(firedOnMain))")
check(FolderWatcher(url: dir.appendingPathComponent("missing"), onChange: {}) == nil, "watcher: missing folder -> nil")

print("SelfCheck OK")
