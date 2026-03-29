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


# ---------------------------------------------------------------------------
# Manifest I/O
# ---------------------------------------------------------------------------


def read_manifest(manifest_path):
    """Read sync manifest JSON. Returns default if file doesn't exist."""
    if not os.path.exists(manifest_path):
        return {"version": 1, "bookmarks": {}}
    with open(manifest_path) as f:
        return json.load(f)


def write_manifest(manifest, manifest_path):
    """Write manifest atomically (temp file + rename)."""
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    dir_name = os.path.dirname(manifest_path)
    with tempfile.NamedTemporaryFile(
        mode="w", dir=dir_name, suffix=".tmp", delete=False
    ) as f:
        json.dump(manifest, f, indent=2)
        tmp_path = f.name
    shutil.move(tmp_path, manifest_path)


# ---------------------------------------------------------------------------
# Diff / Sync
# ---------------------------------------------------------------------------


def compute_diff(safari_bookmarks, manifest, chrome_url_index):
    """Compute add/update/delete operations between Safari, manifest, and Chrome.

    Returns {"add": [...], "update": [...], "delete": [...]}.
    """
    manifest_bm = manifest.get("bookmarks", {})
    diff = {"add": [], "update": [], "delete": []}

    for url, safari_info in safari_bookmarks.items():
        if url not in chrome_url_index and url not in manifest_bm:
            # New bookmark: in Safari, not in Chrome, not in manifest
            diff["add"].append({
                "url": url,
                "title": safari_info["title"],
                "folder_path": safari_info["folder_path"],
            })
        elif url in manifest_bm:
            old = manifest_bm[url]
            if old.get("folder_path") != safari_info["folder_path"]:
                # Folder move: delete old location, add to new
                diff["delete"].append({"url": url})
                diff["add"].append({
                    "url": url,
                    "title": safari_info["title"],
                    "folder_path": safari_info["folder_path"],
                })
            elif url in chrome_url_index and chrome_url_index[url].get("name") != safari_info["title"]:
                # Title update
                diff["update"].append({
                    "url": url,
                    "new_title": safari_info["title"],
                    "chrome_node": chrome_url_index[url],
                })
        elif url in chrome_url_index and url not in manifest_bm:
            # Already in Chrome (not via us) but title differs
            if chrome_url_index[url].get("name") != safari_info["title"]:
                diff["update"].append({
                    "url": url,
                    "new_title": safari_info["title"],
                    "chrome_node": chrome_url_index[url],
                })

    # Deletions: in manifest but no longer in Safari
    for url in manifest_bm:
        if url not in safari_bookmarks:
            diff["delete"].append({"url": url})

    return diff


def apply_sync(chrome_data, safari_bookmarks, manifest):
    """Apply full sync: compute diff, mutate chrome_data, return new manifest."""
    chrome_index = build_chrome_url_index(chrome_data)
    diff = compute_diff(safari_bookmarks, manifest, chrome_index)
    counter = [get_max_chrome_id(chrome_data) + 1]

    # Deletes first
    for item in diff["delete"]:
        remove_bookmark_from_chrome(chrome_data, item["url"])
        log.info("Deleted: %s", item["url"])

    # Updates (mutate in-place)
    for item in diff["update"]:
        item["chrome_node"]["name"] = item["new_title"]
        log.info("Updated: %s -> %s", item["url"], item["new_title"])

    # Adds last
    for item in diff["add"]:
        add_bookmark_to_chrome(
            chrome_data, item["url"], item["title"], item["folder_path"], counter
        )
        log.info("Added: %s (%s)", item["url"], item["title"])

    # Build new manifest from current Safari state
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
