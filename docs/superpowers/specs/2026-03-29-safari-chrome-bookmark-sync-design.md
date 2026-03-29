# Safari-to-Chrome Bookmark Sync

## Overview

One-way sync of Safari bookmarks into Chrome. Safari is the source of truth and is never modified. The sync runs automatically at login and whenever Safari bookmarks change, using a macOS LaunchAgent. Chrome-only bookmarks are never touched.

## Requirements

- Pull all Safari bookmarks (excluding Reading List) into Chrome
- Mirror Safari's folder structure into Chrome's Bookmarks Bar
- Match bookmarks by URL, always
- Add new bookmarks from Safari to Chrome
- Update bookmark title in Chrome if it changed in Safari
- Delete bookmarks from Chrome that were removed from Safari
- Never delete Chrome-only bookmarks
- Never write to Safari's Bookmarks.plist
- Run on login and on Safari bookmark changes
- No impact on Chrome startup time
- Work regardless of whether Safari is open

## Architecture

```
Safari Bookmarks.plist  -->  sync_bookmarks.py  -->  Chrome Bookmarks (JSON)
         (read-only)              |                        (write)
                                  v
                          last_sync.json (manifest)
```

Single Python 3 script. No external dependencies -- stdlib only (plistlib, json, os, shutil, logging).

## Sync Algorithm

Each run:

1. Read Safari `~/Library/Safari/Bookmarks.plist` via `plistlib`
2. Read Chrome `~/Library/Application Support/Google/Chrome/Default/Bookmarks` as JSON
3. Read manifest `~/.safari-chrome-sync/last_sync.json` (empty set on first run)
4. Build Safari bookmark set: `{url: (title, folder_path)}` for every leaf bookmark
5. Build Chrome bookmark index: `{url: [node_references]}` for quick lookup
6. Apply diff:
   - **Add**: URL in Safari, not in Chrome -> create bookmark in Chrome under matching folder path
   - **Update**: URL in both, title differs -> update title in Chrome
   - **Delete**: URL in manifest, not in current Safari -> remove from Chrome
   - **Skip**: URL in Chrome, not in Safari, not in manifest -> Chrome-native, ignore
7. Write Chrome Bookmarks JSON (atomic: write to temp file, then rename)
8. Write updated manifest with current Safari URL set and titles

## Folder Mapping

| Safari Location | Chrome Location |
|---|---|
| BookmarksBar / Favorites (top-level) | Bookmarks Bar (root) |
| BookmarksMenu | Other Bookmarks |
| Any subfolder | Mirrored path under its parent |

- Safari's root container names (BookmarksBar, BookmarksMenu) map to Chrome's existing root folders
- All subfolders are created as-is if they don't exist
- Empty folders left behind after deletions are cleaned up

## Manifest Format

```json
{
  "version": 1,
  "last_sync": "2026-03-29T12:00:00",
  "bookmarks": {
    "https://example.com": {
      "title": "Example",
      "folder_path": "Bookmarks Bar/Dev"
    }
  }
}
```

The manifest tracks every URL synced from Safari, along with its title and folder path at the time of sync. This allows detection of:
- Deletions: URL in manifest but gone from Safari
- Title changes: URL in both but title differs
- Moves: URL in both but folder_path differs (treated as delete + add)

## File Locations

| File | Path |
|---|---|
| Sync script | `~/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome/sync_bookmarks.py` |
| Manifest | `~/.safari-chrome-sync/last_sync.json` |
| LaunchAgent plist | `~/Library/LaunchAgents/com.aek.safari-chrome-sync.plist` |
| Log file | `~/.safari-chrome-sync/sync.log` |

## LaunchAgent Configuration

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.aek.safari-chrome-sync</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>/Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome/sync_bookmarks.py</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>WatchPaths</key>
    <array>
        <string>/Users/aek/Library/Safari/Bookmarks.plist</string>
    </array>
    <key>StandardOutPath</key>
    <string>/Users/aek/.safari-chrome-sync/sync.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/aek/.safari-chrome-sync/sync.log</string>
</dict>
</plist>
```

- `RunAtLoad`: syncs once at login
- `WatchPaths`: re-syncs whenever Safari bookmarks file changes on disk (including iCloud sync updates)

## Edge Cases

| Case | Behavior |
|---|---|
| First run (no manifest) | All Safari bookmarks are added, no deletes |
| Chrome not installed / no Default profile | Exit cleanly, log warning |
| Chrome is running | Chrome hot-reloads its Bookmarks file on change |
| Duplicate URLs in Safari (across folders) | Keep first occurrence, skip subsequent |
| Safari Reading List entries | Excluded from sync |
| Script crash mid-write | Atomic write (temp file + rename) prevents corruption |
| Safari bookmarks unchanged since last sync | Script detects no diff, exits immediately |
| Bookmark moved to different folder in Safari | Treated as delete from old location + add to new location |

## What This Does NOT Do

- Never writes to Safari's Bookmarks.plist
- Never deletes Chrome-only bookmarks (URLs not in manifest)
- Never runs inside Chrome's process
- No Chrome extension required
- No external Python packages required

## Testing Strategy

- Unit tests for folder mapping logic
- Unit tests for diff algorithm (add/update/delete detection)
- Integration test with sample Safari plist and Chrome bookmarks JSON
- Verify atomic write doesn't corrupt Chrome bookmarks
- Verify Chrome-only bookmarks survive sync
- Verify Reading List is excluded
