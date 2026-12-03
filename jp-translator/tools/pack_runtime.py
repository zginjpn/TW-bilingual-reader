"""交付打包：把 llama.cpp runtime 与模型复制进项目目录（runtime/ + models/）。

交付包从此自包含，不再引用开发机上的任何路径。

用法（开发机执行一次）：
    python tools/pack_runtime.py --runtime "D:\\...\\llama-cpp-b10941" --model "D:\\...\\xxx.gguf"
    python tools/pack_runtime.py --check          # 只看当前项目是否已自带

说明：
  - 只复制 llama-server 运行必需的文件（exe + dll），不复制 .zip/.log 等杂物。
  - 目标文件已存在时默认跳过（加 --force 覆盖），不删除任何东西。
"""

import argparse
import glob
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUNTIME_DIR = os.path.join(ROOT, "runtime")
MODELS_DIR = os.path.join(ROOT, "models")

KEEP_EXT = {".exe", ".dll"}
KEEP_NAME_PREFIX = ("ggml", "llama", "mtmd")
SKIP_NAME = {"llama-bench.exe", "llama-cli.exe", "llama-gguf.exe", "llama-gguf-split.exe",
             "llama-perplexity.exe", "llama-quantize.exe", "llama-tokenize.exe", "llama-embedding.exe",
             "llama-tts.exe", "llama-mtmd-cli.exe", "llama-gemma3-cli.exe", "llama-server-impl.dll"}


def copy_runtime(src, force=False):
    if not os.path.isdir(src):
        print(f"[ERROR] runtime 目录不存在: {src}")
        return 1
    os.makedirs(RUNTIME_DIR, exist_ok=True)
    copied = skipped = 0
    for name in sorted(os.listdir(src)):
        path = os.path.join(src, name)
        if not os.path.isfile(path):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext not in KEEP_EXT:
            continue
        if name in SKIP_NAME:
            continue
        if ext == ".exe" and not name.startswith(("llama-server", "ggml")):
            continue
        dst = os.path.join(RUNTIME_DIR, name)
        if os.path.exists(dst) and not force:
            skipped += 1
            continue
        shutil.copy2(path, dst)
        copied += 1
    size = sum(os.path.getsize(os.path.join(RUNTIME_DIR, f)) for f in os.listdir(RUNTIME_DIR))
    print(f"[runtime] 复制 {copied} 个文件（跳过 {skipped} 个已存在）→ {RUNTIME_DIR}  ({size/1e6:.1f} MB)")
    return 0


def copy_model(src, force=False):
    if not os.path.isfile(src):
        print(f"[ERROR] 模型文件不存在: {src}")
        return 1
    os.makedirs(MODELS_DIR, exist_ok=True)
    dst = os.path.join(MODELS_DIR, os.path.basename(src))
    if os.path.exists(dst) and not force:
        print(f"[model] 已存在，跳过: {dst}")
        return 0
    shutil.copy2(src, dst)
    print(f"[model] {os.path.getsize(dst)/1e9:.2f} GB → {dst}")
    return 0


def check():
    exes = glob.glob(os.path.join(RUNTIME_DIR, "llama-server*"))
    ggufs = glob.glob(os.path.join(MODELS_DIR, "*.gguf"))
    print(f"runtime/: {exes if exes else '空'}")
    print(f"models/:  {[os.path.basename(g) for g in ggufs] if ggufs else '空'}")
    if ggufs:
        size = sum(os.path.getsize(g) for g in ggufs)
        print(f"model 合计: {size/1e9:.2f} GB")
    return 0 if (exes and ggufs) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runtime", help="llama.cpp 构建目录（含 llama-server.exe）")
    ap.add_argument("--model", help="模型 GGUF 路径")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    if args.check:
        return check()
    if not args.runtime and not args.model:
        ap.print_help()
        return 1
    rc = 0
    if args.runtime:
        rc |= copy_runtime(args.runtime, args.force)
    if args.model:
        rc |= copy_model(args.model, args.force)
    print()
    check()
    return rc


if __name__ == "__main__":
    sys.exit(main())
