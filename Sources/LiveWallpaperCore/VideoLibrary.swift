import AVFoundation
import ImageIO
import UniformTypeIdentifiers

public enum VideoLibrary {
    public static var defaultFolder: URL {
        FileManager.default.urls(for: .moviesDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("LiveWallpaper")
    }

    /// Video files directly in `folder`, natural-sorted by name ("2" before "10"). Missing folder → [].
    public static func videos(in folder: URL) -> [URL] {
        let files = (try? FileManager.default.contentsOfDirectory(
            at: folder, includingPropertiesForKeys: [.contentTypeKey], options: [.skipsHiddenFiles])) ?? []
        return files
            .filter { (try? $0.resourceValues(forKeys: [.contentTypeKey]).contentType)??.conforms(to: .movie) == true }
            .sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }
    }

    /// Videos whose name contains every word of `query`, ignoring case and accents ("dem mua" finds "Đêm mưa").
    public static func search(_ videos: [URL], for query: String) -> [URL] {
        func plain(_ s: String) -> String {
            s.folding(options: [.caseInsensitive, .diacriticInsensitive], locale: nil).replacingOccurrences(of: "đ", with: "d")
        }
        let words = plain(query).split(separator: " ")
        return videos.filter { url in
            let name = plain(url.deletingPathExtension().lastPathComponent)
            return words.allSatisfy { name.contains($0) }
        }
    }

    /// Still frame at 1 s (or mid-video if shorter; first frames are often black), at most `maxPixelWidth` wide.
    /// Nil for unreadable files.
    public static func thumbnail(for url: URL, maxPixelWidth: CGFloat) async -> CGImage? {
        let asset = AVURLAsset(url: url)
        guard let duration = try? await asset.load(.duration), duration.seconds > 0 else { return nil }
        let generator = AVAssetImageGenerator(asset: asset)
        generator.appliesPreferredTrackTransform = true
        generator.maximumSize = CGSize(width: maxPixelWidth, height: maxPixelWidth)
        let time = CMTimeMinimum(CMTime(seconds: 1, preferredTimescale: 600),
                                 CMTimeMultiplyByRatio(duration, multiplier: 1, divisor: 2))
        return try? await generator.image(at: time).image
    }

    /// Writes a 4K-wide JPEG still of `url` into `dir` (for the system wallpaper and lock screen) and returns it.
    /// The name includes the video's modification time: macOS caches wallpapers by path, so a replaced video needs a new file.
    public static func stillImage(for url: URL, in dir: URL) async -> URL? {
        let modified = (try? url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast
        let file = dir.appendingPathComponent("\(url.deletingPathExtension().lastPathComponent)-\(Int(modified.timeIntervalSince1970)).jpg")
        if FileManager.default.fileExists(atPath: file.path) { return file }
        guard let image = await thumbnail(for: url, maxPixelWidth: 3840) else { return nil }
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        guard let dest = CGImageDestinationCreateWithURL(file as CFURL, "public.jpeg" as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(dest, image, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        return CGImageDestinationFinalize(dest) ? file : nil
    }

    /// False for unreadable or half-written files, so a bad pick never replaces the current wallpaper.
    public static func isPlayable(_ url: URL) async -> Bool {
        (try? await AVURLAsset(url: url).load(.isPlayable)) ?? false
    }
}
