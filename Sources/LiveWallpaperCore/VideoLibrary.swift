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

    /// False for unreadable or half-written files, so a bad pick never replaces the current wallpaper.
    public static func isPlayable(_ url: URL) async -> Bool {
        (try? await AVURLAsset(url: url).load(.isPlayable)) ?? false
    }
}
