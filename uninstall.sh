#!/bin/bash
# uninstall.sh — Remove the Safari-to-Chrome bookmark sync LaunchAgent
set -euo pipefail

PLIST_NAME="com.aek.safari-chrome-sync"
PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"

# Unload the agent
launchctl bootout "gui/$(id -u)/$PLIST_NAME" 2>/dev/null && echo "LaunchAgent unloaded" || echo "LaunchAgent was not loaded"

# Remove the plist
if [ -f "$PLIST_PATH" ]; then
    rm "$PLIST_PATH"
    echo "Removed $PLIST_PATH"
fi

echo "Uninstalled. Sync data preserved at ~/.safari-chrome-sync/"
echo "To remove sync data: rm -rf ~/.safari-chrome-sync"
