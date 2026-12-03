import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from library import Library  # noqa: E402


PAIRS = [
    {"source": "半円", "target": "semicircle", "source_lang": "ja", "target_lang": "en", "para": 0},
    {"source": "直径", "target": "diameter", "source_lang": "ja", "target_lang": "en", "para": 0},
]


class TestLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "library.json")
        self.lib = Library(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_history_add_and_persist(self):
        self.lib.add_history("半円のテスト", "ja-en", title="半円")
        self.assertEqual(len(self.lib.data["history"]), 1)
        again = Library(self.path)
        self.assertEqual(len(again.data["history"]), 1)
        self.assertEqual(again.data["history"][0]["direction"], "ja-en")
        # 同じ原文・方向は重複しない
        self.lib.add_history("半円のテスト", "ja-en")
        self.assertEqual(len(self.lib.data["history"]), 1)

    def test_history_remove_and_clear(self):
        self.lib.add_history("A", "ja-en")
        ts = self.lib.data["history"][0]["ts"]
        self.lib.remove_history(ts)
        self.assertEqual(self.lib.data["history"], [])
        self.lib.add_history("B", "ja-en")
        self.lib.clear_history()
        self.assertEqual(self.lib.data["history"], [])

    def test_favorite_toggle(self):
        self.assertTrue(self.lib.toggle_favorite("ja-en", PAIRS))
        self.assertEqual(len(self.lib.data["favorites"]), 1)
        self.assertIsNotNone(self.lib.favorite_for("ja-en", PAIRS))
        again = Library(self.path)
        self.assertEqual(len(again.data["favorites"]), 1)
        self.assertFalse(self.lib.toggle_favorite("ja-en", PAIRS))
        self.assertEqual(self.lib.data["favorites"], [])

    def test_history_with_pairs_roundtrip(self):
        self.lib.add_history("半円のテスト", "ja-en", pairs=PAIRS)
        entry = self.lib.data["history"][0]
        self.assertEqual(entry["pairs"][0]["target"], "semicircle")
        # 再読み込みしてもペアが残る（再翻訳なしで復元できる）
        again = Library(self.path)
        self.assertEqual(again.data["history"][0]["pairs"], PAIRS)

    def test_history_without_pairs_still_works(self):
        self.lib.add_history("半円のテスト", "ja-en")
        self.assertNotIn("pairs", self.lib.data["history"][0])

    def test_favorite_pairs_roundtrip(self):
        self.lib.toggle_favorite("ja-en", PAIRS, title="テスト")
        entry = self.lib.data["favorites"][0]
        self.assertEqual(entry["pairs"][1]["target"], "diameter")
        self.assertEqual(entry["title"], "テスト")


if __name__ == "__main__":
    unittest.main()
