"""入口：TW。

    python main.py
    python main.py --smoke     # 起動確認（窓を出さずに UI/PDF を組み立てる）

旧「リアルタイム翻訳」はアプリ内の「リアルタイム翻訳」ボタンから開く。
"""

import os
import sys
import time
import tkinter as tk

import config
from config import APP_NAME
from ui_wakuro import WakuroApp


def smoke() -> int:
    """exe 化後の起動確認。logs/smoke_ok.txt を書いて終了する。"""
    root = tk.Tk()
    root.withdraw()
    app = WakuroApp(root)
    root.update()
    root.update_idletasks()
    from export_pdf import build_pdf
    logs = os.path.join(config.APP_DIR, "logs")
    os.makedirs(logs, exist_ok=True)
    pdf = os.path.join(logs, "smoke.pdf")
    pairs = [
        {"source": "半円のテスト。", "target": "A semicircle test.",
         "source_lang": "ja", "target_lang": "en", "para": 0},
    ]
    build_pdf(pdf, pairs, "both")
    with open(os.path.join(logs, "smoke_ok.txt"), "w", encoding="utf-8") as f:
        f.write(f"ok {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"engine={app._engine_desc}\n")
        f.write(f"pdf={os.path.getsize(pdf)} bytes\n")
        f.write(f"sheet={app.preview_sheet.sheet.winfo_width()}x{app.preview_sheet.sheet.winfo_height()}\n")
        f.write(f"view={app._view}\n")
        f.write(f"tts={'ready' if app._tts.available() else 'unavailable'}\n")
    root.destroy()
    return 0


def tts_smoke() -> int:
    """音声読み上げの起動確認。logs/tts_smoke.txt を書いて終了する。"""
    from tts import SpeechEngine
    logs = os.path.join(config.APP_DIR, "logs")
    os.makedirs(logs, exist_ok=True)
    path = os.path.join(logs, "tts_smoke.txt")
    try:
        engine = SpeechEngine()
        voices = engine.voices()
        err = engine.speak("音声テストです。", "ja")
        with open(path, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + chr(10))
            f.write(f"voices={voices}" + chr(10))
            f.write(f"result={err or 'ok'}" + chr(10))
        return 0 if not err else 1
    except Exception as e:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"error={e!r}" + chr(10))
        return 1


def engine_smoke() -> int:
    """内蔵 Google 翻訳の疎通確認。logs/engine_smoke.txt を書いて終了する。"""
    from engines import build_engine, describe_engine
    logs = os.path.join(config.APP_DIR, "logs")
    os.makedirs(logs, exist_ok=True)
    path = os.path.join(logs, "engine_smoke.txt")
    engine = build_engine()
    try:
        out = engine.translate_batch(["半円のテストです。"], "ja-en")
        ok = bool(out and out[0].strip())
        with open(path, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + chr(10))
            f.write(f"engine={describe_engine(engine)}" + chr(10))
            f.write(f"result={out}" + chr(10))
            f.write(f"ok={ok}" + chr(10))
        return 0 if ok else 1
    except Exception as e:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"error={e!r}" + chr(10))
        return 1


def offline_smoke() -> int:
    """オフライン M2M100 の疎通確認。logs/offline_smoke.txt を書いて終了する。"""
    from engines import M2M100Translator, describe_engine
    logs = os.path.join(config.APP_DIR, "logs")
    os.makedirs(logs, exist_ok=True)
    path = os.path.join(logs, "offline_smoke.txt")
    try:
        engine = M2M100Translator()
        out = engine.translate_batch(["半円のテストです。"], "ja-en")
        ok = bool(out and out[0].strip())
        with open(path, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + chr(10))
            f.write(f"engine={describe_engine(engine)}" + chr(10))
            f.write(f"model={config.offline_model_dir()}" + chr(10))
            f.write(f"result={out}" + chr(10))
            f.write(f"ok={ok}" + chr(10))
        return 0 if ok else 1
    except Exception as e:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"error={e!r}" + chr(10))
        return 1


def word_smoke() -> int:
    """Word (.docx) 出力の疎通確認。logs/word_smoke.docx を書いて終了する。"""
    from export_word import build_word
    logs = os.path.join(config.APP_DIR, "logs")
    os.makedirs(logs, exist_ok=True)
    path = os.path.join(logs, "word_smoke.docx")
    pairs = [
        {"source": "半円のテスト。", "target": "A semicircle test.",
         "source_lang": "ja", "target_lang": "en", "para": 0},
    ]
    try:
        build_word(path, pairs, "both", title="TW Word smoke")
        ok = os.path.isfile(path) and os.path.getsize(path) > 1000
        with open(os.path.join(logs, "word_smoke.txt"), "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + chr(10))
            f.write(f"docx={os.path.getsize(path) if os.path.isfile(path) else 0} bytes" + chr(10))
            f.write(f"ok={ok}" + chr(10))
        return 0 if ok else 1
    except Exception as e:
        with open(os.path.join(logs, "word_smoke.txt"), "w", encoding="utf-8") as f:
            f.write(f"error={e!r}" + chr(10))
        return 1


def ebook_smoke() -> int:
    """電子書籍（EPUB + 図版 + PDF）の疎通確認。logs/ebook_smoke.txt を書いて終了。"""
    import tempfile
    import zipfile
    from ebook import load_book
    from export_pdf import build_pdf

    logs = os.path.join(config.APP_DIR, "logs")
    os.makedirs(logs, exist_ok=True)
    path = os.path.join(logs, "ebook_smoke.txt")
    try:
        from PIL import Image
        tmp = tempfile.mkdtemp(prefix="ebook_smoke_")
        fig = os.path.join(tmp, "fig.png")
        Image.new("RGB", (320, 200), (210, 70, 70)).save(fig)
        epub = os.path.join(tmp, "smoke.epub")
        container = (
            '<?xml version="1.0"?><container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="OEBPS/content.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>'
        )
        opf = (
            '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" '
            'version="2.0" unique-identifier="id"><metadata '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>スモーク</dc:title>'
            '</metadata><manifest><item id="c" href="ch.xhtml" '
            'media-type="application/xhtml+xml"/><item id="i" href="images/fig.png" '
            'media-type="image/png"/></manifest><spine><itemref idref="c"/></spine></package>'
        )
        ch = (
            '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><body>'
            '<p>半円のテストです。</p><p><img src="images/fig.png" alt="図"/></p>'
            '<p>図の説明です。</p></body></html>'
        )
        with zipfile.ZipFile(epub, "w") as z:
            z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
            z.writestr("META-INF/container.xml", container)
            z.writestr("OEBPS/content.opf", opf)
            z.writestr("OEBPS/ch.xhtml", ch)
            z.writestr("OEBPS/images/fig.png", open(fig, "rb").read())
        book = load_book(epub)
        images = book.image_blocks
        pairs = [{"source": b.text, "target": b.text, "source_lang": "ja",
                  "target_lang": "en", "para": i}
                 for i, b in enumerate(book.blocks) if b.kind == "text"]
        items = []
        ti = 0
        for b in book.blocks:
            if b.kind == "image":
                items.append({"type": "image", "data": b.data, "alt": b.alt})
            else:
                items.append({"type": "pair", "pair": pairs[ti]})
                ti += 1
        pdf = os.path.join(tmp, "smoke.pdf")
        build_pdf(pdf, pairs, "both", title="ebook", items=items)
        raw = open(pdf, "rb").read()

        # PDF 本の読み込み（PyMuPDF）も確認する
        pdf_book = os.path.join(tmp, "text.pdf")
        from reportlab.pdfgen import canvas as _canvas
        cv = _canvas.Canvas(pdf_book)
        cv.drawString(72, 760, "PDF smoke text.")
        cv.save()
        pdf_blocks = load_book(pdf_book).blocks
        pdf_ok = any(b.kind == "text" for b in pdf_blocks)

        ok = bool(images) and raw.count(b"/Subtype /Image") >= 1 and pdf_ok
        with open(path, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + chr(10))
            f.write(f"title={book.title}" + chr(10))
            f.write(f"blocks={[b.kind for b in book.blocks]}" + chr(10))
            f.write(f"images={len(images)} pdf_images={raw.count(b' /Subtype /Image')}" + chr(10))
            f.write(f"pdf_reader={pdf_ok}" + chr(10))
            f.write(f"ok={ok}" + chr(10))
        return 0 if ok else 1
    except Exception as e:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"error={e!r}" + chr(10))
        return 1


def kana_smoke() -> int:
    """ひらがな変換の疎通確認。logs/kana_smoke.txt を書いて終了する。"""
    from kana import available, to_hiragana
    logs = os.path.join(config.APP_DIR, "logs")
    os.makedirs(logs, exist_ok=True)
    path = os.path.join(logs, "kana_smoke.txt")
    try:
        out = to_hiragana("半円のテストです。")
        ok = "はんえん" in out
        with open(path, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + chr(10))
            f.write(f"pykakasi={available()}" + chr(10))
            f.write(f"result={out}" + chr(10))
            f.write(f"ok={ok}" + chr(10))
        return 0 if ok else 1
    except Exception as e:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"error={e!r}" + chr(10))
        return 1


def project_smoke() -> int:
    """TW 対訳ファイル（保存→再開）とひらがな変換の疎通確認。"""
    import tempfile
    from kana import to_hiragana
    from project import default_project_name, load_project, save_project

    logs = os.path.join(config.APP_DIR, "logs")
    os.makedirs(logs, exist_ok=True)
    path = os.path.join(logs, "project_smoke.txt")
    pairs = [
        {"source": "半円のテスト。", "target": "A semicircle test.",
         "source_lang": "ja", "target_lang": "en", "para": 0},
        {"source": "直径のテスト。", "target": "A diameter test.",
         "source_lang": "ja", "target_lang": "en", "para": 1},
    ]
    try:
        hira = to_hiragana("半円のテストです。")
        with tempfile.TemporaryDirectory(prefix="tw_project_") as tmp:
            file_path = os.path.join(tmp, default_project_name())
            save_project(file_path, pairs, "半円のテスト。", "ja-en", "both")
            data = load_project(file_path)
        ok = (hira == "はんえんのてすとです。"
              and data["pairs"] == pairs
              and data["direction"] == "ja-en")
        with open(path, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + chr(10))
            f.write(f"hiragana={hira}" + chr(10))
            f.write(f"project_pairs={len(data['pairs'])}" + chr(10))
            f.write(f"direction={data['direction']}" + chr(10))
            f.write(f"name={default_project_name()}" + chr(10))
            f.write(f"ok={ok}" + chr(10))
        return 0 if ok else 1
    except Exception as e:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"error={e!r}" + chr(10))
        return 1


def main():
    if "--project-smoke" in sys.argv:
        return project_smoke()
    if "--kana-smoke" in sys.argv:
        return kana_smoke()
    if "--ebook-smoke" in sys.argv:
        return ebook_smoke()
    if "--word-smoke" in sys.argv:
        return word_smoke()
    if "--offline-smoke" in sys.argv:
        return offline_smoke()
    if "--engine-smoke" in sys.argv:
        return engine_smoke()
    if "--tts-smoke" in sys.argv:
        return tts_smoke()
    if "--smoke" in sys.argv:
        try:
            return smoke()
        except Exception as e:
            logs = os.path.join(config.APP_DIR, "logs")
            os.makedirs(logs, exist_ok=True)
            with open(os.path.join(logs, "smoke_error.txt"), "w", encoding="utf-8") as f:
                f.write(repr(e))
            return 1
    from engines import build_engine, describe_engine
    print(f"[{APP_NAME}] engine={describe_engine(build_engine())}", flush=True)
    try:
        root = tk.Tk()
    except tk.TclError as e:
        print(f"无法启动图形界面（Tk 不可用）：{e}", file=sys.stderr)
        return 1
    WakuroApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
