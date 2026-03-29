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
