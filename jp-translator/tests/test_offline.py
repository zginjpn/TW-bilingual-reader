"""オフライン M2M100 の動作確認（モデル同梱時のみ）。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from docmodel import build_document  # noqa: E402
from engines import M2M100Translator, build_engine, describe_engine, translate_document  # noqa: E402
from glossary import Entry, Glossary  # noqa: E402


@unittest.skipUnless(config.offline_model_available(), "offline model not installed")
class TestOfflineTranslator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = M2M100Translator()
        cls.engine.ensure_ready()

    def test_describe(self):
        self.assertEqual(describe_engine(self.engine), "オフライン M2M100（ネット不要）")

    def test_translate_ja_en(self):
        out = self.engine.translate_batch(["こんにちは。"], "ja-en")
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].strip())
        self.assertNotIn("QXZTERM", out[0])

    def test_translate_en_ja(self):
        out = self.engine.translate_batch(["Hello, how are you?"], "en-ja")
        self.assertTrue(out and out[0].strip())

    def test_translate_other_targets(self):
        for tgt in ("zh", "ko", "fr", "es", "pt", "vi"):
            out = self.engine.translate_batch(["半円のテストです。"], f"ja-{tgt}")
            self.assertTrue(out and out[0].strip(), tgt)

    def test_pipeline_glossary(self):
        glossary = Glossary([Entry("ラストベルト", "Rust Belt", "ja-en")])
        doc = build_document("ラストベルトは衰退した。")
        result = translate_document(doc, self.engine, glossary, None)
        self.assertEqual(len(result.pairs), 1)
        self.assertIn("Rust Belt", result.pairs[0]["target"])
        self.assertEqual(result.missing, [])

    def test_build_engine_offline(self):
        eng = build_engine("offline")
        self.assertIsInstance(eng, M2M100Translator)

    def test_language_codes(self):
        self.assertEqual(config.offline_lang("zh-CN"), "zh")
        self.assertEqual(config.offline_lang("ja"), "ja")
        self.assertEqual(config.offline_lang("en"), "en")
        self.assertEqual(config.offline_lang("es"), "es")
        self.assertEqual(config.offline_lang("pt-BR"), "pt")
        self.assertEqual(config.offline_lang("vi"), "vi")


if __name__ == "__main__":
    unittest.main(verbosity=2)
