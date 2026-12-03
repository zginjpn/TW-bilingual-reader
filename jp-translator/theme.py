"""UI テーマ（色・フォント・フラットボタン・セグメント）。

既存の Tk/ttk でも「紙とインク」の落ち着いた見た目にするための共通部品。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

# ---------------------------------------------------------------- palette
BG = "#f3efe7"          # 画面の下地（温かい紙）
BG_DARK = "#e9e3d8"
CARD = "#fffdf9"        # A4 の紙
CARD_ALT = "#faf6ee"
INK = "#23201c"         # 本文
INK_SOFT = "#5f5a52"
MUTED = "#8c857a"
LINE = "#e5ded2"
LINE_STRONG = "#d6cdbf"
ACCENT = "#0f6f66"      # 深い青緑
ACCENT_D = "#0b5a53"
ACCENT_L = "#e6f2ef"
GREEN = "#1f7a4d"
GREEN_L = "#eaf5ef"
GOLD = "#b7791f"
RED = "#b42318"
RED_L = "#fdecea"
EN_INK = "#1f4e6b"
SHADOW = "#ded6c8"
SRC_BG = "#e8f2fb"      # 原文の淡い青
SRC_INK = "#1d3f5e"     # 原文の青系インク
TR_BG = "#fdecec"       # 訳文の淡い赤
TR_INK = "#7a2e2e"      # 訳文の赤系インク
SHADOW2 = "#e9e2d6"

FONT_UI = "Yu Gothic UI"
FONT_UI_FALLBACK = ["Meiryo UI", "Segoe UI", "MS Gothic"]


class FlatButton(tk.Button):
    """フラットなボタン。variant: primary / secondary / ghost / danger / success。"""

    _VARIANTS = {
        "primary": (ACCENT, "#ffffff", ACCENT_D, ACCENT_L),
        "secondary": (CARD, INK, "#f0ebe2", ACCENT_L),
        "ghost": (BG, INK_SOFT, "#ece6da", ACCENT_L),
        "ghost_card": (CARD, INK_SOFT, "#f0ebe2", ACCENT_L),
        "danger": (RED_L, RED, "#f8d7d3", RED_L),
        "success": (GREEN_L, GREEN, "#d7ecdf", GREEN_L),
    }

    def __init__(self, master, text="", command=None, variant="ghost", **kw):
        bg, fg, hover, active = self._VARIANTS.get(variant, self._VARIANTS["ghost"])
        super().__init__(
            master, text=text, command=command, bg=bg, fg=fg,
            activebackground=hover, activeforeground=fg,
            relief="flat", bd=0, highlightthickness=0,
            padx=kw.pop("padx", 12), pady=kw.pop("pady", 5),
            cursor="hand2", font=kw.pop("font", (FONT_UI, 9)),
            **kw,
        )
        self._normal_bg = bg
        self._hover_bg = hover
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")

    def _on_enter(self, _event=None):
        if str(self["state"]) != "disabled":
            self.configure(bg=self._hover_bg)

    def _on_leave(self, _event=None):
        if str(self["state"]) != "disabled":
            self.configure(bg=self._normal_bg)

    def set_variant(self, variant: str):
        bg, fg, hover, _active = self._VARIANTS.get(variant, self._VARIANTS["ghost"])
        self._normal_bg, self._hover_bg = bg, hover
        self.configure(bg=bg, fg=fg, activebackground=hover, activeforeground=fg)


class Segmented(tk.Frame):
    """セグメントコントロール。variable には value が入る。options=[(label, value)]。"""

    def __init__(self, master, variable: tk.StringVar, options, command=None,
                 font=None, bg=CARD):
        super().__init__(master, bg=LINE, bd=0, highlightthickness=0)
        self.variable = variable
        self.command = command
        self._font = font or (FONT_UI, 9)
        self._bg = bg
        self._buttons = {}
        inner = tk.Frame(self, bg=bg)
        inner.pack(padx=1, pady=1)
        for label, value in options:
            b = tk.Button(
                inner, text=label, relief="flat", bd=0, highlightthickness=0,
                padx=10, pady=4, font=self._font, cursor="hand2",
                command=lambda v=value: self.set(v, notify=True),
            )
            b.pack(side="left")
            self._buttons[value] = b
        self._refresh()

    def set(self, value, notify=False):
        self.variable.set(value)
        self._refresh()
        if notify and self.command:
            self.command()

    def _refresh(self):
        cur = self.variable.get()
        for value, b in self._buttons.items():
            if value == cur:
                b.configure(bg=ACCENT, fg="white", activebackground=ACCENT_D,
                            activeforeground="white")
            else:
                b.configure(bg=self._bg, fg=INK_SOFT, activebackground=ACCENT_L,
                            activeforeground=ACCENT)


def configure_ttk(root, ui_font: str = FONT_UI):
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("TButton", font=(ui_font, 9), padding=(10, 5),
                    background=CARD, foreground=INK, bordercolor=LINE,
                    lightcolor=CARD, darkcolor=CARD, relief="flat")
    style.map("TButton",
              background=[("active", "#f0ebe2"), ("disabled", "#f2eee6")],
              foreground=[("disabled", MUTED)])
    style.configure("TRadiobutton", background=BG, foreground=INK, font=(ui_font, 9))
    style.configure("TCheckbutton", background=BG, foreground=INK, font=(ui_font, 9))
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 4, 0, 0))
    style.configure("TNotebook.Tab", font=(ui_font, 10), padding=(14, 6),
                    background="#ece6da", foreground=INK_SOFT, borderwidth=0)
    style.map("TNotebook.Tab",
              background=[("selected", CARD)],
              foreground=[("selected", ACCENT)],
              expand=[("selected", (0, 0, 0, 2))])
    style.configure("TProgressbar", troughcolor=BG_DARK, background=ACCENT,
                    thickness=6, borderwidth=0)
    style.configure("Treeview", font=(ui_font, 9), rowheight=26, background=CARD,
                    fieldbackground=CARD, foreground=INK, borderwidth=0)
    style.configure("Treeview.Heading", font=(ui_font, 9), background="#f6f2ea",
                    foreground=INK_SOFT, relief="flat", padding=(6, 4))
    style.map("Treeview", background=[("selected", ACCENT_L)],
              foreground=[("selected", INK)])
    style.configure("TEntry", fieldbackground=CARD, bordercolor=LINE,
                    lightcolor=LINE, darkcolor=LINE, padding=5)
    style.configure("TCombobox", fieldbackground=CARD, background=CARD,
                    bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                    arrowcolor=INK_SOFT, padding=4)
    style.configure("TLabelframe", background=BG, bordercolor=LINE)
    style.configure("TLabelframe.Label", background=BG, foreground=INK_SOFT,
                    font=(ui_font, 9))
    style.configure("TScrollbar", background=BG_DARK, troughcolor=BG,
                    bordercolor=BG, arrowcolor=MUTED, width=10)
    style.configure("TScale", background=ACCENT, troughcolor=BG_DARK)
