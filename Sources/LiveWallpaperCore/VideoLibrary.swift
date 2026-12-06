import AVFoundation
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

    /// False for unreadable or half-written files, so a bad pick never replaces the current wallpaper.
    public static func isPlayable(_ url: URL) async -> Bool {
        (try? await AVURLAsset(url: url).load(.isPlayable)) ?? false
    }
}
