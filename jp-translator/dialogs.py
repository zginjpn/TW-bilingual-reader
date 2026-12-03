"""設定・用語集・本・用語レポートのダイアログ。"""

from __future__ import annotations

import copy
import datetime as _dt
import os
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk
from urllib.parse import quote

import config
import dnd
import imageutil
import theme
from book import Book, Page
from engines import build_engine, describe_engine
from glossary import Entry, Glossary

FONT_UI = theme.FONT_UI


def _ui_font(size=10, bold=False):
    return (FONT_UI, size, "bold") if bold else (FONT_UI, size)


def image_position_choices(pairs):
    """画像を挿入できる位置の一覧（表示文字列, after 値）を返す。

    after = -1 は本文の先頭、after = i は「文 i+1 の直後」。
    """
    values = ["先頭（本文の前）"]
    afters = [-1]
    for i, pair in enumerate(pairs or []):
        text = (pair.get("source") or "").replace(chr(10), " ").strip()
        if len(text) > 30:
            text = text[:30] + "…"
        label = f"文 {i + 1} の後"
        if text:
            label += f"：{text}"
        if i == len(pairs) - 1:
            label += "（末尾）"
        values.append(label)
        afters.append(i)
    return values, afters


def _make_link_label(parent, text, url, font=None, **kw):
    """クリックで URL / mailto: を開くラベル。"""
    label = tk.Label(
        parent, text=text, bg=theme.BG, fg=theme.ACCENT,
        font=font or _ui_font(9), cursor="hand2", anchor="w", **kw,
    )
    label.bind("<Button-1>", lambda _e: webbrowser.open(url))
    label.bind("<Enter>", lambda _e: label.configure(fg=theme.ACCENT_D))
    label.bind("<Leave>", lambda _e: label.configure(fg=theme.ACCENT))
    return label


class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self.title("設定")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=theme.BG)
        self.on_saved = on_saved

        self.engine_var = tk.StringVar(value=config.engine_mode())
        self._offline_available = config.offline_model_available()
        self.size_var = tk.IntVar(value=config.ui_font_size())
        self.jp_font_var = tk.StringVar(value=config.ui_jp_font())
        self.en_font_var = tk.StringVar(value=config.ui_en_font())
        self.cache_var = tk.BooleanVar(value=config.use_cache())
        self.notes_var = tk.BooleanVar(value=config.pdf_include_notes())
        self.tts_var = tk.BooleanVar(value=config.tts_enabled())
        self.tts_online_var = tk.BooleanVar(value=config.tts_online())
        self.tts_rate_var = tk.IntVar(value=config.tts_rate())

        body = tk.Frame(self, bg=theme.BG, padx=18, pady=14)
        body.pack(fill="both", expand=True)

        self.nb = ttk.Notebook(body)
        self.nb.pack(fill="both", expand=True)
        tab_engine = tk.Frame(self.nb, bg=theme.BG, padx=8, pady=8)
        tab_view = tk.Frame(self.nb, bg=theme.BG, padx=8, pady=8)
        tab_about = tk.Frame(self.nb, bg=theme.BG, padx=8, pady=8)
        self.nb.add(tab_engine, text="翻訳")
        self.nb.add(tab_view, text="表示・音声")
        self.nb.add(tab_about, text="このアプリについて")

        eng = ttk.LabelFrame(tab_engine, text="翻訳エンジン")
        eng.pack(fill="x", pady=(0, 10))
        tk.Label(eng, text="翻訳エンジン（ネットがないときはオフライン）",
                 bg=theme.BG, fg=theme.INK, font=_ui_font(10, bold=True),
                 anchor="w").pack(fill="x", padx=10, pady=(8, 2))
        choices = [
            ("auto", "自動（オンライン優先 / オフライン時は M2M100）"),
            ("google", "内蔵 Google 翻訳（インターネット接続が必要）"),
            ("offline", "オフライン M2M100（ネット接続不要・モデル同梱時）"),
        ]
        for value, text in choices:
            rb = tk.Radiobutton(
                eng, text=text, variable=self.engine_var, value=value,
                command=self._update_engine_info, bg=theme.BG, fg=theme.INK,
                activebackground=theme.BG, activeforeground=theme.INK,
                selectcolor=theme.CARD, anchor="w", font=_ui_font(9),
                padx=2, pady=1,
            )
            rb.pack(fill="x", padx=12)
            if value == "offline" and not self._offline_available:
                rb.configure(state="disabled", fg=theme.MUTED)
        self.engine_info = tk.Label(
            eng, text="", bg=theme.BG, fg=theme.INK_SOFT, font=_ui_font(8),
            anchor="w", wraplength=620, justify="left",
        )
        self.engine_info.pack(fill="x", padx=10, pady=(4, 2))
        model_text = ("オフラインモデル: 検出済み（" + config.offline_model_dir() + "）"
                      if self._offline_available else
                      "オフラインモデル: 未配置（軽量版ではオフライン翻訳は使えません）")
        tk.Label(eng, text=model_text, bg=theme.BG,
                 fg=theme.GREEN if self._offline_available else theme.MUTED,
                 font=_ui_font(8), anchor="w", wraplength=620,
                 justify="left").pack(fill="x", padx=10)
        row2 = tk.Frame(eng, bg=theme.BG)
        row2.pack(fill="x", padx=10, pady=(6, 8))
        ttk.Button(row2, text="接続 / 翻訳テスト", command=self._test_engine).pack(side="left")
        self.test_label = tk.Label(row2, text="", bg=theme.BG, fg=theme.INK_SOFT,
                                   font=_ui_font(8), anchor="w")
        self.test_label.pack(side="left", padx=8, fill="x", expand=True)
        self._update_engine_info()

        disp = ttk.LabelFrame(tab_view, text="表示 / 印刷")
        disp.pack(fill="x", pady=(0, 10))
        row = tk.Frame(disp, bg=theme.BG)
        row.pack(fill="x", padx=10, pady=5)
        tk.Label(row, text="文字サイズ (pt)", bg=theme.BG, font=_ui_font(9)).pack(side="left")
        ttk.Spinbox(row, from_=10, to=28, width=5, textvariable=self.size_var).pack(side="left", padx=6)
        tk.Label(row, text="日本語フォント", bg=theme.BG, font=_ui_font(9)).pack(side="left", padx=(12, 0))
        self.jp_combo = ttk.Combobox(row, textvariable=self.jp_font_var, width=16)
        self.jp_combo.pack(side="left", padx=4)
        tk.Label(row, text="English", bg=theme.BG, font=_ui_font(9)).pack(side="left", padx=(8, 0))
        self.en_combo = ttk.Combobox(row, textvariable=self.en_font_var, width=16)
        self.en_combo.pack(side="left", padx=4)
        try:
            from tkinter import font as tkfont
            fams = sorted(set(tkfont.families()))
            self.jp_combo["values"] = fams
            self.en_combo["values"] = fams
        except tk.TclError:
            pass

        ttk.Checkbutton(disp, text="翻訳結果をキャッシュする（同じ文の再翻訳を速くする）",
                        variable=self.cache_var).pack(anchor="w", padx=10, pady=2)
        ttk.Checkbutton(disp, text="図版ノートを PDF の最終ページに含める",
                        variable=self.notes_var).pack(anchor="w", padx=10, pady=(2, 8))

        voice = ttk.LabelFrame(tab_view, text="音声読み上げ (TTS)")
        voice.pack(fill="x", pady=(0, 10))
        ttk.Checkbutton(voice, text="原文・訳文をクリックしたら読み上げる",
                        variable=self.tts_var).pack(anchor="w", padx=10, pady=(5, 2))
        ttk.Checkbutton(voice, text="その言語の音声が無い場合はオンライン音声を使う",
                        variable=self.tts_online_var).pack(anchor="w", padx=10, pady=2)
        row = tk.Frame(voice, bg=theme.BG)
        row.pack(fill="x", padx=10, pady=(2, 7))
        tk.Label(row, text="読み上げ速度", bg=theme.BG, font=_ui_font(9)).pack(side="left")
        ttk.Spinbox(row, from_=-10, to=10, width=5, textvariable=self.tts_rate_var).pack(side="left", padx=6)
        tk.Label(row, text="（-10 = 遅い / 0 = 標準 / 10 = 速い）", bg=theme.BG,
                 fg=theme.MUTED, font=_ui_font(8)).pack(side="left")
        tk.Label(voice, text="日本語音声が無い PC では、オンライン音声（Google）を使用します。"
                             "オフラインにしたい場合はこのチェックを外してください。",
                 bg=theme.BG, fg=theme.MUTED, font=_ui_font(8), wraplength=620,
                 justify="left").pack(fill="x", padx=10, pady=(0, 6))

        self._build_about_tab(tab_about)

        tk.Label(body, text="※ 上級者向け: 環境変数 GOOGLE_TRANSLATE_API_KEY を設定すると Google Cloud Translation を使います。",
                 bg=theme.BG, fg=theme.MUTED, font=_ui_font(8), wraplength=620, justify="left").pack(fill="x")

        btns = tk.Frame(body, bg=theme.BG)
        btns.pack(fill="x", pady=(12, 0))
        ttk.Button(btns, text="保存", command=self._save).pack(side="right", padx=4)
        ttk.Button(btns, text="キャンセル", command=self.destroy).pack(side="right", padx=4)

    def _build_about_tab(self, parent):
        """開発元・連絡先を表示するタブ。"""
        head = tk.Frame(parent, bg=theme.BG)
        head.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(head, text=f"{config.APP_NAME}  v{config.APP_VERSION}", bg=theme.BG,
                 fg=theme.INK, font=_ui_font(16, bold=True), anchor="w").pack(side="left")
        tk.Label(head, text="  Bilingual Reader & Word Processor", bg=theme.BG,
                 fg=theme.MUTED, font=_ui_font(9), anchor="w").pack(side="left", pady=(6, 0))

        box = ttk.LabelFrame(parent, text="開発・お問い合わせ")
        box.pack(fill="x", padx=2, pady=(6, 8))

        self._about_row(box, "会社名 / ホームページ",
                        f"{config.COMPANY_NAME}   {config.COMPANY_URL}",
                        config.COMPANY_URL)
        self._about_row(box, "社長メールアドレス",
                        config.PRESIDENT_EMAIL, "mailto:" + config.PRESIDENT_EMAIL,
                        copy_text=config.PRESIDENT_EMAIL)
        self._about_row(box, "開発担当メールアドレス",
                        config.DEVELOPER_EMAIL, "mailto:" + config.DEVELOPER_EMAIL,
                        copy_text=config.DEVELOPER_EMAIL)

        tk.Label(box, text="不具合・ご要望・導入のご相談は、開発担当までご連絡ください。",
                 bg=theme.BG, fg=theme.MUTED, font=_ui_font(8), anchor="w",
                 wraplength=600, justify="left").pack(fill="x", padx=12, pady=(4, 8))

        self.contact_status = tk.Label(parent, text="", bg=theme.BG, fg=theme.GREEN,
                                       font=_ui_font(8), anchor="w")
        self.contact_status.pack(fill="x", padx=12, pady=(0, 4))

    def _about_row(self, parent, label, value, url=None, copy_text=None):
        row = tk.Frame(parent, bg=theme.BG)
        row.pack(fill="x", padx=12, pady=4)
        tk.Label(row, text=label, bg=theme.BG, fg=theme.INK_SOFT,
                 font=_ui_font(9), width=20, anchor="w").pack(side="left")
        if url:
            link = _make_link_label(row, value, url, font=_ui_font(9))
            link.pack(side="left", fill="x", expand=True)
        else:
            tk.Label(row, text=value, bg=theme.BG, fg=theme.INK,
                     font=_ui_font(9), anchor="w").pack(side="left", fill="x", expand=True)
        if copy_text:
            theme.FlatButton(
                row, text="コピー", variant="ghost", font=_ui_font(8),
                padx=8, pady=2,
                command=lambda t=copy_text: self._copy_contact(t),
            ).pack(side="right", padx=(8, 0))

    def _copy_contact(self, text):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.contact_status.configure(text=f"コピーしました：{text}")
        except tk.TclError:
            pass

    def _update_engine_info(self):
        mode = self.engine_var.get()
        if mode == "offline":
            msg = ("M2M100 をこの PC 内で実行します。ネット接続は不要です。"
                   "翻訳品質は Google より低く、初回だけモデル読み込みに数秒かかります。")
        elif mode == "google":
            msg = "Google 翻訳の Web サービスを使います。インターネット接続が必要です。"
        else:
            msg = ("起動時にネット接続を確認し、オンラインなら Google、"
                   "オフラインなら M2M100 を使います。")
        if not self._offline_available:
            msg += "\n※ オフラインモデルが未配置のため、オフライン翻訳は選べません。"
        self.engine_info.configure(text=msg)

    def _test_engine(self):
        mode = self.engine_var.get()
        if mode == "offline" and not self._offline_available:
            self.test_label.configure(text="失敗: オフラインモデルが未配置です", fg=theme.RED)
            return
        self.test_label.configure(text="テスト中…", fg=theme.INK_SOFT)

        def worker():
            try:
                tr = build_engine(mode)
                out = tr.translate_batch(["こんにちは"], "ja-en")
                msg = f"OK（{describe_engine(tr)}）: " + (out[0][:60] if out else "(empty)")
                color = theme.GREEN
            except Exception as e:
                msg = "失敗: " + str(e).splitlines()[0][:90]
                color = theme.RED
            try:
                self.after(0, lambda: self.test_label.configure(text=msg, fg=color))
            except (tk.TclError, RuntimeError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _save(self):
        try:
            size = max(10, min(28, int(self.size_var.get())))
        except (TypeError, ValueError, tk.TclError):
            size = 16
        try:
            tts_rate = max(-10, min(10, int(self.tts_rate_var.get())))
        except (TypeError, ValueError, tk.TclError):
            tts_rate = 0
        try:
            engine_mode = self.engine_var.get()
            if engine_mode == "offline" and not self._offline_available:
                messagebox.showwarning("設定", "オフラインモデルが見つかりません。", parent=self)
                return
            config.save_local_config({
                "engine_mode": engine_mode,
                "font_size": size,
                "jp_font": self.jp_font_var.get().strip() or "MS Gothic",
                "en_font": self.en_font_var.get().strip() or "Segoe UI",
                "use_cache": 1 if self.cache_var.get() else 0,
                "pdf_include_notes": 1 if self.notes_var.get() else 0,
                "tts_enabled": 1 if self.tts_var.get() else 0,
                "tts_online": 1 if self.tts_online_var.get() else 0,
                "tts_rate": tts_rate,
            })
        except OSError as e:
            messagebox.showerror("設定", f"設定を保存できません：{e}", parent=self)
            return
        self.on_saved()
        self.destroy()


def _image_position_text(pairs, after):
    """after 値から「先頭 / 文Nの後 / 末尾」の説明を作る。"""
    if not pairs:
        return "先頭"
    try:
        after = int(after)
    except (TypeError, ValueError):
        after = -1
    if after < 0:
        return "先頭"
    if after >= len(pairs) - 1:
        return f"文 {len(pairs)} の後（末尾）"
    return f"文 {after + 1} の後"


class ImageInsertDialog(tk.Toplevel):
    """画像を挿入する位置とファイルを選ぶダイアログ。

    位置は「マウスでクリックした場所」が既定。必要ならこの画面で変更できる。
    """

    def __init__(self, parent, pairs, default_after=-1, initial_files=None):
        super().__init__(parent)
        self.title("画像を挿入")
        self.transient(parent)
        self.configure(bg=theme.BG)
        self.geometry("780x610")
        self.minsize(680, 540)
        self.result = None
        self.files = []
        self._drop_targets = []

        body = tk.Frame(self, bg=theme.BG, padx=16, pady=12)
        body.pack(fill="both", expand=True)
        self.body = body

        tk.Label(body, text="画像を挿入", bg=theme.BG, fg=theme.INK,
                 font=_ui_font(14, bold=True), anchor="w").pack(fill="x")
        tk.Label(body, text="PNG / JPEG / TIFF（複数ページ可）/ WEBP / BMP / GIF などに対応しています。",
                 bg=theme.BG, fg=theme.MUTED, font=_ui_font(8), anchor="w",
                 wraplength=720, justify="left").pack(fill="x", pady=(2, 8))

        files_box = ttk.LabelFrame(body, text="画像ファイル")
        files_box.pack(fill="both", expand=True, pady=(0, 8))
        inner = tk.Frame(files_box, bg=theme.BG)
        inner.pack(fill="both", expand=True, padx=8, pady=6)
        lb_frame = tk.Frame(inner, bg=theme.BG)
        lb_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(
            lb_frame, height=7, bg=theme.CARD, fg=theme.INK, relief="flat",
            selectbackground="#2e7d32", selectforeground="#ffffff",
            font=_ui_font(9), activestyle="none",
        )
        sb = ttk.Scrollbar(lb_frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.listbox.bind("<Delete>", lambda _e: self._remove_selected())

        row = tk.Frame(inner, bg=theme.BG)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="ファイルを追加...", command=self._choose_files).pack(side="left")
        ttk.Button(row, text="選択を削除", command=self._remove_selected).pack(side="left", padx=6)
        tk.Label(row, text="この画面に画像をドラッグ＆ドロップしても追加できます",
                 bg=theme.BG, fg=theme.MUTED, font=_ui_font(8)).pack(side="left", padx=8)

        pos_box = ttk.LabelFrame(body, text="挿入位置")
        pos_box.pack(fill="x", pady=(0, 8))
        prow = tk.Frame(pos_box, bg=theme.BG)
        prow.pack(fill="x", padx=10, pady=8)
        tk.Label(prow, text="挿入位置", bg=theme.BG, fg=theme.INK_SOFT,
                 font=_ui_font(9)).pack(side="left")
        self.position_values, self.position_afters = image_position_choices(pairs)
        try:
            idx = self.position_afters.index(int(default_after))
        except (TypeError, ValueError):
            idx = 0
        self.position_var = tk.StringVar(value=self.position_values[idx])
        self.position_combo = ttk.Combobox(
            prow, textvariable=self.position_var, values=self.position_values,
            state="readonly", width=58, font=_ui_font(9),
        )
        self.position_combo.current(idx)
        self.position_combo.pack(side="left", fill="x", expand=True, padx=8)
        tk.Label(pos_box, text="※ 本文をクリックすると、その場所が既定の挿入位置になります。"
                              "コピーした画像は、本文で Ctrl+V でも貼り付けられます。",
                 bg=theme.BG, fg=theme.MUTED, font=_ui_font(8), anchor="w",
                 wraplength=700, justify="left").pack(
                     fill="x", padx=12, pady=(0, 6))

        btns = tk.Frame(body, bg=theme.BG)
        btns.pack(fill="x", pady=(6, 0))
        ttk.Button(btns, text="キャンセル", command=self.destroy).pack(side="right", padx=4)
        theme.FlatButton(btns, text="挿入", command=self._insert,
                         variant="primary", font=_ui_font(10, bold=True),
                         padx=18, pady=6).pack(side="right", padx=4)

        if initial_files:
            self.add_files(initial_files)
        self.after(120, self._enable_drop)

    def _enable_drop(self):
        try:
            if not self.winfo_exists():
                return
            self._drop_targets = [
                dnd.enable_file_drop(self, self._on_drop),
                dnd.enable_file_drop(self.body, self._on_drop),
                dnd.enable_file_drop(self.listbox, self._on_drop),
            ]
        except Exception:
            self._drop_targets = []

    def _on_drop(self, paths, _x, _y, _widget):
        self.add_files(paths)

    def _refresh(self):
        self.listbox.delete(0, "end")
        for path in self.files:
            name = os.path.basename(path)
            try:
                n = os.path.getsize(path)
            except OSError:
                n = 0
            if n >= 1024 * 1024:
                size = f"{n / (1024 * 1024):.1f} MB"
            elif n >= 1024:
                size = f"{n / 1024:.0f} KB"
            else:
                size = f"{n} B"
            self.listbox.insert("end", f"{name}    {size}")

    def add_files(self, paths):
        paths = imageutil.merge_paths(paths or [])
        if not paths:
            return
        bad = []
        added = 0
        for path in paths:
            if not imageutil.is_image_file(path):
                bad.append(os.path.basename(path))
                continue
            if path in self.files:
                continue
            self.files.append(path)
            added += 1
        self._refresh()
        if bad:
            messagebox.showwarning(
                "画像を挿入",
                "次のファイルは画像として読み込めませんでした：\n" + "\n".join(bad[:8]),
                parent=self,
            )
        if added:
            self.listbox.see("end")

    def _choose_files(self):
        paths = filedialog.askopenfilenames(
            parent=self, title="画像を選択",
            filetypes=imageutil.image_filetypes(),
        )
        if paths:
            self.add_files(paths)

    def _remove_selected(self):
        sel = list(self.listbox.curselection())
        for i in reversed(sel):
            if 0 <= i < len(self.files):
                del self.files[i]
        self._refresh()

    def _insert(self):
        if not self.files:
            messagebox.showwarning("画像を挿入", "画像ファイルを追加してください。", parent=self)
            return
        idx = self.position_combo.current()
        if idx < 0 or idx >= len(self.position_afters):
            idx = 0
        self.result = (list(self.files), self.position_afters[idx])
        self.destroy()


class ImagePositionDialog(tk.Toplevel):
    """挿入済み画像の位置を変更する小さなダイアログ。"""

    def __init__(self, parent, pairs, current_after=-1, title="画像の位置を変更"):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=theme.BG)
        self.result = None

        body = tk.Frame(self, bg=theme.BG, padx=18, pady=14)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=title, bg=theme.BG, fg=theme.INK,
                 font=_ui_font(12, bold=True), anchor="w").pack(fill="x", pady=(0, 8))

        self.values, self.afters = image_position_choices(pairs)
        try:
            idx = self.afters.index(int(current_after))
        except (TypeError, ValueError):
            idx = 0
        self.var = tk.StringVar(value=self.values[idx])
        combo = ttk.Combobox(body, textvariable=self.var, values=self.values,
                             state="readonly", width=58, font=_ui_font(9))
        combo.current(idx)
        combo.pack(fill="x", pady=(0, 12))

        btns = tk.Frame(body, bg=theme.BG)
        btns.pack(fill="x")
        ttk.Button(btns, text="キャンセル", command=self.destroy).pack(side="right", padx=4)
        theme.FlatButton(btns, text="変更", command=self._ok, variant="primary",
                         font=_ui_font(10, bold=True), padx=16, pady=5).pack(
                             side="right", padx=4)

    def _ok(self):
        idx = self.position_combo_index()
        self.result = self.afters[idx]
        self.destroy()

    def position_combo_index(self):
        for i, value in enumerate(self.values):
            if value == self.var.get():
                return i
        return 0


class ImageManagerDialog(tk.Toplevel):
    """本文に挿入した画像の一覧。削除・位置変更ができる。"""

    def __init__(self, parent, images, pairs, on_changed, on_insert=None):
        super().__init__(parent)
        self.title("挿入した画像")
        self.transient(parent)
        self.configure(bg=theme.BG)
        self.geometry("820x470")
        self.minsize(640, 380)
        self.images = images
        self.pairs = pairs
        self.on_changed = on_changed
        self.on_insert = on_insert

        body = tk.Frame(self, bg=theme.BG, padx=14, pady=12)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="挿入した画像", bg=theme.BG, fg=theme.INK,
                 font=_ui_font(13, bold=True), anchor="w").pack(fill="x")
        tk.Label(body, text="右クリックでも画像を削除・移動できます。",
                 bg=theme.BG, fg=theme.MUTED, font=_ui_font(8), anchor="w").pack(
                     fill="x", pady=(2, 8))

        frame = tk.Frame(body, bg=theme.BG)
        frame.pack(fill="both", expand=True)
        cols = ("no", "name", "position", "size")
        self.tree = ttk.Treeview(frame, columns=cols, show="headings", height=12)
        for col, label, width, anchor in [
            ("no", "#", 44, "center"), ("name", "ファイル名", 330, "w"),
            ("position", "挿入位置", 210, "w"), ("size", "サイズ", 100, "e"),
        ]:
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, anchor=anchor)
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda _e: self._move())

        btns = tk.Frame(body, bg=theme.BG)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="画像を追加...", command=self._add).pack(side="left")
        ttk.Button(btns, text="削除", command=self._delete).pack(side="left", padx=6)
        ttk.Button(btns, text="位置変更", command=self._move).pack(side="left")
        ttk.Button(btns, text="閉じる", command=self.destroy).pack(side="right")
        self._fill()

    def _selected_index(self):
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except (TypeError, ValueError):
            return None

    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        for i, img in enumerate(self.images):
            try:
                after = int(img.get("after", -1))
            except (TypeError, ValueError):
                after = -1
            self.tree.insert("", "end", iid=str(i), values=(
                i + 1, img.get("name", "") or "(画像)",
                _image_position_text(self.pairs, after),
                imageutil.describe_size(img.get("data") or b""),
            ))
        if not self.images:
            self.tree.insert("", "end", values=(
                "", "（まだ画像がありません。右クリックまたは「画像 ▾」から挿入できます）",
                "", "",
            ))

    def _delete(self):
        idx = self._selected_index()
        if idx is None or idx >= len(self.images):
            return
        name = self.images[idx].get("name", "") or "この画像"
        if not messagebox.askyesno("画像を削除", f"「{name}」を削除しますか？", parent=self):
            return
        del self.images[idx]
        self.on_changed()
        self._fill()

    def _move(self):
        idx = self._selected_index()
        if idx is None or idx >= len(self.images):
            return
        img = self.images[idx]
        try:
            after = int(img.get("after", -1))
        except (TypeError, ValueError):
            after = -1
        dlg = ImagePositionDialog(self, self.pairs, after, title="画像の位置を変更")
        self.wait_window(dlg)
        if dlg.result is None:
            return
        img["after"] = dlg.result
        self.on_changed()
        self._fill()
        try:
            self.tree.selection_set(str(idx))
        except tk.TclError:
            pass

    def _add(self):
        if self.on_insert:
            self.on_insert()


class GlossaryDialog(tk.Toplevel):
    def __init__(self, parent, glossary: Glossary, on_saved):
        super().__init__(parent)
        self.title("用語集 — Rust Belt 型の誤訳を防ぐ")
        self.transient(parent)
        self.geometry("980x620")
        self.configure(bg=theme.BG)
        self.glossary = glossary
        self.work = Glossary(copy.deepcopy(glossary.entries), glossary.path)
        self.on_saved = on_saved
        self.dirty = False

        top = tk.Frame(self, bg=theme.BG, padx=12, pady=8)
        top.pack(fill="both", expand=True)
        cols = ("source", "target", "direction", "case", "wrong")
        self.tree = ttk.Treeview(top, columns=cols, show="headings", height=12)
        for c, label, w in [
            ("source", "原語", 190), ("target", "指定訳語", 190),
            ("direction", "方向", 80), ("case", "大小文字", 70), ("wrong", "既知の誤訳", 300),
        ]:
            self.tree.heading(c, text=label)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        form = ttk.LabelFrame(top, text="用語の追加 / 編集")
        form.pack(fill="x", pady=(8, 0))
        row1 = tk.Frame(form, bg=theme.BG)
        row1.pack(fill="x", padx=8, pady=4)
        self.source_var = tk.StringVar()
        self.target_var = tk.StringVar()
        self.dir_var = tk.StringVar(value="ja-en")
        self.case_var = tk.BooleanVar(value=False)
        self.wrong_var = tk.StringVar()
        self.note_var = tk.StringVar()
        tk.Label(row1, text="原語", bg=theme.BG, font=_ui_font(9)).pack(side="left")
        ttk.Entry(row1, textvariable=self.source_var, width=22).pack(side="left", padx=4)
        tk.Label(row1, text="→ 指定訳語", bg=theme.BG, font=_ui_font(9)).pack(side="left")
        ttk.Entry(row1, textvariable=self.target_var, width=22).pack(side="left", padx=4)
        tk.Label(row1, text="方向", bg=theme.BG, font=_ui_font(9)).pack(side="left")
        ttk.Combobox(row1, textvariable=self.dir_var, values=["ja-en", "en-ja", "both"],
                     width=8, state="readonly").pack(side="left", padx=4)
        ttk.Checkbutton(row1, text="大小文字を区別", variable=self.case_var).pack(side="left", padx=6)

        row2 = tk.Frame(form, bg=theme.BG)
        row2.pack(fill="x", padx=8, pady=4)
        tk.Label(row2, text="既知の誤訳 (カンマ区切り)", bg=theme.BG, font=_ui_font(9)).pack(side="left")
        ttk.Entry(row2, textvariable=self.wrong_var, width=42).pack(side="left", padx=4)
        tk.Label(row2, text="メモ", bg=theme.BG, font=_ui_font(9)).pack(side="left")
        ttk.Entry(row2, textvariable=self.note_var, width=30).pack(side="left", padx=4)

        btns = tk.Frame(form, bg=theme.BG)
        btns.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(btns, text="追加", command=self._add).pack(side="left", padx=3)
        ttk.Button(btns, text="更新", command=self._update).pack(side="left", padx=3)
        ttk.Button(btns, text="削除", command=self._delete).pack(side="left", padx=3)
        self.status = tk.Label(btns, text="", bg=theme.BG, fg=theme.GREEN, font=_ui_font(9))
        self.status.pack(side="left", padx=10)
        ttk.Button(btns, text="保存", command=self._save).pack(side="right", padx=3)
        ttk.Button(btns, text="閉じる", command=self._close).pack(side="right", padx=3)
        self._refresh()

    def _refresh(self):
        self.tree.delete(*self.tree.get_children())
        for e in self.work.entries:
            self.tree.insert("", "end", values=(
                e.source, e.target, e.direction, "する" if e.case_sensitive else "",
                ", ".join(e.wrong),
            ))

    def _selected_index(self):
        sel = self.tree.selection()
        return self.tree.index(sel[0]) if sel else None

    def _on_select(self, _event=None):
        idx = self._selected_index()
        if idx is None or idx >= len(self.work.entries):
            return
        e = self.work.entries[idx]
        self.source_var.set(e.source)
        self.target_var.set(e.target)
        self.dir_var.set(e.direction)
        self.case_var.set(e.case_sensitive)
        self.wrong_var.set(", ".join(e.wrong))
        self.note_var.set(e.note)

    def _form_entry(self):
        return Entry(
            source=self.source_var.get().strip(),
            target=self.target_var.get().strip(),
            direction=self.dir_var.get() or "both",
            case_sensitive=bool(self.case_var.get()),
            wrong=[w.strip() for w in self.wrong_var.get().split(",") if w.strip()],
            note=self.note_var.get().strip(),
        )

    def _add(self):
        e = self._form_entry()
        if not e.source or not e.target:
            messagebox.showwarning("用語集", "原語と指定訳語を入力してください。", parent=self)
            return
        self.work.add(e)
        self.dirty = True
        self._refresh()
        self.status.configure(text="追加しました（保存を押してください）")

    def _update(self):
        idx = self._selected_index()
        if idx is None:
            return
        e = self._form_entry()
        if not e.source or not e.target:
            return
        self.work.replace_at(idx, e)
        self.dirty = True
        self._refresh()
        self.status.configure(text="更新しました（保存を押してください）")

    def _delete(self):
        idx = self._selected_index()
        if idx is None:
            return
        if not messagebox.askyesno("用語集", "この用語を削除しますか？", parent=self):
            return
        self.work.remove_at(idx)
        self.dirty = True
        self._refresh()
        self.status.configure(text="削除しました（保存を押してください）")

    def _save(self):
        try:
            self.glossary.entries = self.work.entries
            self.glossary.save()
        except OSError as e:
            messagebox.showerror("用語集", f"保存できません：{e}", parent=self)
            return
        self.dirty = False
        self.status.configure(text="保存しました")
        self.on_saved()

    def _close(self):
        if self.dirty and not messagebox.askyesno("用語集", "変更を保存せずに閉じますか？", parent=self):
            return
        self.destroy()


class BookWindow(tk.Toplevel):
    """「自分の本」— ページ一覧 + 本文 + Google 検索。"""

    def __init__(self, parent, book: Book, on_book_loaded=None):
        super().__init__(parent)
        self.title("私の本")
        self.geometry("940x660")
        self.configure(bg=theme.BG)
        self.book = book
        self.on_book_loaded = on_book_loaded
        self._pages = list(book.pages)

        left = tk.Frame(self, bg=theme.BG, padx=10, pady=10)
        left.pack(side="left", fill="y")
        self.search_var = tk.StringVar()
        ent = ttk.Entry(left, textvariable=self.search_var, width=24)
        ent.pack(fill="x", pady=(0, 6))
        ent.bind("<KeyRelease>", lambda e: self._refresh_list())
        self.listbox = tk.Listbox(left, width=28, height=24, font=_ui_font(10),
                                  activestyle="none", exportselection=False,
                                  bg=theme.CARD, fg=theme.INK,
                                  selectbackground=theme.ACCENT_L,
                                  selectforeground=theme.INK,
                                  highlightthickness=0, relief="flat", bd=0)
        self.listbox.pack(fill="y", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        ttk.Button(left, text="本を読み込む (JSON)", command=self._load_book).pack(fill="x", pady=(6, 2))
        ttk.Button(left, text="Google で検索", command=self._google_selected).pack(fill="x", pady=2)

        right = tk.Frame(self, bg=theme.CARD, padx=18, pady=14)
        right.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        self.title_label = tk.Label(right, text="", bg=theme.CARD, fg=theme.INK,
                                    font=_ui_font(16, True), anchor="w", justify="left")
        self.title_label.pack(fill="x")
        self.body_text = tk.Text(right, wrap="word", font=_ui_font(11), bg=theme.CARD, fg=theme.INK,
                                 relief="flat", bd=0, padx=0, pady=8)
        self.body_text.pack(fill="both", expand=True)
        self.body_text.configure(state="disabled")
        self._refresh_list()

    def _refresh_list(self):
        q = self.search_var.get().strip()
        self._pages = self.book.search(q) if q else list(self.book.pages)
        self.listbox.delete(0, "end")
        for p in self._pages:
            self.listbox.insert("end", p.title)
        if self._pages:
            self.listbox.selection_set(0)
            self._show(self._pages[0])

    def _on_select(self, _event=None):
        sel = self.listbox.curselection()
        if sel and sel[0] < len(self._pages):
            self._show(self._pages[sel[0]])

    def _show(self, page: Page):
        self.title_label.configure(text=page.title)
        self.body_text.configure(state="normal")
        self.body_text.delete("1.0", "end")
        self.body_text.insert("1.0", page.body)
        self.body_text.configure(state="disabled")

    def show_page(self, page_id: str) -> bool:
        page = self.book.by_id(page_id)
        if not page:
            return False
        if page not in self._pages:
            self.search_var.set("")
            self._refresh_list()
        try:
            idx = self._pages.index(page)
        except ValueError:
            return False
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(idx)
        self.listbox.see(idx)
        self._show(page)
        self.lift()
        return True

    def _google_selected(self):
        sel = self.listbox.curselection()
        keyword = self._pages[sel[0]].title if sel and sel[0] < len(self._pages) else self.search_var.get()
        if keyword:
            webbrowser.open("https://www.google.com/search?hl=ja&q=" + quote(keyword))

    def _load_book(self):
        path = filedialog.askopenfilename(parent=self, title="本の JSON を選択",
                                          filetypes=[("JSON", "*.json"), ("すべて", "*.*")])
        if not path:
            return
        try:
            new_book = Book.load(path)
        except Exception as e:
            messagebox.showerror("本", f"読み込めません：{e}", parent=self)
            return
        self.book = new_book
        if self.on_book_loaded:
            self.on_book_loaded(new_book)
        self._refresh_list()
        messagebox.showinfo("本", f"「{new_book.title}」を読み込みました（{len(new_book.pages)} ページ）。", parent=self)


class TermPopup(tk.Toplevel):
    """用語の意味 + 本のページ + Google。"""

    def __init__(self, parent, entry, on_edit=None, on_book=None, page=None):
        super().__init__(parent)
        self.title("用語")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=theme.BG)
        body = tk.Frame(self, bg=theme.BG, padx=18, pady=14)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=f"{entry.source}  →  {entry.target}", bg=theme.BG,
                 font=_ui_font(14, True), anchor="w").pack(fill="x")
        if entry.note:
            tk.Label(body, text=entry.note, bg=theme.BG, fg=theme.INK_SOFT, font=_ui_font(10),
                     wraplength=460, justify="left", anchor="w").pack(fill="x", pady=(6, 0))
        if entry.wrong:
            tk.Label(body, text="既知の誤訳: " + ", ".join(entry.wrong), bg=theme.BG,
                     fg=theme.GOLD, font=_ui_font(9), wraplength=460, justify="left",
                     anchor="w").pack(fill="x", pady=(4, 0))
        btns = tk.Frame(body, bg=theme.BG)
        btns.pack(fill="x", pady=(12, 0))
        if page is not None:
            ttk.Button(btns, text="本のページを開く",
                       command=lambda: (on_book and on_book(page.id), self.destroy())).pack(side="left", padx=3)
        ttk.Button(btns, text="Google で検索",
                   command=lambda: webbrowser.open("https://www.google.com/search?hl=ja&q=" + quote(entry.source))
                   ).pack(side="left", padx=3)
        if on_edit:
            ttk.Button(btns, text="用語集を編集",
                       command=lambda: (on_edit(), self.destroy())).pack(side="left", padx=3)
        ttk.Button(btns, text="閉じる", command=self.destroy).pack(side="right", padx=3)


class GlossaryReportDialog(tk.Toplevel):
    """用語が訳文に反映されなかった文の一覧（品質ゲート）。"""

    def __init__(self, parent, missing, on_edit=None):
        super().__init__(parent)
        self.title("用語チェック — 未反映の用語")
        self.geometry("900x480")
        self.configure(bg=theme.BG)
        body = tk.Frame(self, bg=theme.BG, padx=12, pady=10)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="原文に用語があるのに、訳文に指定訳語が見つからなかった文です。",
                 bg=theme.BG, fg=theme.INK_SOFT, font=_ui_font(9), anchor="w").pack(fill="x")
        cols = ("sid", "source", "target", "sentence")
        self.tree = ttk.Treeview(body, columns=cols, show="headings", height=16)
        for c, label, w in [("sid", "文", 50), ("source", "原語", 130),
                            ("target", "指定訳語", 150), ("sentence", "原文", 520)]:
            self.tree.heading(c, text=label)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, pady=6)
        for row in missing:
            self.tree.insert("", "end", values=(
                row.get("sid", 0) + 1, row.get("source", ""), row.get("target", ""), row.get("sentence", ""),
            ))
        btns = tk.Frame(body, bg=theme.BG)
        btns.pack(fill="x")
        if on_edit:
            ttk.Button(btns, text="用語集を編集", command=lambda: (on_edit(), self.destroy())).pack(side="left")
        ttk.Button(btns, text="閉じる", command=self.destroy).pack(side="right")


class LibraryDialog(tk.Toplevel):
    """履歴とお気に入りの一覧（Google 翻訳の履歴 / 保存済みの相当）。"""

    def __init__(self, parent, library, on_restore):
        super().__init__(parent)
        self.title("履歴とお気に入り")
        self.transient(parent)
        self.geometry("780x540")
        self.minsize(620, 420)
        self.configure(bg=theme.BG)
        self.library = library
        self.on_restore = on_restore

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=12, pady=(10, 6))
        self.nb = nb

        self.hist = self._make_tree(nb, "履歴")
        self.fav = self._make_tree(nb, "お気に入り")

        btns = tk.Frame(self, bg=theme.BG)
        btns.pack(fill="x", padx=12, pady=(0, 10))
        ttk.Button(btns, text="復元", command=self._restore).pack(side="left")
        ttk.Button(btns, text="削除", command=self._delete).pack(side="left", padx=6)
        ttk.Button(btns, text="全削除", command=self._clear).pack(side="left")
        ttk.Button(btns, text="閉じる", command=self.destroy).pack(side="right")
        tk.Label(btns, text="ダブルクリックでも復元できます", bg=theme.BG, fg=theme.MUTED,
                 font=_ui_font(8)).pack(side="right", padx=10)

        self.hist.bind("<Double-1>", lambda e: self._restore())
        self.fav.bind("<Double-1>", lambda e: self._restore())
        self._fill()

    def _make_tree(self, parent, label):
        tab = tk.Frame(parent, bg=theme.BG)
        parent.add(tab, text=label)
        frame = tk.Frame(tab, bg=theme.BG)
        frame.pack(fill="both", expand=True, padx=6, pady=6)
        tree = ttk.Treeview(frame, columns=("time", "dir", "title"),
                            show="headings", height=12)
        for col, text, width in (("time", "日時", 110), ("dir", "方向", 90),
                                 ("title", "内容", 480)):
            tree.heading(col, text=text)
            tree.column(col, width=width, anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        return tree

    @staticmethod
    def _fmt_time(ts) -> str:
        try:
            return _dt.datetime.fromtimestamp(int(ts)).strftime("%m-%d %H:%M")
        except (TypeError, ValueError, OSError):
            return ""

    def _fill(self):
        self._hist_entries = list(self.library.data.get("history", []))
        self._fav_entries = list(self.library.data.get("favorites", []))
        for tree in (self.hist, self.fav):
            for item in tree.get_children():
                tree.delete(item)
        for i, entry in enumerate(self._hist_entries):
            self.hist.insert("", "end", iid=f"h{i}",
                             values=(self._fmt_time(entry.get("ts")),
                                     entry.get("direction", ""),
                                     entry.get("title", "")))
        for i, entry in enumerate(self._fav_entries):
            self.fav.insert("", "end", iid=f"f{i}",
                            values=(self._fmt_time(entry.get("ts")),
                                    entry.get("direction", ""),
                                    entry.get("title", "")))
        if not self._hist_entries:
            self.hist.insert("", "end", values=("", "", "（履歴はまだありません）"))
        if not self._fav_entries:
            self.fav.insert("", "end", values=("", "", "（お気に入りはまだありません）"))

    def _current(self):
        fav = self.nb.index("current") == 1
        tree = self.fav if fav else self.hist
        selection = tree.selection()
        if not selection:
            return None, None, None
        key = str(selection[0])
        prefix = "f" if fav else "h"
        if not key.startswith(prefix):
            return None, None, None
        try:
            idx = int(key[1:])
        except ValueError:
            return None, None, None
        entries = self._fav_entries if fav else self._hist_entries
        if idx < 0 or idx >= len(entries):
            return None, None, None
        return ("favorite" if fav else "history"), entries[idx], tree

    def _restore(self):
        kind, entry, _tree = self._current()
        if not entry:
            messagebox.showinfo("履歴とお気に入り", "復元する項目を選んでください。", parent=self)
            return
        self.on_restore(kind, entry)
        self.destroy()

    def _delete(self):
        kind, entry, _tree = self._current()
        if not entry:
            return
        if kind == "favorite":
            self.library.remove_favorite(entry.get("sig"))
        else:
            self.library.remove_history(entry.get("ts"))
        self._fill()

    def _clear(self):
        fav = self.nb.index("current") == 1
        what = "お気に入り" if fav else "履歴"
        if not messagebox.askyesno(what, f"{what}をすべて削除しますか？", parent=self):
            return
        if fav:
            self.library.clear_favorites()
        else:
            self.library.clear_history()
        self._fill()
