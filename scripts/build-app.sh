#!/usr/bin/env bash
# Build build/LiveWallpaper.app (ad-hoc signed). With --install: copy to /Applications and open it.
set -euo pipefail
cd "$(dirname "$0")/.."

swift build -c release --product LiveWallpaper
APP=build/LiveWallpaper.app
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
cp "$(swift build -c release --show-bin-path)/LiveWallpaper" "$APP/Contents/MacOS/"
cp Packaging/Info.plist "$APP/Contents/"
codesign --force -s - "$APP"
echo "Built $APP"

if [[ "${1:-}" == "--install" ]]; then
    pkill -x LiveWallpaper || true
    for _ in {1..50}; do pgrep -x LiveWallpaper >/dev/null || break; sleep 0.1; done  # open fails while the old one is still quitting
    rm -rf /Applications/LiveWallpaper.app
    cp -R "$APP" /Applications/
    open /Applications/LiveWallpaper.app
    echo "Installed /Applications/LiveWallpaper.app"
fi
