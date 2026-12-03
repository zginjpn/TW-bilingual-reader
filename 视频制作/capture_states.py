"""TW の実画面を撮影して、動画用の状態別スクリーンショットと座標を書き出す。"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import sys
import time
import tkinter as tk
from pathlib import Path

from PIL import ImageGrab

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor DPI aware
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

from PIL import ImageStat

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "jp-translator"
DEMO = Path(r"D:\TW_demo")
OUT = HERE / "states"

os.environ.setdefault("JP_TRANSLATOR_FONT_SIZE", "20")
sys.path.insert(0, str(SRC))

import ui_wakuro  # noqa: E402
import project as project_io  # noqa: E402
from ebook import load_book  # noqa: E402

SAMPLE_PROJECT = DEMO / "saved" / "demo.tw.json"
BOOK_SHAPES = DEMO / "books" / "デモ絵本_図形の本_ja.epub"
BOOK_PETER = DEMO / "books" / "The_Tale_of_Peter_Rabbit_en.epub"
BOOK_PDF = DEMO / "books" / "図形の本_日本語.pdf"


def pump(root, seconds: float = 0.2) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def wait_idle(root, app, timeout: float = 240) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if not app._busy:
            pump(root, 0.4)
            return True
        time.sleep(0.03)
    return False


def find_widgets(root):
    found = {}

    def walk(w):
        try:
            txt = w.cget("text")
        except tk.TclError:
            txt = ""
        if txt and txt not in found:
            found[txt] = w
        for c in w.winfo_children():
            walk(c)

    walk(root)
    return found


def rect_abs(w, ox, oy):
    try:
        x, y = w.winfo_rootx(), w.winfo_rooty()
        return [x - ox, y - oy, w.winfo_width(), w.winfo_height()]
    except tk.TclError:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--skip-ebook", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    backup = {}
    for name in ("library.json", "cache/translations.json"):
        p = SRC / name
        if p.exists():
            backup[name] = p.read_bytes()

    root = tk.Tk()
    root.tk.call("tk", "scaling", 96.0 / 72.0)
    app = ui_wakuro.WakuroApp(root)
    root.geometry("1920x1040+0+0")
    root.attributes("-topmost", True)
    root.update_idletasks()
    pump(root, 0.6)
    ox, oy = root.winfo_rootx(), root.winfo_rooty()
    cw, ch = root.winfo_width(), root.winfo_height()
    print("window", ox, oy, cw, ch, "dpi", root.winfo_fpixels("1i"))

    elements = find_widgets(root)
    rects = {}
    for key, text in {
        "convert": "変換", "restore": "原文に戻る", "hiragana": "ひらがな",
        "open": "開く", "save": "保存", "ebook": "電子書籍", "sample": "サンプル",
        "clear": "クリア", "print": "印刷", "pdf": "PDF", "word": "Word",
        "copy": "コピー", "fav": "★",
    }.items():
        for t, w in elements.items():
            if (text == "変換" and "変換" in t) or t == text:
                rects[key] = rect_abs(w, ox, oy)
                break
    for key, val in (("both", "both"), ("src", "src"), ("tgt", "tgt")):
        b = app.mode_seg._buttons.get(val)
        if b is not None:
            rects["mode_" + key] = rect_abs(b, ox, oy)
    rects["engine"] = rect_abs(app.engine_badge, ox, oy)
    rects["doc"] = rect_abs(app.doc_text, ox, oy)
    rects["sheet"] = rect_abs(app.sheet, ox, oy)
    rects["status"] = rect_abs(app.status_label, ox, oy)
    print("rects", json.dumps(rects, ensure_ascii=False))

    metadata = {"window": [ox, oy, cw, ch], "states": {}}

    def shot(name):
        pump(root, 0.15)
        img = ImageGrab.grab(bbox=(ox, oy, ox + cw, oy + ch))
        path = OUT / f"{name}.png"
        img.save(path)
        stat = ImageStat.Stat(img)
        meta = {"file": str(path), "size": list(img.size),
                "stddev": [round(v, 1) for v in stat.stddev],
                "rects": dict(rects)}
        # 画像の位置（電子書籍）
        try:
            imgs = app.preview_text.dump("1.0", "end", image=True)
            boxes = []
            for item in imgs:
                idx = item[2]
                b = app.preview_text.bbox(idx)
                if b:
                    tx, ty = app.doc_text.winfo_rootx(), app.doc_text.winfo_rooty()
                    boxes.append([tx + b[0] - ox, ty + b[1] - oy, b[2], b[3]])
            meta["images"] = boxes

            # 行ごとの正確な矩形（dlineinfo は表示行全体の幅を返す）
            tx, ty = app.doc_text.winfo_rootx(), app.doc_text.winfo_rooty()
            lines = []
            for ln in range(1, 80):
                try:
                    info = app.preview_text.dlineinfo(f"{ln}.0")
                except tk.TclError:
                    break
                if not info:
                    continue
                lines.append([tx + info[0] - ox, ty + info[1] - oy,
                              info[2], info[3]])
            meta["lines"] = lines
            if len(lines) >= 2:
                x0 = min(l[0] for l in lines[:2])
                y0 = lines[0][1]
                x1 = max(l[0] + l[2] for l in lines[:2])
                y1 = lines[1][1] + lines[1][3]
                meta["pair_block"] = [x0, y0, x1 - x0, y1 - y0]
        except tk.TclError:
            pass
        metadata["states"][name] = meta
        print("shot", name, img.size, "stddev", meta["stddev"], "imgs", meta.get("images"))

    # 1) 入力（サンプル）
    app._set_input(ui_wakuro.SAMPLE_TEXT)
    pump(root, 0.4)
    shot("input")
    if args.probe:
        root.destroy()
        return 0

    # 2) 2文2行（保存済みプロジェクトを開く = 再翻訳なし）
    data = project_io.load_project(str(SAMPLE_PROJECT))
    app._apply_project(data, str(SAMPLE_PROJECT))
    pump(root, 0.5)
    shot("result")
    for mode in ("src", "tgt"):
        app.mode_var.set(mode)
        app._on_mode_change()
        pump(root, 0.3)
        shot("result_" + mode)
    app.mode_var.set("both")
    app._on_mode_change()
    pump(root, 0.3)

    # 3) ひらがな
    app._set_input(ui_wakuro.SAMPLE_TEXT)
    app._convert_source_to_hiragana()
    pump(root, 0.4)
    shot("hiragana")

    if not args.skip_ebook:
        # 4) 図形の本（日本語 → English）
        app._set_input("")
        app.source_var.set("日本語")
        app._on_source_change()
        app.target_var.set("English")
        app._on_target_change()
        book = load_book(str(BOOK_SHAPES))
        app.ebook = book
        app._source_text = "\n\n".join(b.text for b in book.blocks if b.kind == "text")
        app._start_ebook_translation(book)
        ok = wait_idle(root, app, 240)
        print("shapes done", ok, "pairs", len(app.pairs))
        pump(root, 0.5)
        # 画像の位置へスクロール
        for i, ordinal in enumerate((0, 1, 3)):
            imgs = app.preview_text.dump("1.0", "end", image=True)
            if not imgs:
                break
            idx = imgs[min(ordinal, len(imgs) - 1)][2]
            app.preview_text.see(idx)
            pump(root, 0.2)
            for _ in range(60):
                bb = app.preview_text.bbox(idx)
                if not bb:
                    break
                top = app.doc_text.winfo_rooty() + bb[1] - oy
                if top > 360:
                    app.preview_text.yview_scroll(-2, "units")
                elif top < 300:
                    app.preview_text.yview_scroll(2, "units")
                else:
                    break
                pump(root, 0.04)
            pump(root, 0.2)
            shot(f"ebook_shapes_{i}")
        # 5) Peter Rabbit（English → 日本語）
        app.source_var.set("English")
        app._on_source_change()
        app.target_var.set("日本語")
        app._on_target_change()
        book = load_book(str(BOOK_PETER))
        app.ebook = book
        app._source_text = "\n\n".join(b.text for b in book.blocks if b.kind == "text")
        app._start_ebook_translation(book)
        ok = wait_idle(root, app, 300)
        print("peter done", ok, "pairs", len(app.pairs))
        pump(root, 0.5)
        for i, ordinal in enumerate((0, 2, 8)):
            imgs = app.preview_text.dump("1.0", "end", image=True)
            if not imgs:
                break
            idx = imgs[min(ordinal, len(imgs) - 1)][2]
            app.preview_text.see(idx)
            pump(root, 0.2)
            for _ in range(60):
                bb = app.preview_text.bbox(idx)
                if not bb:
                    break
                top = app.doc_text.winfo_rooty() + bb[1] - oy
                if top > 360:
                    app.preview_text.yview_scroll(-2, "units")
                elif top < 300:
                    app.preview_text.yview_scroll(2, "units")
                else:
                    break
                pump(root, 0.04)
            pump(root, 0.2)
            shot(f"ebook_peter_{i}")

    # 6) オフライン表示（変換はしない）
    try:
        from engines import build_engine, describe_engine
        eng = build_engine("offline")
        app._engine = eng
        app._engine_desc = describe_engine(eng)
        app._update_engine_badge()
        pump(root, 0.3)
        shot("offline")
    except Exception as e:  # noqa: BLE001
        print("offline badge failed", e)

    # 7) 設定ダイアログ / 用語集
    try:
        app._show_settings()
        pump(root, 0.8)
        img = ImageGrab.grab(bbox=(ox, oy, 1920, 1080))
        img.save(OUT / "settings.png")
        win = app._settings_window
        if win is not None:
            win.destroy()
        pump(root, 0.2)
    except Exception as e:  # noqa: BLE001
        print("settings failed", e)

    metadata["elements"] = {k: v for k, v in rects.items()}
    (OUT / "states.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=1), encoding="utf-8")
    root.destroy()

    for name, blob in backup.items():
        (SRC / name).write_bytes(blob)
    print("done ->", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
