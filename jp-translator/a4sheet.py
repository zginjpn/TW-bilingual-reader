"""A4 比率の白い紙 (Tk Frame)。

fit_window=True では、紙をウィンドウいっぱいに広げる（画面表示用）。
PDF / 印刷は従来どおり A4 縦。
"""

from __future__ import annotations

import tkinter as tk

import config
import theme


class A4Sheet(tk.Frame):
    def __init__(self, parent, callback=None, bg=theme.CARD, padding=True,
                 fit_window=False):
        super().__init__(parent, bg=parent.cget("bg"))
        self._callback = callback
        self._fit_window = fit_window
        self.scale = 1.0
        self.shadow2 = tk.Frame(self, bg=theme.SHADOW2)
        self.shadow = tk.Frame(self, bg=theme.SHADOW)
        self.sheet = tk.Frame(self, bg=bg, highlightbackground=theme.LINE_STRONG,
                              highlightthickness=1)
        self._padding = padding
        self.pad_x = 20
        self.pad_y = 28
        self.inner = tk.Frame(self.sheet, bg=bg)
        if padding:
            self.inner.pack(fill="both", expand=True)
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        if self._fit_window:
            # 画面いっぱいの紙。PDF は別途 A4 で出力する。
            margin = 8
            w = max(160, event.width - margin * 2)
            h = max(160, event.height - margin * 2)
            x = (event.width - w) // 2
            y = (event.height - h) // 2
            # 紙の面積に応じて文字を少しだけ大きくする（大きい画面ほど読みやすく）
            area = (w * h) / (config.A4_W * config.A4_H)
            scale = min(1.25, max(0.9, area ** 0.5))
        else:
            avail_w = max(100, event.width - 16)
            avail_h = max(100, event.height - 16)
            scale = min(avail_w / config.A4_W, avail_h / config.A4_H)
            w = int(config.A4_W * scale)
            h = int(config.A4_H * scale)
            x = (event.width - w) // 2
            y = (event.height - h) // 2
        self.shadow2.place(x=x + 6, y=y + 6, width=w, height=h)
        self.shadow.place(x=x + 3, y=y + 3, width=w, height=h)
        self.sheet.place(x=x, y=y, width=w, height=h)
        if self._padding:
            if self._fit_window:
                pad_x = max(18, int(round(event.width * 0.035)))
                pad_y = max(14, int(round(event.height * 0.03)))
            else:
                pad_x = max(4, int(round(18 / 210 * w)))
                pad_y = max(4, int(round(18 / 297 * h)))
            self.pad_x, self.pad_y = pad_x, pad_y
            self.inner.pack_configure(padx=pad_x, pady=pad_y)
        self.scale = scale
        if self._callback:
            self._callback(scale)
