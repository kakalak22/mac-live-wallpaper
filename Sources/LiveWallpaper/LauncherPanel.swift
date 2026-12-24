import AppKit
import Carbon.HIToolbox
import LiveWallpaperCore
import SwiftUI

/// What the launcher shows: the library filtered by `query`, with one selected video.
final class LauncherState: ObservableObject {
    static let columns = 4
    let library: LibraryModel
    @Published var query = "" { didSet { if query != oldValue { selected = 0 } } }
    @Published var selected = 0

    init(library: LibraryModel) {
        self.library = library
        selected = library.videos.firstIndex { $0.resolvingSymlinksInPath() == library.current } ?? 0
    }

    var results: [URL] { VideoLibrary.search(library.videos, for: query) }

    func move(_ step: Int) {
        let target = selected + step
        if results.indices.contains(target) { selected = target }
    }
}

/// Spotlight-style picker: type to filter, arrows to move, Return to use, Esc or a click elsewhere to close.
final class LauncherPanel: NSPanel {
    private let state: LauncherState

    init(library: LibraryModel) {
        state = LauncherState(library: library)
        super.init(contentRect: NSRect(x: 0, y: 0, width: 920, height: 600),
                   styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .floating
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        isReleasedWhenClosed = false
        backgroundColor = .clear
        isOpaque = false
        contentView = NSHostingView(rootView: LauncherView(state: state, library: library) { [weak self] in self?.use($0) })
        let mouse = NSEvent.mouseLocation
        if let area = (NSScreen.screens.first { $0.frame.contains(mouse) } ?? .main)?.visibleFrame {
            setFrameOrigin(NSPoint(x: area.midX - frame.width / 2, y: area.midY - frame.height / 2))
        }
    }

    override var canBecomeKey: Bool { true } // borderless windows refuse the keyboard by default

    /// SwiftUI's @FocusState only works the first time such a panel opens, so put the cursor in the search field directly.
    private func focusSearch() {
        contentView?.layoutSubtreeIfNeeded()
        func field(in view: NSView) -> NSTextField? {
            (view as? NSTextField) ?? view.subviews.lazy.compactMap(field).first
        }
        if let field = contentView.flatMap(field) { makeFirstResponder(field) }
    }

    override func becomeKey() {
        super.becomeKey()
        focusSearch()
    }

    override func resignKey() {
        super.resignKey()
        close()
    }

    override func sendEvent(_ event: NSEvent) {
        if event.type == .keyDown, !(firstResponder is NSTextView) { focusSearch() } // typed before SwiftUI settled
        // While an input method (Telex…) is composing, Return and arrows belong to it.
        let composing = (firstResponder as? NSTextView)?.hasMarkedText() ?? false
        guard event.type == .keyDown, !composing else { return super.sendEvent(event) }
        switch Int(event.keyCode) {
        case kVK_LeftArrow: state.move(-1)
        case kVK_RightArrow: state.move(1)
        case kVK_UpArrow: state.move(-LauncherState.columns)
        case kVK_DownArrow: state.move(LauncherState.columns)
        case kVK_Escape: close()
        case kVK_Return, kVK_ANSI_KeypadEnter:
            let results = state.results
            if results.indices.contains(state.selected) { use(results[state.selected]) }
        default: super.sendEvent(event)
        }
    }

    private func use(_ url: URL) {
        close()
        state.library.onPick(url)
    }
}

private struct LauncherView: View {
    @ObservedObject var state: LauncherState
    @ObservedObject var library: LibraryModel
    let onUse: (URL) -> Void

    var body: some View {
        let results = state.results
        VStack(spacing: 0) {
            HStack(spacing: 12) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField("Tìm hình nền…", text: $state.query).textFieldStyle(.plain)
                Text("\(results.count)").foregroundStyle(.secondary).font(.body.monospacedDigit())
            }
            .font(.title2)
            .padding(18)
            Divider()
            if results.isEmpty {
                Text(library.videos.isEmpty ? "Chưa có video nào" : "Không có hình nào khớp")
                    .foregroundStyle(.secondary).frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                ScrollViewReader { scroll in
                    ScrollView {
                        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8, alignment: .top), count: LauncherState.columns), spacing: 8) {
                            ForEach(Array(results.enumerated()), id: \.element) { index, url in
                                Button { onUse(url) } label: {
                                    ThumbnailCell(url: url, isCurrent: url.resolvingSymlinksInPath() == library.current)
                                        .padding(8)
                                        .background(index == state.selected ? Color.accentColor.opacity(0.35) : .clear,
                                                    in: RoundedRectangle(cornerRadius: 12))
                                }
                                .buttonStyle(.plain)
                                .accessibilityAddTraits(index == state.selected ? .isSelected : [])
                            }
                        }
                        .padding(12)
                    }
                    .onChange(of: state.selected) { if results.indices.contains($0) { scroll.scrollTo(results[$0]) } }
                    .onChange(of: state.query) { _ in
                        if let first = state.results.first { DispatchQueue.main.async { scroll.scrollTo(first, anchor: .center) } }
                    }
                    .onAppear {
                        guard results.indices.contains(state.selected) else { return }
                        let url = results[state.selected]
                        DispatchQueue.main.async { scroll.scrollTo(url, anchor: .center) } // the grid has no size yet
                    }
                }
            }
            Divider()
            Text("← ↑ ↓ → chọn    ⏎ dùng    esc đóng").font(.caption).foregroundStyle(.secondary).padding(10)
        }
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18))
        .clipShape(RoundedRectangle(cornerRadius: 18))
    }
}

/// A system-wide shortcut. Carbon's hot keys, unlike event monitors, need no Accessibility permission.
final class HotKey {
    private var ref: EventHotKeyRef?
    private var handler: EventHandlerRef?
    private let action: () -> Void

    /// Nil when another app already owns the shortcut.
    init?(keyCode: Int, modifiers: Int, action: @escaping () -> Void) {
        self.action = action
        var pressed = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, _, context in
            Unmanaged<HotKey>.fromOpaque(context!).takeUnretainedValue().action()
            return noErr
        }, 1, &pressed, Unmanaged.passUnretained(self).toOpaque(), &handler)
        let id = EventHotKeyID(signature: 0x4C57_5051, id: 1) // "LWPQ"
        guard RegisterEventHotKey(UInt32(keyCode), UInt32(modifiers), id, GetApplicationEventTarget(), 0, &ref) == noErr else { return nil }
    }

    deinit {
        if let ref { UnregisterEventHotKey(ref) }
        if let handler { RemoveEventHandler(handler) }
    }
}
