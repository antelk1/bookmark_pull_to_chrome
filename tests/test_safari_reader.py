# tests/test_safari_reader.py
import os
import plistlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sync_bookmarks import parse_safari_bookmarks

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "safari_simple.plist")


def _make_dedup_fixture():
    """Write a temporary plist with duplicate URLs and return its path."""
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
                        "WebBookmarkUUID": "LEAF-A",
                        "URLString": "https://example.com",
                        "URIDictionary": {"title": "Example First"},
                    },
                    {
                        "WebBookmarkType": "WebBookmarkTypeLeaf",
                        "WebBookmarkUUID": "LEAF-B",
                        "URLString": "https://example.com",
                        "URIDictionary": {"title": "Example Duplicate"},
                    },
                    {
                        "WebBookmarkType": "WebBookmarkTypeLeaf",
                        "WebBookmarkUUID": "LEAF-C",
                        "URLString": "https://unique.example.com",
                        "URIDictionary": {"title": "Unique"},
                    },
                ],
            },
        ],
    }
    tmp = tempfile.NamedTemporaryFile(suffix=".plist", delete=False)
    plistlib.dump(data, tmp, fmt=plistlib.FMT_BINARY)
    tmp.close()
    return tmp.name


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
        self.assertEqual(len(bookmarks), 5)

    def test_dedup_keeps_first_occurrence(self):
        path = _make_dedup_fixture()
        try:
            bookmarks = parse_safari_bookmarks(path)
            # Duplicate URL should appear only once
            self.assertIn("https://example.com", bookmarks)
            self.assertEqual(bookmarks["https://example.com"]["title"], "Example First")
            # Unique URL should also be present
            self.assertIn("https://unique.example.com", bookmarks)
            # Total: 2 unique URLs (not 3 raw entries)
            self.assertEqual(len(bookmarks), 2)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
