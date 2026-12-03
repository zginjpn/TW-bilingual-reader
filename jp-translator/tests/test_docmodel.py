import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from docmodel import build_document, detect_language, split_sentences  # noqa: E402


class TestDocModel(unittest.TestCase):
    def test_japanese_sentences(self):
        segs = split_sentences("これは一つ目です。これは二つ目です！三つ目？", "ja")
        self.assertEqual([s.text for s in segs], ["これは一つ目です。", "これは二つ目です！", "三つ目？"])

    def test_english_abbreviation(self):
        text = "Mr. Smith went to the U.S. in 2020. He said, \"Hello!\" Then he left."
        segs = split_sentences(text, "en")
        self.assertEqual(len(segs), 3)
        self.assertEqual(segs[0].text, "Mr. Smith went to the U.S. in 2020.")
        self.assertEqual(segs[1].text, 'He said, "Hello!"')

    def test_paragraph_preserved(self):
        segs = split_sentences("一文目。\n二文目。\n\n三文目。", "ja")
        self.assertEqual([s.para for s in segs], [0, 0, 1])

    def test_direction(self):
        self.assertEqual(detect_language("円を直径で半分に分ける。"), "ja")
        self.assertEqual(detect_language("The Rust Belt is declining."), "en")
        self.assertEqual(detect_language("Rust Belt ラストベルト"), "ja")

    def test_multilingual_detection(self):
        self.assertEqual(detect_language("这是一段中文测试。"), "zh")
        self.assertEqual(detect_language("안녕하세요. 반갑습니다."), "ko")
        self.assertEqual(detect_language("Bonjour, ça va très bien."), "fr")
        self.assertEqual(detect_language("¿Cómo estás? Muy bien."), "es")
        self.assertEqual(detect_language("Não, obrigado. Está tudo bem?"), "pt")
        self.assertEqual(detect_language("Tiếng Việt rất đẹp."), "vi")

    def test_build_document_multilingual_targets(self):
        doc = build_document("これはテストです。", "ja-zh")
        self.assertEqual((doc.source_lang, doc.target_lang, doc.direction), ("ja", "zh", "ja-zh"))
        doc = build_document("This is a test.", "en-ko")
        self.assertEqual((doc.source_lang, doc.target_lang, doc.direction), ("en", "ko", "en-ko"))
        doc = build_document("これはテストです。", "auto-fr")
        self.assertEqual((doc.source_lang, doc.target_lang, doc.direction), ("ja", "fr", "ja-fr"))
        for tgt in ("es", "pt", "vi"):
            doc = build_document("これはテストです。", f"ja-{tgt}")
            self.assertEqual(doc.direction, f"ja-{tgt}")
            self.assertEqual(doc.target_lang, tgt)

    def test_build_document_en_ja(self):
        doc = build_document("The Rust Belt declined. It was painful.")
        self.assertEqual(doc.direction, "en-ja")
        self.assertEqual(doc.source_lang, "en")
        self.assertEqual(doc.target_lang, "ja")
        self.assertEqual(len(doc.segments), 2)


if __name__ == "__main__":
    unittest.main()
