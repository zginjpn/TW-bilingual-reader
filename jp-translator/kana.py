"""原文をひらがなに変換する。

漢字・カタカナを読み（ひらがな）に直す。読み辞書には pykakasi を使い、
同梱できない環境では「カタカナ → ひらがな」だけの簡易変換に落とす。

    from kana import to_hiragana
    to_hiragana("半円のテストです。")   # -> "はんえんのてすとです。"
"""

from __future__ import annotations

import threading

_lock = threading.Lock()
_converter = None
_converter_checked = False


def _get_converter():
    """pykakasi の変換器を一度だけ作る。無ければ None。"""
    global _converter, _converter_checked
    if _converter_checked:
        return _converter
    with _lock:
        if _converter_checked:
            return _converter
        try:
            import pykakasi

            _converter = pykakasi.kakasi()
        except Exception:                       # noqa: BLE001
            _converter = None
        _converter_checked = True
    return _converter


def _kana_fallback(text: str) -> str:
    """カタカナだけをひらがなに直す（漢字はそのまま）。"""
    out = []
    for ch in text or "":
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:           # ァ..ヶ
            out.append(chr(code - 0x60))
        elif code == 0x30FD:                   # ヽ
            out.append("\u309D")
        elif code == 0x30FE:                   # ヾ
            out.append("\u309E")
        elif ch == "\u30F7":                   # ヷ
            out.append("\u308F")
        elif ch == "\u30F8":                   # ヸ
            out.append("\u3090")
        elif ch == "\u30F9":                   # ヹ
            out.append("\u3091")
        elif ch == "\u30FA":                   # ヺ
            out.append("\u3092")
        else:
            out.append(ch)
    return "".join(out)


def _convert_line(converter, line: str) -> str:
    parts = []
    for item in converter.convert(line):
        # hira が空になるのは改行など。元の文字を残す。
        parts.append(item.get("hira") or item.get("orig") or "")
    return "".join(parts)


def to_hiragana(text: str) -> str:
    """漢字・カタカナをひらがなに変換する。

    pykakasi は改行を渡すと余計な文字を補うことがあるため、行単位で変換する。
    改行・空行・英数字・記号はそのまま残す。
    """
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    converter = _get_converter()
    if converter is None:
        return _kana_fallback(text)
    lines = []
    for line in text.split("\n"):
        try:
            lines.append(_convert_line(converter, line))
        except Exception:                       # noqa: BLE001
            lines.append(_kana_fallback(line))
    return "\n".join(lines)


def available() -> bool:
    """漢字の読み変換（pykakasi）が使えるか。"""
    return _get_converter() is not None
