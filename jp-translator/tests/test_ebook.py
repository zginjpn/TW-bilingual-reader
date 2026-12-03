import io
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ebook import EbookError, load_book, load_epub  # noqa: E402

CONTAINER = '''<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>'''

OPF = '''<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>テストの本</dc:title>
  </metadata>
  <manifest>
    <item id="ch1" href="ch1.xhtml" media-type="application/xhtml+xml"/>
    <item id="ch2" href="text/ch2.xhtml" media-type="application/xhtml+xml"/>
    <item id="img1" href="images/fig1.png" media-type="image/png"/>
    <item id="img2" href="images/fig2.png" media-type="image/png"/>
  </manifest>
  <spine>
    <itemref idref="ch1"/>
    <itemref idref="ch2"/>
  </spine>
</package>'''

CH1 = '''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>ch1</title></head><body>
<h1>第1章</h1>
<p>円を直径で2つに分けると、それぞれの形は半円になります。</p>
<div class="figure"><img src="images/fig1.png" alt="図1"/></div>
<p>これは図1の説明です。</p>
</body></html>'''

CH2 = '''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>ch2</title></head><body>
<p>第2章の本文です。</p>
<p><img src="../images/fig2.png" alt="図2"/></p>
</body></html>'''


def _png(size=120, color=(200, 40, 40)):
    from PIL import Image
    img = Image.new("RGB", (size, size // 2), color)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def make_epub(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/content.opf", OPF)
        z.writestr("OEBPS/ch1.xhtml", CH1)
        z.writestr("OEBPS/text/ch2.xhtml", CH2)
        z.writestr("OEBPS/images/fig1.png", _png(220))
        z.writestr("OEBPS/images/fig2.png", _png(260, (40, 80, 200)))


class TestEbook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "book.epub")
        make_epub(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_title_and_order(self):
        book = load_epub(self.path)
        self.assertEqual(book.title, "テストの本")
        kinds = [b.kind for b in book.blocks]
        self.assertEqual(kinds, ["text", "text", "image", "text", "text", "image"])
        self.assertIn("第1章", book.blocks[0].text)
        self.assertIn("半円", book.blocks[1].text)
        self.assertEqual(book.blocks[3].text, "これは図1の説明です。")

    def test_images_resolved(self):
        book = load_epub(self.path)
        imgs = book.image_blocks
        self.assertEqual(len(imgs), 2)
        self.assertGreater(len(imgs[0].data), 100)
        self.assertTrue(imgs[0].name.endswith("images/fig1.png"))
        self.assertTrue(imgs[1].name.endswith("images/fig2.png"))
        self.assertEqual(imgs[1].alt, "図2")

    def test_bad_file(self):
        with self.assertRaises(EbookError):
            load_epub(os.path.join(self.tmp.name, "nope.pdf"))
        bad = os.path.join(self.tmp.name, "bad.epub")
        with open(bad, "wb") as f:
            f.write(b"not a zip")
        with self.assertRaises(EbookError):
            load_epub(bad)


class TestOtherFormats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fig = os.path.join(self.tmp.name, "fig.png")
        from PIL import Image
        Image.new("RGB", (300, 160), (40, 100, 180)).save(self.fig)

    def tearDown(self):
        self.tmp.cleanup()

    def _pdf(self):
        from reportlab.pdfgen import canvas
        from reportlab.lib.utils import ImageReader
        path = os.path.join(self.tmp.name, "book.pdf")
        c = canvas.Canvas(path)
        c.setTitle("PDFの本")
        c.drawString(72, 760, "First paragraph of the PDF.")
        c.drawImage(ImageReader(self.fig), 72, 500, width=300, height=160)
        c.drawString(72, 460, "Second paragraph after the figure.")
        c.showPage()
        c.save()
        return path

    def test_load_pdf(self):
        book = load_book(self._pdf())
        self.assertEqual(book.title, "PDFの本")
        kinds = [b.kind for b in book.blocks]
        self.assertEqual(kinds, ["text", "image", "text"])
        self.assertIn("First paragraph", book.blocks[0].text)

    def test_load_docx_with_image(self):
        from docx import Document as WordDocument
        path = os.path.join(self.tmp.name, "book.docx")
        doc = WordDocument()
        doc.add_paragraph("First paragraph of the Word file.")
        doc.add_picture(self.fig)
        doc.add_paragraph("Second paragraph after the figure.")
        doc.save(path)
        book = load_book(path)
        self.assertEqual([b.kind for b in book.blocks], ["text", "image", "text"])
        self.assertIn("First paragraph", book.blocks[0].text)
        self.assertGreater(len(book.blocks[1].data), 200)

    def test_load_text(self):
        path = os.path.join(self.tmp.name, "book.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("第1章" + chr(10) * 2 + "半円のテストです。" + chr(10) * 2 + "図形の説明です。")
        book = load_book(path)
        self.assertEqual(len(book.blocks), 3)
        self.assertEqual(book.blocks[1].text, "半円のテストです。")

    def test_load_html_with_image(self):
        path = os.path.join(self.tmp.name, "book.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write("<html><head><title>HTMLの本</title></head><body>"
                    "<h1>見出し</h1><p>本文です。</p>"
                    "<img src='fig.png' alt='図'><p>図の説明です。</p></body></html>")
        book = load_book(path)
        self.assertEqual(book.title, "HTMLの本")
        self.assertEqual([b.kind for b in book.blocks],
                         ["text", "text", "image", "text"])
        self.assertEqual(book.image_blocks[0].alt, "図")

    def test_pdf_disguised_as_epub(self):
        src = self._pdf()
        fake = os.path.join(self.tmp.name, "fake.epub")
        with open(src, "rb") as f, open(fake, "wb") as g:
            g.write(f.read())
        book = load_book(fake)
        self.assertTrue(book.blocks)

    def test_unsupported_formats(self):
        for name, head in (("book.mobi", b"BOOKMOBI" + bytes(100)),
                           ("book.azw3", b"BOOKMOBI" + bytes(100))):
            path = os.path.join(self.tmp.name, name)
            with open(path, "wb") as f:
                f.write(head)
            with self.assertRaises(EbookError) as ctx:
                load_book(path)
            self.assertIn("Kindle", str(ctx.exception))
        docx = os.path.join(self.tmp.name, "book.docx")
        with zipfile.ZipFile(docx, "w") as z:
            z.writestr("word/document.xml", "<w:document/>")
        with self.assertRaises(EbookError):
            load_book(docx)
        zp = os.path.join(self.tmp.name, "book.zip")
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("a.txt", "x")
        with self.assertRaises(EbookError):
            load_book(zp)


if __name__ == "__main__":
    unittest.main()
