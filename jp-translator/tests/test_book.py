import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from book import Book, DEFAULT_PAGES  # noqa: E402


class TestBook(unittest.TestCase):
    def test_defaults(self):
        b = Book("私の本", DEFAULT_PAGES)
        self.assertEqual(len(b.pages), 8)
        self.assertEqual(b.find_by_keyword("Rust Belt").id, "rust-belt")
        self.assertEqual(b.by_id("semicircle").title, "半円")

    def test_keywords_sorted(self):
        b = Book("私の本", DEFAULT_PAGES)
        kws = b.keywords()
        self.assertEqual(kws, sorted(kws, key=lambda x: len(x[0]), reverse=True))

    def test_save_load(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "book.json")
            b = Book("テスト本", DEFAULT_PAGES, path)
            b.save()
            b2 = Book.load(path)
            self.assertEqual(b2.title, "テスト本")
            self.assertEqual(len(b2.pages), 8)

    def test_search(self):
        b = Book("私の本", DEFAULT_PAGES)
        self.assertTrue(b.search("Rust"))
        self.assertEqual(b.search("存在しない語"), [])


if __name__ == "__main__":
    unittest.main()
