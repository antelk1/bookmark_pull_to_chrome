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

            if title == "com.apple.ReadingList":
                return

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


def read_chrome_bookmarks(chrome_path):
    """Read Chrome Bookmarks JSON. Returns None if file doesn't exist."""
    if not os.path.exists(chrome_path):
        log.warning("Chrome bookmarks not found: %s", chrome_path)
        return None
    with open(chrome_path) as f:
        return json.load(f)


def next_chrome_id(counter):
    """Return next Chrome bookmark ID as string, incrementing counter[0]."""
    val = counter[0]
    counter[0] += 1
    return str(val)


def _max_id(node):
    """Recursively find the max ID in a bookmark node tree."""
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
    """Build {url: node_ref} index from Chrome bookmarks."""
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
    """Find or create a folder by path like 'bookmark_bar/Dev/React'.

    First segment is Chrome root key.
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
                "date_added": str(
                    int(
                        datetime.now(timezone.utc).timestamp() * 1e6
                        + 11644473600 * 1e6
                    )
                ),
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
    """Add a bookmark node to Chrome data under the given folder path."""
    folder = find_or_create_folder(chrome_data, folder_path, counter)
    bookmark = {
        "date_added": str(
            int(
                datetime.now(timezone.utc).timestamp() * 1e6 + 11644473600 * 1e6
            )
        ),
        "date_last_used": "0",
        "id": next_chrome_id(counter),
        "name": title,
        "type": "url",
        "url": url,
    }
    folder.setdefault("children", []).append(bookmark)


def remove_bookmark_from_chrome(chrome_data, url):
    """Remove all bookmarks with URL. Returns True if any removed."""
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
    """Atomic write (temp file + rename)."""
    dir_name = os.path.dirname(chrome_path)
    with tempfile.NamedTemporaryFile(
        mode="w", dir=dir_name, suffix=".tmp", delete=False
    ) as f:
        json.dump(chrome_data, f, indent=3)
        tmp_path = f.name
    shutil.move(tmp_path, chrome_path)
