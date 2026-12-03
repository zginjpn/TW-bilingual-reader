"""TW 対訳ファイル（保存した 2文2行ページ）の読み書き。

保存したファイルを開くと、翻訳し直さずにそのまま 2文2行で表示する。
（原文・訳文のペアをそのまま持つので、クリック読み上げもすぐ使える。）

    save_project("book.tw.json", pairs, source_text, "ja-en", "both", ebook)
    data = load_project("book.tw.json")
"""

from __future__ import annotations

import base64
import datetime
import json
import os
import re

import config
from ebook import Block, Ebook

PROJECT_FORMAT = "tw-bilingual"
PROJECT_VERSION = 1
PROJECT_EXT = ".tw.json"
PROJECT_FILETYPES = [
    ("TW 対訳ファイル", "*.tw.json *.twproj *.twb"),
    ("JSON", "*.json"),
    ("すべて", "*.*"),
]
_EXTENSIONS = (".tw.json", ".twproj", ".twb", ".json")


class ProjectError(RuntimeError):
    """TW 対訳ファイルとして読めなかったときの、そのまま表示できるメッセージ。"""


def default_project_name() -> str:
    return config.APP_NAME + "_" + datetime.datetime.now().strftime("%Y%m%d-%H%M") + PROJECT_EXT


def is_project_path(path: str) -> bool:
    """拡張子から TW 対訳ファイルらしいか判定する。"""
    lower = (path or "").lower()
    return any(lower.endswith(ext) for ext in _EXTENSIONS)


def _clean_pairs(pairs):
    cleaned = []
    for pair in pairs or []:
        if not isinstance(pair, dict):
            continue
        source = str(pair.get("source", "") or "")
        target = str(pair.get("target", "") or "")
        try:
            para = int(pair.get("para", 0) or 0)
        except (TypeError, ValueError):
            para = 0
        cleaned.append({
            "source": source,
            "target": target,
            "source_lang": str(pair.get("source_lang", "ja") or "ja"),
            "target_lang": str(pair.get("target_lang", "en") or "en"),
            "para": para,
        })
    return cleaned


def _serialize_images(images):
    """本文に挿入した画像（画面 / PDF / Word 用）を JSON 化する。"""
    out = []
    for item in images or []:
        if not isinstance(item, dict):
            continue
        data = item.get("data") or b""
        if not isinstance(data, (bytes, bytearray)) or not data:
            continue
        try:
            after = int(item.get("after", -1))
        except (TypeError, ValueError):
            after = -1
        out.append({
            "data": base64.b64encode(bytes(data)).decode("ascii"),
            "name": str(item.get("name", "") or ""),
            "alt": str(item.get("alt", "") or ""),
            "after": after,
        })
    return out


def _deserialize_images(raw):
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            data = base64.b64decode(item.get("data") or "", validate=False)
        except (ValueError, TypeError):
            data = b""
        if not data:
            continue
        try:
            after = int(item.get("after", -1))
        except (TypeError, ValueError):
            after = -1
        out.append({
            "data": data,
            "name": str(item.get("name", "") or ""),
            "alt": str(item.get("alt", "") or ""),
            "after": after,
        })
    return out


def _serialize_ebook(ebook):
    if ebook is None:
        return None
    blocks = []
    for block in getattr(ebook, "blocks", []) or []:
        if block.kind == "text":
            blocks.append({"kind": "text", "text": block.text})
        elif block.kind == "image" and block.data:
            blocks.append({
                "kind": "image",
                "data": base64.b64encode(block.data).decode("ascii"),
                "name": block.name or "",
                "alt": block.alt or "",
            })
    return {"title": getattr(ebook, "title", "") or "", "blocks": blocks}


def _deserialize_ebook(raw):
    if not isinstance(raw, dict):
        return None
    blocks = []
    for item in raw.get("blocks") or []:
        if not isinstance(item, dict):
            continue
        if item.get("kind") == "image":
            try:
                data = base64.b64decode(item.get("data") or "", validate=False)
            except (ValueError, TypeError):
                data = b""
            if data:
                blocks.append(Block("image", data=data,
                                    name=str(item.get("name", "") or ""),
                                    alt=str(item.get("alt", "") or "")))
        else:
            text = str(item.get("text", "") or "")
            if text:
                blocks.append(Block("text", text=text))
    if not blocks:
        return None
    return Ebook(title=str(raw.get("title", "") or ""), blocks=blocks)


def _split_direction(direction: str, pairs):
    match = re.fullmatch(r"([a-z]{2})-([a-z]{2})", str(direction or ""))
    if match:
        return match.group(1), match.group(2)
    if pairs:
        return (str(pairs[0].get("source_lang", "ja") or "ja"),
                str(pairs[0].get("target_lang", "en") or "en"))
    return "ja", "en"


def save_project(path: str, pairs, source_text: str = "", direction: str = "",
                 mode: str = "both", ebook=None, title: str = "",
                 images=None) -> str:
    """2文2行ページを保存する（原子書き込み）。保存したパスを返す。"""
    pairs = _clean_pairs(pairs)
    if not pairs:
        raise ProjectError("保存する訳文がありません。先に「変換」を押してください。")
    source_lang, target_lang = _split_direction(direction, pairs)
    if not direction:
        direction = f"{source_lang}-{target_lang}"
    data = {
        "format": PROJECT_FORMAT,
        "version": PROJECT_VERSION,
        "app": config.APP_NAME,
        "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "title": (title or (pairs[0].get("source", "") if pairs else ""))[:120],
        "direction": direction,
        "source_lang": source_lang,
        "target_lang": target_lang,
        "mode": mode if mode in ("both", "src", "tgt") else "both",
        "source_text": source_text or "",
        "pairs": pairs,
        "ebook": _serialize_ebook(ebook),
        "images": _serialize_images(images),
    }
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path


def load_project(path: str) -> dict:
    """TW 対訳ファイルを読む。形式が違う/壊れている場合は ProjectError。"""
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ProjectError(f"TW 対訳ファイルとして読み込めません：{e}") from e
    if not isinstance(data, dict) or data.get("format") != PROJECT_FORMAT:
        raise ProjectError("TW の対訳ファイルではありません（保存形式が違います）。")
    pairs = _clean_pairs(data.get("pairs"))
    if not pairs:
        raise ProjectError("訳文が入っていません。")
    try:
        version = int(data.get("version") or 0)
    except (TypeError, ValueError):
        version = 0
    if version > PROJECT_VERSION:
        raise ProjectError("このファイルは新しいバージョンの TW で保存されています。")
    direction = str(data.get("direction", "") or "")
    source_lang, target_lang = _split_direction(direction, pairs)
    if "-" not in direction:
        direction = f"{source_lang}-{target_lang}"
    mode = data.get("mode")
    return {
        "pairs": pairs,
        "direction": direction,
        "source_lang": source_lang,
        "target_lang": target_lang,
        "mode": mode if mode in ("both", "src", "tgt") else "both",
        "source_text": str(data.get("source_text", "") or ""),
        "title": str(data.get("title", "") or ""),
        "ebook": _deserialize_ebook(data.get("ebook")),
        "images": _deserialize_images(data.get("images")),
        "saved_at": str(data.get("saved_at", "") or ""),
    }
