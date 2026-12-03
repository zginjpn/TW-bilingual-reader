import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image  # noqa: E402

import imageutil  # noqa: E402


class TestImageUtil(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, name):
        return os.path.join(self.dir, name)

    def test_tiff_single_page_is_normalized(self):
        p = self.path("figure.tif")
        Image.new("RGB", (320, 200), "red").save(p, "TIFF")
        out = imageutil.prepare_image_file(p)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["name"], "figure.png")
        self.assertEqual(out[0]["alt"], "figure")
        self.assertEqual(Image.open(io.BytesIO(out[0]["data"])).format, "PNG")
        self.assertEqual(Image.open(io.BytesIO(out[0]["data"])).size, (320, 200))

    def test_tiff_multiple_pages(self):
        p = self.path("scan.tif")
        Image.new("RGB", (120, 80), "red").save(
            p, "TIFF", save_all=True,
            append_images=[Image.new("RGB", (120, 80), "blue")],
        )
        out = imageutil.prepare_image_file(p)
        self.assertEqual(len(out), 2)
        self.assertEqual([x["name"] for x in out], ["scan_1.png", "scan_2.png"])
        self.assertIn("1 / 2", out[0]["alt"])
        self.assertEqual(Image.open(io.BytesIO(out[0]["data"])).getpixel((0, 0)),
                         (255, 0, 0))
        self.assertEqual(Image.open(io.BytesIO(out[1]["data"])).getpixel((0, 0)),
                         (0, 0, 255))

    def test_16bit_tiff_is_scaled_not_clipped(self):
        p = self.path("gray16.tif")
        img = Image.new("I;16", (4, 4))
        img.putdata([0, 1000, 32768, 65535] * 4)
        img.save(p, "TIFF")
        out = imageutil.prepare_image_file(p)
        got = Image.open(io.BytesIO(out[0]["data"]))
        self.assertEqual(got.mode, "RGB")
        self.assertEqual(got.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(got.getpixel((3, 0)), (255, 255, 255))
        self.assertLess(got.getpixel((1, 0))[0], 20)

    def test_alpha_png_keeps_alpha(self):
        p = self.path("alpha.png")
        Image.new("RGBA", (32, 32), (255, 0, 0, 120)).save(p, "PNG")
        out = imageutil.prepare_image_file(p)
        got = Image.open(io.BytesIO(out[0]["data"]))
        self.assertEqual(got.mode, "RGBA")
        self.assertEqual(got.getpixel((0, 0))[3], 120)

    def test_large_image_is_downscaled(self):
        p = self.path("big.jpg")
        Image.new("RGB", (imageutil.MAX_IMAGE_DIM + 500, 200), "green").save(
            p, "JPEG")
        out = imageutil.prepare_image_file(p)
        self.assertLessEqual(max(Image.open(io.BytesIO(out[0]["data"])).size),
                             imageutil.MAX_IMAGE_DIM)

    def test_clipboard_image_object(self):
        item = imageutil.prepare_image_object(
            Image.new("RGBA", (100, 50), (0, 0, 255, 200)))
        self.assertTrue(item["name"].startswith("clipboard_"))
        self.assertEqual(item["alt"], "")
        self.assertEqual(Image.open(io.BytesIO(item["data"])).size, (100, 50))

    def test_invalid_file_is_rejected(self):
        p = self.path("not-image.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("hello")
        self.assertFalse(imageutil.is_image_file(p))
        with self.assertRaises(ValueError):
            imageutil.prepare_image_file(p)

    def test_filetypes_include_tiff(self):
        patterns = " ".join(x[1] for x in imageutil.image_filetypes())
        self.assertIn("*.tif", patterns)
        self.assertIn("*.tiff", patterns)


if __name__ == "__main__":
    unittest.main()
