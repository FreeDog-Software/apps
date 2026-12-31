#!/bin/bash
# Installs or updates the watchdog, which checks on builds every five minutes. connect-mac.sh runs this for you.
# Usage: pipeline/install-watchdog.sh [--remove]
set -euo pipefail

id=dev.kmz42.ios-factory-watchdog
folder="$HOME/Library/Application Support/ios-factory"
agent="$HOME/Library/LaunchAgents/$id.plist"
log="$HOME/Library/Logs/ios-factory-watchdog.log"

launchctl bootout "gui/$UID/$id" 2>/dev/null || true
if [ "${1:-}" = --remove ]; then
  rm -rf "$folder" "$agent"
  echo "Removed the watchdog."
  exit 0
fi

mkdir -p "$folder" "$(dirname "$agent")"
cp "$(dirname "$0")/watchdog.py" "$folder/watchdog.py"
cat > "$agent" <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$id</string>
  <key>ProgramArguments</key><array><string>/usr/bin/python3</string><string>$folder/watchdog.py</string></array>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StartInterval</key><integer>300</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$log</string>
  <key>StandardErrorPath</key><string>$log</string>
</dict></plist>
END
# Right after a bootout, macOS can need a moment before it accepts the same name again.
for _ in 1 2 3 4 5; do
  launchctl bootstrap "gui/$UID" "$agent" 2>/dev/null && break
  sleep 1
done
launchctl list "$id" >/dev/null
echo "The watchdog is on. It writes what it does to $log."
