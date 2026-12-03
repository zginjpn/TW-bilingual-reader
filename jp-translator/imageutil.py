"""画像ファイルの読み込みと形式変換。

TW の本文に貼り付ける画像は、画面 / PDF / Word のどれでも同じように
表示できるよう、読み込み時に PNG（または JPEG）へ正規化する。

対応形式は Pillow が読めるもの（PNG / JPEG / TIFF / WEBP / BMP / GIF /
ICO / TGA / PCX / JPEG2000 など）。TIFF の複数ページは、すべてのページを
別々の画像として返す。
"""

from __future__ import annotations

import datetime as _dt
import io
import os
from typing import Iterable

from PIL import Image, ImageOps

# 埋め込み画像の最大辺（px）。A4 印刷でも十分な解像度に抑えて、
# .tw.json が巨大になりすぎないようにする。
MAX_IMAGE_DIM = 2400
JPEG_QUALITY = 90

# Pillow が読み込める代表的な画像拡張子。
# （.pdf / .eps などは「画像の挿入」には向かないので除外する）
IMAGE_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp",
    ".bmp", ".dib", ".gif", ".tif", ".tiff", ".ico",
    ".tga", ".pcx", ".ppm", ".pgm", ".pnm", ".pbm",
    ".jp2", ".j2k", ".jpx", ".jpf", ".ras", ".sgi",
    ".xbm", ".dds", ".avif", ".heic", ".heif",
)


def available_extensions():
    """この Pillow が実際に開ける拡張子だけを返す。"""
    try:
        registered = Image.registered_extensions()
    except Exception:
        registered = {}
    return tuple(ext for ext in IMAGE_EXTENSIONS if ext in registered)


def image_filetypes():
    """ファイル選択ダイアログ用の filetypes。"""
    exts = available_extensions() or IMAGE_EXTENSIONS
    patterns = " ".join("*" + ext for ext in exts)
    return [
        ("画像（PNG / JPEG / TIFF / WEBP / BMP / GIF など）", patterns),
        ("TIFF", "*.tif *.tiff"),
        ("すべてのファイル", "*.*"),
    ]


def looked_like_image(path: str) -> bool:
    """拡張子から画像ファイルらしいか（実際に開けるかは is_image_file で確認）。"""
    ext = os.path.splitext(path or "")[1].lower()
    return ext in IMAGE_EXTENSIONS


def is_image_file(path: str) -> bool:
    """Pillow で画像として開けるか。巨大画像でもヘッダーだけ確認する。"""
    try:
        with Image.open(path) as img:
            img.verify()
        return True
    except Exception:
        return False


def _fmt_size(data: bytes) -> str:
    n = len(data)
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n} B"


def _prepare_frame(frame: Image.Image, source_format: str) -> tuple[bytes, str]:
    """1 フレームを PNG / JPEG に正規化して (data, ext) を返す。"""
    frame = ImageOps.exif_transpose(frame)
    frame.load()

    has_alpha = (
        frame.mode in ("RGBA", "LA")
        or (frame.mode == "P" and "transparency" in frame.info)
    )

    # 16bit / 32bit / CMYK / パレットなどを、表示・印刷できる 8bit にそろえる。
    if frame.mode.startswith("I;16") or frame.mode == "I":
        lo, hi = frame.getextrema()
        if hi > 255:
            scale = 255.0 / hi if hi else 1.0
            frame = frame.point(lambda v: v * scale).convert("L")
        else:
            frame = frame.convert("L")
    elif frame.mode == "F":
        lo, hi = frame.getextrema()
        hi = hi or 1.0
        frame = frame.point(lambda v: v * (255.0 / hi)).convert("L")
    elif frame.mode == "CMYK":
        frame = frame.convert("RGB")
    elif frame.mode in ("1", "L"):
        frame = frame.convert("L")
    elif frame.mode == "P":
        frame = frame.convert("RGBA" if has_alpha else "RGB")
    elif frame.mode not in ("RGB", "RGBA", "LA"):
        frame = frame.convert("RGBA" if has_alpha else "RGB")

    if frame.mode == "L":
        frame = frame.convert("RGB")
    elif frame.mode == "LA":
        frame = frame.convert("RGBA")

    # 大きすぎる画像は縮小する（縦横比は維持）。
    if max(frame.size) > MAX_IMAGE_DIM:
        frame.thumbnail((MAX_IMAGE_DIM, MAX_IMAGE_DIM), Image.LANCZOS)

    # 元が JPEG で透過なしなら JPEG のまま（写真の容量を抑える）。
    use_jpeg = (source_format == "JPEG" and not has_alpha and frame.mode == "RGB")
    buf = io.BytesIO()
    if use_jpeg:
        frame.save(buf, "JPEG", quality=JPEG_QUALITY, optimize=True)
        return buf.getvalue(), ".jpg"
    frame.save(buf, "PNG", optimize=True)
    return buf.getvalue(), ".png"


def _alt_text(stem: str, page: int, pages: int) -> str:
    if pages <= 1:
        return stem
    return f"{stem}（{page} / {pages}）"


def prepare_image_file(path: str) -> list[dict]:
    """画像ファイルを読み、本文に挿入できる形にする。

    戻り値: [{"data": bytes, "name": str, "alt": str}, ...]
    TIFF の複数ページは 1 ページずつ別要素になる。
    """
    if not path or not os.path.isfile(path):
        raise ValueError("画像ファイルが見つかりません。")
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise ValueError(f"画像ファイルを読み込めません：{e}") from e
    if not raw:
        raise ValueError("画像ファイルが空です。")

    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception as e:  # noqa: BLE001 - Pillow の例外は多種多様
        raise ValueError("画像として読み込めません（対応していない形式か、壊れています）。") from e

    fmt = (img.format or "").upper()
    # アニメーション GIF は 1 コマ目だけ。TIFF は全ページを挿入する。
    pages = getattr(img, "n_frames", 1) if fmt == "TIFF" else 1
    try:
        pages = max(1, int(pages))
    except (TypeError, ValueError):
        pages = 1

    base = os.path.splitext(os.path.basename(path))[0] or "image"
    out = []
    for i in range(pages):
        try:
            img.seek(i)
            img.load()
            frame = img.copy()
            data, ext = _prepare_frame(frame, fmt)
        except Exception as e:  # noqa: BLE001
            if i == 0:
                raise ValueError("画像を変換できませんでした。") from e
            # 2 ページ目以降が壊れている場合は、読めたページだけ使う。
            break
        suffix = f"_{i + 1}" if pages > 1 else ""
        out.append({
            "data": data,
            "name": f"{base}{suffix}{ext}",
            "alt": _alt_text(base, i + 1, pages),
        })
    if not out:
        raise ValueError("画像を変換できませんでした。")
    return out


def prepare_image_object(img: Image.Image, prefix: str = "clipboard") -> dict:
    """クリップボードから取った PIL 画像を、本文に挿入できる形にする。"""
    try:
        img.load()
        frame = img.copy()
        data, ext = _prepare_frame(frame, (img.format or "").upper())
    except Exception as e:  # noqa: BLE001
        raise ValueError("クリップボードの画像を変換できませんでした。") from e
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return {
        "data": data,
        "name": f"{prefix}_{stamp}{ext}",
        "alt": "",
    }


def describe_size(data: bytes) -> str:
    return _fmt_size(data or b"")


def merge_paths(paths: Iterable[str]) -> list[str]:
    """重複を除きつつ、存在する画像パスだけを順番どおりに返す。"""
    out = []
    seen = set()
    for path in paths or []:
        if not path:
            continue
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        if os.path.isfile(path):
            out.append(path)
    return out
