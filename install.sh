#!/bin/bash
# install.sh — Install the Safari-to-Chrome bookmark sync LaunchAgent
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST_NAME="com.aek.safari-chrome-sync"
PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"
SYNC_DIR="$HOME/.safari-chrome-sync"
SCRIPT_PATH="$SCRIPT_DIR/sync_bookmarks.py"

# Create sync directory and copy script there (avoids CloudStorage permission issues)
mkdir -p "$SYNC_DIR"
cp "$SCRIPT_DIR/sync_bookmarks.py" "$SYNC_DIR/sync_bookmarks.py"
INSTALLED_SCRIPT="$SYNC_DIR/sync_bookmarks.py"
echo "Copied sync script to $INSTALLED_SCRIPT"

# Write the LaunchAgent plist
cat > "$PLIST_PATH" << PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$PLIST_NAME</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>$INSTALLED_SCRIPT</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>WatchPaths</key>
    <array>
        <string>$HOME/Library/Safari/Bookmarks.plist</string>
    </array>
    <key>StandardOutPath</key>
    <string>$SYNC_DIR/sync.log</string>
    <key>StandardErrorPath</key>
    <string>$SYNC_DIR/sync.log</string>
</dict>
</plist>
PLIST

echo "Wrote LaunchAgent to $PLIST_PATH"

# Unload if already loaded, then load
launchctl bootout "gui/$(id -u)/$PLIST_NAME" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST_PATH"

echo "LaunchAgent loaded. Sync will run at login and when Safari bookmarks change."
echo "Log file: $SYNC_DIR/sync.log"
