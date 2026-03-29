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
        "bookmark_bar": {"children": [], "id": "1", "name": "Bookmarks bar", "type": "folder"},
        "other": {"children": [], "id": "2", "name": "Other bookmarks", "type": "folder"},
        "synced": {"children": [], "id": "3", "name": "Mobile bookmarks", "type": "folder"},
    },
    "version": 1,
}


class TestManifest(unittest.TestCase):
    def test_read_missing_manifest(self):
        manifest = read_manifest("/tmp/nonexistent_manifest.json")
        self.assertEqual(manifest, {"version": 1, "bookmarks": {}})

    def test_write_and_read_manifest(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            path = f.name
        try:
            data = {"version": 1, "bookmarks": {"https://example.com": {"title": "Example", "folder_path": "bookmark_bar"}}}
            write_manifest(data, path)
            loaded = read_manifest(path)
            self.assertEqual(loaded, data)
        finally:
            os.unlink(path)


class TestComputeDiff(unittest.TestCase):
    def test_new_bookmark_detected_as_add(self):
        safari = {"https://example.com": {"title": "Example", "folder_path": "bookmark_bar"}}
        manifest = {"version": 1, "bookmarks": {}}
        chrome_index = {}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["add"]), 1)
        self.assertEqual(diff["add"][0]["url"], "https://example.com")

    def test_title_change_detected_as_update(self):
        safari = {"https://example.com": {"title": "New Title", "folder_path": "bookmark_bar"}}
        manifest = {"version": 1, "bookmarks": {"https://example.com": {"title": "Old Title", "folder_path": "bookmark_bar"}}}
        chrome_node = {"id": "10", "name": "Old Title", "type": "url", "url": "https://example.com"}
        chrome_index = {"https://example.com": chrome_node}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["update"]), 1)
        self.assertEqual(diff["update"][0]["new_title"], "New Title")

    def test_deleted_bookmark_detected(self):
        safari = {}
        manifest = {"version": 1, "bookmarks": {"https://example.com": {"title": "Example", "folder_path": "bookmark_bar"}}}
        chrome_index = {}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["delete"]), 1)
        self.assertEqual(diff["delete"][0]["url"], "https://example.com")

    def test_chrome_only_bookmark_ignored(self):
        safari = {}
        manifest = {"version": 1, "bookmarks": {}}
        chrome_index = {"https://chrome-only.com": {"id": "10", "name": "Chrome Only", "type": "url", "url": "https://chrome-only.com"}}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["add"]), 0)
        self.assertEqual(len(diff["update"]), 0)
        self.assertEqual(len(diff["delete"]), 0)

    def test_unchanged_bookmark_no_action(self):
        safari = {"https://example.com": {"title": "Example", "folder_path": "bookmark_bar"}}
        manifest = {"version": 1, "bookmarks": {"https://example.com": {"title": "Example", "folder_path": "bookmark_bar"}}}
        chrome_node = {"id": "10", "name": "Example", "type": "url", "url": "https://example.com"}
        chrome_index = {"https://example.com": chrome_node}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["add"]), 0)
        self.assertEqual(len(diff["update"]), 0)
        self.assertEqual(len(diff["delete"]), 0)

    def test_folder_move_detected(self):
        safari = {"https://example.com": {"title": "Example", "folder_path": "bookmark_bar/NewFolder"}}
        manifest = {"version": 1, "bookmarks": {"https://example.com": {"title": "Example", "folder_path": "bookmark_bar/OldFolder"}}}
        chrome_node = {"id": "10", "name": "Example", "type": "url", "url": "https://example.com"}
        chrome_index = {"https://example.com": chrome_node}
        diff = compute_diff(safari, manifest, chrome_index)
        self.assertEqual(len(diff["delete"]), 1)
        self.assertEqual(len(diff["add"]), 1)


class TestApplySync(unittest.TestCase):
    def test_full_sync_add_update_delete(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        chrome["roots"]["bookmark_bar"]["children"].append(
            {"id": "10", "name": "Old Title", "type": "url", "url": "https://update-me.com", "date_added": "0", "date_last_used": "0"}
        )
        chrome["roots"]["bookmark_bar"]["children"].append(
            {"id": "11", "name": "Delete Me", "type": "url", "url": "https://delete-me.com", "date_added": "0", "date_last_used": "0"}
        )
        chrome["roots"]["bookmark_bar"]["children"].append(
            {"id": "12", "name": "Chrome Only", "type": "url", "url": "https://chrome-only.com", "date_added": "0", "date_last_used": "0"}
        )

        safari = {
            "https://new-one.com": {"title": "New Bookmark", "folder_path": "bookmark_bar"},
            "https://update-me.com": {"title": "Updated Title", "folder_path": "bookmark_bar"},
        }
        manifest = {
            "version": 1,
            "bookmarks": {
                "https://update-me.com": {"title": "Old Title", "folder_path": "bookmark_bar"},
                "https://delete-me.com": {"title": "Delete Me", "folder_path": "bookmark_bar"},
            },
        }

        new_manifest = apply_sync(chrome, safari, manifest)

        urls = {c["url"]: c["name"] for c in chrome["roots"]["bookmark_bar"]["children"]}
        self.assertIn("https://new-one.com", urls)
        self.assertEqual(urls["https://new-one.com"], "New Bookmark")
        self.assertIn("https://update-me.com", urls)
        self.assertEqual(urls["https://update-me.com"], "Updated Title")
        self.assertNotIn("https://delete-me.com", urls)
        self.assertIn("https://chrome-only.com", urls)

        self.assertIn("https://new-one.com", new_manifest["bookmarks"])
        self.assertIn("https://update-me.com", new_manifest["bookmarks"])
        self.assertNotIn("https://delete-me.com", new_manifest["bookmarks"])
