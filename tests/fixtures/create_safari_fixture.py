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
                    "WebBookmarkType": "WebBookmarkTypeLeaf",
                    "WebBookmarkUUID": "LEAF-5",
                    "URLString": "https://github.com",
                    "URIDictionary": {"title": "GitHub"},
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

print("Created tests/fixtures/safari_simple.plist")
