import SwiftUI
import LiveWallpaperCore

/// State the library window shows; AppDelegate keeps it in sync with the folder and the playing video.
final class LibraryModel: ObservableObject {
    @Published var videos: [URL] = []
    @Published var current: URL?          // symlink-resolved path of the playing video
    @Published var folder: URL = VideoLibrary.defaultFolder
    var onPick: (URL) -> Void = { _ in }
    var onOpenFolder: () -> Void = {}
    var onChooseFolder: () -> Void = {}
}

struct LibraryView: View {
    @ObservedObject var model: LibraryModel

    var body: some View {
        VStack(spacing: 0) {
            if model.videos.isEmpty {
                VStack(spacing: 12) {
                    Image(systemName: "film.stack").font(.system(size: 40)).foregroundStyle(.secondary)
                    Text("Chưa có video nào").font(.headline)
                    Text("Bỏ file .mp4 hoặc .mov vào thư mục, video sẽ tự hiện ở đây.")
                        .foregroundStyle(.secondary)
                    Button("Mở thư mục", action: model.onOpenFolder)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                ScrollView {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 200), spacing: 16, alignment: .top)], spacing: 16) {
                        ForEach(model.videos, id: \.self) { url in
                            Button { model.onPick(url) } label: {
                                ThumbnailCell(url: url, isCurrent: url.resolvingSymlinksInPath() == model.current)
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .padding(16)
                }
            }
            Divider()
            HStack {
                Text((model.folder.path as NSString).abbreviatingWithTildeInPath)
                    .lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
                Spacer()
                Button("Mở thư mục", action: model.onOpenFolder)
                Button("Đổi thư mục…", action: model.onChooseFolder)
            }
            .padding(12)
        }
        .frame(minWidth: 480, minHeight: 320)
    }
}

struct ThumbnailCell: View {
    let url: URL
    let isCurrent: Bool
    private static let cache = NSCache<NSString, CGImage>() // so the launcher opens with its pictures ready
    @State private var image: CGImage?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            ZStack {
                Rectangle().fill(.quaternary)
                if let image {
                    Image(decorative: image, scale: 1).resizable().scaledToFill()
                }
            }
            .aspectRatio(16 / 9, contentMode: .fit)
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .overlay(RoundedRectangle(cornerRadius: 8).stroke(isCurrent ? Color.accentColor : .clear, lineWidth: 3))

            Text(url.deletingPathExtension().lastPathComponent).lineLimit(1).truncationMode(.middle)
            if isCurrent {
                Label("Đang dùng", systemImage: "checkmark.circle.fill").font(.caption).foregroundStyle(.tint)
            }
        }
        .contentShape(Rectangle())
        .accessibilityLabel(url.lastPathComponent + (isCurrent ? ", đang dùng" : ""))
        .task(id: url) {
            let modified = (try? FileManager.default.attributesOfItem(atPath: url.path)[.modificationDate] as? Date) ?? .distantPast
            let key = "\(url.path)|\(modified.timeIntervalSince1970)" as NSString // a replaced video needs a new picture
            if let cached = Self.cache.object(forKey: key) { image = cached; return }
            image = await VideoLibrary.thumbnail(for: url, maxPixelWidth: 480)
            if let image { Self.cache.setObject(image, forKey: key) }
        }
    }
}
