import AppKit
import AVFoundation
import Carbon.HIToolbox
import IOKit.ps
import LiveWallpaperCore
import ServiceManagement
import SwiftUI

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private let player = AVQueuePlayer()
    private var looper: AVPlayerLooper?
    private var windows: [NSWindow] = []
    private var statusItem: NSStatusItem!
    private let pauseItem = NSMenuItem(title: "Tạm dừng", action: #selector(togglePause), keyEquivalent: "p")
    private let batteryItem = NSMenuItem(title: "Dừng khi chạy pin", action: #selector(toggleBattery), keyEquivalent: "")
    private var userPaused = false
    private var screensAsleep = false
    private let menu = NSMenu()
    private var watcher: FolderWatcher?
    private let library = LibraryModel()
    private var libraryWindow: NSWindow?
    private var launcher: LauncherPanel?
    private var launcherKey: HotKey?
    private var currentStill: URL?
    private var libraryFolder: URL {
        get { UserDefaults.standard.string(forKey: "libraryFolder").map { URL(fileURLWithPath: $0) } ?? VideoLibrary.defaultFolder }
        set { UserDefaults.standard.set(newValue.path, forKey: "libraryFolder") }
    }

    func applicationDidFinishLaunching(_ note: Notification) {
        UserDefaults.standard.register(defaults: ["pauseOnBattery": true])
        player.isMuted = true
        player.preventsDisplaySleepDuringVideoPlayback = false // let the Mac sleep as usual

        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        statusItem.button?.image = NSImage(systemSymbolName: "play.rectangle", accessibilityDescription: "Live Wallpaper")
        menu.delegate = self
        library.onPick = { [weak self] in self?.switchTo($0) }
        library.onOpenFolder = { [weak self] in self?.openFolder() }
        library.onChooseFolder = { [weak self] in self?.chooseFolder() }
        statusItem.menu = menu
        launcherKey = HotKey(keyCode: kVK_ANSI_W, modifiers: controlKey | optionKey) { [weak self] in self?.toggleLauncher() }
        watchLibrary()

        rebuildWindows()
        NotificationCenter.default.addObserver(self, selector: #selector(rebuildWindows),
                                               name: NSApplication.didChangeScreenParametersNotification, object: nil)
        let ws = NSWorkspace.shared.notificationCenter
        ws.addObserver(self, selector: #selector(screensSlept), name: NSWorkspace.screensDidSleepNotification, object: nil)
        ws.addObserver(self, selector: #selector(screensWoke), name: NSWorkspace.screensDidWakeNotification, object: nil)
        // macOS only lets an app set the wallpaper of the Space currently shown, so re-apply on every Space switch.
        ws.addObserver(self, selector: #selector(applyStill), name: NSWorkspace.activeSpaceDidChangeNotification, object: nil)
        // Re-check playback whenever the Mac switches between AC power and battery.
        if let src = IOPSNotificationCreateRunLoopSource({ ctx in
            Unmanaged<AppDelegate>.fromOpaque(ctx!).takeUnretainedValue().updatePlayback()
        }, Unmanaged.passUnretained(self).toOpaque())?.takeRetainedValue() {
            CFRunLoopAddSource(CFRunLoopGetMain(), src, .defaultMode)
        }

        if let path = UserDefaults.standard.string(forKey: "videoPath"), FileManager.default.fileExists(atPath: path) {
            play(URL(fileURLWithPath: path))
        } else if let first = VideoLibrary.videos(in: libraryFolder).first {
            switchTo(first)
        } else {
            showLibrary() // nothing to play yet: show where videos go
        }
    }

    /// Opening the app again (Spotlight, Launchpad, `open`) shows the library, even if the menu bar icon is hidden.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showLibrary()
        return true
    }

    @objc private func showLibrary() {
        if libraryWindow == nil {
            let w = NSWindow(contentViewController: NSHostingController(rootView: LibraryView(model: library)))
            w.title = "Thư viện hình nền"
            w.setContentSize(NSSize(width: 720, height: 480))
            w.isReleasedWhenClosed = false
            w.center()
            w.setFrameAutosaveName("LibraryWindow")
            libraryWindow = w
        }
        rebuildMenu()
        NSApp.activate(ignoringOtherApps: true)
        libraryWindow?.makeKeyAndOrderFront(nil)
    }

    @objc private func toggleLauncher() {
        if let launcher, launcher.isVisible { return launcher.close() }
        rebuildMenu() // refreshes the video list
        launcher = LauncherPanel(library: library)
        launcher?.makeKeyAndOrderFront(nil)
    }

    /// One borderless window per screen, at desktop level: below Finder's icons, above nothing.
    @objc private func rebuildWindows() {
        NotificationCenter.default.removeObserver(self, name: NSWindow.didChangeOcclusionStateNotification, object: nil)
        windows.forEach { $0.orderOut(nil) }
        windows = NSScreen.screens.map { screen in
            let w = NSWindow(contentRect: screen.frame, styleMask: .borderless, backing: .buffered, defer: false)
            w.level = NSWindow.Level(Int(CGWindowLevelForKey(.desktopWindow)))
            w.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
            w.ignoresMouseEvents = true
            w.isReleasedWhenClosed = false
            w.backgroundColor = .clear // transparent until a video plays, so an empty library shows the system wallpaper, not black
            w.isOpaque = false
            let view = NSView()
            let layer = AVPlayerLayer(player: player)
            layer.videoGravity = .resizeAspectFill
            view.layer = layer
            view.wantsLayer = true
            w.contentView = view
            w.setFrame(screen.frame, display: true)
            w.orderFront(nil)
            NotificationCenter.default.addObserver(self, selector: #selector(updatePlayback),
                                                   name: NSWindow.didChangeOcclusionStateNotification, object: w)
            return w
        }
        applyStill()
        updatePlayback()
    }

    private func play(_ url: URL) {
        looper?.disableLooping()
        player.removeAllItems()
        looper = AVPlayerLooper(player: player, templateItem: AVPlayerItem(url: url))
        UserDefaults.standard.set(url.path, forKey: "videoPath")
        rebuildMenu()
        updatePlayback()
        Task { @MainActor in
            let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
                .appendingPathComponent("LiveWallpaper/Stills")
            let still = await VideoLibrary.stillImage(for: url, in: dir)
            guard UserDefaults.standard.string(forKey: "videoPath") == url.path else { return } // a newer pick won
            currentStill = still
            applyStill()
        }
    }

    /// Mirror the video as the system wallpaper, which Mission Control and the lock screen show
    /// (neither can show a live window).
    @objc private func applyStill() {
        guard let still = currentStill else { return }
        let options: [NSWorkspace.DesktopImageOptionKey: Any] = [
            .imageScaling: NSImageScaling.scaleProportionallyUpOrDown.rawValue, .allowClipping: true]
        for screen in NSScreen.screens where NSWorkspace.shared.desktopImageURL(for: screen) != still {
            try? NSWorkspace.shared.setDesktopImageURL(still, for: screen, options: options)
        }
    }

    /// Play only when it can be seen and it's cheap: not paused, screens awake, some window visible, not on battery (unless allowed).
    @objc private func updatePlayback() {
        let visible = windows.contains { $0.occlusionState.contains(.visible) }
        let onBattery = (IOPSGetProvidingPowerSourceType(nil)?.takeUnretainedValue() as String?) == kIOPMBatteryPowerKey
        let pauseOnBattery = UserDefaults.standard.bool(forKey: "pauseOnBattery")
        let shouldPlay = looper != nil && !userPaused && !screensAsleep && visible && !(onBattery && pauseOnBattery)
        shouldPlay ? player.play() : player.pause()
        pauseItem.title = userPaused ? "Tiếp tục" : "Tạm dừng"
        batteryItem.state = pauseOnBattery ? .on : .off
    }

    // MARK: Library

    private func watchLibrary() {
        try? FileManager.default.createDirectory(at: libraryFolder, withIntermediateDirectories: true)
        watcher = FolderWatcher(url: libraryFolder) { [weak self] in self?.rebuildMenu() }
        rebuildMenu()
    }

    func menuNeedsUpdate(_ menu: NSMenu) { rebuildMenu() }

    private func rebuildMenu() {
        menu.removeAllItems()
        let current = UserDefaults.standard.string(forKey: "videoPath").map { URL(fileURLWithPath: $0).resolvingSymlinksInPath() }
        let videos = VideoLibrary.videos(in: libraryFolder)
        library.videos = videos
        library.current = current
        library.folder = libraryFolder
        let quick = NSMenuItem(title: "Chọn nhanh…", action: #selector(toggleLauncher), keyEquivalent: launcherKey == nil ? "" : "w")
        quick.keyEquivalentModifierMask = [.control, .option]
        menu.addItem(quick)
        menu.addItem(NSMenuItem(title: "Mở thư viện…", action: #selector(showLibrary), keyEquivalent: "l"))
        menu.addItem(.separator())
        if videos.isEmpty { menu.addItem(NSMenuItem(title: "(Thư mục trống)", action: nil, keyEquivalent: "")) }
        for url in videos {
            let item = NSMenuItem(title: url.lastPathComponent, action: #selector(pickVideo(_:)), keyEquivalent: "")
            item.representedObject = url
            item.state = url.resolvingSymlinksInPath() == current ? .on : .off
            menu.addItem(item)
        }
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "Mở thư mục", action: #selector(openFolder), keyEquivalent: ""))
        menu.addItem(NSMenuItem(title: "Chọn thư mục…", action: #selector(chooseFolder), keyEquivalent: ""))
        menu.addItem(.separator())
        menu.addItem(pauseItem)
        menu.addItem(batteryItem)
        if Bundle.main.bundleIdentifier != nil { // only meaningful when running as LiveWallpaper.app
            let login = NSMenuItem(title: "Mở khi đăng nhập", action: #selector(toggleLaunchAtLogin), keyEquivalent: "")
            login.state = launchesAtLogin ? .on : .off
            menu.addItem(login)
        }
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "Thoát", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        menu.items.forEach { if $0.action != #selector(NSApplication.terminate(_:)) { $0.target = self } }
    }

    @objc private func pickVideo(_ sender: NSMenuItem) {
        if let url = sender.representedObject as? URL { switchTo(url) }
    }

    /// Only replace the current wallpaper with a file that actually plays (not half-written or broken).
    private func switchTo(_ url: URL) {
        Task { @MainActor in
            if await VideoLibrary.isPlayable(url) { play(url) } else { NSSound.beep() }
        }
    }

    @objc private func openFolder() { NSWorkspace.shared.open(libraryFolder) }

    @objc private func chooseFolder() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.directoryURL = libraryFolder
        NSApp.activate(ignoringOtherApps: true)
        if panel.runModal() == .OK, let url = panel.url {
            libraryFolder = url
            watchLibrary()
        }
    }

    // MARK: Launch at login

    private var launchAgentURL: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/LaunchAgents/com.kakalak22.LiveWallpaper.plist")
    }

    private var launchesAtLogin: Bool {
        SMAppService.mainApp.status == .enabled || FileManager.default.fileExists(atPath: launchAgentURL.path)
    }

    @objc private func toggleLaunchAtLogin() {
        if launchesAtLogin {
            try? SMAppService.mainApp.unregister()
            try? FileManager.default.removeItem(at: launchAgentURL)
            return
        }
        do {
            try SMAppService.mainApp.register()
            if SMAppService.mainApp.status == .requiresApproval { SMAppService.openSystemSettingsLoginItems() }
        } catch {
            // SMAppService can reject ad-hoc signed apps; a per-user LaunchAgent does the same job.
            let plist: NSDictionary = ["Label": "com.kakalak22.LiveWallpaper",
                                       "ProgramArguments": [Bundle.main.executablePath ?? ""],
                                       "RunAtLoad": true]
            try? FileManager.default.createDirectory(at: launchAgentURL.deletingLastPathComponent(), withIntermediateDirectories: true)
            if !plist.write(to: launchAgentURL, atomically: true) { NSSound.beep() }
        }
    }

    @objc private func toggleBattery() {
        UserDefaults.standard.set(!UserDefaults.standard.bool(forKey: "pauseOnBattery"), forKey: "pauseOnBattery")
        updatePlayback()
    }
    @objc private func togglePause() { userPaused.toggle(); updatePlayback() }
    @objc private func screensSlept() { screensAsleep = true; updatePlayback() }
    @objc private func screensWoke() { screensAsleep = false; updatePlayback() }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory) // menu bar only, no Dock icon
app.run()
