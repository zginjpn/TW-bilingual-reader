import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import kana  # noqa: E402


class TestKana(unittest.TestCase):
    def test_kanji_to_hiragana(self):
        self.assertEqual(kana.to_hiragana("半円のテストです。"), "はんえんのてすとです。")

    def test_katakana_and_latin_kept(self):
        out = kana.to_hiragana("アメリカ ABC 123")
        self.assertEqual(out, "あめりか ABC 123")
        self.assertIn("ABC", out)

    def test_newlines_preserved(self):
        out = kana.to_hiragana("円です。\n\n半円です。")
        self.assertEqual(out, "えんです。\n\nはんえんです。")
        self.assertEqual(out.count("\n"), 2)

    def test_empty(self):
        self.assertEqual(kana.to_hiragana(""), "")

    def test_fallback_covers_katakana(self):
        self.assertEqual(kana._kana_fallback("カタカナ・テスト"), "かたかな・てすと")


if __name__ == "__main__":
    unittest.main()
