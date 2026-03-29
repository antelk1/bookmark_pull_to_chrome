# bookmark_pull_to_chrome

One-way Safari-to-Chrome bookmark sync for macOS. Runs automatically in the background — syncs at login and whenever Safari bookmarks change.

## What It Does

- Reads Safari's `Bookmarks.plist` and mirrors bookmarks into Chrome's `Bookmarks` JSON
- Mirrors Safari's folder structure into Chrome's Bookmarks Bar
- Matches bookmarks by URL:
  - **New** bookmarks in Safari are added to Chrome
  - **Renamed** bookmarks in Safari are updated in Chrome
  - **Deleted** bookmarks from Safari are removed from Chrome
  - **Chrome-only** bookmarks are never touched
- Excludes Safari Reading List
- Safari is read-only — never modified

## Requirements

- macOS (tested on macOS 26 Tahoe)
- Python 3 (ships with macOS / Xcode Command Line Tools)
- Google Chrome installed with at least one profile (`Default`)
- Full Disk Access granted to `/usr/bin/python3` (see below)

## Installation

### 1. Clone the repo

```bash
git clone https://github.com/antelk1/bookmark_pull_to_chrome.git
cd bookmark_pull_to_chrome
```

### 2. Grant Full Disk Access to python3

The sync script needs to read Safari's bookmarks, which macOS protects behind Full Disk Access.

1. Open **System Settings > Privacy & Security > Full Disk Access**
2. Click **+**
3. Press **Cmd+Shift+G** and type `/usr/bin/python3`
4. Select it and click **Open**
5. Toggle it **on**

### 3. Run the installer

```bash
./install.sh
```

This will:
- Copy `sync_bookmarks.py` to `~/.safari-chrome-sync/`
- Install a LaunchAgent (`com.aek.safari-chrome-sync`) that runs at login and watches for Safari bookmark changes
- Run the first sync immediately

### 4. Verify

Check the log to confirm it worked:

```bash
cat ~/.safari-chrome-sync/sync.log
```

You should see output like:
```
Starting Safari-to-Chrome bookmark sync
Read 756 Safari bookmarks
Added: https://example.com (Example)
...
Sync complete: 756 added, 0 updated, 0 deleted
```

Open Chrome and check your Bookmarks Bar.

## Updating

If you pull a new version of `sync_bookmarks.py`, re-run the installer to copy the updated script:

```bash
./install.sh
```

## Uninstalling

```bash
./uninstall.sh
```

This removes the LaunchAgent. Sync data is preserved at `~/.safari-chrome-sync/`. To remove that too:

```bash
rm -rf ~/.safari-chrome-sync
```

## How It Works

- **Safari bookmarks** are stored in `~/Library/Safari/Bookmarks.plist` (binary plist)
- **Chrome bookmarks** are stored in `~/Library/Application Support/Google/Chrome/Default/Bookmarks` (JSON)
- A **manifest** at `~/.safari-chrome-sync/last_sync.json` tracks which URLs were synced from Safari, so Chrome-only bookmarks are never deleted
- A **macOS LaunchAgent** triggers the sync at login (`RunAtLoad`) and whenever Safari's bookmarks file changes on disk (`WatchPaths`) — including changes from iCloud bookmark sync
- Chrome hot-reloads its bookmarks file, so changes appear without restarting Chrome

## File Locations

| File | Path |
|---|---|
| Installed sync script | `~/.safari-chrome-sync/sync_bookmarks.py` |
| Sync manifest | `~/.safari-chrome-sync/last_sync.json` |
| Sync log | `~/.safari-chrome-sync/sync.log` |
| LaunchAgent | `~/Library/LaunchAgents/com.aek.safari-chrome-sync.plist` |

## Running Tests

```bash
python3 -m unittest discover tests -v
```

## License

MIT
