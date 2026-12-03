"""用語集（Rust Belt 型の誤訳を正式に潰すための仕組み）。

3段構え:
  1. 翻訳前に原語をトークン (QXZTERM01QXZ) に置換 → 機械翻訳に壊されないようにする
  2. 翻訳後にトークンを指定訳語へ戻す
  3. 既知の誤訳 (wrong) を指定訳語へ置換する（例: Last Belt → Rust Belt）

用語集は glossary.json。UI から追加・編集できる。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

_TOKEN_FMT = "QXZTERM{:02d}QXZ"
_TOKEN_RE = re.compile(r"Q\s*X\s*Z\s*T\s*E\s*R\s*M\s*0*(\d+)\s*Q\s*X\s*Z", re.IGNORECASE)


@dataclass
class Entry:
    source: str
    target: str
    direction: str = "both"          # ja-en / en-ja / both
    case_sensitive: bool = False
    wrong: List[str] = field(default_factory=list)
    note: str = ""

    def matches_direction(self, direction: str) -> bool:
        return self.direction in ("both", "", direction)


@dataclass
class Protected:
    text: str
    tokens: Dict[str, Tuple[str, Entry]]   # token -> (target, entry)
    entries: List[Entry] = field(default_factory=list)


DEFAULT_ENTRIES = [
    Entry("ラストベルト", "Rust Belt", "ja-en", False,
          ["Last Belt", "last belt", "Last belt"],
          "米国中西部の製造業衰退地域。直訳の Last Belt は誤り。"),
    Entry("ラスト・ベルト", "Rust Belt", "ja-en", False,
          ["Last Belt", "last belt"], "表記ゆれ。"),
    Entry("Rust Belt", "ラストベルト", "en-ja", False,
          ["ラスト・ベルト", "ラストベルト地帯"], "固有名詞としてカタカナで定着。"),
    Entry("半円", "semicircle", "ja-en", False,
          ["half circle", "half-circle"], "数学用語。"),
    Entry("semicircle", "半円", "en-ja", False, [], "数学用語。"),
    Entry("直径", "diameter", "ja-en", False, [], "数学用語。"),
    Entry("diameter", "直径", "en-ja", False, [], "数学用語。"),
    Entry("円", "circle", "ja-en", False,
          ["yen", "Yen"], "数学文脈では通貨の「円」ではなく図形の circle。"),
    Entry("circle", "円", "en-ja", False, [], "数学用語。"),
    Entry("大谷翔平", "Shohei Ohtani", "ja-en", False,
          ["Ohtani Shohei", "Shotani Ohtani"], "人名は原語表記。"),
    Entry("Shohei Ohtani", "大谷翔平", "en-ja", False, [], "人名。"),
    Entry("GIGAスクール構想", "GIGA School Program", "ja-en", False,
          ["GIGA school concept"], "日本の教育 ICT 政策の固有名。"),
    Entry("リベラルアーツ", "liberal arts", "ja-en", False,
          ["liberal art"], "教養教育。"),
]


def _find_spans(text: str, term: str, case_sensitive: bool, boundary: bool = False):
    if not term:
        return []
    flags = 0 if case_sensitive else re.IGNORECASE
    pattern = re.escape(term)
    if boundary and re.fullmatch(r"[A-Za-z0-9 .'\-]+", term):
        pattern = r"(?<![A-Za-z0-9])" + pattern + r"(?:'s|s|es|ed|d|ing)?(?![A-Za-z0-9])"
    return [(m.start(), m.end()) for m in re.finditer(pattern, text or "", flags)]


def _overlaps(span, covered) -> bool:
    a, b = span
    return any(not (b <= c or a >= d) for c, d in covered)


class Glossary:
    def __init__(self, entries: Optional[Sequence[Entry]] = None, path: Optional[str] = None):
        self.entries: List[Entry] = list(entries if entries is not None else [])
        self.path = path

    @classmethod
    def load(cls, path: str) -> "Glossary":
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            raw = data.get("entries", data) if isinstance(data, dict) else data
            entries = [cls._entry_from_dict(x) for x in raw if isinstance(x, dict)]
            if entries:
                return cls(entries, path)
        except (OSError, ValueError):
            pass
        g = cls(DEFAULT_ENTRIES, path)
        try:
            g.save()
        except OSError:
            pass
        return g

    @staticmethod
    def _entry_from_dict(d: dict) -> Entry:
        wrong = d.get("wrong") or []
        if isinstance(wrong, str):
            wrong = [w.strip() for w in wrong.split(",") if w.strip()]
        return Entry(
            source=str(d.get("source", "")).strip(),
            target=str(d.get("target", "")).strip(),
            direction=str(d.get("direction", "both") or "both"),
            case_sensitive=bool(d.get("case_sensitive", False)),
            wrong=[str(w) for w in wrong],
            note=str(d.get("note", "")),
        )

    def save(self, path: Optional[str] = None) -> None:
        path = path or self.path
        if not path:
            return
        data = {
            "version": 1,
            "entries": [
                {
                    "source": e.source,
                    "target": e.target,
                    "direction": e.direction,
                    "case_sensitive": e.case_sensitive,
                    "wrong": e.wrong,
                    "note": e.note,
                }
                for e in self.entries
                if e.source and e.target
            ],
        }
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def entries_for(self, direction: str) -> List[Entry]:
        return [e for e in self.entries if e.source and e.target and e.matches_direction(direction)]

    def link_terms(self, direction: str):
        out = []
        for e in self.entries_for(direction):
            out.append({"term": e.target, "kind": "glossary", "entry": e})
            if e.source != e.target:
                out.append({"term": e.source, "kind": "glossary", "entry": e})
        return out

    def hint(self, direction: str, limit: int = 20) -> str:
        entries = self.entries_for(direction)[:limit]
        return "; ".join(f"{e.source} → {e.target}" for e in entries)

    def find_used(self, text: str, direction: str) -> List[Entry]:
        used = []
        covered = []
        for e in sorted(self.entries_for(direction), key=lambda x: len(x.source), reverse=True):
            spans = [_span for _span in _find_spans(text, e.source, e.case_sensitive, True)
                     if not _overlaps(_span, covered)]
            if spans:
                used.append(e)
                covered.extend(spans)
        return used

    def prepare(self, text: str, direction: str, use_tokens: bool = True) -> Protected:
        """use_tokens=True: トークン保護（Google 向け）。
        use_tokens=False: 原文のまま + 用語ヒント（トークンを使わないエンジン向け）。"""
        if use_tokens:
            return self.protect(text, direction)
        return Protected(text, {}, self.find_used(text, direction))

    def protect(self, text: str, direction: str) -> Protected:
        entries = sorted(self.entries_for(direction), key=lambda e: len(e.source), reverse=True)
        if not text or not entries:
            return Protected(text, {}, [])

        lookup: Dict[str, Entry] = {}
        pieces = []
        for e in entries:
            lookup[e.source.casefold()] = e
            body = re.escape(e.source)
            if re.fullmatch(r"[A-Za-z0-9 .'\-]+", e.source):
                # 英単語は境界を見る（circle が semicircle の一部にマッチしない）。
                # 複数形などはまとめてトークン化する（EN→JA では数の区別は不要）。
                body = r"(?<![A-Za-z0-9])" + body + r"(?:'s|s|es|ed|d|ing)?(?![A-Za-z0-9])"
            pieces.append(f"(?:{body})" if e.case_sensitive else f"(?i:{body})")
        pattern = re.compile("|".join(pieces))

        tokens: Dict[str, Tuple[str, Entry]] = {}
        used: List[Entry] = []
        lookup_list = sorted(lookup.items(), key=lambda kv: len(kv[0]), reverse=True)

        def repl(m):
            matched = m.group(0)
            entry = lookup.get(matched.casefold())
            if entry is None:
                # 複数形など suffix 付きの一致は、長い原語から前方一致で探す
                folded = matched.casefold()
                for src, cand in lookup_list:
                    if folded.startswith(src):
                        entry = cand
                        break
            if entry is None:
                return matched
            token = _TOKEN_FMT.format(len(tokens))
            tokens[token] = (entry.target, entry)
            if entry not in used:
                used.append(entry)
            return token

        return Protected(pattern.sub(repl, text), tokens, used)

    def restore(self, text: str, protected: Protected):
        """トークンを戻し、戻せなかった用語を返す。"""
        missing: List[Entry] = []
        if not text:
            return text, [e for _, e in protected.tokens.values()]
        for token, (target, entry) in protected.tokens.items():
            if re.search(re.escape(token), text, re.IGNORECASE):
                text = re.sub(re.escape(token), target, text, flags=re.IGNORECASE)
            else:
                missing.append(entry)
        # トークンが崩れた場合（空白混入など）の保険
        if protected.tokens and "QXZ" in text.upper():
            def repl(m):
                idx = int(m.group(1))
                token = _TOKEN_FMT.format(idx)
                return protected.tokens.get(token, (m.group(0), None))[0]
            text = _TOKEN_RE.sub(repl, text)
            text = re.sub(r"(?i)Q\s*X\s*Z\s*T\s*E\s*R\s*M\s*\d+\s*Q\s*X\s*Z", "", text)
        for entry in protected.entries:
            text = self.apply_wrong(text, entry)
        return text, missing

    @staticmethod
    def apply_wrong(text: str, entry: Entry) -> str:
        for wrong in entry.wrong:
            if not wrong:
                continue
            text = re.sub(re.escape(wrong), entry.target, text, flags=re.IGNORECASE)
        return text

    def verify(self, source: str, translated: str, direction: str) -> List[Entry]:
        """原文に用語があるのに訳文に指定訳語が無いものを返す（品質ゲート）。

        長い用語が短い用語を覆う場合は短い方をスキップする（半円 vs 円）。
        英単語は境界を見る（circle が semicircle の一部にマッチしない）。
        """
        missing = []
        covered = []
        for e in sorted(self.entries_for(direction), key=lambda x: len(x.source), reverse=True):
            spans = [_span for _span in _find_spans(source, e.source, e.case_sensitive, True)
                     if not _overlaps(_span, covered)]
            if not spans:
                continue
            covered.extend(spans)
            if not _find_spans(translated, e.target, e.case_sensitive, True):
                missing.append(e)
        return missing

    def add(self, entry: Entry) -> None:
        self.entries.append(entry)

    def remove_at(self, index: int) -> None:
        if 0 <= index < len(self.entries):
            self.entries.pop(index)

    def replace_at(self, index: int, entry: Entry) -> None:
        if 0 <= index < len(self.entries):
            self.entries[index] = entry
