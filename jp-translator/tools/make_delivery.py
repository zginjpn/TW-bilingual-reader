r"""交付包生成：把「能直接交给客户的文件」组装到一个干净目录。

产出结构（客户只需双击 exe）：
    交付版/
    ├── TW.exe  ← 本体（Python 不要 / モデル・ランタイム不要）
    ├── 使用手順.txt
    ├── マニュアル.html
    └── logs/                   ← 起動時に自動生成

翻訳は内蔵 Google 翻訳（API キー不要）を使うため、同梱するのは exe と説明書だけ。

用法：
    python tools/make_delivery.py                       # 输出到 ..\jp-translator-交付版
    python tools/make_delivery.py --out D:\deliver --with-source

注意：只复制，不删除任何东西。
"""

import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

EXE_NAMES = ["TW.exe"]
SOURCE_FILES = [
    "main.py", "ui.py", "ui_wakuro.py", "config.py", "kana.py", "project.py",
    "docmodel.py", "glossary.py", "book.py", "engines.py", "export_pdf.py",
    "notes.py", "notes_ui.py", "a4sheet.py", "dialogs.py", "theme.py",
    "imageutil.py", "dnd.py", "export_word.py", "ebook.py", "library.py", "tts.py",
    "glossary.json", "book.json", "requirements.txt", "README.md",
]


def copy_tree(src, dst):
    os.makedirs(dst, exist_ok=True)
    n = 0
    for root, _dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target_dir = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(target_dir, exist_ok=True)
        for f in files:
            shutil.copy2(os.path.join(root, f), os.path.join(target_dir, f))
            n += 1
    return n


def link_or_copy(src, dst, hardlink=True):
    if os.path.exists(dst):
        return "skip"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if hardlink:
        try:
            os.link(src, dst)
            return "hardlink"
        except OSError:
            pass
    shutil.copy2(src, dst)
    return "copy"


def dir_size(path):
    total = 0
    for root, _d, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(ROOT), "jp-translator-交付版"))
    ap.add_argument("--with-source", action="store_true", help="源码も同梱（保守用）")
    ap.add_argument("--with-offline-model", action="store_true",
                    help="オフライン翻訳モデル（models/m2m100-418m-int8）も同梱")
    ap.add_argument("--no-hardlink", action="store_true")
    args = ap.parse_args()

    hardlink = not args.no_hardlink
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)

    # 1. exe
    exe = next((os.path.join(ROOT, n) for n in EXE_NAMES if os.path.exists(os.path.join(ROOT, n))), None)
    if not exe:
        print("[ERROR] exe が見つかりません。先に PyInstaller でビルドしてください:")
        print('        python -m PyInstaller --onefile --windowed --name "TW" main.py')
        return 1
    shutil.copy2(exe, os.path.join(out, os.path.basename(exe)))
    print(f"[exe] {os.path.basename(exe)}  ({os.path.getsize(exe)/1e6:.1f} MB)")

    # 2. 使用手順 + 用語集/本 + ログ置き場
    for extra in ["使用手順.txt", "マニュアル.html", "画面例.png", "画面例_電子書籍.png",
                  "納品物について.txt", "glossary.json", "book.json"]:
        p = os.path.join(ROOT, extra)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(out, extra))
            print(f"[doc/data] {extra}")
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)
    os.makedirs(os.path.join(out, "cache"), exist_ok=True)

    # 3. オフライン翻訳モデル（任意）
    if args.with_offline_model:
        model_src = os.path.join(ROOT, "models", "m2m100-418m-int8")
        model_dst = os.path.join(out, "models", "m2m100-418m-int8")
        if not os.path.isdir(model_src):
            print(f"[ERROR] オフラインモデルが見つかりません: {model_src}")
            return 1
        n = copy_tree(model_src, model_dst)
        print(f"[offline-model] {n} files ({dir_size(model_dst)/1e6:.1f} MB)")

    # 4. 源码（任意）
    if args.with_source:
        os.makedirs(os.path.join(out, "src"), exist_ok=True)
        for f in SOURCE_FILES:
            p = os.path.join(ROOT, f)
            if os.path.exists(p):
                shutil.copy2(p, os.path.join(out, "src", f))
        for d in ["tests", "tools"]:
            p = os.path.join(ROOT, d)
            if os.path.isdir(p):
                copy_tree(p, os.path.join(out, "src", d))
        print(f"[src] ソース同梱 ({dir_size(os.path.join(out,'src'))/1e6:.1f} MB)")

    print(f"\n交付版: {out}")
    print(f"合計:   {dir_size(out)/1e9:.2f} GB")
    print("客户機での操作: フォルダを置く → TW.exe をダブルクリック")
    return 0


if __name__ == "__main__":
    sys.exit(main())
