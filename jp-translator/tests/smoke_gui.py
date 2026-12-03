"""界面自检：真实创建 Tk 窗口，注入日语，等自动翻译出结果，然后自动关闭。

    python tests/smoke_gui.py

不需要人工操作；失败时返回非 0。窗口会短暂出现（约 2 秒）。
"""

import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui import TranslatorApp  # noqa: E402

SRC = "お客様のご要望に沿えるよう、最善を尽くしてまいります。"
TIMEOUT = 300.0


def wait_until(root, pred, timeout=TIMEOUT):
    t0 = time.time()
    while time.time() - t0 < timeout:
        root.update()
        if pred():
            return True
        time.sleep(0.05)
    return False


def main():
    root = tk.Tk()
    app = TranslatorApp(root)

    if not wait_until(root, lambda: "接続済み" in app.service_label.cget("text") or "接続できません" in app.service_label.cget("text"), timeout=TIMEOUT):
        print("FAIL: サービス状態が更新されない（モデルのロードが遅い可能性）")
        root.destroy()
        return 1
    print(f"[1] サービス状態: {app.service_label.cget('text')}")
    if "接続できません" in app.service_label.cget("text"):
        root.destroy()
        return 1

    # 注入日语 → 触发防抖自动翻译
    app.input_text.insert("1.0", SRC)
    app._on_input()
    if not wait_until(root, lambda: "翻訳完了" in app.status.cget("text") or "エラー" in app.status.cget("text")):
        print(f"FAIL: 時間内に結果が出ない (status={app.status.cget('text')})")
        root.destroy()
        return 1

    status = app.status.cget("text")
    original = app.original_text.cget("text")
    result = app.translated_text.cget("text")
    print(f"[2] 状态: {status}")
    print(f"[3] 原文: {original}")
    print(f"[4] 译文: {result}")

    ok = "翻訳完了" in status and result != "翻訳エラー" and any("\u4e00" <= c <= "\u9fff" for c in result)
    if not ok:
        print("FAIL: 訳文が異常")
        root.destroy()
        return 1

    # 言語切替で再翻訳されること（英語）
    app._switch_lang("en")
    if not wait_until(root, lambda: app.translated_text.cget("text") not in ("翻訳エラー", "（空）") and "翻訳完了" in app.status.cget("text"), timeout=20):
        print(f"FAIL: 言語切替後に再翻訳されない (status={app.status.cget('text')})")
        root.destroy()
        return 1
    print(f"[5] 切到 English: {app.translated_text.cget('text')}  ({app.status.cget('text')})")

    root.destroy()
    print("\nGUI スモークテスト合格")
    return 0


if __name__ == "__main__":
    sys.exit(main())
