"""Word (.docx) 出力と、Word / PDF から原文を取り込むテスト。"""

import io
import os
import sys
import tempfile
import unittest
import zipfile

from docx import Document as WordDocument
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ebook import load_book  # noqa: E402
from export_word import build_word, default_word_name  # noqa: E402
from ui_wakuro import read_source_file  # noqa: E402


class TestWordExport(unittest.TestCase):
    def _pairs(self):
        return [
            {"source": "半円のテストです。", "target": "This is a semicircle test.",
             "source_lang": "ja", "target_lang": "en", "para": 0},
            {"source": "ラストベルトは衰退した。", "target": "Rust Belt has declined.",
             "source_lang": "ja", "target_lang": "en", "para": 0},
        ]

    def test_build_word(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "out.docx")
            build_word(path, self._pairs(), "both", title="Word Test")
            self.assertTrue(os.path.isfile(path))
            doc = WordDocument(path)
            text = "\n".join(p.text for p in doc.paragraphs)
            self.assertIn("半円のテストです。", text)
            self.assertIn("This is a semicircle test.", text)
            self.assertIn("Rust Belt has declined.", text)
            # A4 縦
            self.assertAlmostEqual(doc.sections[0].page_width.mm, 210, delta=1)
            self.assertAlmostEqual(doc.sections[0].page_height.mm, 297, delta=1)
            # 原文=青 / 訳文=赤の背景
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8")
            self.assertIn("E8F2FB", xml)
            self.assertIn("FDECEC", xml)

    def test_image(self):
        buf = io.BytesIO()
        Image.new("RGB", (320, 200), (200, 80, 80)).save(buf, "PNG")
        items = [
            {"type": "image", "data": buf.getvalue(), "alt": "図1"},
            {"type": "pair", "pair": self._pairs()[0]},
        ]
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "img.docx")
            build_word(path, self._pairs(), "both", title="Image", items=items)
            doc = WordDocument(path)
            self.assertEqual(len(doc.inline_shapes), 1)
            self.assertIn("図1", "\n".join(p.text for p in doc.paragraphs))

    def test_webp_image_converted(self):
        buf = io.BytesIO()
        try:
            Image.new("RGB", (320, 200), (80, 120, 200)).save(buf, "WEBP")
        except Exception:
            self.skipTest("Pillow WebP plugin not available")
        items = [{"type": "image", "data": buf.getvalue(), "alt": "WEBP図"}]
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "webp.docx")
            build_word(path, self._pairs(), "both", title="WebP", items=items)
            doc = WordDocument(path)
            self.assertEqual(len(doc.inline_shapes), 1)
            self.assertIn("WEBP図", "\n".join(p.text for p in doc.paragraphs))

    def test_modes(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "src.docx")
            build_word(path, self._pairs(), "src")
            text = "\n".join(p.text for p in WordDocument(path).paragraphs)
            self.assertIn("半円のテストです。", text)
            self.assertNotIn("This is a semicircle test.", text)
            path = os.path.join(td, "tgt.docx")
            build_word(path, self._pairs(), "tgt")
            text = "\n".join(p.text for p in WordDocument(path).paragraphs)
            self.assertNotIn("半円のテストです。", text)
            self.assertIn("This is a semicircle test.", text)

    def test_default_name(self):
        self.assertTrue(default_word_name().endswith(".docx"))


class TestSourceImport(unittest.TestCase):
    def test_docx_import(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "source.docx")
            doc = WordDocument()
            doc.add_paragraph("半円のテストです。")
            doc.add_paragraph("ラストベルトは衰退した。")
            table = doc.add_table(rows=1, cols=2)
            table.rows[0].cells[0].text = "円"
            table.rows[0].cells[1].text = "circle"
            doc.save(path)
            text = read_source_file(path)
            self.assertIn("半円のテストです。", text)
            self.assertIn("ラストベルトは衰退した。", text)
            self.assertIn("円 | circle", text)
            book = load_book(path)
            self.assertTrue(any(b.kind == "text" for b in book.blocks))

    def test_pdf_import(self):
        from reportlab.pdfgen import canvas
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "source.pdf")
            c = canvas.Canvas(path)
            c.drawString(72, 760, "Semicircle test text.")
            c.save()
            text = read_source_file(path)
            self.assertIn("Semicircle", text)
            book = load_book(path)
            self.assertTrue(any(b.kind == "text" for b in book.blocks))


if __name__ == "__main__":
    unittest.main(verbosity=2)
