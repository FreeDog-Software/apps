#!/bin/bash
# Builds Factory Status, puts it in ~/Applications and opens it at login. Run again to update.
# Usage: menubar/install.sh            install or update
#        menubar/install.sh --remove   remove it
set -euo pipefail
cd "$(dirname "$0")"

app="$HOME/Applications/Factory Status.app"
id=dev.kmz42.factory-status
agent="$HOME/Library/LaunchAgents/$id.plist"

quit() {
  local pid
  for pid in $(pgrep -f "$app/Contents/MacOS/FactoryStatus" || true); do kill "$pid"; done
}

if [ "${1:-}" = --remove ]; then
  launchctl bootout "gui/$UID/$id" 2>/dev/null || true
  quit
  rm -rf "$app" "$agent"
  echo "Removed Factory Status. Your runners are untouched."
  exit 0
fi

swift build --configuration release --quiet
binary="$(swift build --configuration release --show-bin-path)/FactoryStatus"

quit
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$(dirname "$agent")"
cp "$binary" "$app/Contents/MacOS/FactoryStatus"
cat > "$app/Contents/Info.plist" <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>$id</string>
  <key>CFBundleName</key><string>Factory Status</string>
  <key>CFBundleExecutable</key><string>FactoryStatus</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>LSUIElement</key><true/>
</dict></plist>
END
codesign --force --sign - "$app" 2>/dev/null

cat > "$agent" <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$id</string>
  <key>ProgramArguments</key><array><string>/usr/bin/open</string><string>-g</string><string>$app</string></array>
  <key>RunAtLoad</key><true/>
</dict></plist>
END
launchctl bootout "gui/$UID/$id" 2>/dev/null || true
launchctl bootstrap "gui/$UID" "$agent"
echo "Factory Status is in your menu bar, and opens when you log in."
