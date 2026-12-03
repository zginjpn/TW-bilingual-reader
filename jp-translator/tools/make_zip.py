r"""把交付目录打成 zip（给 U 盘 / 客户）。

要点：
  - 模型 .gguf 已是压缩格式 → 用 STORE（不浪费 CPU，也快）；其余文件用 DEFLATE。
  - 日文/中文文件名带 UTF-8 标记，Windows 10/11 与 7-Zip 都能正确解压。
  - zip 内带一个顶层目录名（默认 = 源文件夹名），解压时不会把文件撒到桌面上。
  - 只读源目录，不删除任何东西。

用法：
    python tools/make_zip.py                                # 默认打 ..\jp-translator-交付版
    python tools/make_zip.py --src <目录> --out <zip路径>
"""

import argparse
import hashlib
import os
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_SRC = os.path.join(os.path.dirname(ROOT), "jp-translator-交付版")
DEFAULT_OUT = os.path.join(os.path.dirname(ROOT), "jp-translator-delivery.zip")

STORE_EXT = {".gguf", ".zip", ".7z", ".exe"}   # 已压缩或收益低的：直接存储


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_SRC)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--level", type=int, default=6, help="DEFLATE 压缩级别")
    ap.add_argument("--root", default="", help="zip 内の最上位フォルダ名（既定: src のフォルダ名）")
    args = ap.parse_args()

    src = os.path.abspath(args.src)
    out = os.path.abspath(args.out)
    root_in_zip = args.root or os.path.basename(src)
    if not os.path.isdir(src):
        print(f"[ERROR] 交付目录不存在: {src}")
        print("        先跑: python tools/make_delivery.py --with-source")
        return 1

    files = []
    for root, _dirs, names in os.walk(src):
        for n in sorted(names):
            p = os.path.join(root, n)
            files.append((p, os.path.relpath(p, src).replace("\\", "/")))
    total_raw = sum(os.path.getsize(p) for p, _ in files)
    print(f"[ZIP] {src}")
    print(f"      输出: {out}")
    print(f"      文件: {len(files)} 个 / {total_raw/1e9:.2f} GB")

    t0 = time.time()
    written = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=args.level, allowZip64=True) as z:
        for path, rel in files:
            ext = os.path.splitext(path)[1].lower()
            method = zipfile.ZIP_STORED if ext in STORE_EXT else zipfile.ZIP_DEFLATED
            z.write(path, arcname=f"{root_in_zip}/{rel}", compress_type=method)
            written += 1
            size = os.path.getsize(path)
            if size > 50_000_000:      # 大文件打一行进度，避免刷屏
                print(f"      + {rel}  ({size/1e9:.2f} GB, {'store' if method == zipfile.ZIP_STORED else 'deflate'})")
    dt = time.time() - t0
    zsize = os.path.getsize(out)

    h = hashlib.sha256()
    with open(out, "rb") as f:
        for chunk in iter(lambda: f.read(8 << 20), b""):
            h.update(chunk)

    print(f"\n[完成] {written} 文件, 用时 {dt:.0f}s")
    print(f"       zip 大小: {zsize/1e9:.2f} GB（原始 {total_raw/1e9:.2f} GB）")
    print(f"       SHA-256: {h.hexdigest()}")
    with open(out + ".sha256.txt", "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{h.hexdigest()}  {os.path.basename(out)}\n")
    print(f"       校验文件: {out}.sha256.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
