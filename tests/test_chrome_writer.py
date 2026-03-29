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
            {"id": "10", "name": "Example", "type": "url", "url": "https://example.com"}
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
        add_bookmark_to_chrome(chrome, "https://example.com", "Example", "bookmark_bar", counter)
        children = chrome["roots"]["bookmark_bar"]["children"]
        self.assertEqual(len(children), 1)
        self.assertEqual(children[0]["url"], "https://example.com")
        self.assertEqual(children[0]["name"], "Example")
        self.assertEqual(children[0]["type"], "url")

    def test_add_to_subfolder(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        counter = [4]
        add_bookmark_to_chrome(chrome, "https://react.dev", "React", "bookmark_bar/Dev", counter)
        dev_folder = chrome["roots"]["bookmark_bar"]["children"][0]
        self.assertEqual(dev_folder["name"], "Dev")
        self.assertEqual(len(dev_folder["children"]), 1)
        self.assertEqual(dev_folder["children"][0]["url"], "https://react.dev")


class TestRemoveBookmark(unittest.TestCase):
    def test_remove_from_root(self):
        chrome = json.loads(json.dumps(EMPTY_CHROME))
        chrome["roots"]["bookmark_bar"]["children"].append(
            {"id": "10", "name": "Example", "type": "url", "url": "https://example.com"}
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
            {"id": "10", "name": "Test", "type": "url", "url": "https://test.com"}
        )
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            path = f.name
        try:
            write_chrome_bookmarks(chrome, path)
            with open(path) as f:
                written = json.load(f)
            self.assertEqual(written["roots"]["bookmark_bar"]["children"][0]["url"], "https://test.com")
        finally:
            os.unlink(path)
