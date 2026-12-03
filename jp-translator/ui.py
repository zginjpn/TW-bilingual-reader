"""リアルタイム翻訳ウィンドウ（内蔵 Google 翻訳）。

入力停止 0.7 秒で自動翻訳する。設計上の要点:
  1. リクエスト番号ガード：遅れて返ってきた古い結果で新しい訳文を上書きしない。
  2. ワーカースレッドはキューにイベントを入れるだけ。ウィジェット操作はすべて
     メインスレッド（Tk のスレッド制約を守るため）。
"""

import queue
import threading
import time
import tkinter as tk

import config
import theme
from config import DEBOUNCE_MS
from engines import GoogleWebTranslator

PLACEHOLDER_SRC = "ここに入力した日本語が表示されます"
PLACEHOLDER_DST = "翻訳結果がここに表示されます"

FONT_UI = "Yu Gothic UI"
FONT_JP = "Yu Gothic UI"
FONT_ZH = "Microsoft YaHei UI"   # 中国語訳は簡体字グリフのフォントで表示

FONT_VI = "Segoe UI"       # ベトナム語の声調記号に対応

LANG_KEYS = [k for k in config.WAKURO_LANG_ORDER if k != "ja"]
DEFAULT_TARGET = config.DEFAULT_LANG if config.DEFAULT_LANG in LANG_KEYS else "en"


class TranslatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("リアルタイム翻訳（内蔵 Google 翻訳）")
        self.root.geometry("780x660")
        self.root.minsize(640, 520)
        self.root.configure(bg=theme.BG)

        self.engine = GoogleWebTranslator()
        self.current_lang = DEFAULT_TARGET
        self.timer = None
        self.last_text = ""
        self.request_id = 0
        self.queue = queue.Queue()

        self._build_ui()
        self.root.bind("<Destroy>", self._on_destroy, add="+")
        self._poll_job = self.root.after(50, self._poll_queue)

    # ---------------------------------------------------------------- UI 構築
    def _build_ui(self):
        tk.Label(
            self.root, text="日本語 → リアルタイム翻訳（内蔵 Google 翻訳）",
            font=(FONT_UI, 15, "bold"), bg=theme.BG, fg=theme.INK,
        ).pack(pady=(16, 8))

        self.service_label = tk.Label(
            self.root, text="内蔵 Google 翻訳 — API キー不要（インターネット接続を使用）",
            font=(FONT_UI, 9), bg=theme.BG, fg=theme.MUTED, anchor="w",
        )
        self.service_label.pack(fill="x", padx=22)

        self.input_text = tk.Text(
            self.root, height=4, font=(FONT_JP, 16), wrap="word",
            relief="solid", bd=1, undo=True,
        )
        self.input_text.pack(fill="x", padx=20, pady=(6, 8))
        self.input_text.bind("<KeyRelease>", self._on_input)
        self.input_text.bind("<Control-Return>", lambda e: (self._do_translate(), "break")[1])

        lang_frame = tk.Frame(self.root, bg=theme.BG)
        lang_frame.pack(fill="x", padx=20, pady=(0, 8))
        self.lang_buttons = {}
        for key in LANG_KEYS:
            btn = tk.Button(
                lang_frame, text=config.lang_label(key), font=(FONT_UI, 11),
                relief="solid", bd=1, padx=12, pady=4, bg=theme.CARD, fg=theme.INK,
                command=lambda k=key: self._switch_lang(k),
            )
            btn.pack(side="left", padx=3, pady=3)
            self.lang_buttons[key] = btn
        self._highlight_lang(self.current_lang)

        tk.Label(
            self.root, text="日本語原文", font=(FONT_UI, 10),
            bg=theme.BG, fg=theme.MUTED, anchor="w",
        ).pack(fill="x", padx=22)
        self.original_text = tk.Label(
            self.root, text=PLACEHOLDER_SRC, font=(FONT_JP, 18),
            bg=theme.CARD, fg=theme.MUTED, wraplength=710, justify="left", anchor="w",
            relief="solid", bd=1, padx=14, pady=12,
        )
        self.original_text.pack(fill="x", padx=20, pady=(2, 8))

        self.translated_label = tk.Label(
            self.root, text=self._dst_title(self.current_lang), font=(FONT_UI, 10),
            bg=theme.BG, fg=theme.MUTED, anchor="w",
        )
        self.translated_label.pack(fill="x", padx=22)
        self.translated_text = tk.Label(
            self.root, text=PLACEHOLDER_DST, font=(FONT_ZH, 18),
            bg=theme.CARD, fg=theme.MUTED, wraplength=710, justify="left", anchor="w",
            relief="solid", bd=1, padx=14, pady=12,
        )
        self.translated_text.pack(fill="x", padx=20, pady=(2, 8))

        self.status = tk.Label(
            self.root, text="", font=(FONT_UI, 10), bg=theme.BG, fg=theme.MUTED,
        )
        self.status.pack(pady=(2, 10))

    @staticmethod
    def _dst_title(key):
        return f"{config.lang_label(key)}訳"

    @staticmethod
    def _dst_font(key):
        if config.lang_google(key).startswith("zh"):
            return FONT_ZH
        if key == "vi":
            return FONT_VI
        return FONT_JP

    # ---------------------------------------------------------------- イベントループ
    def _on_destroy(self, event):
        if event.widget is self.root and getattr(self, "_poll_job", None):
            try:
                self.root.after_cancel(self._poll_job)
            except tk.TclError:
                pass
            self._poll_job = None

    def _poll_queue(self):
        """メインスレッドでワーカーのイベントを処理する。"""
        try:
            while True:
                ev = self.queue.get_nowait()
                if ev[0] == "result":
                    self._show_result(ev[1], ev[2], ev[3])
                elif ev[0] == "error":
                    self._show_error(ev[1], ev[2], ev[3])
        except queue.Empty:
            pass
        self._poll_job = self.root.after(50, self._poll_queue)

    # ---------------------------------------------------------------- 言語切替
    def _highlight_lang(self, key):
        for k, btn in self.lang_buttons.items():
            if k == key:
                btn.configure(bg=theme.ACCENT, fg="white", relief="flat")
            else:
                btn.configure(bg=theme.CARD, fg=theme.INK, relief="solid")

    def _switch_lang(self, key):
        self.current_lang = key
        self._highlight_lang(key)
        self.translated_label.configure(text=self._dst_title(key))
        self.translated_text.configure(font=(self._dst_font(key), 18))
        if self.input_text.get("1.0", "end").strip():
            self.last_text = ""            # 言語を変えたら同じ原文でも翻訳し直す
            self._do_translate()

    # ---------------------------------------------------------------- 入力
    def _on_input(self, _event=None):
        text = self.input_text.get("1.0", "end").strip()

        if not text:
            self.original_text.configure(text=PLACEHOLDER_SRC, fg=theme.MUTED)
            self.translated_text.configure(text=PLACEHOLDER_DST, fg=theme.MUTED)
            self.status.configure(text="")
            self.last_text = ""
            return

        self.original_text.configure(text=text, fg=theme.INK)
        if text == self.last_text:
            return
        if self.timer:
            self.root.after_cancel(self.timer)
        self.timer = self.root.after(DEBOUNCE_MS, self._do_translate)

    # ---------------------------------------------------------------- 翻訳
    def _do_translate(self):
        text = self.input_text.get("1.0", "end").strip()
        if not text:
            return
        self.last_text = text
        self.request_id += 1
        rid = self.request_id
        target = self.current_lang
        self.status.configure(text="翻訳中…", fg=theme.ACCENT)

        def worker():
            t0 = time.perf_counter()
            try:
                out = self.engine.translate_batch([text], f"ja-{target}")
                result = (out[0] if out else "").strip()
                self.queue.put(("result", rid, result, time.perf_counter() - t0))
            except Exception as e:                     # noqa: BLE001 - UI 側で必ず受け止める
                self.queue.put(("error", rid, str(e), time.perf_counter() - t0))

        threading.Thread(target=worker, daemon=True).start()

    def _show_result(self, rid, result, dt):
        if rid != self.request_id:                     # 古い結果は捨てる
            return
        self.translated_text.configure(text=result or "（空）", fg=theme.INK)
        self.status.configure(text=f"翻訳完了  {dt:.2f}s", fg=theme.GREEN)

    def _show_error(self, rid, msg, dt):
        if rid != self.request_id:
            return
        self.translated_text.configure(text="翻訳エラー", fg=theme.RED)
        self.status.configure(text=f"エラー：{msg.splitlines()[0][:120]}  ({dt:.2f}s)", fg=theme.RED)
