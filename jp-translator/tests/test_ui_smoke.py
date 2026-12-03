import os
import sys
import tempfile
import time
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config  # noqa: E402
import test_ebook  # noqa: E402
import ui_wakuro  # noqa: E402
from engines import M2M100Translator  # noqa: E402
from ui_wakuro import WakuroApp  # noqa: E402


class StubEngine:
    id = "stub-ui"
    supports_context = False
    use_glossary_tokens = True

    def ensure_ready(self):
        pass

    def translate_batch(self, texts, direction, contexts=None, hints=None):
        prefix = "EN " if direction == "ja-en" else "JA "
        return [prefix + t for t in texts]

    def describe(self):
        return "stub"


def _tk_available():
    try:
        r = tk.Tk()
        r.destroy()
        return True
    except tk.TclError:
        return False


@unittest.skipUnless(_tk_available(), "Tk display not available")
class TestUISmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.geometry("1200x820")
        cls.app = WakuroApp(cls.root)
        cls.app._engine = StubEngine()
        cls.app._engine_desc = "stub"
        cls.app.cache.enabled = False
        # テストでユーザーの履歴ファイルを汚さない
        cls.app.library.add_history = lambda *a, **k: None
        cls.tmp = tempfile.TemporaryDirectory()
        cls.epub_path = os.path.join(cls.tmp.name, "book.epub")
        test_ebook.make_epub(cls.epub_path)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except tk.TclError:
            pass
        cls.tmp.cleanup()

    def setUp(self):
        app = self.app
        app.mode_var.set("both")
        app.mode = "both"
        app.edit_var.set(False)
        app.edit_mode = False
        app.source_var.set("自動判定")
        app.target_var.set("English")
        app._refresh_target_options()
        app._update_direction_hint()
        app.preview_text.configure(state="normal")
        app._dirty = False
        app._last_report = []
        app._inserted_images = []
        app._render_units = None
        app.report_btn.pack_forget()
        app._set_input("円を直径で2つに分けると、それぞれの形は半円になります。アメリカのラストベルトは製造業の衰退を象徴しています。")
        app.convert()
        deadline = time.time() + 10
        while app._busy and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)
        for _ in range(5):
            self.root.update()

    def test_translate_and_render(self):
        self.assertEqual(len(self.app.pairs), 2)
        self.assertIn("Rust Belt", self.app.pairs[1]["target"])
        text = self.app.preview_text.get("1.0", "end")
        self.assertIn("半円", text)
        self.assertIn("semicircle", text)
        self.assertGreater(len(self.app._link_map), 0)

    def test_mode_switch(self):
        self.app.mode_var.set("ja")
        self.app._on_mode_change()
        self.root.update()
        text = self.app.preview_text.get("1.0", "end")
        self.assertIn("半円", text)
        self.assertNotIn("semicircle", text)
        self.app.mode_var.set("en")
        self.app._on_mode_change()
        self.root.update()
        text = self.app.preview_text.get("1.0", "end")
        self.assertNotIn("半円", text)
        self.assertIn("semicircle", text)

    def test_edit_sync(self):
        self.app.edit_var.set(True)
        self.app._toggle_edit()
        self.root.update()
        ranges = self.app.preview_text.tag_ranges("p0t")
        self.assertTrue(ranges)
        self.app.preview_text.delete("2.0", "2.end")
        self.app.preview_text.insert("2.0", "EDITED EN")
        self.app.edit_var.set(False)
        self.app._toggle_edit()
        self.root.update()
        self.assertEqual(self.app.pairs[0]["target"], "EDITED EN")

    def test_copy_sentence_from_context_menu(self):
        app = self.app
        app.edit_var.set(True)
        app._toggle_edit()
        self.root.update()
        text = app.preview_text
        app._menu_index = text.index("1.0")
        app._copy_sentence("s")
        self.assertEqual(self.root.clipboard_get(), app.pairs[0]["source"])
        self.assertTrue(text.tag_ranges("copy_hl"))
        self.assertIn("文字", app.status_label.cget("text"))
        app._menu_index = text.index("2.0")
        app._copy_sentence("t")
        self.assertEqual(self.root.clipboard_get(), app.pairs[0]["target"])
        app._menu_index = text.index("1.0")
        app._copy_sentence("both")
        copied = self.root.clipboard_get()
        self.assertIn(app.pairs[0]["source"], copied)
        self.assertIn(app.pairs[0]["target"], copied)
        app.edit_var.set(False)
        app._toggle_edit()
        self.root.update()

    def test_copy_blocked_in_read_mode(self):
        app = self.app
        app.edit_var.set(False)
        app._toggle_edit()
        self.root.update()
        app._menu_index = app.preview_text.index("1.0")
        app._copy_sentence("s")
        self.assertIn("編集", app.status_label.cget("text"))
        app._copy_display()
        self.assertIn("編集", app.status_label.cget("text"))

    def test_edit_copy_paste_selection(self):
        app = self.app
        app.edit_var.set(True)
        app._toggle_edit()
        self.root.update()
        text = app.preview_text
        text.tag_remove("sel", "1.0", "end")
        text.tag_add("sel", "2.0", "2.3")
        app._copy_display()
        self.assertEqual(self.root.clipboard_get(), text.get("2.0", "2.3"))
        self.assertTrue(text.tag_ranges("copy_hl"))
        self.assertIn("3文字", app.status_label.cget("text"))
        self.root.clipboard_clear()
        self.root.clipboard_append("AA" + chr(10) + "BB")
        text.mark_set("insert", "2.0")
        app._menu_paste()
        self.assertIn("AA BB", text.get("2.0", "2.end"))
        app.edit_var.set(False)
        app._toggle_edit()
        self.root.update()

    def test_input_view_copy_selection(self):
        app = self.app
        app._set_input("あいうえお")
        text = app.preview_text
        text.tag_add("sel", "1.0", "1.2")
        app._copy_display()
        self.assertEqual(self.root.clipboard_get(), "あい")

    def test_link_click(self):
        called = []
        original = self.app._open_book
        self.app._open_book = lambda info: called.append(info)
        try:
            link_tag = next(iter(self.app._link_map))
            ranges = self.app.preview_text.tag_ranges(link_tag)
            self.assertTrue(ranges)
            # マウス位置に依存しないよう、クリック位置をタグの先頭に固定する
            original_index = self.app._event_index
            self.app._event_index = lambda event: ranges[0]
            try:
                self.app._on_preview_click(SimpleNamespace(state=0))
            finally:
                self.app._event_index = original_index
            self.assertTrue(called)
        finally:
            self.app._open_book = original

    def test_offline_fallback_only_on_network_error(self):
        if not M2M100Translator.is_available():
            self.skipTest("offline model not installed")
        from unittest import mock
        with mock.patch.object(config, "engine_mode", return_value="auto"):
            fallback = WakuroApp._offline_fallback(
                object(), "Google 翻訳に接続できません。インターネット接続を確認してください。")
            self.assertIsInstance(fallback, M2M100Translator)
            self.assertIsNone(WakuroApp._offline_fallback(object(), "API キーが未設定です"))
            self.assertIsNone(WakuroApp._offline_fallback(M2M100Translator(), "接続できません"))

    def test_translate_falls_back_to_offline(self):
        from unittest import mock

        class Bad:
            id = "bad"
            supports_context = False
            use_glossary_tokens = False

            def translate_batch(self, *a, **k):
                raise ui_wakuro.EngineError(
                    "Google 翻訳に接続できません。インターネット接続を確認してください。")

        class Good:
            id = "good"
            supports_context = False
            use_glossary_tokens = False

            def translate_batch(self, texts, *a, **k):
                return ["OFFLINE " + t for t in texts]

            def describe(self):
                return "stub offline"

        app = self.app
        old = app._engine
        while True:
            try:
                app._queue.get_nowait()
            except Exception:
                break
        try:
            app._engine = Bad()
            doc = ui_wakuro.build_document("半円のテストです。", "ja-en")
            with mock.patch.object(WakuroApp, "_offline_fallback", return_value=Good()):
                result = app._translate_with_fallback(doc)
            self.assertEqual(result.pairs[0]["target"], "OFFLINE 半円のテストです。")
            ev = app._queue.get_nowait()
            self.assertEqual(ev[0], "engine_fallback")
            self.assertEqual(ev[2], "stub offline")
        finally:
            app._engine = old

    def test_inserted_image_units(self):
        app = self.app
        app._inserted_images = [
            {"data": b"\x89PNG test image", "name": "fig.png",
             "alt": "挿入図", "after": 0},
        ]
        app._rebuild_render_units()
        units = app._render_units or []
        self.assertEqual([u.get("type") for u in units],
                         ["pair", "image", "pair"])
        self.assertEqual(units[1].get("alt"), "挿入図")
        app._inserted_images = []
        app._render_units = None

    def test_target_language_selection(self):
        app = self.app
        app.source_var.set("日本語")
        app._on_source_change()
        self.assertEqual(len(app.target_combo["values"]), 7)
        self.assertNotIn("日本語", app.target_combo["values"])
        self.assertIn("Português", app.target_combo["values"])
        self.assertIn("Tiếng Việt", app.target_combo["values"])
        app.target_var.set("中文")
        app._on_target_change()
        app._set_input("半円のテストです。")
        app.convert()
        deadline = time.time() + 10
        while app._busy and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)
        for _ in range(5):
            self.root.update()
        self.assertEqual(app.doc.direction, "ja-zh")
        self.assertEqual(app.pairs[0]["source_lang"], "ja")
        self.assertEqual(app.pairs[0]["target_lang"], "zh")

    def test_single_page_translation_below_source(self):
        app = self.app
        self.assertIs(app.left_sheet, app.preview_sheet)
        self.assertIs(app.input_text, app.preview_text)
        self.assertEqual(app.doc_text.get("1.0", "1.end").strip(), app.pairs[0]["source"])
        self.assertEqual(app.doc_text.get("2.0", "2.end").strip(), app.pairs[0]["target"])
        self.assertIn("semicircle", app.doc_text.get("2.0", "2.end"))

    def test_click_translation_speaks(self):
        app = self.app
        app._link_map.clear()
        app._term_map.clear()
        called = []
        original = app._speak_pair
        app._speak_pair = lambda i, role="t": called.append(i)
        try:
            ranges = app.doc_text.tag_ranges("p0t")
            self.assertTrue(ranges)
            bbox = app.doc_text.bbox(ranges[0])
            self.assertTrue(bbox)
            event = SimpleNamespace(state=0, x=bbox[0] + 2, y=bbox[1] + 2)
            app._on_preview_click(event)
            self.assertEqual(called, [0])
        finally:
            app._speak_pair = original

    def test_click_translation_over_link_still_speaks(self):
        app = self.app
        called = []
        opened = []
        original_speak = app._speak_pair
        original_open = app._open_book
        app._speak_pair = lambda i, role="t": called.append(i)
        app._open_book = lambda info: opened.append(info)
        try:
            ranges = app.doc_text.tag_ranges("p0t")
            tag = "link_over_target_test"
            app._link_map[tag] = {"kind": "book", "page_id": "x", "keyword": "x"}
            app.doc_text.tag_add(tag, ranges[0], ranges[1])
            bbox = app.doc_text.bbox(ranges[0])
            event = SimpleNamespace(state=0, x=bbox[0] + 2, y=bbox[1] + 2)
            app._on_preview_click(event)
            self.assertEqual(called, [0])
            self.assertEqual(opened, [])
            # Ctrl+クリックは下線語を開く（従来どおり）
            app._on_preview_click(SimpleNamespace(state=4, x=bbox[0] + 2, y=bbox[1] + 2))
            self.assertEqual(len(opened), 1)
        finally:
            app._speak_pair = original_speak
            app._open_book = original_open

    def test_click_source_speaks(self):
        app = self.app
        app._link_map.clear()
        app._term_map.clear()
        called = []
        original = app._speak_pair
        app._speak_pair = lambda i, role="t": called.append((i, role))
        try:
            ranges = app.doc_text.tag_ranges("p0s")
            self.assertTrue(ranges)
            bbox = app.doc_text.bbox(ranges[0])
            self.assertTrue(bbox)
            event = SimpleNamespace(state=0, x=bbox[0] + 2, y=bbox[1] + 2)
            app._on_preview_click(event)
            self.assertEqual(called, [(0, "s")])
        finally:
            app._speak_pair = original

    def test_ebook_render_with_images(self):
        app = self.app
        book = ui_wakuro.load_book(self.epub_path)
        app.ebook = book
        app._source_text = (chr(10) * 2).join(b.text for b in book.blocks if b.kind == "text")
        app._start_ebook_translation(book)
        deadline = time.time() + 10
        while app._busy and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)
        for _ in range(5):
            self.root.update()
        self.assertEqual([u["type"] for u in app._render_units],
                         ["pair", "pair", "image", "pair", "pair", "image"])
        self.assertEqual(len(app._ebook_photos), 2)
        self.assertTrue(app.preview_text.dump("1.0", "end", image=True))
        # 電子書籍でも「編集」中は「この文の原文をコピー」が使える
        app.edit_var.set(True)
        app._toggle_edit()
        self.root.update()
        app._menu_index = app.preview_text.index("1.0")
        app._copy_sentence("s")
        self.assertEqual(self.root.clipboard_get(), app.pairs[0]["source"])
        app.edit_var.set(False)
        app._toggle_edit()
        self.root.update()
        # PDF にも画像が入る
        out = os.path.join(self.tmp.name, "book.pdf")
        ui_wakuro.build_pdf(out, app.pairs, "both", title="ebook", items=app._pdf_items())
        with open(out, "rb") as f:
            self.assertGreater(f.read().count(b"/Subtype /Image"), 0)

    def test_restore_input(self):
        app = self.app
        app._restore_input()
        self.assertEqual(app._view, "input")
        self.assertEqual(app.pairs, [])
        self.assertIn("半円", app.doc_text.get("1.0", "end"))

    def test_hiragana_button_in_input_view(self):
        app = self.app
        app._set_input("半円のテストです。")
        app._convert_source_to_hiragana()
        self.assertEqual(app.doc_text.get("1.0", "end").strip(),
                         "はんえんのてすとです。")
        self.assertIn("ひらがな", app.status_label.cget("text"))

    def test_hiragana_button_keeps_translation(self):
        app = self.app
        targets = [p["target"] for p in app.pairs]
        app._convert_source_to_hiragana()
        self.assertIn("えんをちょっけい", app.pairs[0]["source"])
        self.assertEqual([p["target"] for p in app.pairs], targets)

    def test_save_and_reopen_project_without_retranslate(self):
        app = self.app
        path = os.path.join(self.tmp.name, "saved.tw.json")
        old_save = ui_wakuro.filedialog.asksaveasfilename
        ui_wakuro.filedialog.asksaveasfilename = lambda **k: path
        try:
            app.save_translation()
        finally:
            ui_wakuro.filedialog.asksaveasfilename = old_save
        self.assertTrue(os.path.exists(path))
        self.assertIn("保存しました", app.status_label.cget("text"))

        expected = [dict(p) for p in app.pairs]
        app._set_input("別の原文です。")
        calls = []
        old_batch = app._engine.translate_batch
        app._engine.translate_batch = lambda *a, **k: calls.append(a) or []
        try:
            app._open_project(path)
        finally:
            app._engine.translate_batch = old_batch
        self.assertEqual(calls, [])
        self.assertEqual(app._view, "bilingual")
        self.assertEqual(app.pairs, expected)
        self.assertIn("再変換なし", app.status_label.cget("text"))

        # 開き直したページは、すぐクリック読み上げできる
        called = []
        old_speak = app._speak_pair
        app._speak_pair = lambda i, role="t": called.append((i, role))
        app._link_map.clear()
        app._term_map.clear()
        try:
            ranges = app.doc_text.tag_ranges("p0t")
            bbox = app.doc_text.bbox(ranges[0])
            event = SimpleNamespace(state=0, x=bbox[0] + 2, y=bbox[1] + 2)
            app._on_preview_click(event)
        finally:
            app._speak_pair = old_speak
        self.assertEqual(called, [(0, "t")])

    def test_insert_tiff_at_clicked_position_and_delete(self):
        app = self.app
        path = os.path.join(self.tmp.name, "scan.tif")
        first = Image.new("RGB", (120, 80), "red")
        second = Image.new("RGB", (120, 80), "blue")
        first.save(path, "TIFF", save_all=True, append_images=[second])

        # 2 番目の文の原文の上側をクリック → 「文1の後」が挿入位置
        ranges = app.doc_text.tag_ranges("p1s")
        bbox = app.doc_text.bbox(ranges[0])
        app._on_preview_click(SimpleNamespace(
            state=0, x=bbox[0] + 2, y=bbox[1] + 2))
        self.assertEqual(app._insert_after, 0)
        self.assertIsNotNone(app._caret_window)

        app._insert_image_files([path], app._current_insert_after())
        self.assertEqual(len(app._inserted_images), 2)
        self.assertEqual([i["after"] for i in app._inserted_images], [0, 0])
        inserted = [u for u in (app._render_units or [])
                    if u.get("source") == "inserted"]
        self.assertEqual(len(inserted), 2)
        self.assertTrue(app._image_tags)

        app._delete_inserted_image(inserted[0])
        self.assertEqual(len(app._inserted_images), 1)
        with mock.patch.object(ui_wakuro.messagebox, "askyesno", return_value=True):
            app._delete_all_images()
        self.assertEqual(app._inserted_images, [])
        self.assertFalse(app._image_tags)

    def test_clipboard_image_paste(self):
        app = self.app
        app._insert_after = 1
        with mock.patch.object(
                ui_wakuro.ImageGrab, "grabclipboard",
                return_value=Image.new("RGB", (80, 60), "blue")):
            ok = app._paste_image_from_clipboard()
        self.assertTrue(ok)
        self.assertEqual(len(app._inserted_images), 1)
        self.assertEqual(app._inserted_images[0]["after"], 1)
        self.assertEqual(app._inserted_images[0]["alt"], "")
        with mock.patch.object(ui_wakuro.messagebox, "askyesno", return_value=True):
            app._delete_all_images()
        self.assertEqual(app._inserted_images, [])

    def test_settings_shows_company_contacts(self):
        from dialogs import SettingsDialog
        dlg = SettingsDialog(self.root, lambda: None)
        try:
            dlg.update_idletasks()
            self.assertEqual(len(dlg.nb.tabs()), 3)
            texts = []

            def walk(widget):
                try:
                    text = widget.cget("text")
                    if text:
                        texts.append(str(text))
                except Exception:
                    pass
                for child in widget.winfo_children():
                    walk(child)

            walk(dlg)
            joined = chr(10).join(texts)
            self.assertIn("LCC株式会社", joined)
            self.assertIn("https://www.lcc-japan.co.jp/", joined)
            self.assertIn("toshi10@lcc-japan.co.jp", joined)
            self.assertIn("zhu@lcc-japan.co.jp", joined)
        finally:
            dlg.destroy()

    def test_pdf_export(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "out.pdf")
            old_save = ui_wakuro.filedialog.asksaveasfilename
            old_ask = ui_wakuro.messagebox.askyesno
            old_open = ui_wakuro.open_pdf
            ui_wakuro.filedialog.asksaveasfilename = lambda **k: path
            ui_wakuro.messagebox.askyesno = lambda *a, **k: False
            ui_wakuro.open_pdf = lambda p: None
            try:
                self.app.export_pdf()
            finally:
                ui_wakuro.filedialog.asksaveasfilename = old_save
                ui_wakuro.messagebox.askyesno = old_ask
                ui_wakuro.open_pdf = old_open
            self.assertTrue(os.path.exists(path))
            self.assertGreater(os.path.getsize(path), 1000)


if __name__ == "__main__":
    unittest.main()
