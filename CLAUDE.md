# Safari-to-Chrome Bookmark Sync

## What This Is
One-way bookmark sync: Safari -> Chrome. Reads Safari's Bookmarks.plist, mirrors into Chrome's Bookmarks JSON. Runs via macOS LaunchAgent at login and on Safari bookmark changes.

## Tech Stack
- Python 3 (stdlib only: plistlib, json, os, shutil, logging)
- macOS LaunchAgent for scheduling
- No external dependencies

## Key Files
- `sync_bookmarks.py` — main sync script
- `~/Library/LaunchAgents/com.aek.safari-chrome-sync.plist` — LaunchAgent
- `~/.safari-chrome-sync/last_sync.json` — manifest tracking synced URLs
- `~/.safari-chrome-sync/sync.log` — log output

## Design Rules
- Safari is read-only, never written to
- Always match bookmarks by URL
- Chrome-only bookmarks are never touched (not in manifest = not ours)
- Atomic writes to Chrome Bookmarks file (temp + rename)
- Exclude Safari Reading List

## Spec
- `docs/superpowers/specs/2026-03-29-safari-chrome-bookmark-sync-design.md`
