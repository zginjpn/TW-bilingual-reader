"""デモ絵本をアプリで開いてスクリーンショットを撮る。"""
import os
import sys
import time
import tkinter as tk

from PIL import ImageGrab

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "jp-translator"))

import ui_wakuro
from ebook import load_book


def capture(epub_path, source_label, target_label, out_png, image_ordinal=0):
    root = tk.Tk()
    app = ui_wakuro.WakuroApp(root)
    root.geometry("1440x950+70+40")
    for _ in range(12):
        root.update()
        time.sleep(0.02)
    app.source_var.set(source_label)
    app._on_source_change()
    app.target_var.set(target_label)
    app._on_target_change()
    book = load_book(epub_path)
    app.ebook = book
    app._source_text = (chr(10) * 2).join(b.text for b in book.blocks if b.kind == "text")
    app._start_ebook_translation(book)
    deadline = time.time() + 180
    while app._busy and time.time() < deadline:
        root.update()
        time.sleep(0.03)
    for _ in range(30):
        root.update()
        time.sleep(0.02)
    # 図版の位置までスクロール
    images = app.preview_text.dump("1.0", "end", image=True)
    if images:
        idx = images[min(image_ordinal, len(images) - 1)][2]
        app.preview_text.see(idx)
        root.update()
    root.attributes("-topmost", True)
    root.update()
    time.sleep(0.9)
    root.update()
    x, y = root.winfo_rootx(), root.winfo_rooty()
    w, h = root.winfo_width(), root.winfo_height()
    ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(out_png)
    print(out_png, "pairs", len(app.pairs), "images", len(images),
          "status", app.status_label.cget("text"))
    root.destroy()


if __name__ == "__main__":
    capture(os.path.join(HERE, "books", "デモ絵本_図形の本_ja.epub"),
            "日本語", "English", os.path.join(HERE, "screenshots", "図形の本_画面.png"), 0)
    capture(os.path.join(HERE, "books", "The_Tale_of_Peter_Rabbit_en.epub"),
            "English", "日本語", os.path.join(HERE, "screenshots", "Peter_Rabbit_画面.png"), 2)
    capture(os.path.join(HERE, "books", "図形の本_日本語.pdf"),
            "日本語", "English", os.path.join(HERE, "screenshots", "PDF版_画面.png"), 0)
