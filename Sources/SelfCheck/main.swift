import Foundation
import LiveWallpaperCore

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
check(await VideoLibrary.isPlayable(garbage) == false, "isPlayable: garbage -> false")
check(VideoLibrary.defaultFolder.path.hasSuffix("Movies/LiveWallpaper"), "default folder")

print("SelfCheck OK")
