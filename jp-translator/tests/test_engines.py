import json
import os
import sys
import tempfile
import threading
import unittest

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from docmodel import build_document  # noqa: E402
from engines import (  # noqa: E402
    Cancelled, EngineError, GoogleV2Translator, M2M100Translator,
    TranslationCache, build_engine, translate_document,
)
from glossary import Entry, Glossary  # noqa: E402


class FakeEngine:
    id = "fake"
    supports_context = False
    use_glossary_tokens = True

    def __init__(self):
        self.calls = 0

    def ensure_ready(self):
        pass

    def translate_batch(self, texts, direction, contexts=None, hints=None):
        self.calls += 1
        return ["T: " + t for t in texts]


class TestGoogle(unittest.TestCase):
    def test_batch(self):
        seen = []

        def handler(request):
            body = json.loads(request.content)
            seen.append(body)
            return httpx.Response(200, json={
                "data": {"translations": [{"translatedText": f"[{body['target']}] {x}"} for x in body["q"]]}
            })

        tr = GoogleV2Translator("KEY", client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)))
        out = tr.translate_batch(["a", "b"], "ja-en")
        self.assertEqual(out, ["[en] a", "[en] b"])
        self.assertEqual(seen[0]["source"], "ja")
        self.assertEqual(seen[0]["target"], "en")

    def test_google_target_codes(self):
        seen = []

        def handler(request):
            body = json.loads(request.content)
            seen.append(body)
            return httpx.Response(200, json={
                "data": {"translations": [{"translatedText": "X"} for _ in body["q"]]}
            })

        tr = GoogleV2Translator("KEY", client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)))
        tr.translate_batch(["a"], "ja-zh")
        self.assertEqual(seen[0]["source"], "ja")
        self.assertEqual(seen[0]["target"], "zh-CN")
        tr.translate_batch(["a"], "en-ko")
        self.assertEqual(seen[1]["source"], "en")
        self.assertEqual(seen[1]["target"], "ko")
        tr.translate_batch(["a"], "ja-pt")
        self.assertEqual(seen[2]["target"], "pt")
        tr.translate_batch(["a"], "ja-vi")
        self.assertEqual(seen[3]["target"], "vi")

    def test_error(self):
        def handler(request):
            return httpx.Response(403, json={"error": {"message": "bad key"}})

        tr = GoogleV2Translator("KEY", client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)))
        with self.assertRaises(EngineError) as ctx:
            tr.translate_batch(["a"], "ja-en")
        self.assertIn("403", str(ctx.exception))

    def test_missing_key(self):
        tr = GoogleV2Translator("")
        with self.assertRaises(EngineError):
            tr.ensure_ready()


class TestOfflineSelection(unittest.TestCase):
    def test_offline_mode_does_not_silently_use_google(self):
        from unittest import mock
        with mock.patch.object(M2M100Translator, "is_available", return_value=False):
            eng = build_engine("offline")
            self.assertIsInstance(eng, M2M100Translator)
            self.assertIn("モデル未検出", eng.describe())
            with self.assertRaises(EngineError) as ctx:
                eng.ensure_ready()
            self.assertIn("見つかりません", str(ctx.exception))


class TestPipeline(unittest.TestCase):
    def test_translate_and_cache(self):
        g = Glossary([Entry("ラストベルト", "Rust Belt", "ja-en")])
        doc = build_document("ラストベルトは衰退した。")
        with tempfile.TemporaryDirectory() as td:
            cache = TranslationCache(os.path.join(td, "cache.json"), True)
            eng = FakeEngine()
            res = translate_document(doc, eng, g, cache)
            self.assertEqual(len(res.pairs), 1)
            self.assertIn("Rust Belt", res.pairs[0]["target"])
            self.assertEqual(eng.calls, 1)
            # 2回目はキャッシュ
            cache2 = TranslationCache(os.path.join(td, "cache.json"), True)
            eng2 = FakeEngine()
            res2 = translate_document(doc, eng2, g, cache2)
            self.assertEqual(eng2.calls, 0)
            self.assertEqual(res2.cached, 1)

    def test_cancel(self):
        doc = build_document("一文目。二文目。")
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(Cancelled):
            translate_document(doc, FakeEngine(), Glossary([]), None, cancel=cancel)

    def test_missing_report(self):
        g = Glossary([Entry("ラストベルト", "Rust Belt", "ja-en")])
        doc = build_document("ラストベルトは衰退した。")

        class Bad(FakeEngine):
            def translate_batch(self, texts, direction, contexts=None, hints=None):
                return ["The Last Belt declined."]

        res = translate_document(doc, Bad(), g, None)
        self.assertEqual(len(res.missing), 1)
        self.assertEqual(res.missing[0]["source"], "ラストベルト")


if __name__ == "__main__":
    unittest.main()
