"""文書モデル：原文を「文」単位に分割し、2文2行のペアを作る。

設計上の要点:
  1. 1文 = 1翻訳単位。行単位ではなく句点/ピリオドで切る。
  2. 段落（空行）は保持するが、単なる改行は「文の区切り」として扱う。
     → 1文1行で貼り付けた文章でも、空行を入れない限り余計な空行を作らない。
  3. 日本語は 。！？、英語は .!? を基本に切る。英語の略語 (Mr. / U.S. 等) は切らない。
  4. 方向は自動判定（かな/漢字 vs ラテン文字の比率）。UI で手動上書き可。

このモジュールは Tk に依存しない（テスト可能）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, List, Sequence

import config

# 文末に付いてきた閉じ括弧・引用符は同じ文に含める
_CLOSERS = "」』）】》〉”’\"'"
_JA_ENDS = "。！？!?"
_EN_CLOSERS = '"' + "'" + ")" + "]"
_EN_ABBREV = {
    "mr", "mrs", "ms", "dr", "prof", "st", "jr", "sr", "vs", "etc",
    "e.g", "i.e", "u.s", "u.k", "no", "fig", "inc", "ltd", "co",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept",
    "oct", "nov", "dec", "approx", "dept", "est", "min", "max",
}

_KANA_RE = re.compile(r"[\u3040-\u30ff]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_HANGUL_RE = re.compile(r"[가-힣ᄀ-ᄒ]")
# ベトナム語固有の字（đ / ă / ơ / ư と声調記号）
_VI_HINT_RE = re.compile(r"[\u0102\u0103\u0110\u0111\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]")
# ポルトガル語固有の ã / õ と頻出語
_PT_HINT_RE = re.compile(r"[ãõ]|\b(?:não|você|obrigad[oa]|então|também)\b", re.IGNORECASE)
_FR_HINT_RE = re.compile(r"[àâçéèêëîïôûùüÿœæ]", re.IGNORECASE)
_ES_HINT_RE = re.compile(r"[áíóúñ¿¡]", re.IGNORECASE)


@dataclass
class Segment:
    """1つの翻訳単位。text は原文、translation は訳文。"""

    sid: int
    text: str
    para: int = 0
    translation: str = ""


@dataclass
class Document:
    source_text: str
    source_lang: str          # ja / en / zh / ko / fr / es / pt / vi
    target_lang: str          # ja / en / zh / ko / fr / es / pt / vi
    direction: str            # "ja-en" / "ja-zh" / ...
    segments: List[Segment] = field(default_factory=list)

    def pair_dicts(self):
        """UI / PDF 用のペア辞書。source が上、target が下（原文優先）。"""
        return [
            {
                "source": s.text,
                "target": s.translation,
                "source_lang": self.source_lang,
                "target_lang": self.target_lang,
                "para": s.para,
            }
            for s in self.segments
        ]


def detect_language(text: str, default: str = "ja") -> str:
    """文字種から原文の言語を粗く判定する。

    かな→日本語、ハングル→韓国語、漢字だけ→中国語（短い語は日本語）、
    ラテン文字→ベトナム語/ポルトガル語/フランス語/スペイン語の固有字が
    無ければ英語。短い混在文は誤判定しうるので、UI 側で手動指定できる。
    """
    text = text or ""
    kana = len(_KANA_RE.findall(text))
    cjk = len(_CJK_RE.findall(text))
    hangul = len(_HANGUL_RE.findall(text))
    latin = len(_LATIN_RE.findall(text))
    if hangul and hangul >= max(1, cjk + latin):
        return "ko"
    if kana:
        return "ja"
    if cjk:
        if latin > 3 * cjk:
            return "en"
        # 漢字だけの長い文は中国語、短い語（半円など）は日本語扱い
        return "zh" if cjk > 4 else "ja"
    if latin:
        if _VI_HINT_RE.search(text):
            return "vi"
        if _PT_HINT_RE.search(text):
            return "pt"
        if _ES_HINT_RE.search(text):
            return "es"
        if _FR_HINT_RE.search(text):
            return "fr"
        return "en"
    return default


def _split_japanese_line(line: str) -> List[str]:
    out: List[str] = []
    start = 0
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch in _JA_ENDS:
            j = i + 1
            # 「！？」「。。」のような連続した文末記号はまとめる
            while j < n and line[j] in _JA_ENDS:
                j += 1
            # 閉じ括弧・引用符も同じ文に含める
            while j < n and line[j] in _CLOSERS:
                j += 1
            chunk = line[start:j].strip()
            if chunk:
                out.append(chunk)
            start = j
            i = j
        else:
            i += 1
    tail = line[start:].strip()
    if tail:
        out.append(tail)
    return out


def _split_english_line(line: str) -> List[str]:
    out: List[str] = []
    start = 0
    # 文末記号 + 直後の閉じ括弧/引用符
    pattern = re.compile(r'[.!?]+["\')\]]*')
    for m in pattern.finditer(line):
        end = m.end()
        # 直後が空白/行末でなければ文末ではない（U.S. の最初のピリオド等）
        if end < len(line) and not line[end].isspace():
            continue
        before = line[start:m.start()]
        # 略語チェック: 直前のトークンが Mr / U.S / e.g などなら切らない
        token_match = re.search(r"([A-Za-z][A-Za-z.]*)$", before)
        token = token_match.group(1).rstrip(".").lower() if token_match else ""
        if token in _EN_ABBREV:
            continue
        if len(token) == 1 and token.isalpha():
            continue
        # "..." は文末とみなさない（慣用的な省略記号）
        if set(m.group(0).rstrip(_EN_CLOSERS)) == {"."} and len(m.group(0)) >= 3:
            continue
        chunk = line[start:end].strip()
        if chunk:
            out.append(chunk)
        start = end
    tail = line[start:].strip()
    if tail:
        out.append(tail)
    return out


def _iter_lines(text: str):
    """行と段落番号を返す。空行で段落番号を進める。"""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    para = 0
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            para += 1
            continue
        yield para, line


def split_sentences(text: str, lang: str | None = None) -> List[Segment]:
    """原文を文単位に分割する。lang を省略すると自動判定。"""
    lang = lang or detect_language(text)
    splitter = _split_japanese_line if lang in ("ja", "zh") else _split_english_line
    segments: List[Segment] = []
    sid = 0
    for para, line in _iter_lines(text):
        # 箇条書きの記号は残す（翻訳には影響しにくいが、原文の見た目を保つ）
        for sentence in splitter(line):
            sentence = sentence.strip()
            if not sentence:
                continue
            segments.append(Segment(sid=sid, text=sentence, para=para))
            sid += 1
    return segments


def build_document(text: str, direction: str = "auto") -> Document:
    """direction: auto / <src>-<tgt>（例: ja-en, ja-zh, en-ko, auto-fr）。"""
    text = (text or "").strip()
    direction = (direction or "auto").strip()
    if direction == "auto":
        src = detect_language(text)
        tgt = config.default_target(src)
    elif direction.startswith("auto-"):
        src = detect_language(text)
        tgt = direction.split("-", 1)[1]
    elif "-" in direction:
        src, tgt = direction.split("-", 1)
    else:
        src, tgt = detect_language(text), "en"
    if src not in config.WAKURO_LANGUAGES:
        src = detect_language(text)
    if src not in config.WAKURO_LANGUAGES:
        src = "ja"
    if tgt not in config.WAKURO_LANGUAGES or tgt == src:
        tgt = config.default_target(src)
    segs = split_sentences(text, src)
    return Document(
        source_text=text,
        source_lang=src,
        target_lang=tgt,
        direction=f"{src}-{tgt}",
        segments=segs,
    )


def contains_japanese(text: str) -> bool:
    return bool(_KANA_RE.search(text or "") or _CJK_RE.search(text or ""))


def contains_latin(text: str) -> bool:
    return bool(_LATIN_RE.search(text or ""))
