"""「自分の本」— キーワードから開く内部ページ。

book.json の形式:
{
  "title": "私の本",
  "pages": [
    {"id": "semicircle", "title": "半円", "keywords": ["半円", "semicircle"],
     "body": "円を直径で2つに分けたときの、それぞれの形。...", "related": ["circle", "diameter"]}
  ]
}

ページは UI の「本」ボタン、またはプレビュー中の下線付きキーワードから開く。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence


@dataclass
class Page:
    id: str
    title: str
    keywords: List[str] = field(default_factory=list)
    body: str = ""
    related: List[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "keywords": self.keywords,
            "body": self.body,
            "related": self.related,
        }


DEFAULT_PAGES = [
    Page(
        "semicircle", "半円",
        ["半円", "semicircle", "half circle"],
        "円を直径で2つに分けたときの、それぞれの形。\n\n"
        "直径が円をちょうど半分に切るので、弧は円周の半分、面積は円の半分になる。\n"
        "英語では semicircle。semi（半分）+ circle（円）。\n\n"
        "関連: 円 / 直径",
        ["circle", "diameter"],
    ),
    Page(
        "diameter", "直径",
        ["直径", "diameter"],
        "円の中心を通り、円周上の2点を結ぶ線分。長さは半径の2倍。\n\n"
        "直径 d、半径 r のとき d = 2r。円周は πd、面積は πr²。\n"
        "英語では diameter。dia（向こう側）+ meter（測る）。",
        ["circle", "semicircle"],
    ),
    Page(
        "circle", "円",
        ["円", "circle", "サークル"],
        "1つの点（中心）から等しい距離にある点の集まり。\n\n"
        "数学の circle は図形。日本の通貨の「円」は yen なので、文脈で区別する。\n"
        "このアプリでは、数学文脈の「円」を circle に固定する用語集を用意している。",
        ["diameter", "semicircle"],
    ),
    Page(
        "rust-belt", "ラストベルト（Rust Belt）",
        ["ラストベルト", "ラスト・ベルト", "Rust Belt", "Last Belt"],
        "アメリカ中西部・北東部の製造業が衰退した地域の通称。\n\n"
        "Rust は「さび」。かつて鉄鋼・自動車で栄えた工場地帯がさび付いたことから\n"
        "Rust Belt と呼ばれる。Last Belt（最後のベルト）は誤訳。\n\n"
        "日経新聞の英語版で Last Belt と訳された例があり、文脈知らずの機械翻訳の\n"
        "典型例として有名。用語集で Rust Belt に固定できる。",
        ["liberal-arts"],
    ),
    Page(
        "ohtani", "大谷翔平（Shohei Ohtani）",
        ["大谷翔平", "Shohei Ohtani", "Ohtani"],
        "日本のプロ野球選手。投手と打者の二刀流で、MLB で歴史的な成績を残した。\n\n"
        "英語表記は Shohei Ohtani（名前 → 姓の順）。日本語の「大谷翔平」を\n"
        "そのままローマ字にすると Ohtani Shohei になるが、英語圏では逆順が標準。\n"
        "人名はカタカナ英語にせず、原語表記を保つ。",
        [],
    ),
    Page(
        "giga", "GIGAスクール構想",
        ["GIGAスクール構想", "GIGA School Program", "GIGA"],
        "文部科学省が進める、小中学生に1人1台の端末と高速通信環境を整備する政策。\n\n"
        "端末は Chromebook / iPad / Windows PC の3系統。自治体ごとに選定が異なる。\n"
        "英語では GIGA School Program と表記する。",
        [],
    ),
    Page(
        "liberal-arts", "リベラルアーツ（liberal arts）",
        ["リベラルアーツ", "liberal arts", "教養"],
        "特定の職業技術ではなく、思考力・判断力・表現力の土台となる幅広い学問。\n\n"
        "語源は「自由な人にふさわしい学問」。英語では liberal arts。\n"
        "日英2行表記で、言葉の背景にある歴史や文脈ごと理解するのが狙い。",
        ["rust-belt"],
    ),
    Page(
        "two-line", "2文2行（two-line bilingual）",
        ["2文2行", "日英2行", "two-line"],
        "1つの文のすぐ下に、その訳文を置く表示形式。\n\n"
        "左右に分けた翻訳画面では、用語チェックのたびに目線が左右に往復する。\n"
        "上下に置けば、原文と訳文の対応が一目で分かる。\n"
        "このアプリの中心にある考え方。",
        ["liberal-arts"],
    ),
]


class Book:
    def __init__(self, title: str = "私の本", pages: Optional[Sequence[Page]] = None, path: Optional[str] = None):
        self.title = title
        self.pages: List[Page] = list(pages if pages is not None else [])
        self.path = path
        self._by_id: Dict[str, Page] = {p.id: p for p in self.pages}

    @classmethod
    def load(cls, path: str) -> "Book":
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            pages = []
            for p in data.get("pages", []):
                pages.append(Page(
                    id=str(p.get("id", "")).strip(),
                    title=str(p.get("title", "")).strip(),
                    keywords=[str(k) for k in (p.get("keywords") or []) if str(k).strip()],
                    body=str(p.get("body", "")),
                    related=[str(k) for k in (p.get("related") or []) if str(k).strip()],
                ))
            if pages:
                return cls(str(data.get("title", "私の本")), pages, path)
        except (OSError, ValueError):
            pass
        b = cls("私の本", DEFAULT_PAGES, path)
        try:
            b.save()
        except OSError:
            pass
        return b

    def save(self, path: Optional[str] = None) -> None:
        path = path or self.path
        if not path:
            return
        data = {"title": self.title, "pages": [p.to_dict() for p in self.pages]}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def by_id(self, page_id: str) -> Optional[Page]:
        return self._by_id.get(page_id)

    def find_by_keyword(self, keyword: str) -> Optional[Page]:
        key = (keyword or "").strip().casefold()
        for p in self.pages:
            for k in p.keywords:
                if k.casefold() == key:
                    return p
        return None

    def keywords(self):
        """[(keyword, page_id)] — 長い語を先に。重複は最初のページを優先。"""
        out = []
        seen = set()
        for p in self.pages:
            for k in p.keywords:
                norm = k.casefold()
                if not k or norm in seen:
                    continue
                seen.add(norm)
                out.append((k, p.id))
        out.sort(key=lambda x: len(x[0]), reverse=True)
        return out

    def search(self, query: str) -> List[Page]:
        q = (query or "").strip().casefold()
        if not q:
            return list(self.pages)
        hits = []
        for p in self.pages:
            hay = (p.title + "\n" + p.body + "\n" + " ".join(p.keywords)).casefold()
            if q in hay:
                hits.append(p)
        return hits
