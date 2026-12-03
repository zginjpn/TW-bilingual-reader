"""TW — メイン UI。

左: A4 の原文入力 / 右: A4 の 2文2行プレビュー + 図版ノート。
既存のリアルタイム翻訳 (ui.py) は「リアルタイム翻訳」ボタンから別ウィンドウで開く。
"""

from __future__ import annotations

import io
import os
import queue
import re
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, font as tkfont, messagebox, ttk
from urllib.parse import quote

import config
import imageutil
import project as project_io
import theme
from a4sheet import A4Sheet
from book import Book
from dialogs import (
    BookWindow, GlossaryDialog, GlossaryReportDialog, ImageInsertDialog,
    ImageManagerDialog, ImagePositionDialog, LibraryDialog, SettingsDialog, TermPopup,
)
from docmodel import Document, build_document, detect_language
from ebook import EbookError, load_book
from engines import (
    Cancelled, M2M100Translator, TranslationCache, build_engine, describe_engine,
    translate_document,
)
from export_pdf import build_pdf, default_pdf_name, open_pdf, print_pdf
from export_word import build_word, default_word_name, open_word
from glossary import Glossary
from kana import to_hiragana
from library import Library
from notes import NoteModel
from notes_ui import NotesTab
from PIL import Image, ImageGrab, ImageTk

from tts import SpeechEngine
from ui import TranslatorApp

BG = theme.BG
CARD = theme.CARD
PANEL = theme.CARD_ALT
INK = theme.INK
INK_SOFT = theme.INK_SOFT
TEXT = theme.INK
MUTED = theme.MUTED
ACCENT = theme.ACCENT
ACCENT_L = theme.ACCENT_L
GREEN = theme.GREEN
GREEN_L = theme.GREEN_L
RED_L = theme.RED_L
RED = theme.RED
EN_INK = theme.EN_INK
LINE = theme.LINE
GOLD = theme.GOLD
# 選択中 = 緑 / コピー直後 = 濃い緑（どちらも白文字）
SEL_GREEN = "#2e7d32"
COPY_GREEN = "#1b5e20"
SAMPLE_TEXT = (
    "円を直径で2つに分けると、それぞれの形は半円になります。\n"
    "アメリカのラストベルトは製造業の衰退を象徴しています。\n"
    "大谷翔平はワールドシリーズで歴史的な活躍を見せました。\n\n"
    "日本の初等教育では、すべての検定教科書を日英2行表記にすると、"
    "英語が自然に目に入ります。"
)
PLACEHOLDER = (
    "ここに日本語または英語の原文を貼り付けてください。\n\n"
    "・句点（。！？）またはピリオドで1文ずつに分かれます。\n"
    "・「サンプル」ボタンで例文を入力できます。\n"
    "・「変換」を押すと、右側に「原文 → 訳文」の2行で並びます。"
)


def pick_font(preferred: str, fallbacks) -> str:
    try:
        families = set(tkfont.families())
    except tk.TclError:
        return preferred
    for name in [preferred] + list(fallbacks):
        if name in families:
            return name
    return preferred


def read_text_file(path: str) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp932", "utf-16"):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    with open(path, "rb") as f:
        return f.read().decode("utf-8", errors="replace")


def read_source_file(path: str) -> str:
    """原文として読む。PDF / Word は本文だけを取り出す。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".doc":
        raise ValueError(
            "旧形式の Word（.doc）は未対応です。\n"
            "Word で「名前を付けて保存」→ .docx を選んでください。"
        )
    if ext in (".pdf", ".docx"):
        book = load_book(path)
        text = "\n\n".join(b.text for b in book.blocks if b.kind == "text")
        if not text.strip():
            raise ValueError(
                "このファイルから文字を取り出せませんでした。\n"
                "スキャンした PDF（画像だけ）は OCR が必要です。"
            )
        return text
    return read_text_file(path)


class WakuroApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{config.APP_NAME} — Bilingual Reader & Word Processor")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w = min(1500, max(1100, sw - 80))
        h = min(1000, max(640, sh - 80))
        self.root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2)}")
        self.root.minsize(1100, 640)
        self.root.configure(bg=BG)

        self.ui_font = pick_font(theme.FONT_UI, theme.FONT_UI_FALLBACK)
        self.jp_font = pick_font(config.ui_jp_font(), ["Yu Gothic", "MS Gothic", "Meiryo", "Noto Sans JP"])
        self.en_font = pick_font(config.ui_en_font(), ["Georgia", "Segoe UI", "Times New Roman", "Arial"])
        self.zh_font = pick_font("Microsoft YaHei UI", ["Microsoft YaHei", "微软雅黑", "Yu Gothic", "Meiryo", "MS Gothic", "SimSun"])
        self.ko_font = pick_font("Malgun Gothic", ["Yu Gothic", "Meiryo", "MS Gothic"])
        self.vi_font = pick_font("Segoe UI", ["Arial", "Tahoma", self.en_font])
        self.base_size = config.ui_font_size()
        self._lang_label = {k: config.lang_label(k) for k in config.WAKURO_LANG_ORDER}
        self._label_lang = {v: k for k, v in self._lang_label.items()}

        self.glossary = Glossary.load(config.GLOSSARY_PATH)
        self.book = Book.load(config.BOOK_PATH)
        self.library = Library(config.LIBRARY_PATH)
        self.ebook = None
        self._render_units = None
        self._ebook_photos = []
        self._inserted_images = []
        self._image_tags = {}
        self._image_seq = 0
        self._pair_lines = {}
        self._selected_image = None
        self._image_drag = None
        self._insert_after = None
        self._caret_window = None
        self._preview_cursor_index = "1.0"
        self._image_insert_dialog = None
        self._image_manager_dialog = None
        self._drop_targets = []
        self.cache = TranslationCache(os.path.join(config.CACHE_DIR, "translations.json"), config.use_cache())
        self.notes = NoteModel()

        self.pairs = []
        self.doc = None
        self.mode = "both"
        self.edit_mode = False
        self._dirty = False
        self._view = "input"          # input = 原文入力 / bilingual = 2文2行
        self._source_text = ""
        self._copy_hl_job = None
        self._tts_busy = False
        self._tts_seq = 0
        self._speaking_text = ""
        self._tts = SpeechEngine()
        self._notes_win = None
        self.notes_tab = None
        self._busy = False
        self._cancel = None
        self._last_report = []
        self._pdf_path = ""
        self._project_path = ""
        self._link_map = {}
        self._term_map = {}
        self._keyword_lookup = {}
        self._link_pattern = None
        self._link_seq = 0
        self._queue = queue.Queue()
        self._placeholder_active = False
        self._book_window = None
        self._library_window = None
        self._glossary_window = None
        self._settings_window = None
        self._realtime = None
        self._realtime_win = None

        self._engine = build_engine()
        self._engine_desc = describe_engine(self._engine)
        self._init_style()
        self._build_ui()
        self._insert_placeholder()
        self._update_view_buttons()
        self._update_engine_badge()
        self._update_direction_hint()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Destroy>", self._on_root_destroy, add="+")
        self.root.bind("<Control-s>", self._save_shortcut)
        self.root.bind("<Control-o>", self._open_shortcut)
        self.root.bind("<Control-v>", self._paste_shortcut)
        self._recommend_job = None
        self._setup_file_drop()
        self._poll_job = self.root.after(60, self._poll_queue)

    # ---------------------------------------------------------------- style / layout
    def _init_style(self):
        theme.configure_ttk(self.root, self.ui_font)

    def _build_ui(self):
        self.left_scale = 1.0
        self.preview_scale = 1.0
        self._build_header()

        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True, padx=18, pady=8)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        self._build_toolbar(main)
        self._build_page(main)
        self._build_status()
        self._page_job = self.root.after(60, self._refresh_page_heads)

    def _build_header(self):
        header = tk.Frame(self.root, bg=CARD, height=88)
        header.pack(fill="x")
        header.pack_propagate(False)

        top = tk.Frame(header, bg=CARD, height=48)
        top.pack(fill="x")
        top.pack_propagate(False)
        left = tk.Frame(top, bg=CARD)
        left.pack(side="left", padx=18, pady=8)

        mark = tk.Canvas(left, width=38, height=38, bg=CARD, highlightthickness=0)
        mark.create_oval(2, 2, 36, 36, fill=ACCENT, outline="")
        mark.create_text(19, 19, text="TW", fill="white", font=(self.ui_font, 10, "bold"))
        mark.pack(side="left")
        brand = tk.Frame(left, bg=CARD)
        brand.pack(side="left", padx=(10, 0))
        tk.Label(brand, text=config.APP_NAME, bg=CARD, fg=INK,
                 font=(self.ui_font, 18, "bold")).pack(anchor="w")
        tk.Label(brand, text="原文のすぐ下に訳文 / 原文・訳文クリックで読み上げ  —  Digital International Word Processor",
                 bg=CARD, fg=MUTED, font=(self.ui_font, 8)).pack(anchor="w")

        self.engine_badge = tk.Label(top, text="", bg=ACCENT_L, fg=ACCENT,
                                     font=(self.ui_font, 8), padx=12, pady=5)
        self.engine_badge.pack(side="right", padx=18)

        bottom = tk.Frame(header, bg=CARD, height=39)
        bottom.pack(fill="x")
        bottom.pack_propagate(False)
        tk.Label(bottom, text="原文", bg=CARD, fg=MUTED,
                 font=(self.ui_font, 8)).pack(side="left", padx=(18, 3), pady=6)
        self.source_var = tk.StringVar(value="自動判定")
        self.source_combo = ttk.Combobox(
            bottom, textvariable=self.source_var, state="readonly", width=12,
            values=["自動判定"] + [self._lang_label[k] for k in config.WAKURO_LANG_ORDER],
            font=(self.ui_font, 9),
        )
        self.source_combo.pack(side="left", pady=5)
        self.source_combo.bind("<<ComboboxSelected>>", self._on_source_change)
        self.swap_btn = theme.FlatButton(
            bottom, text="⇄", command=self._swap_languages, variant="ghost_card",
            font=(self.ui_font, 11, "bold"), padx=9, pady=3,
        )
        self.swap_btn.pack(side="left", padx=5)
        tk.Label(bottom, text="訳文", bg=CARD, fg=MUTED,
                 font=(self.ui_font, 8)).pack(side="left", padx=(0, 3), pady=6)
        self.target_var = tk.StringVar(value=self._lang_label["en"])
        self.target_combo = ttk.Combobox(
            bottom, textvariable=self.target_var, state="readonly", width=13,
            values=[self._lang_label[k] for k in config.target_languages("ja")],
            font=(self.ui_font, 9),
        )
        self.target_combo.pack(side="left", pady=5)
        self.target_combo.bind("<<ComboboxSelected>>", self._on_target_change)
        self.char_label = tk.Label(bottom, text="", bg=CARD, fg=MUTED,
                                   font=(self.ui_font, 8), anchor="w")
        self.char_label.pack(side="left", padx=10)

        actions = tk.Frame(bottom, bg=CARD)
        actions.pack(side="right", padx=14, pady=4)
        tk.Frame(actions, bg=LINE, width=1, height=22).pack(side="left", padx=(0, 8), pady=3)
        for text, cmd in [
            ("履歴", self._show_library),
            ("設定", self._show_settings),
            ("用語集", self._show_glossary),
            ("本", self._show_book),
            ("図版ノート", self._show_notes),
            ("リアルタイム", self._show_realtime),
        ]:
            theme.FlatButton(actions, text=text, command=cmd,
                             variant="ghost_card", padx=10, pady=5).pack(side="left", padx=2)

        tk.Frame(header, bg=LINE, height=1).pack(side="bottom", fill="x")

    def _on_source_change(self, _event=None):
        self._refresh_target_options()
        self._update_direction_hint()
        if self.pairs:
            self._status("原文の言語を変更しました。もう一度「変換」を押してください。", GOLD)

    def _on_target_change(self, _event=None):
        self._update_direction_hint()
        if self.pairs:
            self._status("訳文の言語を変更しました。もう一度「変換」を押してください。", GOLD)

    def _make_page_head(self, parent, left_text, right_text="A4"):
        frame = tk.Frame(parent, bg=CARD)
        left = tk.Label(frame, text=left_text, bg=CARD, fg=MUTED,
                        font=(self.ui_font, 7, "bold"))
        left.pack(side="left")
        right = tk.Label(frame, text=right_text, bg=CARD, fg=MUTED,
                         font=(self.ui_font, 7))
        right.pack(side="right")
        tk.Frame(frame, bg=LINE, height=1).pack(side="bottom", fill="x", pady=(2, 0))
        frame.left_label = left
        frame.right_label = right
        return frame

    def _set_page_head(self, text):
        if hasattr(self, "page_head"):
            try:
                self.page_head.left_label.configure(text=text)
            except tk.TclError:
                pass

    def _place_page_head(self, sheet, frame):
        px, py = sheet.pad_x, sheet.pad_y
        # relwidth=1 + 負の width で、親のリサイズに自動追従させる
        frame.place(relx=0, rely=0, x=px, y=max(3, int(py * 0.18)),
                    relwidth=1, width=-2 * px)

    def _toolbar_sep(self, parent, **kw):
        """ツールバーの区切り線。"""
        tk.Frame(parent, bg=LINE, width=1, height=24).pack(
            side="left", padx=kw.get("padx", 10), pady=7)

    def _build_toolbar(self, parent):
        bar = tk.Frame(parent, bg=BG)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        left = tk.Frame(bar, bg=BG)
        left.pack(side="left")
        right = tk.Frame(bar, bg=BG)
        right.pack(side="right")

        # 1) 変換（主操作）
        self.convert_btn = theme.FlatButton(
            left, text="▶  変換して2文2行に", command=self.convert,
            variant="primary", font=(self.ui_font, 12, "bold"), padx=20, pady=8,
        )
        self.convert_btn.pack(side="left", padx=(0, 8))
        self.restore_btn = theme.FlatButton(
            left, text="原文に戻る", command=self._restore_input,
            variant="secondary", font=(self.ui_font, 9), padx=12, pady=7,
        )
        self.restore_btn.pack(side="left")
        self.hiragana_btn = theme.FlatButton(
            left, text="あ ひらがな", command=self._convert_source_to_hiragana,
            variant="secondary", font=(self.ui_font, 9), padx=12, pady=7,
        )
        self.hiragana_btn.pack(side="left", padx=(6, 0))

        # 2) ファイル操作
        self._toolbar_sep(bar)
        files = tk.Frame(bar, bg=BG)
        files.pack(side="left")
        for text, cmd in [("開く", self._open_text), ("保存", self.save_translation),
                          ("電子書籍", self._open_ebook), ("画像 ▾", self._show_image_menu),
                          ("サンプル", self._insert_sample), ("クリア", self._clear_input)]:
            btn = theme.FlatButton(files, text=text, command=cmd, variant="ghost",
                                   padx=10, pady=7, font=(self.ui_font, 9))
            btn.pack(side="left", padx=2)
            if text.startswith("画像"):
                self.image_btn = btn

        # 3) 表示モード
        self.mode_var = tk.StringVar(value="both")
        self.mode_seg = theme.Segmented(
            right, self.mode_var,
            [("両方", "both"), ("原文", "src"), ("訳文", "tgt")],
            command=self._on_mode_change, font=(self.ui_font, 9), bg=BG,
        )
        self.mode_seg.pack(side="left", padx=(0, 8))

        self.edit_var = tk.BooleanVar(value=False)
        self.edit_check = tk.Checkbutton(
            right, text="編集", variable=self.edit_var, command=self._toggle_edit,
            indicatoron=False, bg=BG, fg=INK_SOFT, activebackground=theme.ACCENT_L,
            activeforeground=INK, selectcolor=theme.ACCENT_L, relief="flat", bd=0,
            highlightthickness=0, font=(self.ui_font, 9), padx=10, pady=6, cursor="hand2",
        )
        self.edit_check.pack(side="left")

        # 4) 出力
        self._toolbar_sep(right)
        for text, cmd in [("★", self._toggle_favorite), ("印刷", self._print),
                          ("PDF", self.export_pdf), ("Word", self.export_word)]:
            theme.FlatButton(right, text=text, command=cmd, variant="ghost",
                             padx=10, pady=7, font=(self.ui_font, 9)).pack(side="left", padx=2)
        self.copy_btn = theme.FlatButton(
            right, text="コピー", command=self._copy_display, variant="ghost",
            padx=10, pady=7, font=(self.ui_font, 9),
        )
        self.copy_btn.pack(side="left", padx=2)
        self.copy_menu_btn = theme.FlatButton(
            right, text="▾", command=self._show_copy_menu, variant="ghost",
            padx=7, pady=7, font=(self.ui_font, 9),
        )
        self.copy_menu_btn.pack(side="left", padx=(0, 2))

    def _build_page(self, parent):
        holder = tk.Frame(parent, bg=BG)
        holder.grid(row=1, column=0, sticky="nsew")
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)

        self.sheet = A4Sheet(holder, callback=self._on_page_scale, bg=CARD,
                             fit_window=True)
        self.sheet.pack(fill="both", expand=True)
        # 旧UI・スモークテストとの互換エイリアス
        self.left_sheet = self.sheet
        self.preview_sheet = self.sheet
        self.page_head = self._make_page_head(self.sheet.sheet, "O R I G I N A L", "SCREEN")
        self.left_page_head = self.page_head
        self.preview_page_head = self.page_head

        tf = tk.Frame(self.sheet.inner, bg=CARD)
        tf.pack(fill="both", expand=True)
        self.doc_text = tk.Text(
            tf, wrap="word", undo=True, relief="flat", bd=0, bg=CARD, fg=INK,
            insertbackground=ACCENT, selectbackground=SEL_GREEN,
            selectforeground="#ffffff", inactiveselectbackground=SEL_GREEN,
            padx=0, pady=0, spacing1=4, spacing3=4,
            font=(self.jp_font, self.base_size),
        )
        self.doc_text.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.doc_text.yview)
        sb.pack(side="right", fill="y")
        self.doc_text.configure(yscrollcommand=sb.set)
        # 旧UI・テストとの互換エイリアス（同じ1枚のページ）
        self.input_text = self.doc_text
        self.preview_text = self.doc_text
        self.doc_text.bind("<KeyRelease>", self._on_doc_changed)
        self.doc_text.bind("<FocusIn>", self._on_input_focus_in)
        self.doc_text.bind("<FocusOut>", self._on_input_focus_out)
        self.doc_text.bind("<Control-Return>", lambda e: (self.convert(), "break")[1])
        self.doc_text.bind("<Button-1>", self._on_preview_click)
        self.doc_text.bind("<Motion>", self._on_doc_motion)
        self.doc_text.bind("<KeyRelease>", self._on_preview_edit, add="+")
        self.doc_text.bind("<BackSpace>", self._guard_backspace)
        self.doc_text.bind("<Delete>", self._guard_delete)
        self.doc_text.bind("<<Paste>>", self._on_preview_paste)
        self.doc_text.bind("<<Copy>>", self._on_copy_event, add="+")
        self.doc_text.bind("<Control-a>", self._guard_select_all)
        self.doc_text.bind("<B1-Motion>", self._on_drag_motion)
        self.doc_text.bind("<ButtonRelease-1>", self._on_drag_release)
        for seq in ("<Double-Button-1>", "<Triple-Button-1>", "<Shift-Button-1>"):
            self.doc_text.bind(seq, self._guard_drag_select)
        self._build_context_menu()
        self._init_tags()

    def _build_context_menu(self):
        self._context_menu = tk.Menu(self.root, tearoff=0)
        self._context_menu.add_command(label="ここに画像を挿入...",
                                       command=self._menu_insert_image)
        self._context_menu.add_command(label="ここに画像を貼り付け",
                                       command=self._menu_paste_image)
        self._context_menu.add_command(label="画像を管理...", command=self._manage_images)
        self._context_menu.add_separator()
        self._context_menu.add_command(label="選択範囲をコピー", command=self._menu_copy)
        self._context_menu.add_command(label="この文の原文をコピー",
                                       command=lambda: self._copy_sentence("s"))
        self._context_menu.add_command(label="この文の訳文をコピー",
                                       command=lambda: self._copy_sentence("t"))
        self._context_menu.add_command(label="原文＋訳文をコピー",
                                       command=lambda: self._copy_sentence("both"))
        self._context_menu.add_separator()
        self._context_menu.add_command(label="切り取り", command=self._menu_cut)
        self._context_menu.add_command(label="貼り付け", command=self._menu_paste)
        self._context_menu.add_command(label="すべて選択", command=self._menu_select_all)
        self._context_menu.add_separator()
        self._context_menu.add_command(label="ページ全体をコピー", command=self._copy_display)
        self._menu_index = "insert"
        self.doc_text.bind("<Button-3>", self._show_context_menu)

    def _text_editable(self):
        """原文入力中、または訳文の編集モードなら文字を編集できる。"""
        return self._view == "input" or self.edit_mode

    def _has_selection(self):
        try:
            return bool(self.preview_text.tag_ranges("sel"))
        except tk.TclError:
            return False

    def _copy_blocked_hint(self):
        self._status("コピーは「編集」にチェックすると使えます", GOLD)

    def _guard_select_all(self, _event=None):
        return None if self._text_editable() else "break"

    def _guard_drag_select(self, _event=None):
        """読み取り専用では、ドラッグ・ダブル/トリプルクリックの選択を止める。"""
        if self._text_editable():
            return None
        try:
            self.preview_text.tag_remove("sel", "1.0", "end")
        except tk.TclError:
            pass
        return "break"

    def _on_drag_motion(self, event):
        drag = self._image_drag
        if drag is None:
            return self._guard_drag_select(event)
        x = getattr(event, "x", 0)
        y = getattr(event, "y", 0)
        sx, sy = drag.get("start", (x, y))
        if abs(x - sx) + abs(y - sy) > 4:
            drag["moved"] = True
        if drag.get("moved"):
            after = self._after_at_text_point(x, y)
            drag["target"] = after
            self._show_drop_marker(after)
            self._status(f"移動先：{self._position_label(after)}（離すと移動）", ACCENT)
        return "break"

    def _on_drag_release(self, event):
        drag = self._image_drag
        if drag is None:
            return self._guard_drag_select(event)
        self._image_drag = None
        self._clear_drop_marker()
        unit = drag.get("unit")
        if not drag.get("moved"):
            return "break"
        if unit is None or unit.get("source") != "inserted":
            self._status("電子書籍の図版は移動できません", GOLD)
            return "break"
        ref = unit.get("ref")
        if not isinstance(ref, dict):
            return "break"
        after = drag.get("target")
        if after is None:
            after = self._after_at_text_point(getattr(event, "x", 0), getattr(event, "y", 0))
        after = self._clamp_after(after)
        ref["after"] = after
        self._insert_after = after
        self._images_changed()
        self._status(f"画像を移動しました：{self._position_label(after)}", GREEN)
        return "break"

    def _show_context_menu(self, event):
        editable = self._text_editable()
        has_sel = self._has_selection()
        try:
            self._menu_index = self.preview_text.index(f"@{event.x},{event.y}")
            self._menu_y = event.y
        except tk.TclError:
            self._menu_index = "insert"
            self._menu_y = None

        unit = self._image_unit_at(self._menu_index)
        if unit is not None:
            self._show_image_context_menu(event, unit)
            return
        if not editable:
            self._show_readonly_menu(event)
            return

        i, _role = self._pair_at(self._menu_index)
        has_line = i is not None
        try:
            self._context_menu.entryconfigure(
                "選択範囲をコピー",
                state="normal" if (has_sel and editable) else "disabled")
            self._context_menu.entryconfigure(
                "この文の原文をコピー", state="normal" if has_line else "disabled")
            self._context_menu.entryconfigure(
                "この文の訳文をコピー", state="normal" if has_line else "disabled")
            self._context_menu.entryconfigure(
                "原文＋訳文をコピー", state="normal" if has_line else "disabled")
            self._context_menu.entryconfigure(
                "切り取り", state="normal" if editable and has_sel else "disabled")
            self._context_menu.entryconfigure(
                "貼り付け", state="normal" if editable else "disabled")
            self._context_menu.entryconfigure(
                "すべて選択", state="normal" if editable else "disabled")
        except tk.TclError:
            pass
        try:
            self._context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._context_menu.grab_release()

    def _show_readonly_menu(self, event):
        """読み取り専用でも使える画像メニュー（Word の右クリックに近い）。"""
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="ここに画像を挿入...", command=self._menu_insert_image)
        menu.add_command(label="ここに画像を貼り付け", command=self._menu_paste_image)
        menu.add_separator()
        menu.add_command(label="この位置を画像の挿入位置にする",
                         command=self._menu_set_insert)
        menu.add_command(label="画像を管理...", command=self._manage_images)
        menu.add_command(label="挿入画像をすべて削除", command=self._delete_all_images,
                         state="normal" if self._inserted_images else "disabled")
        menu.add_separator()
        menu.add_command(label="文字のコピーは「編集」にチェックすると使えます",
                         state="disabled")
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _show_image_context_menu(self, event, unit):
        menu = tk.Menu(self.root, tearoff=0)
        name = (unit.get("name") or "画像").strip()
        if unit.get("source") == "inserted":
            menu.add_command(label=f"この画像を削除：{name}",
                             command=lambda: self._delete_inserted_image(unit))
            menu.add_command(label="この画像の位置を変更...",
                             command=lambda: self._move_inserted_image(unit))
            menu.add_command(label="この画像の位置を挿入位置にする",
                             command=lambda: self._set_insert_after_from_image(unit))
        else:
            menu.add_command(label="電子書籍の図版（元ファイルから来ているため削除できません）",
                             state="disabled")
            menu.add_command(label="この画像の位置を挿入位置にする",
                             command=lambda: self._set_insert_after_from_image(unit))
        menu.add_separator()
        menu.add_command(label="画像を管理...", command=self._manage_images)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _show_copy_menu(self):
        """ツールバー「コピー ▾」— 選択・文・ページ全体を選んでコピー。"""
        if not self._text_editable():
            self._copy_blocked_hint()
            return
        index = getattr(self, "_menu_index", "insert")
        i, _role = self._pair_at(index)
        menu = tk.Menu(self.root, tearoff=0)
        has_sel = self._has_selection() and self._text_editable()
        menu.add_command(label="選択範囲をコピー", command=self._menu_copy,
                         state="normal" if has_sel else "disabled")
        menu.add_command(label="この文の原文をコピー",
                         command=lambda: self._copy_sentence("s", index),
                         state="normal" if i is not None else "disabled")
        menu.add_command(label="この文の訳文をコピー",
                         command=lambda: self._copy_sentence("t", index),
                         state="normal" if i is not None else "disabled")
        menu.add_command(label="原文＋訳文をコピー",
                         command=lambda: self._copy_sentence("both", index),
                         state="normal" if i is not None else "disabled")
        menu.add_separator()
        menu.add_command(label="ページ全体をコピー", command=self._copy_display)
        try:
            x = self.copy_menu_btn.winfo_rootx()
            y = self.copy_menu_btn.winfo_rooty() + self.copy_menu_btn.winfo_height()
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _pair_at(self, index):
        """指定位置の行が、どの文（pair）の原文/訳文かを返す。"""
        try:
            tags = self.preview_text.tag_names(index)
        except tk.TclError:
            return None, None
        for tag in tags:
            m = re.fullmatch(r"p(\d+)([st])", tag)
            if not m:
                continue
            i = int(m.group(1))
            if 0 <= i < len(self.pairs):
                return i, m.group(2)
        return None, None

    def _copy_sentence(self, role, index=None):
        """指定行（既定は右クリック位置）の原文 / 訳文 / 両方をコピーする。"""
        if not self._text_editable():
            self._copy_blocked_hint()
            return
        i, _tag_role = self._pair_at(index or getattr(self, "_menu_index", "insert"))
        if i is None:
            self._status("文の上で右クリックしてください", GOLD)
            return
        pair = self.pairs[i]
        if role == "both":
            text = (pair.get("source", "") + chr(10) + pair.get("target", "")).strip()
            label = "原文＋訳文"
        elif role == "s":
            text = (pair.get("source", "") or "").strip()
            label = "原文"
        else:
            text = (pair.get("target", "") or "").strip()
            label = "訳文"
        if not text:
            self._status(f"この文の{label}は空です", GOLD)
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        src_range = self._line_range(i, "s")
        tgt_range = self._line_range(i, "t")
        hl = None
        if role == "both" and src_range and tgt_range:
            hl = (src_range[0], tgt_range[1])
        elif role == "s" and src_range:
            hl = src_range
        elif role == "t" and tgt_range:
            hl = tgt_range
        if hl:
            self._flash_copy_highlight(hl[0], hl[1])
        self._status(f"この文の{label}をコピーしました（{len(text)}文字）", GREEN)

    def _menu_cut(self):
        if not self._text_editable() or not self._has_selection():
            return
        try:
            selected = self.preview_text.get("sel.first", "sel.last")
        except tk.TclError:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(selected)
        self.preview_text.delete("sel.first", "sel.last")
        if self.edit_mode:
            self._dirty = True
        self._status("切り取りました", GREEN)

    def _menu_copy(self):
        self._copy_display()

    def _menu_paste(self):
        if not self._text_editable():
            return
        if self._view == "bilingual":
            self._on_preview_paste()
        else:
            try:
                data = self.root.clipboard_get()
            except tk.TclError:
                return
            self.preview_text.insert("insert", data)
        if self.edit_mode:
            self._dirty = True

    def _menu_select_all(self):
        if not self._text_editable():
            return
        self.preview_text.tag_add("sel", "1.0", "end-1c")
        self.preview_text.mark_set("insert", "1.0")
        self._status("すべて選択しました（Ctrl+C でコピー）", GOLD)

    def _init_tags(self):
        size = self.base_size
        text = self.preview_text
        text.tag_configure("ja", font=(self.jp_font, size), foreground=INK,
                           lmargin1=0, lmargin2=0)
        text.tag_configure("en", font=(self.en_font, size), foreground=EN_INK,
                           lmargin1=0, lmargin2=0)
        text.tag_configure("zh", font=(self.zh_font, size), foreground=INK,
                           lmargin1=0, lmargin2=0)
        text.tag_configure("ko", font=(self.ko_font, size), foreground=INK,
                           lmargin1=0, lmargin2=0)
        text.tag_configure("fr", font=(self.en_font, size), foreground=EN_INK,
                           lmargin1=0, lmargin2=0)
        text.tag_configure("es", font=(self.en_font, size), foreground=EN_INK,
                           lmargin1=0, lmargin2=0)
        text.tag_configure("pt", font=(self.en_font, size), foreground=EN_INK,
                           lmargin1=0, lmargin2=0)
        text.tag_configure("vi", font=(self.vi_font, size), foreground=EN_INK,
                           lmargin1=0, lmargin2=0)
        # 原文=淡い青 / 訳文=淡い赤。行の帯で区別する。
        text.tag_configure("src", background=theme.SRC_BG, foreground=theme.SRC_INK,
                           lmargin1=10, lmargin2=10, rmargin=10)
        text.tag_configure("tr", background=theme.TR_BG, foreground=theme.TR_INK,
                           lmargin1=22, lmargin2=22, rmargin=10)
        text.tag_configure("link", foreground=ACCENT, underline=True)
        text.tag_configure("term", background="#fff1c9")
        text.tag_configure("empty", foreground=RED)
        text.tag_configure("copy_hl", background=COPY_GREEN, foreground="#ffffff")
        text.tag_configure("insert_spot", background=theme.ACCENT_L)
        text.tag_configure("drop_marker", background=theme.ACCENT_L)
        text.tag_configure("imgsel", background=theme.ACCENT_L)
        text.tag_configure("ebook_img", justify="center", spacing1=10, spacing3=10)
        text.tag_configure("ebook_caption", foreground=MUTED, justify="center",
                           font=(self.ui_font, max(9, self.base_size - 4)))
        text.tag_configure(
            "hint", foreground=MUTED,
            font=(self.ui_font, max(9, self.base_size - 4)),
        )
        # 行の背景タグ（src / tr）より選択色（緑）を優先させる
        try:
            text.tag_raise("sel")
        except tk.TclError:
            pass

    def _build_status(self):
        bottom = tk.Frame(self.root, bg=CARD)
        bottom.pack(side="bottom", fill="x")
        tk.Frame(self.root, bg=LINE, height=1).pack(side="bottom", fill="x")
        inner = tk.Frame(bottom, bg=CARD)
        inner.pack(fill="x", padx=16, pady=6)
        self.progress = ttk.Progressbar(inner, length=200, mode="determinate")
        self.progress.pack(side="left", padx=(0, 12))
        self.status_label = tk.Label(inner, text="準備完了", bg=CARD, fg=MUTED,
                                     font=(self.ui_font, 9), anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.report_btn = theme.FlatButton(inner, text="用語チェック", command=self._show_report,
                                           variant="danger", font=(self.ui_font, 8),
                                           padx=8, pady=3)
        self.speech_label = tk.Label(inner, text="原文 / 訳文をクリックで読み上げ", bg=CARD, fg=MUTED,
                                     font=(self.ui_font, 8))
        self.speech_label.pack(side="right", padx=(0, 8))
        self.tts_stop_btn = theme.FlatButton(inner, text="■ 停止", command=self._stop_speech,
                                             variant="ghost", font=(self.ui_font, 8),
                                             padx=7, pady=3)
        self.page_label = tk.Label(inner, text="表示 — / PDF は A4", bg=CARD, fg=MUTED,
                                   font=(self.ui_font, 8))
        self.page_label.pack(side="right")
        self.recommend_label = tk.Label(inner, text="", bg=CARD, fg=MUTED,
                                        font=(self.ui_font, 8))
        self.recommend_label.pack(side="right", padx=(0, 10))
        self._update_recommendation()

    def _update_recommendation(self):
        size = max(9, int(round(self.base_size * getattr(self, "_font_scale", 1.0))))
        w = h = 0
        sheet = getattr(self, "preview_sheet", None)
        if sheet is not None:
            try:
                w, h = sheet.inner.winfo_width(), sheet.inner.winfo_height()
            except tk.TclError:
                w = h = 0
        if w < 120 or h < 120:
            # レイアウト前は A4 の本文領域で代用
            w = config.A4_W - 2 * (18 / 210 * config.A4_W)
            h = config.A4_H - 2 * (18 / 297 * config.A4_H)
        try:
            f = tkfont.Font(font=self.doc_text.cget("font"))
            char_w = max(6, f.measure("あ"))
            line_h = max(10, f.metrics("linespace") + 2 * max(2, int(4 * self.left_scale)))
        except tk.TclError:
            char_w = size * 1.333
            line_h = size * 1.65 * 1.333
        chars = max(10, int(w / char_w))
        lines = max(8, int(h / line_h))
        self.recommend_label.configure(
            text=f"推奨: {self.jp_font} {size}pt / 約{chars}字 × {lines}行"
        )

    def _status(self, text, color=MUTED):
        self.status_label.configure(text=text, fg=color)

    # ---------------------------------------------------------------- scale / page
    def _refresh_page_heads(self):
        if hasattr(self, "sheet"):
            self._place_page_head(self.sheet, self.page_head)
        self._update_page_label()
        self._update_recommendation()

    def _on_page_scale(self, scale):
        # 画面いっぱい表示では、紙の面積に応じた控えめな文字倍率が渡ってくる
        self._font_scale = scale
        size = max(9, int(round(self.base_size * scale)))
        self.doc_text.tag_configure("ja", font=(self.jp_font, size))
        self.doc_text.tag_configure("en", font=(self.en_font, size))
        self.doc_text.tag_configure("zh", font=(self.zh_font, size))
        self.doc_text.tag_configure("ko", font=(self.ko_font, size))
        self.doc_text.tag_configure("fr", font=(self.en_font, size))
        self.doc_text.tag_configure("es", font=(self.en_font, size))
        self.doc_text.tag_configure("pt", font=(self.en_font, size))
        self.doc_text.tag_configure("vi", font=(self.vi_font, size))
        self.doc_text.configure(font=(self.jp_font, size),
                                spacing1=max(1, int(4 * scale)),
                                spacing3=max(1, int(4 * scale)))
        self.left_scale = self.preview_scale = scale
        if hasattr(self, "page_head"):
            self._place_page_head(self.sheet, self.page_head)
        if hasattr(self, "recommend_label"):
            try:
                if getattr(self, "_recommend_job", None):
                    self.root.after_cancel(self._recommend_job)
            except tk.TclError:
                pass
            # inner の実サイズが確定してから、行数と推奨値をまとめて更新する
            self._recommend_job = self.root.after(120, self._after_resize)

    def _after_resize(self):
        self._recommend_job = None
        self._update_page_label()
        self._update_recommendation()

    def _on_left_scale(self, scale):
        self._on_page_scale(scale)

    def _on_preview_scale(self, scale):
        self._on_page_scale(scale)

    def _update_page_label(self):
        if not hasattr(self, "page_label"):
            return
        try:
            lines = int(self.preview_text.index("end-1c").split(".")[0])
            f = tkfont.Font(font=self.preview_text.cget("font"))
            linespace = max(1, f.metrics("linespace") + 6)
            height = max(1, self.preview_sheet.inner.winfo_height())
            per_page = max(1, (height - 10) // linespace)
            pages = max(1, (lines + per_page - 1) // per_page)
            self.page_label.configure(text=f"表示 {pages} 画面 / PDF は A4")
        except tk.TclError:
            self.page_label.configure(text="A4")

    # ---------------------------------------------------------------- input
    def _insert_placeholder(self):
        if self._view != "input" or self._get_raw_input().strip():
            return
        self.doc_text.configure(state="normal", fg="#a39a8c")
        self.doc_text.delete("1.0", "end")
        self.doc_text.insert("1.0", PLACEHOLDER)
        self._placeholder_active = True

    def _clear_placeholder(self):
        if self._placeholder_active:
            self.doc_text.delete("1.0", "end")
            self.doc_text.configure(fg=TEXT)
            self._placeholder_active = False

    def _on_input_focus_in(self, _event=None):
        if self._view == "input":
            self._clear_placeholder()

    def _on_input_focus_out(self, _event=None):
        if self._view == "input" and not self._get_raw_input().strip():
            self._insert_placeholder()

    def _get_raw_input(self):
        return self.doc_text.get("1.0", "end")

    def _get_input(self):
        if self._view == "bilingual":
            return self._source_text.strip()
        if self._placeholder_active:
            return ""
        return self._get_raw_input().strip()

    def _set_input(self, text):
        self._clear_insert_spot()
        self._clear_selected_image()
        self._view = "input"
        self.pairs = []
        self.doc = None
        self.ebook = None
        self._render_units = None
        self._ebook_photos = []
        self._insert_after = None
        self._image_tags = {}
        self._pair_lines = {}
        self._source_text = text or ""
        self._dirty = False
        self.edit_mode = False
        self.edit_var.set(False)
        self.edit_check.configure(text="編集", fg=INK_SOFT)
        self._placeholder_active = False
        self.doc_text.configure(state="normal", fg=TEXT)
        self.doc_text.delete("1.0", "end")
        self.doc_text.insert("1.0", text or "")
        self.doc_text.focus_set()
        if not (text or "").strip():
            self._insert_placeholder()
        self._set_page_head("O R I G I N A L")
        self._update_view_buttons()
        self._refresh_target_options()
        self._on_doc_changed()

    def _on_doc_changed(self, _event=None):
        if self._view == "input":
            text = self._get_input()
            self._refresh_target_options()
            self.char_label.configure(text=f"{len(text)} 文字")
            self._update_direction_hint()
        elif self.edit_mode:
            self._dirty = True
            self._status("編集中… モード切替 / PDF出力で反映されます", GOLD)

    def _on_input_changed(self, _event=None):
        self._on_doc_changed(_event)

    def _source_key(self):
        value = self.source_var.get() if hasattr(self, "source_var") else "自動判定"
        if value == "自動判定":
            return "auto"
        return self._label_lang.get(value, "auto")

    def _target_key(self):
        value = self.target_var.get() if hasattr(self, "target_var") else self._lang_label.get("en", "English")
        return self._label_lang.get(value, "en")

    def _detected_source(self):
        text = self._source_text if self._view == "bilingual" else self._get_input()
        lang = detect_language(text) if text else "ja"
        return lang if lang in config.WAKURO_LANGUAGES else "ja"

    def _refresh_target_options(self):
        if not hasattr(self, "target_combo"):
            return
        src = self._source_key()
        if src == "auto":
            src = self._detected_source()
        options = [self._lang_label[k] for k in config.target_languages(src)]
        if list(self.target_combo["values"]) != options:
            self.target_combo["values"] = options
        if self.target_var.get() not in options:
            self.target_var.set(self._lang_label[config.default_target(src)])

    def _update_direction_hint(self):
        text = self._source_text if self._view == "bilingual" else self._get_input()
        manual = self._source_key()
        src = self._detected_source() if manual == "auto" else manual
        tgt = self._target_key()
        if tgt == src:
            tgt = config.default_target(src)
        prefix = "自動判定" if manual == "auto" else "手動"
        arrow = f"{config.lang_label(src)} → {config.lang_label(tgt)}"
        self.char_label.configure(text=f"{prefix}: {arrow}  |  {len(text or '')} 文字")

    def _selected_direction(self):
        src = self._source_key()
        if src == "auto":
            src = self._detected_source()
        tgt = self._target_key()
        if tgt == src:
            tgt = config.default_target(src)
        return f"{src}-{tgt}"

    def _current_source(self):
        """現在の原文。2文2行の編集内容も拾って作り直す。"""
        if self._view != "bilingual" or not self.pairs:
            return self._get_input()
        parts = []
        last_para = None
        for pair in self.pairs:
            if last_para is not None and pair.get("para") != last_para:
                parts.append("")
            parts.append(pair.get("source", ""))
            last_para = pair.get("para")
        text = chr(10).join(parts).strip()
        return text or self._source_text

    def _update_view_buttons(self):
        bilingual = self._view == "bilingual" and bool(self.pairs)
        can_copy = self._text_editable()
        for btn in (getattr(self, "copy_btn", None), getattr(self, "copy_menu_btn", None)):
            if btn is not None:
                try:
                    btn.configure(state="normal" if can_copy else "disabled")
                except tk.TclError:
                    pass
        try:
            self.preview_text.configure(takefocus=1 if can_copy else 0)
        except (tk.TclError, AttributeError):
            pass
        try:
            self.restore_btn.configure(state="normal" if bilingual else "disabled")
            self.edit_check.configure(state="normal" if bilingual else "disabled")
            self.convert_btn.configure(
                text="▶  もう一度変換" if bilingual else "▶  変換して2文2行に"
            )
        except (tk.TclError, AttributeError):
            pass

    def _ensure_input_view(self, confirm=True, ask_clean=True):
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return False
        if self._view == "input":
            return True
        if confirm and (self._dirty or ask_clean):
            msg = (
                "編集中の訳文は失われます。原文の編集に戻りますか？"
                if self._dirty else
                "2文2行表示を閉じて、原文の編集に戻りますか？"
            )
            if not messagebox.askyesno("確認", msg, parent=self.root):
                return False
        self._set_input(self._source_text)
        self._update_view_buttons()
        return True

    def _restore_input(self):
        if self._view != "bilingual":
            return
        if self._ensure_input_view(confirm=True, ask_clean=False):
            self._status("原文の編集に戻りました。もう一度「変換」を押してください。", GOLD)

    def _insert_sample(self):
        if self._ensure_input_view(confirm=True):
            self._inserted_images = []
            self._set_input(SAMPLE_TEXT)

    def _clear_input(self):
        if not self._ensure_input_view(confirm=True):
            return
        if self._get_input() and not messagebox.askyesno("確認", "原文を消しますか？", parent=self.root):
            return
        self._inserted_images = []
        self._set_input("")

    def _open_text(self):
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return
        path = filedialog.askopenfilename(
            parent=self.root, title="開く（TW 対訳 / テキスト / PDF / Word）",
            filetypes=[("TW 対訳ファイル", "*.tw.json *.twproj *.twb"),
                       ("テキスト / PDF / Word", "*.txt *.md *.pdf *.docx"),
                       ("テキスト", "*.txt *.md"), ("PDF", "*.pdf"),
                       ("Word", "*.docx"), ("すべて", "*.*")],
        )
        if not path:
            return
        if project_io.is_project_path(path):
            self._open_project(path)
            return
        if not self._ensure_input_view(confirm=True):
            return
        try:
            text = read_source_file(path)
        except Exception as e:
            messagebox.showerror("原文を開く", f"読み込めません：{e}", parent=self.root)
            return
        self._inserted_images = []
        self._set_input(text)
        self._status(f"原文を読み込みました：{os.path.basename(path)}")

    def _open_shortcut(self, _event=None):
        self._open_text()
        return "break"

    def _save_shortcut(self, _event=None):
        self.save_translation()
        return "break"

    # ---------------------------------------------------------------- save / open project
    def save_translation(self):
        """今の 2文2行ページを TW 対訳ファイルとして保存する。"""
        if not self.pairs:
            messagebox.showinfo("保存", "先に「変換」を押してください。", parent=self.root)
            return
        if self.edit_mode:
            self._sync_from_text()
            self._dirty = False
        initial = (os.path.basename(self._project_path) if self._project_path
                   else project_io.default_project_name())
        path = filedialog.asksaveasfilename(
            parent=self.root, title="TW 対訳ファイルを保存",
            defaultextension=project_io.PROJECT_EXT,
            initialfile=initial, filetypes=project_io.PROJECT_FILETYPES,
        )
        if not path:
            return
        if not path.lower().endswith((".json", ".twproj", ".twb")):
            path += project_io.PROJECT_EXT
        direction = self.doc.direction if self.doc else self._selected_direction()
        title = self.ebook.title if self.ebook is not None else ""
        try:
            project_io.save_project(
                path, self.pairs, source_text=self._current_source(),
                direction=direction, mode=self.mode, ebook=self.ebook, title=title,
                images=self._inserted_images,
            )
        except Exception as e:
            messagebox.showerror("保存", f"保存できません：{e}", parent=self.root)
            return
        self._project_path = path
        self._status(
            f"TW 対訳ファイルを保存しました：{os.path.basename(path)}"
            "（次回は「開く」だけで読み上げできます）", GREEN,
        )

    def _open_project(self, path):
        try:
            data = project_io.load_project(path)
        except Exception as e:
            messagebox.showerror("TW 対訳ファイル", f"読み込めません：{e}", parent=self.root)
            return
        self._apply_project(data, path)

    def _apply_project(self, data, path):
        pairs = data["pairs"]
        direction = data.get("direction") or "ja-en"
        src = data.get("source_lang") or "ja"
        tgt = data.get("target_lang") or "en"
        if direction.count("-") == 1:
            src, tgt = direction.split("-", 1)
        source_text = data.get("source_text") or chr(10).join(
            p.get("source", "") for p in pairs)

        self.ebook = data.get("ebook")
        self._inserted_images = [dict(img) for img in (data.get("images") or [])]
        self._insert_after = None
        self._selected_image = None
        self._render_units = None
        self._ebook_photos = []
        self._view = "bilingual"
        self.pairs = [dict(p) for p in pairs]
        self.doc = Document(source_text=source_text, source_lang=src,
                            target_lang=tgt, direction=direction)
        self._source_text = source_text
        self.mode = data.get("mode") if data.get("mode") in ("both", "src", "tgt") else "both"
        self.mode_var.set(self.mode)
        self.mode_seg.set(self.mode)
        self._dirty = False
        self._last_report = []
        self._placeholder_active = False
        self._project_path = path
        self.report_btn.pack_forget()

        if src in self._lang_label:
            self.source_var.set(self._lang_label[src])
        self._refresh_target_options()
        if tgt in self._lang_label:
            self.target_var.set(self._lang_label[tgt])
        if self.ebook is not None or self._inserted_images:
            self._rebuild_render_units()
        self._render()
        self._update_direction_hint()
        self._update_view_buttons()
        self._status(
            f"TW 対訳ファイルを開きました：{os.path.basename(path)}"
            "（再変換なし・クリックで読み上げ）", GREEN,
        )

    def _convert_source_to_hiragana(self):
        """原文の漢字・カタカナをひらがなに変換する（訳文はそのまま）。"""
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return
        if self._view == "input" or not self.pairs:
            text = self._get_input()
            if not text:
                self._status("ひらがなに変換する原文がありません", GOLD)
                return
            converted = to_hiragana(text)
            if converted == text:
                self._status("原文はすでにひらがなです", MUTED)
                return
            self._set_input(converted)
            self._status("原文をひらがなに変換しました（「変換」で翻訳できます）", GREEN)
            return

        if self.edit_mode:
            self._sync_from_text()
            self._dirty = False
        changed = False
        for pair in self.pairs:
            old = pair.get("source", "") or ""
            new = to_hiragana(old)
            if new != old:
                changed = True
                pair["source"] = new
        if not changed:
            self._status("原文はすでにひらがなです", MUTED)
            return
        self._source_text = self._current_source()
        if self.doc is not None:
            self.doc.source_text = self._source_text
        self._render()
        self._update_direction_hint()
        self._status("原文をひらがなに変換しました（訳文はそのまま）", GREEN)

    # ---------------------------------------------------------------- ebook
    def _open_ebook(self):
        """電子書籍（EPUB / PDF / テキスト）を読み込み、図版 + 2文2行で表示する。"""
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return
        if self._view == "bilingual" and not messagebox.askyesno(
                "電子書籍", "今の表示を閉じて、電子書籍を開きますか？", parent=self.root):
            return
        path = filedialog.askopenfilename(
            parent=self.root, title="電子書籍を開く（EPUB / PDF / Word / テキスト）",
            filetypes=[("電子書籍", "*.epub *.pdf *.txt *.md *.html *.htm *.docx"),
                       ("EPUB", "*.epub"), ("PDF", "*.pdf"), ("Word", "*.docx"),
                       ("テキスト", "*.txt *.md *.html *.htm"),
                       ("すべて", "*.*")],
        )
        if not path:
            return
        try:
            book = load_book(path)
        except EbookError as e:
            messagebox.showerror("電子書籍", str(e), parent=self.root)
            return
        except Exception as e:                       # noqa: BLE001
            messagebox.showerror("電子書籍", f"読み込めませんでした：{e}", parent=self.root)
            return
        if not any(b.kind == "text" for b in book.blocks):
            messagebox.showerror("電子書籍", "本文が見つかりませんでした（画像だけの本には未対応です）。",
                                 parent=self.root)
            return
        self.ebook = book
        self._render_units = None
        self._ebook_photos = []
        self._inserted_images = []
        self._source_text = (chr(10) * 2).join(b.text for b in book.blocks if b.kind == "text")
        self._start_ebook_translation(book)

    def _start_ebook_translation(self, book):
        direction = self._selected_direction()
        src, tgt = direction.split("-", 1)
        doc = Document(source_text=self._source_text, source_lang=src,
                       target_lang=tgt, direction=direction)
        for bi, block in enumerate(book.blocks):
            if block.kind != "text":
                continue
            sub = build_document(block.text, direction)
            for seg in sub.segments:
                seg.sid = len(doc.segments)
                seg.para = bi
                doc.segments.append(seg)
        if not doc.segments:
            messagebox.showerror("電子書籍", "翻訳できる本文が見つかりませんでした。", parent=self.root)
            return
        self.doc = doc
        self._view = "bilingual"
        self._dirty = False
        self._last_report = []
        self._set_busy(True, len(doc.segments))
        self._cancel = threading.Event()
        total = len(doc.segments)
        self._status(f"「{book.title}」を翻訳中… 0/{total}  （{self._engine_desc}）", ACCENT)

        def worker():
            try:
                result = self._translate_with_fallback(
                    doc,
                    progress=lambda done, tot: self._queue.put(("progress", done, tot)),
                    cancel=self._cancel,
                )
                self._queue.put(("done", result))
            except Cancelled:
                self._queue.put(("cancelled",))
            except Exception as e:                   # noqa: BLE001
                self._queue.put(("error", str(e)))

        threading.Thread(target=worker, daemon=True).start()
        self._update_view_buttons()

    def _rebuild_render_units(self):
        """本文（文ペア）と画像を、本の順番どおりに並べた表示単位を作る。

        電子書籍の図版に加えて、ユーザーが「画像」ボタンで挿入した画像も
        同じ表示単位に混ぜる（挿入位置はペア番号 after で指定）。
        """
        base = []
        if self.ebook is not None:
            by_block = {}
            for i, pair in enumerate(self.pairs):
                by_block.setdefault(pair.get("para"), []).append(i)
            for bi, block in enumerate(self.ebook.blocks):
                if block.kind == "image":
                    base.append({"type": "image", "data": block.data,
                                 "name": block.name, "alt": block.alt,
                                 "source": "ebook"})
                else:
                    for i in by_block.get(bi, []):
                        base.append({"type": "pair", "index": i})
        else:
            base = [{"type": "pair", "index": i} for i in range(len(self.pairs))]

        # 挿入画像: after = このペアの直後（-1 は先頭）
        groups = {}
        for img in self._inserted_images:
            data = img.get("data") or b""
            if not data:
                continue
            unit = {"type": "image", "data": data,
                    "name": img.get("name", ""), "alt": img.get("alt", ""),
                    "source": "inserted", "ref": img}
            try:
                after = int(img.get("after", -1))
            except (TypeError, ValueError):
                after = -1
            groups.setdefault(after, []).append(unit)

        units = list(groups.pop(-1, []))
        for unit in base:
            units.append(unit)
            if unit.get("type") == "pair":
                units.extend(groups.pop(unit.get("index"), []))
        # 対応するペアが無い位置（削除後など）は末尾に置く
        for key in sorted(groups):
            units.extend(groups[key])

        self._render_units = units if (self.ebook is not None or self._inserted_images) else None

    # ------------------------------------------------------------ images
    def _setup_file_drop(self):
        """メイン画面への画像ファイル D&D を有効にする。"""
        self._drop_targets = []
        try:
            from dnd import enable_file_drop
        except Exception:
            return
        widgets = [self.root, self.preview_text, self.sheet,
                   self.sheet.sheet, self.sheet.inner]
        for widget in widgets:
            try:
                target = enable_file_drop(widget, self._on_files_dropped)
            except Exception:
                target = None
            if target is not None:
                self._drop_targets.append(target)

    def _on_files_dropped(self, paths, x, y, widget):
        if self._image_insert_dialog is not None:
            try:
                if self._image_insert_dialog.winfo_exists():
                    self._image_insert_dialog.add_files(paths)
                    self._image_insert_dialog.lift()
                    return
            except tk.TclError:
                self._image_insert_dialog = None
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return
        try:
            sx = widget.winfo_rootx() + x
            sy = widget.winfo_rooty() + y
        except tk.TclError:
            sx = sy = -1
        after = self._after_at_screen(sx, sy) if (
            self._view == "bilingual" and self.pairs) else -1
        self._insert_image_files(paths, after, source_label="ドロップした画像を挿入しました")

    def _show_image_menu(self):
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="画像を挿入...", command=self._insert_image)
        menu.add_command(label="クリップボードから画像を貼り付け (Ctrl+V)",
                         command=self._paste_image_menu)
        menu.add_separator()
        state = "normal" if self._inserted_images else "disabled"
        menu.add_command(label="挿入した画像を管理...", command=self._manage_images,
                         state=state)
        menu.add_command(label="挿入画像をすべて削除", command=self._delete_all_images,
                         state=state)
        try:
            x = self.image_btn.winfo_rootx()
            y = self.image_btn.winfo_rooty() + self.image_btn.winfo_height()
        except (tk.TclError, AttributeError):
            x, y = self.root.winfo_pointerxy()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _paste_image_menu(self):
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return
        if not self._paste_image_from_clipboard():
            self._status(
                "クリップボードに画像がありません。画像をコピーしてから貼り付けてください",
                GOLD,
            )

    def _manage_images(self):
        if (self._image_manager_dialog is not None
                and self._image_manager_dialog.winfo_exists()):
            self._image_manager_dialog.pairs = self.pairs
            self._image_manager_dialog.images = self._inserted_images
            self._image_manager_dialog._fill()
            self._image_manager_dialog.lift()
            return
        self._image_manager_dialog = ImageManagerDialog(
            self.root, self._inserted_images, self.pairs,
            on_changed=self._images_changed,
            on_insert=self._insert_image,
        )

    def _refresh_image_manager(self):
        dlg = self._image_manager_dialog
        if dlg is None:
            return
        try:
            if not dlg.winfo_exists():
                return
            dlg.pairs = self.pairs
            dlg.images = self._inserted_images
            dlg._fill()
        except tk.TclError:
            pass

    def _insert_image(self, after=None):
        """Word の「挿入 → 図」のように、選択中の位置へ画像を挿入する。"""
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return
        if after is None:
            after = self._current_insert_after()
        dlg = ImageInsertDialog(self.root, self.pairs, default_after=after)
        self._image_insert_dialog = dlg
        try:
            dlg.lift()
            self.root.wait_window(dlg)
        finally:
            self._image_insert_dialog = None
        if dlg.result is None:
            return
        files, chosen_after = dlg.result
        self._insert_image_files(files, chosen_after)

    def _insert_image_files(self, paths, after=-1, source_label="画像を挿入しました"):
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return
        paths = imageutil.merge_paths(paths or [])
        if not paths:
            self._status("画像ファイルが見つかりません", GOLD)
            return
        prepared = []
        errors = []
        for path in paths:
            try:
                prepared.extend(imageutil.prepare_image_file(path))
            except ValueError as e:
                errors.append(f"{os.path.basename(path)}: {e}")
        if not prepared:
            messagebox.showerror(
                "画像を挿入",
                "画像を読み込めませんでした。\n\n" + "\n".join(errors[:8]),
                parent=self.root,
            )
            self._status("画像を読み込めませんでした", RED)
            return
        self._insert_prepared_images(prepared, after, source_label)
        if errors:
            messagebox.showwarning(
                "画像を挿入",
                "次のファイルは読み込めませんでした：\n" + "\n".join(errors[:8]),
                parent=self.root,
            )

    def _insert_prepared_images(self, prepared, after, source_label="画像を挿入しました"):
        after = self._clamp_after(after)
        count = 0
        for item in prepared or []:
            data = item.get("data") or b""
            if not data:
                continue
            self._inserted_images.append({
                "data": data,
                "name": item.get("name", "") or "image.png",
                "alt": item.get("alt", "") or "",
                "after": after,
            })
            count += 1
        if not count:
            self._status("挿入できる画像がありませんでした", GOLD)
            return
        self._insert_after = after
        self._images_changed()
        if self._view == "bilingual" and self.pairs:
            label = self._position_label(after)
            msg = f"{source_label}：{count}枚（{label}）"
        else:
            msg = f"{source_label}：{count}枚（「変換」後に本文の先頭へ表示されます）"
        self._status(msg, GREEN)

    def _images_changed(self):
        if self._selected_image is not None:
            ref = self._selected_image.get("ref")
            if not any(img is ref for img in self._inserted_images):
                self._clear_selected_image()
        if self._view == "bilingual" and self.pairs:
            self._rebuild_render_units()
            self._render()
        else:
            self._render_units = None
        self._refresh_image_manager()

    def _paste_image_from_clipboard(self, after=None):
        """クリップボードの画像（または画像ファイル）を挿入する。

        画像があった場合は True を返す。
        """
        if self._busy:
            self._status("翻訳中です。完了するか「■ 中止」を押してください。", GOLD)
            return False
        if after is None:
            after = self._current_insert_after()
        try:
            content = ImageGrab.grabclipboard()
        except Exception:
            content = None
        if isinstance(content, list):
            image_paths = []
            for path in content:
                if isinstance(path, str) and imageutil.is_image_file(path):
                    image_paths.append(path)
            if not image_paths:
                return False
            self._insert_image_files(image_paths, after,
                                     source_label="貼り付けた画像を挿入しました")
            return True
        if isinstance(content, Image.Image):
            try:
                item = imageutil.prepare_image_object(content)
            except ValueError as e:
                messagebox.showerror("画像を貼り付け", str(e), parent=self.root)
                return True
            self._insert_prepared_images([item], after,
                                         source_label="貼り付けた画像を挿入しました")
            return True
        return False

    def _current_insert_after(self):
        if not self.pairs:
            return -1
        if self._insert_after is not None:
            return self._clamp_after(self._insert_after)
        if self.edit_mode:
            try:
                return self._after_at_index(self.preview_text.index("insert"))
            except tk.TclError:
                pass
        return -1

    def _clamp_after(self, after):
        if not self.pairs:
            return -1
        try:
            after = int(after)
        except (TypeError, ValueError):
            after = -1
        return max(-1, min(len(self.pairs) - 1, after))

    def _position_label(self, after):
        if not self.pairs:
            return "本文の先頭"
        after = self._clamp_after(after)
        if after < 0:
            return "本文の先頭"
        if after >= len(self.pairs) - 1:
            return f"文 {len(self.pairs)} の後（末尾）"
        return f"文 {after + 1} の後"

    def _after_at_index(self, index, y=None):
        """テキスト位置（マウス位置）から、画像の after 値を求める。"""
        try:
            line = int(str(index).split(".")[0])
        except (TypeError, ValueError):
            line = 1
        info = self._line_map.get(line)
        if info:
            i = info[0]
            if y is not None and self.pairs:
                try:
                    bbox = self.preview_text.bbox(index)
                except tk.TclError:
                    bbox = None
                if bbox and y < bbox[1] + bbox[3] / 2:
                    i -= 1
            return self._clamp_after(i)
        lines = sorted(self._line_map)
        above = [ln for ln in lines if ln <= line]
        if above:
            return self._clamp_after(self._line_map[above[-1]][0])
        below = [ln for ln in lines if ln > line]
        if below:
            return self._clamp_after(self._line_map[below[0]][0] - 1)
        return -1

    def _after_at_text_point(self, x, y):
        try:
            index = self.preview_text.index(f"@{x},{y}")
        except tk.TclError:
            return self._clamp_after(len(self.pairs) - 1)
        return self._after_at_index(index, y)

    def _after_at_screen(self, sx, sy):
        if not self.pairs:
            return -1
        try:
            target = self.root.winfo_containing(sx, sy)
        except tk.TclError:
            target = None
        if target is self.preview_text:
            try:
                return self._after_at_text_point(
                    sx - self.preview_text.winfo_rootx(),
                    sy - self.preview_text.winfo_rooty(),
                )
            except tk.TclError:
                pass
        return -1

    def _set_insertion_point(self, index, y=None):
        if self._view != "bilingual" or not self.pairs:
            return
        self._insert_after = self._after_at_index(index, y)
        self._show_insert_caret()
        try:
            self.preview_text.focus_set()
        except tk.TclError:
            pass

    def _paste_shortcut(self, _event=None):
        """本文の外（ツールバーなど）にフォーカスがあっても Ctrl+V で画像を貼る。"""
        if self._view != "bilingual" or self.edit_mode:
            return None
        try:
            focused = self.root.focus_get()
        except (tk.TclError, KeyError):
            focused = None
        if isinstance(focused, (tk.Entry, tk.Text, tk.Spinbox,
                                ttk.Entry, ttk.Combobox, ttk.Spinbox)):
            return None
        if self._paste_image_from_clipboard():
            return "break"
        self._status(
            "クリップボードに画像がありません。画像をコピーしてから Ctrl+V を押してください",
            GOLD,
        )
        return "break"

    def _set_insert_after_from_image(self, unit):
        ref = unit.get("ref") if isinstance(unit, dict) else None
        if isinstance(ref, dict):
            try:
                self._insert_after = self._clamp_after(ref.get("after", -1))
            except (TypeError, ValueError):
                self._insert_after = -1
        else:
            self._insert_after = self._after_at_index(
                getattr(self, "_menu_index", "1.0"))
        self._show_insert_caret()

    def _insert_anchor_index(self, after):
        if not self.pairs:
            return "1.0"
        try:
            after = int(after)
        except (TypeError, ValueError):
            after = -1
        # 同じ位置に既に画像があれば、その画像群の後ろを挿入位置にする
        # （新しい画像はその位置の末尾に追加されるため）。
        best = None
        for tag, unit in self._image_tags.items():
            if not isinstance(unit, dict) or unit.get("source") != "inserted":
                continue
            ref = unit.get("ref")
            try:
                unit_after = int(ref.get("after", -1)) if isinstance(ref, dict) else -1
            except (TypeError, ValueError):
                unit_after = -1
            if unit_after != after:
                continue
            try:
                ranges = self.preview_text.tag_ranges(tag)
            except tk.TclError:
                ranges = []
            if not ranges:
                continue
            end = ranges[-1]
            if best is None or self.preview_text.compare(end, ">", best):
                best = end
        if best is not None:
            return best
        if after < 0:
            return "1.0"
        for i in range(min(after, len(self.pairs) - 1), -1, -1):
            lines = self._pair_lines.get(i)
            if lines:
                return f"{max(lines)}.end"
        for i in range(after + 1, len(self.pairs)):
            lines = self._pair_lines.get(i)
            if lines:
                return f"{min(lines)}.0"
        return "end-1c"

    def _show_insert_caret(self):
        self._clear_insert_spot()
        if (self._insert_after is None or self._view != "bilingual"
                or not self.pairs):
            return
        idx = self._insert_anchor_index(self._insert_after)
        try:
            bbox = self.preview_text.bbox(idx)
            if not bbox:
                line = max(1, int(idx.split(".")[0]) - 1)
                bbox = self.preview_text.bbox(f"{line}.0")
            height = max(14, int(bbox[3])) if bbox else max(14, self.base_size * 2)
        except tk.TclError:
            height = max(14, self.base_size * 2)
        caret = tk.Frame(self.preview_text, width=3, bg=ACCENT,
                         height=height, bd=0, highlightthickness=0)
        state = str(self.preview_text.cget("state"))
        try:
            self.preview_text.configure(state="normal")
            self.preview_text.mark_set("insert_caret_mark", idx)
            self.preview_text.mark_gravity("insert_caret_mark", "left")
            self.preview_text.window_create(idx, window=caret, align="center",
                                            padx=0, pady=0)
        except tk.TclError:
            try:
                caret.destroy()
            except tk.TclError:
                pass
            return
        finally:
            if state == "disabled":
                try:
                    self.preview_text.configure(state="disabled")
                except tk.TclError:
                    pass
        self._caret_window = caret
        try:
            line = str(idx).split(".")[0]
            self.preview_text.tag_add("insert_spot", f"{line}.0", f"{line}.end")
            self.preview_text.tag_raise("insert_spot")
        except tk.TclError:
            pass

    def _clear_insert_spot(self):
        try:
            self.preview_text.tag_remove("insert_spot", "1.0", "end")
        except tk.TclError:
            pass
        if self._caret_window is None:
            return
        state = str(self.preview_text.cget("state"))
        try:
            self.preview_text.configure(state="normal")
            try:
                self.preview_text.delete("insert_caret_mark")
            except tk.TclError:
                pass
            try:
                self.preview_text.mark_unset("insert_caret_mark")
            except tk.TclError:
                pass
        except tk.TclError:
            pass
        finally:
            if state == "disabled":
                try:
                    self.preview_text.configure(state="disabled")
                except tk.TclError:
                    pass
        try:
            self._caret_window.destroy()
        except tk.TclError:
            pass
        self._caret_window = None

    def _show_drop_marker(self, after):
        self._clear_drop_marker()
        idx = self._insert_anchor_index(after)
        try:
            line = str(idx).split(".")[0]
            self.preview_text.tag_add("drop_marker", f"{line}.0", f"{line}.end")
            self.preview_text.tag_raise("drop_marker")
        except tk.TclError:
            pass

    def _clear_drop_marker(self):
        try:
            self.preview_text.tag_remove("drop_marker", "1.0", "end")
        except tk.TclError:
            pass

    def _image_unit_at(self, index):
        try:
            tags = self.preview_text.tag_names(index)
        except tk.TclError:
            return None
        for tag in tags:
            unit = self._image_tags.get(tag)
            if unit is not None:
                return unit
        return None

    def _highlight_selected_image(self):
        try:
            self.preview_text.tag_remove("imgsel", "1.0", "end")
        except tk.TclError:
            pass
        if self._selected_image is None:
            return
        for tag, unit in self._image_tags.items():
            if unit is not self._selected_image:
                continue
            try:
                ranges = self.preview_text.tag_ranges(tag)
                for j in range(0, len(ranges), 2):
                    self.preview_text.tag_add("imgsel", ranges[j], ranges[j + 1])
            except tk.TclError:
                pass
        try:
            self.preview_text.tag_raise("imgsel")
        except tk.TclError:
            pass

    def _clear_selected_image(self):
        if self._selected_image is None:
            return
        self._selected_image = None
        try:
            self.preview_text.tag_remove("imgsel", "1.0", "end")
        except tk.TclError:
            pass

    def _delete_inserted_image(self, unit, confirm=False):
        if not isinstance(unit, dict) or unit.get("source") != "inserted":
            self._status("電子書籍の図版は元ファイルから来ているため削除できません", GOLD)
            return
        ref = unit.get("ref")
        idx = None
        for i, img in enumerate(self._inserted_images):
            if img is ref:
                idx = i
                break
        if idx is None:
            self._status("この画像はすでに削除されています", GOLD)
            return
        name = self._inserted_images[idx].get("name", "") or "画像"
        if confirm and not messagebox.askyesno(
                "画像を削除", f"「{name}」を削除しますか？", parent=self.root):
            return
        del self._inserted_images[idx]
        self._clear_selected_image()
        self._images_changed()
        self._status(f"画像を削除しました：{name}", GREEN)

    def _delete_all_images(self):
        if not self._inserted_images:
            self._status("削除する画像はありません", GOLD)
            return
        if not messagebox.askyesno(
                "画像を削除",
                f"挿入した画像 {len(self._inserted_images)} 枚をすべて削除しますか？",
                parent=self.root):
            return
        self._inserted_images.clear()
        self._clear_selected_image()
        self._insert_after = None
        self._clear_insert_spot()
        self._images_changed()
        self._status("挿入した画像をすべて削除しました", GREEN)

    def _move_inserted_image(self, unit):
        if not isinstance(unit, dict) or unit.get("source") != "inserted":
            self._status("電子書籍の図版は移動できません", GOLD)
            return
        ref = unit.get("ref")
        if not isinstance(ref, dict):
            return
        try:
            current = int(ref.get("after", -1))
        except (TypeError, ValueError):
            current = -1
        dlg = ImagePositionDialog(self.root, self.pairs, current,
                                  title="画像の位置を変更")
        self.root.wait_window(dlg)
        if dlg.result is None:
            return
        after = self._clamp_after(dlg.result)
        ref["after"] = after
        self._insert_after = after
        self._images_changed()
        self._status(f"画像を移動しました：{self._position_label(after)}", GREEN)

    def _menu_insert_image(self):
        after = self._after_at_index(getattr(self, "_menu_index", "insert"),
                                     getattr(self, "_menu_y", None))
        self._insert_image(after=after)

    def _menu_paste_image(self):
        after = self._after_at_index(getattr(self, "_menu_index", "insert"),
                                     getattr(self, "_menu_y", None))
        if not self._paste_image_from_clipboard(after=after):
            self._status(
                "クリップボードに画像がありません。画像をコピーしてから貼り付けてください",
                GOLD,
            )

    def _menu_set_insert(self):
        index = getattr(self, "_menu_index", "insert")
        self._set_insertion_point(index, getattr(self, "_menu_y", None))
        if self._insert_after is not None:
            self._status(f"挿入位置を {self._position_label(self._insert_after)} にしました",
                         ACCENT)

    def _insert_ebook_image(self, unit):
        data = unit.get("data") or b""
        if not data:
            return
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
            if img.mode in ("RGBA", "LA") or (
                    img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, "white")
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            else:
                img = img.convert("RGB")
        except Exception:
            return
        if (unit.get("source") != "inserted"
                and (img.width < 60 or img.height < 40)):
            # 電子書籍の極小アイコンは飾りなので飛ばす（ユーザー挿入画像は残す）。
            return
        try:
            max_w = max(240, self.preview_sheet.inner.winfo_width() - 48)
        except tk.TclError:
            max_w = 640
        max_h = 420
        scale = min(max_w / img.width, max_h / img.height, 2.0)
        scale = max(scale, 0.01)
        if abs(scale - 1.0) > 0.01:
            img = img.resize((max(1, int(img.width * scale)),
                              max(1, int(img.height * scale))), Image.LANCZOS)
        photo = ImageTk.PhotoImage(img)
        self._ebook_photos.append(photo)
        self.preview_text.insert("end", chr(10))
        idx = self.preview_text.index("end-1c")
        self.preview_text.image_create("end", image=photo, align="baseline")
        end = self.preview_text.index("end-1c")
        tag = f"img_{self._image_seq}"
        self._image_seq += 1
        self.preview_text.tag_add("ebook_img", idx, end)
        self.preview_text.tag_add(tag, idx, end)
        self._image_tags[tag] = unit
        self.preview_text.insert("end", chr(10))
        alt = (unit.get("alt") or "").strip()
        if alt:
            cap_tag = f"imgcap_{tag}"
            self.preview_text.insert("end", alt + chr(10),
                                     ("ebook_caption", cap_tag))
            self._image_tags[cap_tag] = unit

    def _pdf_items(self):
        if self._render_units is None:
            return None
        items = []
        for unit in self._render_units:
            if unit.get("type") == "image":
                items.append({"type": "image", "data": unit.get("data"),
                              "alt": unit.get("alt", "")})
            else:
                i = unit.get("index")
                if i is not None and i < len(self.pairs):
                    items.append({"type": "pair", "pair": self.pairs[i]})
        return items

    # ---------------------------------------------------------------- languages
    def _swap_languages(self):
        src = self._source_key()
        if src == "auto":
            src = self._detected_source()
        tgt = self._target_key()
        if not src or src == tgt:
            return
        self.source_var.set(self._lang_label[tgt])
        self._refresh_target_options()
        self.target_var.set(self._lang_label[src])
        self._update_direction_hint()
        self._status("原文と訳文の言語を入れ替えました。「変換」で再翻訳します", GOLD)

    # ---------------------------------------------------------------- library
    def _show_library(self):
        if self._library_window is not None and self._library_window.winfo_exists():
            self._library_window.lift()
            return
        self._library_window = LibraryDialog(self.root, self.library, self._restore_from_library)

    def _restore_from_library(self, kind, entry):
        pairs = [dict(p) for p in (entry.get("pairs") or [])]
        if pairs:
            what = "お気に入り" if kind == "favorite" else "履歴"
            self._show_saved_pairs(
                pairs, entry.get("direction") or "",
                source_text=entry.get("source") or "",
            )
            self._status(f"{what}を開きました（再翻訳なし・クリックで読み上げ）", GREEN)
            return
        source = entry.get("source") or ""
        direction = entry.get("direction") or ""
        if "-" in direction:
            src, tgt = direction.split("-", 1)
            if src in self._lang_label:
                self.source_var.set(self._lang_label[src])
                self._refresh_target_options()
                if tgt in self._lang_label:
                    self.target_var.set(self._lang_label[tgt])
        self._set_input(source)
        self._inserted_images = []
        self._update_direction_hint()
        self.convert()

    def _show_saved_pairs(self, pairs, direction, source_text=""):
        """お気に入り / 保存済みのペアを、翻訳し直さずに表示する。"""
        if not pairs:
            return
        src, tgt = (direction.split("-", 1) if "-" in direction
                    else (pairs[0].get("source_lang", "ja"),
                          pairs[0].get("target_lang", "en")))
        self.ebook = None
        self._render_units = None
        self._ebook_photos = []
        self._inserted_images = []
        self._view = "bilingual"
        self.pairs = pairs
        self._source_text = source_text or chr(10).join(
            p.get("source", "") for p in pairs)
        self.doc = Document(source_text=self._source_text, source_lang=src,
                            target_lang=tgt, direction=direction or f"{src}-{tgt}")
        self._dirty = False
        self._last_report = []
        self._placeholder_active = False
        self._project_path = ""
        self.report_btn.pack_forget()
        if src in self._lang_label:
            self.source_var.set(self._lang_label[src])
        self._refresh_target_options()
        if tgt in self._lang_label:
            self.target_var.set(self._lang_label[tgt])
        self._render()
        self._update_direction_hint()
        self._update_view_buttons()

    def _toggle_favorite(self):
        if not self.pairs:
            self._status("先に「変換」を押してください", GOLD)
            return
        if self.edit_mode:
            self._sync_from_text()
            self._dirty = False
        direction = self.doc.direction if self.doc else self._selected_direction()
        title = self.ebook.title if self.ebook is not None else ""
        saved = self.library.toggle_favorite(direction, self.pairs, title=title)
        if saved:
            self._status("お気に入りに保存しました（履歴 → お気に入り）", GREEN)
        else:
            self._status("お気に入りから削除しました", MUTED)

    # ---------------------------------------------------------------- translate
    def _translate_with_fallback(self, doc, progress=None, cancel=None):
        """自動モードで Google に接続できないとき、M2M100 に自動で切り替える。

        ワーカースレッドから呼ばれる。エンジンの差し替えは queue 経由で
        メインスレッドに通知する。
        """
        engine = self._engine
        try:
            return translate_document(
                doc, engine, self.glossary, self.cache,
                progress=progress, cancel=cancel,
            )
        except Exception as e:                            # noqa: BLE001
            fallback = self._offline_fallback(engine, e)
            if fallback is None:
                raise
            self._queue.put(("engine_fallback", fallback, describe_engine(fallback)))
            result = translate_document(
                doc, fallback, self.glossary, self.cache,
                progress=progress, cancel=cancel,
            )
            return result

    @staticmethod
    def _offline_fallback(engine, err):
        """ネットワーク起因の失敗だけを M2M100 で再試行する。"""
        if config.engine_mode() != "auto":
            return None
        if isinstance(engine, M2M100Translator):
            return None
        if not M2M100Translator.is_available():
            return None
        msg = str(err)
        hints = (
            "接続できません", "ネットワーク", "タイムアウト", "timed out",
            "timeout", "URLError", "Connection", "getaddrinfo",
            "Name or service not known", "No route to host",
        )
        if not any(h in msg for h in hints):
            return None
        return M2M100Translator()

    def convert(self):
        if self._busy:
            return
        if self._view == "bilingual" and self.edit_mode:
            self._sync_from_text()
        if self._view == "bilingual" and self._dirty:
            if not messagebox.askyesno("確認", "編集中の訳文は破棄されます。再翻訳しますか？", parent=self.root):
                return
        if self.ebook is not None:
            # 電子書籍の表示中は、同じ本を今の言語で翻訳し直す
            self._start_ebook_translation(self.ebook)
            return
        text = self._current_source()
        if not text:
            messagebox.showwarning(config.APP_NAME, "原文を入力してください。", parent=self.root)
            return
        self._source_text = text
        doc = build_document(text, self._selected_direction())
        if not doc.segments:
            messagebox.showwarning(config.APP_NAME, "翻訳できる文が見つかりませんでした。", parent=self.root)
            return
        self.doc = doc
        self._dirty = False
        self._last_report = []
        self._set_busy(True, len(doc.segments))
        self._cancel = threading.Event()
        direction = doc.direction
        total = len(doc.segments)
        self._status(f"翻訳中… 0/{total}  （{self._engine_desc}）", ACCENT)

        def worker():
            try:
                result = self._translate_with_fallback(
                    doc,
                    progress=lambda done, tot: self._queue.put(("progress", done, tot)),
                    cancel=self._cancel,
                )
                self._queue.put(("done", result))
            except Cancelled:
                self._queue.put(("cancelled",))
            except Exception as e:
                self._queue.put(("error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _cancel_translation(self):
        if self._cancel is not None:
            self._cancel.set()
            self._status("中止しています…", MUTED)

    def _set_busy(self, busy, total=0):
        self._busy = busy
        if busy:
            self.convert_btn.set_variant("danger")
            self.convert_btn.configure(text="■  中止", command=self._cancel_translation,
                                       state="normal")
            self.restore_btn.configure(state="disabled")
            self.edit_check.configure(state="disabled")
            self.progress.configure(maximum=max(1, total), value=0)
        else:
            self.convert_btn.set_variant("primary")
            self.convert_btn.configure(command=self.convert, state="normal")
            self._update_view_buttons()
            self._cancel = None

    def _poll_queue(self):
        try:
            while True:
                ev = self._queue.get_nowait()
                if ev[0] == "progress":
                    done, total = ev[1], ev[2]
                    self.progress.configure(maximum=max(1, total), value=done)
                    self._status(f"翻訳中… {done}/{total}  （{self._engine_desc}）", ACCENT)
                elif ev[0] == "done":
                    self._on_done(ev[1])
                elif ev[0] == "engine_fallback":
                    self._engine = ev[1]
                    self._engine_desc = ev[2]
                    self._update_engine_badge()
                    self._status(
                        "Google に接続できないため、オフライン M2M100 に切り替えました",
                        GOLD,
                    )
                elif ev[0] == "error":
                    self._on_error(ev[1])
                elif ev[0] == "cancelled":
                    self._set_busy(False)
                    self._status("中止しました", MUTED)
                elif ev[0] == "tts_done":
                    self._on_tts_done(ev[1], ev[2])
        except queue.Empty:
            pass
        self._poll_job = self.root.after(60, self._poll_queue)

    def _on_done(self, result):
        self.pairs = result.pairs
        self._view = "bilingual"
        self._insert_after = None
        self._selected_image = None
        if self.doc is not None:
            self._source_text = self.doc.source_text
        self._last_report = result.missing
        self._dirty = False
        self._set_busy(False)
        if self.ebook is not None or self._inserted_images:
            self._rebuild_render_units()
        else:
            self._render_units = None
        self._render()
        if self.ebook is None and self.doc is not None:
            title = self.pairs[0].get("source", "") if self.pairs else ""
            try:
                self.library.add_history(self._source_text, self.doc.direction,
                                         title=title, pairs=self.pairs)
            except Exception:
                pass
        msg = f"翻訳完了  {result.total}文 / {result.elapsed:.1f}s"
        if result.cached:
            msg += f"  （キャッシュ {result.cached}文）"
        if result.applied:
            msg += f"  /  用語 {result.applied}件"
        if result.missing:
            msg += f"  /  用語未反映 {len(result.missing)}件"
            self.report_btn.pack(side="right", padx=(6, 8))
            self._status(msg, GOLD)
        else:
            self.report_btn.pack_forget()
            self._status(msg, GREEN)
        if result.warnings:
            self._status(msg + f"  /  警告 {len(result.warnings)}件", GOLD)

    def _on_error(self, msg):
        self._set_busy(False)
        self._status("翻訳エラー", RED)
        if "接続できません" in msg:
            if M2M100Translator.is_available():
                if config.engine_mode() != "auto":
                    msg += (
                        chr(10) + chr(10) +
                        "設定 →「翻訳エンジン」を「自動」または"
                        "「オフライン M2M100」にすると、ネットなしでも翻訳できます。"
                    )
            else:
                msg += (
                    chr(10) + chr(10) +
                    "この版にはオフラインモデルが含まれていません。"
                    "ネットなしで使うには「TW_v3.6_オフライン版」をお使いください。"
                )
        messagebox.showerror("翻訳エラー", msg, parent=self.root)
        if "API キー" in msg or "APIキー" in msg:
            if messagebox.askyesno("設定", "設定画面を開きますか？", parent=self.root):
                self._show_settings()

    def _show_report(self):
        if not self._last_report:
            messagebox.showinfo("用語チェック", "未反映の用語はありません。", parent=self.root)
            return
        GlossaryReportDialog(self.root, self._last_report, on_edit=self._show_glossary)

    # ---------------------------------------------------------------- render
    @staticmethod
    def _pair_text(pair, lang):
        return pair.get("source") if lang == pair.get("source_lang") else pair.get("target")

    def _render(self):
        if self._view == "input" or not self.pairs:
            self._clear_insert_spot()
            self._clear_drop_marker()
            self._set_page_head("O R I G I N A L")
            self._update_view_buttons()
            self._update_page_label()
            return

        if self.ebook is not None:
            self._set_page_head("E - B O O K  /  B I L I N G U A L")
        else:
            self._set_page_head("2 文 2 行  /  B I L I N G U A L")
        yview = self.preview_text.yview()[0]
        self._clear_insert_spot()
        self._clear_drop_marker()
        self.preview_text.configure(state="normal")
        for mark, *_rest in getattr(self, "_mark_order", []):
            try:
                self.preview_text.mark_unset(mark)
            except tk.TclError:
                pass
        self._mark_order = []
        self.preview_text.delete("1.0", "end")
        self._link_map = {}
        self._term_map = {}
        self._link_seq = 0
        self._line_map = {}
        self._pair_lines = {}
        self._image_tags = {}
        self._image_seq = 0
        self._selected_image = None
        self._ebook_photos = []
        self._build_link_pattern()

        units = self._render_units
        if units is None:
            units = [{"type": "pair", "index": i} for i in range(len(self.pairs))]
        last_para = None
        for unit in units:
            if unit.get("type") == "image":
                self._insert_ebook_image(unit)
                last_para = None
                continue
            i = unit.get("index")
            if i is None or i < 0 or i >= len(self.pairs):
                continue
            pair = self.pairs[i]
            para = pair.get("para")
            if last_para is not None and para != last_para:
                self.preview_text.insert("end", chr(10))
            last_para = para
            langs = [pair.get("source_lang", "ja"), pair.get("target_lang", "en")]
            for lang in langs:
                is_target = lang == pair.get("target_lang")
                role = "t" if is_target else "s"
                if self.mode == "src" and role != "s":
                    continue
                if self.mode == "tgt" and role != "t":
                    continue
                if self.mode in config.WAKURO_LANGUAGES and self.mode != lang:
                    continue
                text = self._pair_text(pair, lang) or ""
                line_no = int(self.preview_text.index("end-1c").split(".")[0])
                self._line_map[line_no] = (i, lang)
                self._pair_lines.setdefault(i, []).append(line_no)
                start = self.preview_text.index("end-1c")
                mark = f"m{i}{role}"
                self.preview_text.mark_set(mark, start)
                self.preview_text.mark_gravity(mark, "left")
                self._mark_order.append((mark, i, lang))
                display = text if text else ("（訳文なし）" if is_target else "")
                tags = [f"p{i}{role}", lang, "tr" if is_target else "src"]
                if not text:
                    tags.append("empty")
                self.preview_text.insert("end", display + chr(10), tuple(tags))
                if text:
                    self._apply_links(start, display)
        if not self.edit_mode:
            self.preview_text.configure(state="disabled")
        self._rendered_lines = int(self.preview_text.index("end-1c").split(".")[0])
        if yview:
            self.preview_text.yview_moveto(yview)
        if self._insert_after is not None:
            if not self.pairs or self._insert_after > len(self.pairs) - 1:
                self._insert_after = None
            else:
                self._show_insert_caret()
        self._update_view_buttons()
        self._update_page_label()

    def _build_link_pattern(self):
        lookup = {}
        for kw, page_id in self.book.keywords():
            info = {"kind": "book", "page_id": page_id, "keyword": kw}
            lookup[kw] = info
            lookup[kw.casefold()] = info
        direction = self.doc.direction if self.doc else self._selected_direction()
        if direction == "auto":
            direction = "ja-en"
        for item in self.glossary.link_terms(direction):
            term = item["term"]
            if not term:
                continue
            info = {"kind": "glossary", "entry": item["entry"], "keyword": term}
            lookup.setdefault(term, info)
            lookup.setdefault(term.casefold(), info)
        self._keyword_lookup = lookup
        keys = sorted({k for k in lookup if k}, key=len, reverse=True)
        self._link_pattern = re.compile("|".join(re.escape(k) for k in keys), re.IGNORECASE) if keys else None

    def _apply_links(self, start, text):
        if not self._link_pattern:
            return
        for m in self._link_pattern.finditer(text):
            matched = m.group(0)
            info = self._keyword_lookup.get(matched) or self._keyword_lookup.get(matched.casefold())
            if not info:
                continue
            tag = f"link_{self._link_seq}"
            self._link_seq += 1
            a = f"{start}+{m.start()}c"
            b = f"{start}+{m.end()}c"
            self.preview_text.tag_add(tag, a, b)
            self.preview_text.tag_add("link", a, b)
            if info["kind"] == "glossary":
                self._term_map[tag] = info
                self.preview_text.tag_add("term", a, b)
            else:
                self._link_map[tag] = info

    def _on_preview_click(self, event):
        index = self._event_index(event)
        self._menu_index = index
        self._menu_y = getattr(event, "y", None)
        self._preview_cursor_index = index
        self._clear_copy_highlight()
        ctrl = bool(getattr(event, "state", 0) & 0x0004)

        unit = self._image_unit_at(index)
        if unit is not None:
            self._set_insert_after_from_image(unit)
            self._selected_image = unit
            self._image_drag = {
                "unit": unit,
                "start": (getattr(event, "x", 0), getattr(event, "y", 0)),
                "moved": False,
            }
            self._highlight_selected_image()
            try:
                self.preview_text.focus_set()
            except tk.TclError:
                pass
            if unit.get("source") == "inserted":
                self._status("画像を選択：ドラッグで移動 / 右クリックで削除 / Delete で削除", GOLD)
            else:
                self._status("電子書籍の図版です（元ファイルの画像は削除できません）", GOLD)
            return "break"

        self._clear_selected_image()
        # 挿入位置の目印（縦線）を動かすと文字位置が 1 つずれるため、
        # クリック位置のタグ・リンク判定は、目印を動かす前に済ませておく。
        tags = self.preview_text.tag_names(index)
        hit = {}
        for tag in tags:
            m = re.fullmatch(r"p(\d+)([st])", tag)
            if not m:
                continue
            i = int(m.group(1))
            if i < len(self.pairs) and m.group(2) not in hit:
                hit[m.group(2)] = i
        # 訳文行の通常クリックは、下線語の上でも「読み上げ」を優先する（従来どおり）。
        # 原文行は下線語（用語・本）のクリックを優先し、それ以外は原文を読み上げる。
        role = "t" if "t" in hit else ("s" if "s" in hit else None)
        on_link = any(t in self._link_map or t in self._term_map for t in tags)
        if self._view == "bilingual" and not self.edit_mode:
            self._set_insertion_point(index, getattr(event, "y", None))
        if self.edit_mode and not ctrl:
            return None
        if role == "t" and not ctrl:
            self._speak_pair(hit["t"], "t")
            return "break"
        if role == "s" and not ctrl and not on_link:
            self._speak_pair(hit["s"], "s")
            return "break"
        for tag in tags:
            if tag in self._link_map:
                self._open_book(self._link_map[tag])
                return "break"
            if tag in self._term_map:
                self._show_term(self._term_map[tag])
                return "break"
        # 編集中の Ctrl+クリック / 下線語の Ctrl+クリック
        if role is not None and ctrl:
            self._speak_pair(hit[role], role)
            return "break"
        if self._view == "bilingual" and not self.edit_mode:
            # 読み取り専用では選択そのものをさせない
            return "break"
        return None

    def _event_index(self, event):
        try:
            if hasattr(event, "x") and hasattr(event, "y"):
                return self.preview_text.index(f"@{event.x},{event.y}")
        except (tk.TclError, TypeError):
            pass
        return "current"

    def _on_doc_motion(self, event=None):
        if self.edit_mode:
            self.doc_text.configure(cursor="xterm")
            return
        index = self._event_index(event)
        if self._image_unit_at(index) is not None:
            self.doc_text.configure(cursor="hand2")
            return
        tags = self.preview_text.tag_names(index)
        clickable = any(t in self._link_map or t in self._term_map for t in tags)
        if not clickable:
            for tag in tags:
                m = re.fullmatch(r"p(\d+)([st])", tag)
                if not m:
                    continue
                if int(m.group(1)) < len(self.pairs):
                    clickable = True
                    break
        self.doc_text.configure(cursor="hand2" if clickable else "xterm")

    def _speak_pair(self, index, role="t"):
        """role="s" = 原文（日本語など）/ role="t" = 訳文 を読み上げる。"""
        if index < 0 or index >= len(self.pairs):
            return
        if not config.tts_enabled():
            self._status("音声読み上げは設定でOFFです（設定→音声読み上げ）", GOLD)
            return
        pair = self.pairs[index]
        if role == "s":
            text = (pair.get("source") or "").strip()
            lang = pair.get("source_lang", "ja")
        else:
            text = (pair.get("target") or "").strip()
            lang = pair.get("target_lang", "en")
        if not text:
            self._status("読み上げる原文がありません" if role == "s" else "読み上げる訳文がありません", GOLD)
            return
        if self._tts_busy and self._speaking_text == (role, text):
            self._stop_speech()
            return
        self._tts.stop()
        self._tts_busy = True
        self._tts_seq += 1
        seq = self._tts_seq
        self._speaking_text = (role, text)
        label = config.lang_label(lang)
        self.speech_label.configure(text=f"♪ {label} 読み上げ中…", fg=ACCENT)
        self.tts_stop_btn.pack(side="right", padx=(0, 4))
        self._status(f"読み上げ中…（{label}）", ACCENT)

        def worker():
            err = self._tts.speak(text, lang)
            self._queue.put(("tts_done", seq, err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_tts_done(self, seq, err):
        if seq != self._tts_seq:
            return
        self._tts_busy = False
        self._speaking_text = ""
        self.speech_label.configure(text="原文 / 訳文をクリックで読み上げ", fg=MUTED)
        try:
            self.tts_stop_btn.pack_forget()
        except tk.TclError:
            pass
        if err:
            self._status("読み上げ: " + err, GOLD)
        else:
            self._status("読み上げ完了", GREEN)

    def _stop_speech(self):
        self._tts_seq += 1
        self._tts.stop()
        self._tts_busy = False
        self._speaking_text = ""
        self.speech_label.configure(text="原文 / 訳文をクリックで読み上げ", fg=MUTED)
        try:
            self.tts_stop_btn.pack_forget()
        except tk.TclError:
            pass
        self._status("読み上げを停止しました", MUTED)

    def _sync_if_editing(self):
        if self.edit_mode and self._view == "bilingual" and self.pairs:
            self._sync_from_text()
            self._dirty = False

    def _sync_from_text(self):
        # Tk の mark は編集で消えないので、行の開始位置を mark で覚えておく。
        order = getattr(self, "_mark_order", [])
        if order:
            for idx, (mark, i, lang) in enumerate(order):
                if i >= len(self.pairs):
                    continue
                try:
                    start = self.preview_text.index(mark)
                except tk.TclError:
                    continue
                if idx + 1 < len(order):
                    end = self.preview_text.index(order[idx + 1][0])
                else:
                    end = self.preview_text.index("end-1c")
                text = self.preview_text.get(start, end).strip()
                if text == "（訳文なし）":
                    text = ""
                text = text.replace(chr(10), " ")
                pair = self.pairs[i]
                if lang == pair.get("source_lang"):
                    pair["source"] = text
                else:
                    pair["target"] = text
            if self._view == "bilingual":
                self._source_text = self._current_source()
            return
        # 保険: タグで拾える範囲だけ拾う（役割タグ s=原文 / t=訳文）
        for i, pair in enumerate(self.pairs):
            for suffix, role in (("s", "source"), ("t", "target")):
                ranges = self.preview_text.tag_ranges(f"p{i}{suffix}")
                if not ranges:
                    continue
                text = self.preview_text.get(ranges[0], ranges[-1]).strip()
                if text == "（訳文なし）":
                    text = ""
                pair[role] = text
        if self._view == "bilingual":
            self._source_text = self._current_source()

    def _on_mode_change(self):
        if self.edit_mode:
            self._sync_from_text()
            self._dirty = False
        self.mode = self.mode_var.get()
        self.mode_seg.set(self.mode)
        self._render()

    def _toggle_edit(self):
        if self._view != "bilingual" or not self.pairs:
            self.edit_var.set(False)
            self.edit_mode = False
            self.edit_check.configure(text="編集", fg=INK_SOFT)
            self._status("先に「変換」を押してください", GOLD)
            return
        was_edit = self.edit_mode
        self.edit_mode = bool(self.edit_var.get())
        self.edit_check.configure(
            text="✓ 編集" if self.edit_mode else "編集",
            fg=ACCENT if self.edit_mode else INK_SOFT,
        )
        if was_edit and not self.edit_mode:
            self._sync_from_text()
            self._dirty = False
            try:
                self.preview_text.tag_remove("sel", "1.0", "end")
            except tk.TclError:
                pass
            self._render()
            self._status("編集内容を反映しました", GREEN)
        else:
            self.preview_text.configure(state="normal")
            self._status(
                "編集モード：訳文を直接直せます。ドラッグで選択 → Ctrl+C / X / V / A、"
                "右クリックでメニュー。Ctrl+クリックでリンク / 読み上げ。", GOLD)
        self._update_view_buttons()

    def _guard_backspace(self, _event=None):
        if not self.edit_mode:
            return None
        sel = self.preview_text.tag_ranges("sel")
        if sel and chr(10) in self.preview_text.get(sel[0], sel[1]):
            return "break"
        idx = self.preview_text.index("insert")
        if idx != "1.0" and idx.endswith(".0"):
            return "break"
        return None

    def _guard_delete(self, _event=None):
        if self._selected_image is not None:
            self._delete_inserted_image(self._selected_image)
            return "break"
        if not self.edit_mode:
            return None
        sel = self.preview_text.tag_ranges("sel")
        if sel and chr(10) in self.preview_text.get(sel[0], sel[1]):
            return "break"
        if self.preview_text.get("insert") == chr(10):
            return "break"
        return None

    def _on_preview_paste(self, _event=None):
        if self._view != "bilingual":
            return None
        if not self.edit_mode:
            if self._paste_image_from_clipboard():
                return "break"
            self._status(
                "クリップボードに画像がありません。画像をコピーしてから Ctrl+V を押してください",
                GOLD,
            )
            return "break"
        try:
            data = self.root.clipboard_get()
        except tk.TclError:
            if self._paste_image_from_clipboard():
                return "break"
            return "break"
        data = data.replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
        data = data.replace(chr(10), " ")
        self.preview_text.insert("insert", data)
        self._dirty = True
        return "break"

    def _on_preview_edit(self, _event=None):
        if self._view == "input":
            self._on_doc_changed()
            return
        if self.edit_mode:
            self._dirty = True
            self._update_page_label()
            self._status("編集中… モード切替 / PDF出力で反映されます", GOLD)

    def _on_copy_event(self, _event=None):
        """Ctrl+C など標準のコピーでも、コピーした範囲を緑で示す。"""
        if not self._text_editable():
            return "break"
        if self._has_selection():
            try:
                self._flash_copy_highlight("sel.first", "sel.last")
            except tk.TclError:
                pass
        return None

    def _flash_copy_highlight(self, start, end):
        """コピーした範囲を濃い緑で 2.5 秒間表示する。"""
        try:
            self.preview_text.tag_remove("copy_hl", "1.0", "end")
            self.preview_text.tag_add("copy_hl", start, end)
            self.preview_text.tag_raise("copy_hl")
        except tk.TclError:
            return
        if self._copy_hl_job is not None:
            try:
                self.root.after_cancel(self._copy_hl_job)
            except tk.TclError:
                pass
        self._copy_hl_job = self.root.after(2500, self._clear_copy_highlight)

    def _clear_copy_highlight(self):
        self._copy_hl_job = None
        try:
            self.preview_text.tag_remove("copy_hl", "1.0", "end")
        except tk.TclError:
            pass

    def _line_range(self, i, role):
        try:
            ranges = self.preview_text.tag_ranges(f"p{i}{role}")
        except tk.TclError:
            return None
        if not ranges:
            return None
        return ranges[0], ranges[-1]

    def _copy_display(self):
        if not self._text_editable():
            self._copy_blocked_hint()
            return
        if self._has_selection() and self._text_editable():
            try:
                selected = self.preview_text.get("sel.first", "sel.last")
            except tk.TclError:
                selected = ""
            if selected:
                self.root.clipboard_clear()
                self.root.clipboard_append(selected)
                self._flash_copy_highlight("sel.first", "sel.last")
                self._status(f"選択した文字をコピーしました（{len(selected)}文字）", GREEN)
                return
        if self.edit_mode:
            self._sync_from_text()
            self._dirty = False
        text = self.preview_text.get("1.0", "end").strip()
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._flash_copy_highlight("1.0", "end-1c")
        self._status(f"このページの内容をコピーしました（{len(text)}文字）", GREEN)

    # ---------------------------------------------------------------- links / book
    def _ensure_book_window(self):
        if self._book_window is None or not self._book_window.winfo_exists():
            self._book_window = BookWindow(self.root, self.book, on_book_loaded=self._on_book_loaded)

    def _open_book(self, info):
        self._ensure_book_window()
        page_id = info.get("page_id")
        if page_id and self._book_window.show_page(page_id):
            return
        self._google(info.get("keyword", ""))

    def _open_page_by_id(self, page_id):
        self._ensure_book_window()
        self._book_window.show_page(page_id)

    def _show_term(self, info):
        entry = info["entry"]
        page = self.book.find_by_keyword(entry.target) or self.book.find_by_keyword(entry.source)
        TermPopup(self.root, entry, on_edit=self._show_glossary, on_book=self._open_page_by_id, page=page)

    def _google(self, keyword):
        if keyword:
            webbrowser.open("https://www.google.com/search?hl=ja&q=" + quote(keyword))

    # ---------------------------------------------------------------- export
    def _pdf_title(self):
        if self.ebook is not None:
            return f"{self.ebook.title}（2行対訳）"
        if not self.doc:
            return config.APP_NAME
        src, tgt = self.doc.direction.split("-", 1)
        label = f"{config.lang_label(src)} → {config.lang_label(tgt)}"
        return f"2文2行（{label}）"

    def export_pdf(self):
        if not self.pairs:
            messagebox.showinfo("PDF出力", "先に「変換」を押してください。", parent=self.root)
            return
        if self.edit_mode:
            self._sync_from_text()
            self._dirty = False
        path = filedialog.asksaveasfilename(
            parent=self.root, title="A4 PDF を保存", defaultextension=".pdf",
            initialfile=default_pdf_name(), filetypes=[("PDF", "*.pdf")],
        )
        if not path:
            return
        note = self.notes if (self._notes_include() and self.notes.has_content()) else None
        try:
            build_pdf(path, self.pairs, self.mode, title=self._pdf_title(), note=note,
                      items=self._pdf_items())
        except Exception as e:
            messagebox.showerror("PDF出力", f"PDF を作成できません：{e}", parent=self.root)
            return
        self._pdf_path = path
        self._status(f"PDF を出力しました：{os.path.basename(path)}", GREEN)
        if messagebox.askyesno("PDF出力", f"出力しました。\n{path}\n\n開きますか？", parent=self.root):
            open_pdf(path)

    def export_word(self):
        if not self.pairs:
            messagebox.showinfo("Word出力", "先に「変換」を押してください。", parent=self.root)
            return
        if self.edit_mode:
            self._sync_from_text()
            self._dirty = False
        path = filedialog.asksaveasfilename(
            parent=self.root, title="Word (.docx) を保存", defaultextension=".docx",
            initialfile=default_word_name(), filetypes=[("Word", "*.docx")],
        )
        if not path:
            return
        try:
            build_word(path, self.pairs, self.mode, title=self._pdf_title(),
                       items=self._pdf_items())
        except Exception as e:
            messagebox.showerror("Word出力", f"Word を作成できません：{e}", parent=self.root)
            return
        self._status(f"Word を出力しました：{os.path.basename(path)}", GREEN)
        if messagebox.askyesno("Word出力", f"出力しました。\n{path}\n\n開きますか？", parent=self.root):
            open_word(path)

    def _print(self):
        if not self.pairs:
            messagebox.showinfo("印刷", "先に「変換」を押してください。", parent=self.root)
            return
        if self.edit_mode:
            self._sync_from_text()
            self._dirty = False
        os.makedirs(config.CACHE_DIR, exist_ok=True)
        path = os.path.join(config.CACHE_DIR, "print_" + default_pdf_name())
        note = self.notes if (self._notes_include() and self.notes.has_content()) else None
        try:
            build_pdf(path, self.pairs, self.mode, title=self._pdf_title(), note=note,
                      items=self._pdf_items())
            print_pdf(path)
        except Exception as e:
            messagebox.showerror("印刷", f"印刷できません：{e}", parent=self.root)
            return
        self._status("印刷ダイアログを開きました（既定の PDF アプリ）", GREEN)

    def _notes_include(self):
        tab = self.notes_tab
        try:
            if tab is not None and tab.winfo_exists():
                return bool(tab.include_var.get())
        except tk.TclError:
            pass
        return config.pdf_include_notes()

    # ---------------------------------------------------------------- dialogs
    def _show_notes(self):
        win = self._notes_win
        if win is not None and win.winfo_exists():
            win.lift()
            return
        win = tk.Toplevel(self.root)
        win.title("図版ノート")
        win.geometry("900x800")
        win.configure(bg=BG)
        self._notes_win = win
        self.notes_tab = NotesTab(win, self.notes, on_status=self._status)
        self.notes_tab.pack(fill="both", expand=True)
        self._status("図版ノートを開きました（PDF に含めるかはノート画面で設定）", MUTED)

    def _show_settings(self):
        if self._settings_window is not None and self._settings_window.winfo_exists():
            self._settings_window.lift()
            return
        self._settings_window = SettingsDialog(self.root, self._on_settings_saved)

    def _on_settings_saved(self):
        self._sync_if_editing()
        self.base_size = config.ui_font_size()
        self.jp_font = pick_font(config.ui_jp_font(), ["Yu Gothic", "MS Gothic", "Meiryo", "Noto Sans JP"])
        self.en_font = pick_font(config.ui_en_font(), ["Georgia", "Segoe UI", "Times New Roman", "Arial"])
        self.zh_font = pick_font("Microsoft YaHei UI", ["Microsoft YaHei", "微软雅黑", "Yu Gothic", "Meiryo", "MS Gothic", "SimSun"])
        self.ko_font = pick_font("Malgun Gothic", ["Yu Gothic", "Meiryo", "MS Gothic"])
        self.vi_font = pick_font("Segoe UI", ["Arial", "Tahoma", self.en_font])
        self.cache.enabled = config.use_cache()
        if self.cache.enabled and not self.cache.data:
            self.cache._load()
        self._engine = build_engine()
        self._engine_desc = describe_engine(self._engine)
        self.input_text.configure(font=(self.jp_font, max(9, int(self.base_size * self.left_scale))))
        self.preview_text.configure(font=(self.jp_font, max(9, int(self.base_size * self.preview_scale))))
        self._init_tags()
        self._on_preview_scale(self.preview_scale)
        self._render()
        self._update_engine_badge()
        self._update_recommendation()
        self._status("設定を保存しました（次回の変換から反映）", GREEN)

    def _show_glossary(self):
        if self._glossary_window is not None and self._glossary_window.winfo_exists():
            self._glossary_window.lift()
            return
        self._glossary_window = GlossaryDialog(self.root, self.glossary, self._on_glossary_saved)

    def _on_glossary_saved(self):
        self._sync_if_editing()
        self._status("用語集を保存しました（次回の変換から反映）", GREEN)
        if self.pairs:
            self._render()

    def _show_book(self):
        self._ensure_book_window()
        self._book_window.lift()

    def _on_book_loaded(self, new_book):
        self._sync_if_editing()
        self.book = new_book
        if self.pairs:
            self._render()
        self._status(f"本を読み込みました：{new_book.title}（{len(new_book.pages)} ページ）", GREEN)

    def _show_realtime(self):
        if self._realtime_win is not None and self._realtime_win.winfo_exists():
            self._realtime_win.lift()
            return
        win = tk.Toplevel(self.root)
        win.title("リアルタイム翻訳（旧モード）")
        win.geometry("820x720")
        self._realtime_win = win
        self._realtime = TranslatorApp(win)

    def _update_engine_badge(self):
        text = self._engine_desc
        if "未設定" in text:
            bg, fg = theme.RED_L, RED
        elif "Google" in text:
            bg, fg = theme.GREEN_L, GREEN
        else:
            bg, fg = theme.ACCENT_L, ACCENT
        self.engine_badge.configure(text="● " + text, bg=bg, fg=fg)

    def _on_root_destroy(self, event):
        if event.widget is not self.root:
            return
        for attr in ("_poll_job", "_page_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def _on_close(self):
        if self._busy and not messagebox.askyesno("終了", "翻訳中です。中止して終了しますか？", parent=self.root):
            return
        if self._cancel is not None:
            self._cancel.set()
        try:
            self._tts.shutdown()
        except Exception:
            pass
        try:
            self.cache.save()
        except OSError:
            pass
        self.root.destroy()
