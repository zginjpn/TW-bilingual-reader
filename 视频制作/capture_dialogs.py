"""設定・用語集ダイアログだけを撮影する（スライド用）。"""

from __future__ import annotations

import ctypes
import json
import os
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "jp-translator"
OUT = HERE / "states"

os.environ.setdefault("JP_TRANSLATOR_FONT_SIZE", "20")
sys.path.insert(0, str(SRC))

import ui_wakuro  # noqa: E402


def pump(root, seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def grab(win, name):
    pump(win, 0.4)
    win.update_idletasks()
    x, y = win.winfo_rootx(), win.winfo_rooty()
    w, h = win.winfo_width(), win.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
    img.save(OUT / f"{name}.png")
    print(name, x, y, w, h, img.size)


def main():
    root = tk.Tk()
    root.tk.call("tk", "scaling", 96.0 / 72.0)
    app = ui_wakuro.WakuroApp(root)
    root.geometry("1920x1040+0+0")
    root.attributes("-topmost", True)
    pump(root, 0.8)

    app._show_settings()
    pump(root, 0.8)
    grab(app._settings_window, "dialog_settings")
    app._settings_window.destroy()
    pump(root, 0.3)

    app._show_glossary()
    pump(root, 0.8)
    grab(app._glossary_window, "dialog_glossary")
    app._glossary_window.destroy()
    pump(root, 0.3)

    root.destroy()


if __name__ == "__main__":
    main()
