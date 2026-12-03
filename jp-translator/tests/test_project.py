import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import project  # noqa: E402
from ebook import Block, Ebook  # noqa: E402

PAIRS = [
    {"source": "半円", "target": "semicircle", "source_lang": "ja", "target_lang": "en", "para": 0},
    {"source": "直径", "target": "diameter", "source_lang": "ja", "target_lang": "en", "para": 1},
]


class TestProject(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "sample.tw.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip(self):
        project.save_project(self.path, PAIRS, "半円\n\n直径", "ja-en", "src")
        data = project.load_project(self.path)
        self.assertEqual(data["direction"], "ja-en")
        self.assertEqual(data["source_lang"], "ja")
        self.assertEqual(data["target_lang"], "en")
        self.assertEqual(data["mode"], "src")
        self.assertEqual(data["pairs"], PAIRS)
        self.assertEqual(data["source_text"], "半円\n\n直径")

    def test_default_name_uses_tw(self):
        self.assertTrue(project.default_project_name().startswith("TW_"))
        self.assertTrue(project.default_project_name().endswith(".tw.json"))

    def test_empty_pairs_rejected(self):
        with self.assertRaises(project.ProjectError):
            project.save_project(self.path, [], "test", "ja-en")

    def test_invalid_file_rejected(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write('{"hello": 1}')
        with self.assertRaises(project.ProjectError):
            project.load_project(self.path)

    def test_ebook_roundtrip(self):
        book = Ebook(title="絵本", blocks=[
            Block("text", text="半円です。"),
            Block("image", data=b"\x89PNG test", name="a.png", alt="図"),
        ])
        project.save_project(self.path, PAIRS, "半円です。", "ja-en", "both", ebook=book)
        data = project.load_project(self.path)
        self.assertEqual(data["ebook"].title, "絵本")
        self.assertEqual([b.kind for b in data["ebook"].blocks], ["text", "image"])
        self.assertEqual(data["ebook"].blocks[1].data, b"\x89PNG test")
        self.assertEqual(data["ebook"].blocks[1].alt, "図")

    def test_inserted_images_roundtrip(self):
        images = [{"data": b"\x89PNG inserted", "name": "fig.png",
                   "alt": "挿入図", "after": 0}]
        project.save_project(self.path, PAIRS, "半円\n\n直径", "ja-en", "both",
                             images=images)
        data = project.load_project(self.path)
        self.assertEqual(len(data["images"]), 1)
        self.assertEqual(data["images"][0]["data"], b"\x89PNG inserted")
        self.assertEqual(data["images"][0]["alt"], "挿入図")
        self.assertEqual(data["images"][0]["after"], 0)

    def test_is_project_path(self):
        self.assertTrue(project.is_project_path("a.tw.json"))
        self.assertTrue(project.is_project_path("a.twproj"))
        self.assertTrue(project.is_project_path("a.json"))
        self.assertFalse(project.is_project_path("a.txt"))


if __name__ == "__main__":
    unittest.main()
