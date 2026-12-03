import os
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from export_pdf import build_pdf  # noqa: E402
from notes import NoteModel  # noqa: E402

PAIRS = [
    {"source": "円を直径で2つに分けると、それぞれの形は半円になります。",
     "target": "When a circle is divided into two by its diameter, each shape becomes a semicircle.",
     "source_lang": "ja", "target_lang": "en", "para": 0},
    {"source": "アメリカのラストベルトは製造業の衰退を象徴しています。",
     "target": "The Rust Belt in the United States symbolizes the decline of manufacturing.",
     "source_lang": "ja", "target_lang": "en", "para": 0},
]


class TestExport(unittest.TestCase):
    def test_pdf_text(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "out.pdf")
            build_pdf(path, PAIRS, "both")
            self.assertGreater(os.path.getsize(path), 1000)
            from pypdf import PdfReader
            reader = PdfReader(path)
            self.assertEqual(len(reader.pages), 1)
            text = "\n".join(p.extract_text() or "" for p in reader.pages)
            self.assertIn("Rust Belt", text)
            self.assertIn("半円", text)

    def test_pdf_modes(self):
        with tempfile.TemporaryDirectory() as td:
            for mode in ("both", "ja", "en"):
                path = os.path.join(td, f"{mode}.pdf")
                build_pdf(path, PAIRS, mode)
                self.assertGreater(os.path.getsize(path), 1000)

    def test_pdf_multilingual_and_modes(self):
        pairs = [
            {"source": "半円のテストです。", "target": "半圆的测试。",
             "source_lang": "ja", "target_lang": "zh", "para": 0},
            {"source": "二つ目の文です。", "target": "반원 테스트입니다.",
             "source_lang": "ja", "target_lang": "ko", "para": 0},
            {"source": "三つ目の文です。", "target": "Tiếng Việt rất đẹp.",
             "source_lang": "ja", "target_lang": "vi", "para": 0},
            {"source": "四つ目の文です。", "target": "Não, obrigado.",
             "source_lang": "ja", "target_lang": "pt", "para": 0},
        ]
        with tempfile.TemporaryDirectory() as td:
            for mode in ("both", "src", "tgt"):
                path = os.path.join(td, f"ml_{mode}.pdf")
                build_pdf(path, pairs, mode)
                self.assertGreater(os.path.getsize(path), 1000)
            from pypdf import PdfReader
            text = chr(10).join(p.extract_text() or "" for p in PdfReader(os.path.join(td, "ml_both.pdf")).pages)
            self.assertIn("半圆的测试", text)
            self.assertIn("반원", text)
            self.assertIn("Tiếng Việt", text)
            self.assertIn("Não, obrigado", text)

    def test_notes_png_and_pdf(self):
        with tempfile.TemporaryDirectory() as td:
            img_path = os.path.join(td, "img.png")
            img = Image.new("RGB", (800, 500), "white")
            d = ImageDraw.Draw(img)
            d.ellipse((100, 100, 500, 500), outline="black", width=4)
            d.line((100, 300, 500, 300), fill="black", width=4)
            img.save(img_path)

            note = NoteModel()
            note.load_image(img_path)
            note.start_stroke(100, 100, "#d62828", 4)
            note.add_point(200, 200)
            note.add_point(300, 180)
            note.end_stroke()
            note.erase(200, 200, 30)
            self.assertTrue(note.has_content())
            self.assertTrue(note.undo())

            png = os.path.join(td, "notes.png")
            note.render_png(png, width=800)
            self.assertGreater(os.path.getsize(png), 1000)

            pdf = os.path.join(td, "with_notes.pdf")
            build_pdf(pdf, PAIRS, "both", note=note)
            from pypdf import PdfReader
            reader = PdfReader(pdf)
            self.assertEqual(len(reader.pages), 2)


if __name__ == "__main__":
    unittest.main()
