"""录制前素材准备：把演示素材集中到干净的英文短路径。

用法（在 D:/桌面/翻译 下）：
    python 视频制作/prepare_recording.py
    python 视频制作/prepare_recording.py --dest D:/TW_demo
    python 视频制作/prepare_recording.py --dest D:/TW_demo --reset-history

做的事：
  1. 建立 D:/TW_demo（默认），复制 TW.exe / books / output / glossary / book.json
  2. 默认同时复制离线模型 models/（约 477MB），保证「离线 M2M100」演示可用
  3. 生成 saved/demo.tw.json（用于「保存 → 打开」演示）
  4. 清空 out/（只清空文件，不删目录）
  5. --reset-history：备份并清空 library.json（避免历史/收藏入镜）

注意：TW_デモ/TW.exe 不含离线模型；要拍离线段落，请用默认（从オフライン版复制）。
加 --light 可跳过模型，只录在线流程。

不会改动 TW_デモ 原目录；可重复执行（默认跳过已存在的大文件，--force 覆盖）。
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "TW_デモ"
OFFLINE = ROOT / "TW_v3.5_オフライン版"
PROJECT_FILE = ROOT / "TW_20261120-1205.tw.json"


def log(msg: str) -> None:
    print(f"[prep] {msg}")


def copy_file(src: Path, dst: Path, force: bool = False) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and not force:
        log(f"skip (exists): {dst}")
        return
    shutil.copy2(src, dst)
    log(f"copy: {src.name} -> {dst}")


def copy_tree(src: Path, dst: Path, force: bool = False) -> None:
    copied = skipped = 0
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        target = dst / f.relative_to(src)
        if target.exists() and not force:
            skipped += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, target)
        copied += 1
    log(f"models: copied={copied} skipped={skipped} -> {dst}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=r"D:\TW_demo", help="录制用素材目录")
    ap.add_argument("--force", action="store_true", help="覆盖已存在文件")
    ap.add_argument("--light", action="store_true", help="不复制离线模型（只录在线流程）")
    ap.add_argument("--reset-history", action="store_true", help="备份并清空 library.json")
    args = ap.parse_args()

    dest = Path(args.dest)
    if not DEMO.is_dir():
        log(f"找不到演示目录：{DEMO}")
        return 1

    dest.mkdir(parents=True, exist_ok=True)
    (dest / "out").mkdir(exist_ok=True)
    (dest / "saved").mkdir(exist_ok=True)

    # 1) 应用与演示素材（离线版 exe 与デモ版同一构建）
    exe_src = DEMO / "TW.exe" if args.light else OFFLINE / "TW.exe"
    if not exe_src.exists():
        exe_src = DEMO / "TW.exe"
    copy_file(exe_src, dest / "TW.exe", args.force)
    if not args.light:
        models_src = OFFLINE / "models"
        if models_src.is_dir():
            copy_tree(models_src, dest / "models", args.force)
        else:
            log(f"警告：找不到离线模型 {models_src}，离线段落需改用オフライン版目录拍摄")
    else:
        log("light: 跳过 models/（离线 M2M100 不可用）")

    for name in ("glossary.json", "book.json"):
        src = DEMO / name
        if src.exists():
            copy_file(src, dest / name, args.force)

    books_dst = dest / "books"
    books_dst.mkdir(exist_ok=True)
    for src in sorted((DEMO / "books").iterdir()):
        if src.is_file():
            copy_file(src, books_dst / src.name, args.force)

    out_dst = dest / "output"
    out_dst.mkdir(exist_ok=True)
    for src in sorted((DEMO / "output").iterdir()):
        if src.is_file():
            copy_file(src, out_dst / src.name, args.force)

    # 2) 预先保存的 .tw.json（サンプル 4 句）
    if PROJECT_FILE.exists():
        dst = dest / "saved" / "demo.tw.json"
        copy_file(PROJECT_FILE, dst, True)
        try:
            data = json.loads(dst.read_text(encoding="utf-8"))
            log(f"demo.tw.json: pairs={len(data.get('pairs', []))} direction={data.get('direction')}")
        except Exception as exc:  # noqa: BLE001
            log(f"警告：demo.tw.json 读取失败：{exc}")
    else:
        log("警告：找不到 TW_20261120-1205.tw.json（保存/打开演示需要它）")
        log("      可以在应用里用「サンプル」转换后，「保存」到 saved/demo.tw.json")

    # 3) 清空 out/
    removed = 0
    for f in (dest / "out").iterdir():
        if f.is_file():
            f.unlink()
            removed += 1
    log(f"out/: 已清理 {removed} 个文件")

    # 4) 历史/收藏（可选）
    lib = dest / "library.json"
    if args.reset_history:
        if lib.exists():
            backup_dir = ROOT / "视频制作" / "backup"
            backup_dir.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = backup_dir / f"library_{stamp}.json"
            shutil.copy2(lib, backup)
            lib.unlink()
            log(f"history: 已备份到 {backup} 并清空 library.json")
        else:
            log("history: library.json 不存在，无需清理")

    # 汇总
    print("\n" + "=" * 56)
    print(f"录制目录：{dest}")
    for p in sorted(dest.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(dest)}  ({p.stat().st_size:,} bytes)")
    print("=" * 56)
    print("接下来：")
    print(f"  1. 双击 {dest / 'TW.exe'}，过掉 SmartScreen")
    print("  2. 用「サンプル」和两本 EPUB 各转换一次（缓存热身）")
    print("  3. 设置 → 文字サイズ 20pt / 确认朗读有声")
    print("  4. 设置 → 翻译引擎 → オフライン M2M100 先切换一次（预热模型）")
    print("  5. 清掉历史与收藏（或用 --reset-history 重跑）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
