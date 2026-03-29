# Safari-to-Chrome Bookmark Sync Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One-way sync of Safari bookmarks into Chrome, triggered automatically at login and on Safari bookmark changes.

**Architecture:** Single Python 3 script reads Safari's binary plist, diffs against a JSON manifest of previously synced URLs, and writes changes to Chrome's Bookmarks JSON. A macOS LaunchAgent triggers the script at login and when the Safari plist changes on disk.

**Tech Stack:** Python 3 stdlib (plistlib, json, os, shutil, logging, tempfile, datetime)

---

## File Structure

| File | Responsibility |
|---|---|
| `sync_bookmarks.py` | Main sync script — all logic in one file |
| `tests/test_safari_reader.py` | Tests for Safari plist parsing |
| `tests/test_chrome_writer.py` | Tests for Chrome JSON read/write and diff logic |
| `tests/test_sync.py` | Integration tests for full sync flow |
| `tests/fixtures/` | Sample Safari plists and Chrome bookmark JSONs for testing |

---

### Task 1: Safari Bookmark Parser

**Files:**
- Create: `tests/fixtures/safari_simple.plist`
- Create: `tests/test_safari_reader.py`
- Create: `sync_bookmarks.py`

- [ ] **Step 1: Create a minimal Safari bookmarks plist fixture**

```bash
cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome
mkdir -p tests/fixtures
```

```python
# tests/fixtures/create_safari_fixture.py
# Run once to create the binary plist fixture
import plistlib

data = {
    "WebBookmarkFileVersion": 1,
    "WebBookmarkType": "WebBookmarkTypeList",
    "WebBookmarkUUID": "ROOT-UUID",
    "Title": "",
    "Children": [
        {
            "WebBookmarkType": "WebBookmarkTypeList",
            "WebBookmarkUUID": "BAR-UUID",
            "Title": "BookmarksBar",
            "Children": [
                {
                    "WebBookmarkType": "WebBookmarkTypeLeaf",
                    "WebBookmarkUUID": "LEAF-1",
                    "URLString": "https://example.com",
                    "URIDictionary": {"title": "Example"},
                },
                {
                    "WebBookmarkType": "WebBookmarkTypeList",
                    "WebBookmarkUUID": "FOLDER-DEV",
                    "Title": "Dev",
                    "Children": [
                        {
                            "WebBookmarkType": "WebBookmarkTypeLeaf",
                            "WebBookmarkUUID": "LEAF-2",
                            "URLString": "https://react.dev",
                            "URIDictionary": {"title": "React"},
                        },
                        {
                            "WebBookmarkType": "WebBookmarkTypeLeaf",
                            "WebBookmarkUUID": "LEAF-3",
                            "URLString": "https://python.org",
                            "URIDictionary": {"title": "Python"},
                        },
                    ],
                },
            ],
        },
        {
            "WebBookmarkType": "WebBookmarkTypeList",
            "WebBookmarkUUID": "MENU-UUID",
            "Title": "BookmarksMenu",
            "Children": [
                {
                    "WebBookmarkType": "WebBookmarkTypeLeaf",
                    "WebBookmarkUUID": "LEAF-4",
                    "URLString": "https://news.ycombinator.com",
                    "URIDictionary": {"title": "Hacker News"},
                },
            ],
        },
        {
            "WebBookmarkType": "WebBookmarkTypeList",
            "WebBookmarkUUID": "RL-UUID",
            "Title": "com.apple.ReadingList",
            "Children": [
                {
                    "WebBookmarkType": "WebBookmarkTypeLeaf",
                    "WebBookmarkUUID": "LEAF-RL",
                    "URLString": "https://readlater.example.com",
                    "URIDictionary": {"title": "Read Later"},
                    "ReadingList": {"DateAdded": "2026-01-01T00:00:00"},
                },
            ],
        },
    ],
}

with open("tests/fixtures/safari_simple.plist", "wb") as f:
    plistlib.dump(data, f, fmt=plistlib.FMT_BINARY)

print("Created safari_simple.plist")
```

Run: `python3 tests/fixtures/create_safari_fixture.py`

- [ ] **Step 2: Write failing tests for Safari parser**

```python
# tests/test_safari_reader.py
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sync_bookmarks import parse_safari_bookmarks

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "safari_simple.plist")


class TestSafariReader(unittest.TestCase):
    def test_parses_bookmarks_bar_leaf(self):
        bookmarks = parse_safari_bookmarks(FIXTURE)
        self.assertIn("https://example.com", bookmarks)
        self.assertEqual(bookmarks["https://example.com"]["title"], "Example")
        self.assertEqual(bookmarks["https://example.com"]["folder_path"], "bookmark_bar")

    def test_parses_nested_folder(self):
        bookmarks = parse_safari_bookmarks(FIXTURE)
        self.assertIn("https://react.dev", bookmarks)
        self.assertEqual(bookmarks["https://react.dev"]["title"], "React")
        self.assertEqual(bookmarks["https://react.dev"]["folder_path"], "bookmark_bar/Dev")

    def test_parses_bookmarks_menu(self):
        bookmarks = parse_safari_bookmarks(FIXTURE)
        self.assertIn("https://news.ycombinator.com", bookmarks)
        self.assertEqual(
            bookmarks["https://news.ycombinator.com"]["folder_path"], "other"
        )

    def test_excludes_reading_list(self):
        bookmarks = parse_safari_bookmarks(FIXTURE)
        self.assertNotIn("https://readlater.example.com", bookmarks)

    def test_total_count(self):
        bookmarks = parse_safari_bookmarks(FIXTURE)
        self.assertEqual(len(bookmarks), 4)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 -m pytest tests/test_safari_reader.py -v`
Expected: FAIL with `ImportError: cannot import name 'parse_safari_bookmarks'`

- [ ] **Step 4: Implement parse_safari_bookmarks**

```python
# sync_bookmarks.py
"""Safari-to-Chrome bookmark sync."""

import json
import logging
import os
import plistlib
import shutil
import tempfile
from datetime import datetime, timezone

SAFARI_BOOKMARKS = os.path.expanduser("~/Library/Safari/Bookmarks.plist")
CHROME_BOOKMARKS = os.path.expanduser(
    "~/Library/Application Support/Google/Chrome/Default/Bookmarks"
)
SYNC_DIR = os.path.expanduser("~/.safari-chrome-sync")
MANIFEST_PATH = os.path.join(SYNC_DIR, "last_sync.json")

LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
log = logging.getLogger("safari-chrome-sync")

# Safari root title -> Chrome root key
SAFARI_ROOT_MAP = {
    "BookmarksBar": "bookmark_bar",
    "BookmarksMenu": "other",
}


def parse_safari_bookmarks(plist_path):
    """Parse Safari Bookmarks.plist and return {url: {title, folder_path}}.

    folder_path uses Chrome root keys: 'bookmark_bar', 'other', then
    subfolder names joined by '/'. e.g. 'bookmark_bar/Dev/React'.
    Reading List is excluded.
    """
    with open(plist_path, "rb") as f:
        data = plistlib.load(f)

    bookmarks = {}

    def walk(node, folder_path):
        bm_type = node.get("WebBookmarkType", "")

        if bm_type == "WebBookmarkTypeLeaf":
            url = node.get("URLString", "")
            title = node.get("URIDictionary", {}).get("title", "")
            if url and url not in bookmarks:
                bookmarks[url] = {"title": title, "folder_path": folder_path}
            return

        if bm_type == "WebBookmarkTypeList":
            title = node.get("Title", "")

            # Skip Reading List entirely
            if title == "com.apple.ReadingList":
                return

            # Determine folder path for children
            if title in SAFARI_ROOT_MAP:
                child_path = SAFARI_ROOT_MAP[title]
            elif folder_path and title:
                child_path = f"{folder_path}/{title}"
            else:
                child_path = folder_path

            for child in node.get("Children", []):
                walk(child, child_path)

    for child in data.get("Children", []):
        walk(child, "")

    return bookmarks
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 -m pytest tests/test_safari_reader.py -v`
Expected: All 5 tests PASS

- [ ] **Step 6: Commit**

```bash
git add sync_bookmarks.py tests/test_safari_reader.py tests/fixtures/
git commit -m "feat: add Safari bookmarks plist parser with tests"
```

---

### Task 2: Chrome Bookmarks Reader/Writer

**Files:**
- Create: `tests/test_chrome_writer.py`
- Modify: `sync_bookmarks.py`

- [ ] **Step 1: Write failing tests for Chrome read/write**

```python
# tests/test_chrome_writer.py
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sync_bookmarks import (
    read_chrome_bookmarks,
    build_chrome_url_index,
    find_or_create_folder,
    add_bookmark_to_chrome,
    remove_bookmark_from_chrome,
    write_chrome_bookmarks,
    next_chrome_id,
)

EMPTY_CHROME = {
    "checksum": "0",
    "roots": {
        "bookmark_bar": {
            "children": [],
            "id": "1",
            "name": "Bookmarks bar",
            "type": "folder",
        },
        "other": {
            "children": [],
            "id": "2",
            "name": "Other bookmarks",
            "type": "folder",
        },
        "synced": {
            "children": [],
            "id": "3",
            "name": "Mobile bookmarks",
            "type": "folder",
        },
    },
    "version": 1,
}


class TestChromeReader(unittest.TestCase):
    def test_read_chrome_bookmarks(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(EMPTY_CHROME, f)
            f.flush()
            data = read_chrome_bookmarks(f.name)
        os.unlink(f.name)
        self.assertIn("roots", data)
        self.assertEqual(data["roots"]["bookmark_bar"]["children"], [])

    def test_read_missing_file_returns_none(self):
        result = read_chrome_bookmarks("/tmp/nonexistent_chrome_bookmarks.json")
        self.assertIsNone(result)


class TestChromeUrlIndex(unittest.TestCase):
    def test_empty_chrome(self):
        index = build_chrome_url_index(EMPTY_CHROME)
        self.assertEqual(index, {})

    def test_finds_existing_bookmark(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        chrome["roots"]["bookmark_bar"]["children"].append(
            {
                "id": "10",
                "name": "Example",
                "type": "url",
                "url": "https://example.com",
            }
        )
        index = build_chrome_url_index(chrome)
        self.assertIn("https://example.com", index)
        self.assertEqual(index["https://example.com"]["name"], "Example")


class TestFolderCreation(unittest.TestCase):
    def test_find_existing_root(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        counter = [4]
        folder = find_or_create_folder(chrome, "bookmark_bar", counter)
        self.assertIs(folder, chrome["roots"]["bookmark_bar"])

    def test_create_subfolder(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        counter = [4]
        folder = find_or_create_folder(chrome, "bookmark_bar/Dev", counter)
        self.assertEqual(folder["name"], "Dev")
        self.assertEqual(folder["type"], "folder")
        self.assertEqual(len(chrome["roots"]["bookmark_bar"]["children"]), 1)

    def test_create_nested_subfolder(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        counter = [4]
        folder = find_or_create_folder(chrome, "bookmark_bar/Dev/React", counter)
        self.assertEqual(folder["name"], "React")
        bar_children = chrome["roots"]["bookmark_bar"]["children"]
        self.assertEqual(len(bar_children), 1)
        self.assertEqual(bar_children[0]["name"], "Dev")
        self.assertEqual(len(bar_children[0]["children"]), 1)

    def test_reuse_existing_subfolder(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        counter = [4]
        folder1 = find_or_create_folder(chrome, "bookmark_bar/Dev", counter)
        folder2 = find_or_create_folder(chrome, "bookmark_bar/Dev", counter)
        self.assertIs(folder1, folder2)
        self.assertEqual(len(chrome["roots"]["bookmark_bar"]["children"]), 1)


class TestAddBookmark(unittest.TestCase):
    def test_add_to_root(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        counter = [4]
        add_bookmark_to_chrome(
            chrome, "https://example.com", "Example", "bookmark_bar", counter
        )
        children = chrome["roots"]["bookmark_bar"]["children"]
        self.assertEqual(len(children), 1)
        self.assertEqual(children[0]["url"], "https://example.com")
        self.assertEqual(children[0]["name"], "Example")
        self.assertEqual(children[0]["type"], "url")

    def test_add_to_subfolder(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        counter = [4]
        add_bookmark_to_chrome(
            chrome, "https://react.dev", "React", "bookmark_bar/Dev", counter
        )
        dev_folder = chrome["roots"]["bookmark_bar"]["children"][0]
        self.assertEqual(dev_folder["name"], "Dev")
        self.assertEqual(len(dev_folder["children"]), 1)
        self.assertEqual(dev_folder["children"][0]["url"], "https://react.dev")


class TestRemoveBookmark(unittest.TestCase):
    def test_remove_from_root(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        chrome["roots"]["bookmark_bar"]["children"].append(
            {
                "id": "10",
                "name": "Example",
                "type": "url",
                "url": "https://example.com",
            }
        )
        removed = remove_bookmark_from_chrome(chrome, "https://example.com")
        self.assertTrue(removed)
        self.assertEqual(chrome["roots"]["bookmark_bar"]["children"], [])

    def test_remove_nonexistent_returns_false(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        removed = remove_bookmark_from_chrome(chrome, "https://nonexistent.com")
        self.assertFalse(removed)


class TestAtomicWrite(unittest.TestCase):
    def test_write_and_read_back(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        chrome["roots"]["bookmark_bar"]["children"].append(
            {
                "id": "10",
                "name": "Test",
                "type": "url",
                "url": "https://test.com",
            }
        )
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            path = f.name
        try:
            write_chrome_bookmarks(chrome, path)
            with open(path) as f:
                written = json.load(f)
            self.assertEqual(
                written["roots"]["bookmark_bar"]["children"][0]["url"],
                "https://test.com",
            )
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 -m pytest tests/test_chrome_writer.py -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Implement Chrome reader/writer functions**

Add to `sync_bookmarks.py` after the `parse_safari_bookmarks` function:

```python
def read_chrome_bookmarks(chrome_path):
    """Read Chrome Bookmarks JSON. Returns None if file doesn't exist."""
    if not os.path.exists(chrome_path):
        log.warning("Chrome bookmarks not found: %s", chrome_path)
        return None
    with open(chrome_path) as f:
        return json.load(f)


def next_chrome_id(counter):
    """Return the next Chrome bookmark ID as a string, incrementing counter[0]."""
    val = counter[0]
    counter[0] += 1
    return str(val)


def _max_id(node):
    """Find the maximum integer ID in a Chrome bookmarks tree."""
    max_val = int(node.get("id", "0"))
    for child in node.get("children", []):
        max_val = max(max_val, _max_id(child))
    return max_val


def get_max_chrome_id(chrome_data):
    """Get the max ID across all Chrome bookmark roots."""
    max_val = 0
    for root in chrome_data.get("roots", {}).values():
        if isinstance(root, dict):
            max_val = max(max_val, _max_id(root))
    return max_val


def build_chrome_url_index(chrome_data):
    """Build {url: node_ref} index from Chrome bookmarks for quick lookup."""
    index = {}

    def walk(node):
        if node.get("type") == "url":
            url = node.get("url", "")
            if url and url not in index:
                index[url] = node
        for child in node.get("children", []):
            walk(child)

    for root in chrome_data.get("roots", {}).values():
        if isinstance(root, dict):
            walk(root)
    return index


def find_or_create_folder(chrome_data, folder_path, counter):
    """Find or create a folder in Chrome bookmarks by path.

    folder_path is like 'bookmark_bar/Dev/React'.
    The first segment must be a Chrome root key ('bookmark_bar', 'other', 'synced').
    """
    parts = folder_path.split("/")
    root_key = parts[0]
    current = chrome_data["roots"][root_key]

    for part in parts[1:]:
        found = None
        for child in current.get("children", []):
            if child.get("type") == "folder" and child.get("name") == part:
                found = child
                break
        if found is None:
            found = {
                "children": [],
                "date_added": str(int(datetime.now(timezone.utc).timestamp() * 1e6 + 11644473600 * 1e6)),
                "date_last_used": "0",
                "date_modified": "0",
                "id": next_chrome_id(counter),
                "name": part,
                "type": "folder",
            }
            current.setdefault("children", []).append(found)
        current = found

    return current


def add_bookmark_to_chrome(chrome_data, url, title, folder_path, counter):
    """Add a bookmark to Chrome bookmarks under the given folder path."""
    folder = find_or_create_folder(chrome_data, folder_path, counter)
    bookmark = {
        "date_added": str(int(datetime.now(timezone.utc).timestamp() * 1e6 + 11644473600 * 1e6)),
        "date_last_used": "0",
        "id": next_chrome_id(counter),
        "name": title,
        "type": "url",
        "url": url,
    }
    folder.setdefault("children", []).append(bookmark)


def remove_bookmark_from_chrome(chrome_data, url):
    """Remove all bookmarks with the given URL from Chrome. Returns True if any removed."""
    removed = False

    def walk(node):
        nonlocal removed
        children = node.get("children", [])
        new_children = []
        for child in children:
            if child.get("type") == "url" and child.get("url") == url:
                removed = True
            else:
                if child.get("type") == "folder":
                    walk(child)
                new_children.append(child)
        node["children"] = new_children

    for root in chrome_data.get("roots", {}).values():
        if isinstance(root, dict) and "children" in root:
            walk(root)
    return removed


def write_chrome_bookmarks(chrome_data, chrome_path):
    """Write Chrome bookmarks JSON atomically (temp file + rename)."""
    dir_name = os.path.dirname(chrome_path)
    with tempfile.NamedTemporaryFile(
        mode="w", dir=dir_name, suffix=".tmp", delete=False
    ) as f:
        json.dump(chrome_data, f, indent=3)
        tmp_path = f.name
    shutil.move(tmp_path, chrome_path)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 -m pytest tests/test_chrome_writer.py -v`
Expected: All 11 tests PASS

- [ ] **Step 5: Commit**

```bash
git add sync_bookmarks.py tests/test_chrome_writer.py
git commit -m "feat: add Chrome bookmarks reader, writer, and folder management"
```

---

### Task 3: Manifest and Diff Logic

**Files:**
- Create: `tests/test_sync.py`
- Modify: `sync_bookmarks.py`

- [ ] **Step 1: Write failing tests for manifest and sync logic**

```python
# tests/test_sync.py
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sync_bookmarks import (
    read_manifest,
    write_manifest,
    compute_diff,
    apply_sync,
    read_chrome_bookmarks,
    build_chrome_url_index,
)

EMPTY_CHROME = {
    "checksum": "0",
    "roots": {
        "bookmark_bar": {
            "children": [],
            "id": "1",
            "name": "Bookmarks bar",
            "type": "folder",
        },
        "other": {
            "children": [],
            "id": "2",
            "name": "Other bookmarks",
            "type": "folder",
        },
        "synced": {
            "children": [],
            "id": "3",
            "name": "Mobile bookmarks",
            "type": "folder",
        },
    },
    "version": 1,
}


class TestManifest(unittest.TestCase):
    def test_read_missing_manifest(self):
        manifest = read_manifest("/tmp/nonexistent_manifest.json")
        self.assertEqual(manifest, {"version": 1, "bookmarks": {}})

    def test_write_and_read_manifest(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            path = f.name
        try:
            data = {
                "version": 1,
                "bookmarks": {
                    "https://example.com": {
                        "title": "Example",
                        "folder_path": "bookmark_bar",
                    }
                },
            }
            write_manifest(data, path)
            loaded = read_manifest(path)
            self.assertEqual(loaded, data)
        finally:
            os.unlink(path)


class TestComputeDiff(unittest.TestCase):
    def test_new_bookmark_detected_as_add(self):
        safari = {
            "https://example.com": {
                "title": "Example",
                "folder_path": "bookmark_bar",
            }
        }
        manifest = {"version": 1, "bookmarks": {}}
        chrome_index = {}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["add"]), 1)
        self.assertEqual(diff["add"][0]["url"], "https://example.com")

    def test_title_change_detected_as_update(self):
        safari = {
            "https://example.com": {
                "title": "New Title",
                "folder_path": "bookmark_bar",
            }
        }
        manifest = {
            "version": 1,
            "bookmarks": {
                "https://example.com": {
                    "title": "Old Title",
                    "folder_path": "bookmark_bar",
                }
            },
        }
        chrome_node = {"id": "10", "name": "Old Title", "type": "url", "url": "https://example.com"}
        chrome_index = {"https://example.com": chrome_node}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["update"]), 1)
        self.assertEqual(diff["update"][0]["new_title"], "New Title")

    def test_deleted_bookmark_detected(self):
        safari = {}
        manifest = {
            "version": 1,
            "bookmarks": {
                "https://example.com": {
                    "title": "Example",
                    "folder_path": "bookmark_bar",
                }
            },
        }
        chrome_index = {}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["delete"]), 1)
        self.assertEqual(diff["delete"][0]["url"], "https://example.com")

    def test_chrome_only_bookmark_ignored(self):
        safari = {}
        manifest = {"version": 1, "bookmarks": {}}
        chrome_index = {
            "https://chrome-only.com": {
                "id": "10",
                "name": "Chrome Only",
                "type": "url",
                "url": "https://chrome-only.com",
            }
        }
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["add"]), 0)
        self.assertEqual(len(diff["update"]), 0)
        self.assertEqual(len(diff["delete"]), 0)

    def test_unchanged_bookmark_no_action(self):
        safari = {
            "https://example.com": {
                "title": "Example",
                "folder_path": "bookmark_bar",
            }
        }
        manifest = {
            "version": 1,
            "bookmarks": {
                "https://example.com": {
                    "title": "Example",
                    "folder_path": "bookmark_bar",
                }
            },
        }
        chrome_node = {"id": "10", "name": "Example", "type": "url", "url": "https://example.com"}
        chrome_index = {"https://example.com": chrome_node}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["add"]), 0)
        self.assertEqual(len(diff["update"]), 0)
        self.assertEqual(len(diff["delete"]), 0)

    def test_folder_move_detected(self):
        safari = {
            "https://example.com": {
                "title": "Example",
                "folder_path": "bookmark_bar/NewFolder",
            }
        }
        manifest = {
            "version": 1,
            "bookmarks": {
                "https://example.com": {
                    "title": "Example",
                    "folder_path": "bookmark_bar/OldFolder",
                }
            },
        }
        chrome_node = {"id": "10", "name": "Example", "type": "url", "url": "https://example.com"}
        chrome_index = {"https://example.com": chrome_node}
        diff = compute_diff(safari, manifest, chrome_index)
        # Move = delete from old + add to new
        self.assertEqual(len(diff["delete"]), 1)
        self.assertEqual(len(diff["add"]), 1)


class TestApplySync(unittest.TestCase):
    def test_full_sync_add_update_delete(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        # Pre-existing synced bookmark (will be updated)
        chrome["roots"]["bookmark_bar"]["children"].append(
            {
                "id": "10",
                "name": "Old Title",
                "type": "url",
                "url": "https://update-me.com",
                "date_added": "0",
                "date_last_used": "0",
            }
        )
        # Pre-existing synced bookmark (will be deleted)
        chrome["roots"]["bookmark_bar"]["children"].append(
            {
                "id": "11",
                "name": "Delete Me",
                "type": "url",
                "url": "https://delete-me.com",
                "date_added": "0",
                "date_last_used": "0",
            }
        )
        # Chrome-only bookmark (should survive)
        chrome["roots"]["bookmark_bar"]["children"].append(
            {
                "id": "12",
                "name": "Chrome Only",
                "type": "url",
                "url": "https://chrome-only.com",
                "date_added": "0",
                "date_last_used": "0",
            }
        )

        safari = {
            "https://new-one.com": {
                "title": "New Bookmark",
                "folder_path": "bookmark_bar",
            },
            "https://update-me.com": {
                "title": "Updated Title",
                "folder_path": "bookmark_bar",
            },
        }
        manifest = {
            "version": 1,
            "bookmarks": {
                "https://update-me.com": {
                    "title": "Old Title",
                    "folder_path": "bookmark_bar",
                },
                "https://delete-me.com": {
                    "title": "Delete Me",
                    "folder_path": "bookmark_bar",
                },
            },
        }

        new_manifest = apply_sync(chrome, safari, manifest)

        # Check Chrome state
        urls = {c["url"]: c["name"] for c in chrome["roots"]["bookmark_bar"]["children"]}
        self.assertIn("https://new-one.com", urls)
        self.assertEqual(urls["https://new-one.com"], "New Bookmark")
        self.assertIn("https://update-me.com", urls)
        self.assertEqual(urls["https://update-me.com"], "Updated Title")
        self.assertNotIn("https://delete-me.com", urls)
        self.assertIn("https://chrome-only.com", urls)

        # Check manifest
        self.assertIn("https://new-one.com", new_manifest["bookmarks"])
        self.assertIn("https://update-me.com", new_manifest["bookmarks"])
        self.assertNotIn("https://delete-me.com", new_manifest["bookmarks"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 -m pytest tests/test_sync.py -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Implement manifest and diff functions**

Add to `sync_bookmarks.py` after the existing functions:

```python
def read_manifest(manifest_path):
    """Read the sync manifest. Returns empty manifest if file doesn't exist."""
    if not os.path.exists(manifest_path):
        return {"version": 1, "bookmarks": {}}
    with open(manifest_path) as f:
        return json.load(f)


def write_manifest(manifest, manifest_path):
    """Write the sync manifest atomically."""
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    dir_name = os.path.dirname(manifest_path)
    with tempfile.NamedTemporaryFile(
        mode="w", dir=dir_name, suffix=".tmp", delete=False
    ) as f:
        json.dump(manifest, f, indent=2)
        tmp_path = f.name
    shutil.move(tmp_path, manifest_path)


def compute_diff(safari_bookmarks, manifest, chrome_url_index):
    """Compute add/update/delete operations needed.

    Returns {add: [...], update: [...], delete: [...]}.
    """
    manifest_bm = manifest.get("bookmarks", {})
    diff = {"add": [], "update": [], "delete": []}

    # Detect adds and updates
    for url, safari_info in safari_bookmarks.items():
        if url not in chrome_url_index and url not in manifest_bm:
            # New bookmark — add
            diff["add"].append(
                {
                    "url": url,
                    "title": safari_info["title"],
                    "folder_path": safari_info["folder_path"],
                }
            )
        elif url in manifest_bm:
            old = manifest_bm[url]
            # Check for folder move
            if old.get("folder_path") != safari_info["folder_path"]:
                diff["delete"].append({"url": url})
                diff["add"].append(
                    {
                        "url": url,
                        "title": safari_info["title"],
                        "folder_path": safari_info["folder_path"],
                    }
                )
            elif url in chrome_url_index and chrome_url_index[url].get("name") != safari_info["title"]:
                # Title changed
                diff["update"].append(
                    {
                        "url": url,
                        "new_title": safari_info["title"],
                        "chrome_node": chrome_url_index[url],
                    }
                )
        elif url in chrome_url_index and url not in manifest_bm:
            # URL exists in Chrome but not in manifest — was previously synced
            # before manifest existed, or was added natively. Check title.
            if chrome_url_index[url].get("name") != safari_info["title"]:
                diff["update"].append(
                    {
                        "url": url,
                        "new_title": safari_info["title"],
                        "chrome_node": chrome_url_index[url],
                    }
                )

    # Detect deletes: in manifest but not in current Safari
    for url in manifest_bm:
        if url not in safari_bookmarks:
            diff["delete"].append({"url": url})

    return diff


def apply_sync(chrome_data, safari_bookmarks, manifest):
    """Apply the sync: add, update, delete bookmarks in chrome_data.

    Returns the new manifest to be saved.
    """
    chrome_index = build_chrome_url_index(chrome_data)
    diff = compute_diff(safari_bookmarks, manifest, chrome_index)
    counter = [get_max_chrome_id(chrome_data) + 1]

    # Apply deletes first
    for item in diff["delete"]:
        remove_bookmark_from_chrome(chrome_data, item["url"])
        log.info("Deleted: %s", item["url"])

    # Apply updates
    for item in diff["update"]:
        item["chrome_node"]["name"] = item["new_title"]
        log.info("Updated: %s -> %s", item["url"], item["new_title"])

    # Apply adds
    for item in diff["add"]:
        add_bookmark_to_chrome(
            chrome_data, item["url"], item["title"], item["folder_path"], counter
        )
        log.info("Added: %s (%s)", item["url"], item["title"])

    # Build new manifest
    new_manifest = {
        "version": 1,
        "last_sync": datetime.now(timezone.utc).isoformat(),
        "bookmarks": {},
    }
    for url, info in safari_bookmarks.items():
        new_manifest["bookmarks"][url] = {
            "title": info["title"],
            "folder_path": info["folder_path"],
        }

    if not diff["add"] and not diff["update"] and not diff["delete"]:
        log.info("No changes detected")
    else:
        log.info(
            "Sync complete: %d added, %d updated, %d deleted",
            len(diff["add"]),
            len(diff["update"]),
            len(diff["delete"]),
        )

    return new_manifest
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 -m pytest tests/test_sync.py -v`
Expected: All 9 tests PASS

- [ ] **Step 5: Run all tests**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 -m pytest tests/ -v`
Expected: All 25 tests PASS

- [ ] **Step 6: Commit**

```bash
git add sync_bookmarks.py tests/test_sync.py
git commit -m "feat: add manifest tracking and sync diff logic"
```

---

### Task 4: Main Entry Point

**Files:**
- Modify: `sync_bookmarks.py`

- [ ] **Step 1: Add the main function**

Add to the end of `sync_bookmarks.py`:

```python
def main():
    """Run the Safari-to-Chrome bookmark sync."""
    log.info("Starting Safari-to-Chrome bookmark sync")

    # Read Safari bookmarks
    if not os.path.exists(SAFARI_BOOKMARKS):
        log.error("Safari bookmarks not found: %s", SAFARI_BOOKMARKS)
        return 1

    safari = parse_safari_bookmarks(SAFARI_BOOKMARKS)
    log.info("Read %d Safari bookmarks", len(safari))

    # Read Chrome bookmarks
    chrome_data = read_chrome_bookmarks(CHROME_BOOKMARKS)
    if chrome_data is None:
        log.error("Chrome bookmarks not found: %s", CHROME_BOOKMARKS)
        return 1

    # Read manifest
    os.makedirs(SYNC_DIR, exist_ok=True)
    manifest = read_manifest(MANIFEST_PATH)

    # Apply sync
    new_manifest = apply_sync(chrome_data, safari, manifest)

    # Write Chrome bookmarks
    write_chrome_bookmarks(chrome_data, CHROME_BOOKMARKS)
    log.info("Wrote Chrome bookmarks to %s", CHROME_BOOKMARKS)

    # Write manifest
    write_manifest(new_manifest, MANIFEST_PATH)
    log.info("Wrote manifest to %s", MANIFEST_PATH)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Run all tests to make sure nothing broke**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 -m pytest tests/ -v`
Expected: All 25 tests PASS

- [ ] **Step 3: Dry-run against real data**

Run: `cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome && python3 sync_bookmarks.py`
Expected: Log output showing bookmarks read from Safari, added to Chrome, manifest written. Verify Chrome bookmarks file is populated.

- [ ] **Step 4: Verify Chrome shows the bookmarks**

Open Chrome and check the Bookmarks Bar has the Safari bookmarks with correct folder structure.

- [ ] **Step 5: Commit**

```bash
git add sync_bookmarks.py
git commit -m "feat: add main entry point for sync script"
```

---

### Task 5: LaunchAgent Installation

**Files:**
- Create: `install.sh`

- [ ] **Step 1: Create the install script**

```bash
#!/bin/bash
# install.sh — Install the Safari-to-Chrome bookmark sync LaunchAgent
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST_NAME="com.aek.safari-chrome-sync"
PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"
SYNC_DIR="$HOME/.safari-chrome-sync"
SCRIPT_PATH="$SCRIPT_DIR/sync_bookmarks.py"

# Create sync directory
mkdir -p "$SYNC_DIR"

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
        <string>$SCRIPT_PATH</string>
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
```

- [ ] **Step 2: Make it executable and run it**

Run:
```bash
cd /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome
chmod +x install.sh
./install.sh
```

Expected: LaunchAgent installed and loaded.

- [ ] **Step 3: Verify the LaunchAgent is loaded**

Run: `launchctl print gui/$(id -u)/com.aek.safari-chrome-sync`
Expected: Shows the agent details including WatchPaths and script path.

- [ ] **Step 4: Check the log**

Run: `cat ~/.safari-chrome-sync/sync.log`
Expected: Shows a successful sync run triggered by the LaunchAgent loading.

- [ ] **Step 5: Commit**

```bash
git add install.sh
git commit -m "feat: add LaunchAgent install script for automatic sync"
```

---

### Task 6: Uninstall Script

**Files:**
- Create: `uninstall.sh`

- [ ] **Step 1: Create the uninstall script**

```bash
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
```

- [ ] **Step 2: Make it executable**

Run: `chmod +x /Users/aek/Library/CloudStorage/OneDrive-Personal/ccsb/bookmark_pull_to_chrome/uninstall.sh`

- [ ] **Step 3: Commit**

```bash
git add uninstall.sh
git commit -m "feat: add uninstall script for LaunchAgent removal"
```

---

## Summary

| Task | What | Tests |
|---|---|---|
| 1 | Safari plist parser | 5 |
| 2 | Chrome JSON read/write | 11 |
| 3 | Manifest + diff logic | 9 |
| 4 | Main entry point + real-data run | - |
| 5 | LaunchAgent install | - |
| 6 | Uninstall script | - |

Total: 6 tasks, 25 unit/integration tests, ~300 lines of Python.
