import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tts  # noqa: E402


class TestTTSHelpers(unittest.TestCase):
    def test_split_short(self):
        self.assertEqual(tts.split_text("半円です。"), ["半円です。"])

    def test_split_long_prefers_sentence_end(self):
        text = "あ" * 100 + "。" + "い" * 100 + "。"
        chunks = tts.split_text(text, limit=120)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all(len(c) <= 120 for c in chunks))
        self.assertTrue(chunks[0].endswith("。"))

    def test_split_empty(self):
        self.assertEqual(tts.split_text("   "), [])

    def test_culture_matching(self):
        self.assertTrue(tts._culture_matches("ja-JP", "ja"))
        self.assertTrue(tts._culture_matches("en-US", "en"))
        self.assertTrue(tts._culture_matches("zh-CN", "zh"))
        self.assertTrue(tts._culture_matches("ko-KR", "ko"))
        self.assertTrue(tts._culture_matches("fr-FR", "fr"))
        self.assertTrue(tts._culture_matches("es-ES", "es"))
        self.assertTrue(tts._culture_matches("pt-BR", "pt"))
        self.assertTrue(tts._culture_matches("vi-VN", "vi"))
        self.assertFalse(tts._culture_matches("en-US", "ja"))
        self.assertFalse(tts._culture_matches("zh-CN", "en"))

    def test_voice_preference(self):
        engine = tts.SpeechEngine()
        engine.voices = lambda refresh=False: [
            ("English UK", "en-GB"),
            ("English US", "en-US"),
            ("Japanese", "ja-JP"),
            ("Chinese", "zh-CN"),
            ("Korean", "ko-KR"),
        ]
        self.assertEqual(engine.voice_for("en")[0], "English US")
        self.assertEqual(engine.voice_for("ja")[0], "Japanese")
        self.assertEqual(engine.voice_for("zh")[0], "Chinese")
        self.assertEqual(engine.voice_for("ko")[0], "Korean")
        engine.voices = lambda refresh=False: [
            ("Portuguese BR", "pt-BR"),
            ("Portuguese PT", "pt-PT"),
            ("Vietnamese", "vi-VN"),
        ]
        self.assertEqual(engine.voice_for("pt")[0], "Portuguese BR")
        self.assertEqual(engine.voice_for("vi")[0], "Vietnamese")
        engine.voices = lambda refresh=False: [("English US", "en-US")]
        self.assertIsNone(engine.voice_for("ja"))
        self.assertIsNone(engine.voice_for("fr"))


if __name__ == "__main__":
    unittest.main()
