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
