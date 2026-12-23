# Agent rules: LiveWallpaper

macOS menu-bar app (Swift Package, no Xcode) that plays looping videos from `~/Movies/LiveWallpaper` as the desktop wallpaper.

- Build/test: `swift build`, `swift run SelfCheck` (no XCTest).
- Wallpaper generation tasks (`scripts/make-wallpaper.sh`) are capture-only: write artifacts only to the given `/private/tmp` capture directory, never into the repository.
- Wallpaper videos must be 3840x2160, 30 fps, 600 frames (5400 with the `clouds` effect), h264, seamless loop (`scripts/render_wallpaper.py`). Images: 16:9, no text, logos or watermarks.
- Reviewers of capture tasks: open `manifest.json` and check every referenced file against the task's acceptance criteria; FAIL if any is missing or unreadable. Cloud tasks have no video at review time: it is rendered after PASS.
