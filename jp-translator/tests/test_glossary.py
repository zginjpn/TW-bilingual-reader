import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from glossary import Entry, Glossary  # noqa: E402


class TestGlossary(unittest.TestCase):
    def setUp(self):
        self.g = Glossary([
            Entry("ラストベルト", "Rust Belt", "ja-en", wrong=["Last Belt"]),
            Entry("半円", "semicircle", "ja-en", wrong=["half circle"]),
            Entry("円", "circle", "ja-en", wrong=["yen"]),
            Entry("Rust Belt", "ラストベルト", "en-ja", wrong=["ラスト・ベルト"]),
        ])

    def test_token_protection_and_restore(self):
        p = self.g.protect("円と半円とラストベルト", "ja-en")
        self.assertNotIn("ラストベルト", p.text)
        self.assertIn("QXZTERM", p.text)
        # 模擬翻訳: トークンは保持される
        out, missing = self.g.restore(p.text, p)
        self.assertEqual(missing, [])
        self.assertIn("circle", out)
        self.assertIn("semicircle", out)
        self.assertIn("Rust Belt", out)

    def test_wrong_replacement(self):
        p = self.g.protect("ラストベルト", "ja-en")
        out, _ = self.g.restore("The Last Belt is declining.", p)
        self.assertIn("Rust Belt", out)
        self.assertNotIn("Last Belt", out)

    def test_verify(self):
        missing = self.g.verify("ラストベルトは衰退した。", "The Last Belt declined.", "ja-en")
        self.assertEqual([e.source for e in missing], ["ラストベルト"])

    def test_prepare_without_tokens(self):
        p = self.g.prepare("円と半円", "ja-en", use_tokens=False)
        self.assertEqual(p.text, "円と半円")
        self.assertEqual({e.target for e in p.entries}, {"circle", "semicircle"})

    def test_plural_protection(self):
        g = Glossary([
            Entry("semicircle", "半円", "en-ja"),
            Entry("circle", "円", "en-ja"),
        ])
        p = g.protect("semicircles and circle and circles", "en-ja")
        self.assertEqual(p.text.count("QXZTERM"), 3)
        self.assertNotIn("circle", p.text.lower())

    def test_en_ja_link_terms(self):
        terms = {x["term"] for x in self.g.link_terms("en-ja")}
        self.assertIn("Rust Belt", terms)
        self.assertIn("ラストベルト", terms)


if __name__ == "__main__":
    unittest.main()
