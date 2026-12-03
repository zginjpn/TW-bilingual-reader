"""履歴とお気に入り（Google 翻訳の「履歴 / 保存済み」相当）。

- history   : 変換した原文・方向・時刻（復元すると再翻訳）
- favorites : 保存した 2文2行ページ（復元すると即表示）
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Dict, List, Optional


class Library:
    LIMIT_HISTORY = 50
    LIMIT_FAVORITES = 100
    # 履歴にも訳文ペアを持たせ、復元時に再翻訳しない（大きすぎるものは原文のみ）
    HISTORY_PAIRS_BYTES = 500_000

    def __init__(self, path: str):
        self.path = path
        self.data: Dict[str, List[dict]] = {"history": [], "favorites": []}
        self._load()

    # ------------------------------------------------------------ persistence
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.data["history"] = list(data.get("history") or [])
                self.data["favorites"] = list(data.get("favorites") or [])
        except (OSError, ValueError):
            pass

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass

    # ------------------------------------------------------------ history
    def add_history(self, source_text: str, direction: str, title: str = "", pairs=None):
        text = (source_text or "").strip()
        if not text:
            return
        entry = {
            "ts": int(time.time()),
            "direction": direction,
            "title": (title or text.splitlines()[0])[:80],
            "source": text[:20000],
            "chars": len(text),
        }
        if pairs:
            cleaned = [
                {
                    "source": p.get("source", ""),
                    "target": p.get("target", ""),
                    "source_lang": p.get("source_lang", "ja"),
                    "target_lang": p.get("target_lang", "en"),
                    "para": p.get("para", 0),
                }
                for p in pairs
            ]
            try:
                size = len(json.dumps(cleaned, ensure_ascii=False))
            except (TypeError, ValueError):
                size = self.HISTORY_PAIRS_BYTES + 1
            if size <= self.HISTORY_PAIRS_BYTES:
                entry["pairs"] = cleaned
        history = [e for e in self.data["history"]
                   if not (e.get("source") == entry["source"]
                           and e.get("direction") == direction)]
        history.insert(0, entry)
        self.data["history"] = history[: self.LIMIT_HISTORY]
        self._save()

    def clear_history(self):
        self.data["history"] = []
        self._save()

    def remove_history(self, ts: int):
        self.data["history"] = [e for e in self.data["history"] if e.get("ts") != ts]
        self._save()

    # ------------------------------------------------------------ favorites
    @staticmethod
    def signature(direction: str, pairs: List[dict]) -> str:
        raw = direction + "\x00" + "\x00".join(str(p.get("source", "")) for p in pairs)
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def favorite_for(self, direction: str, pairs: List[dict]) -> Optional[dict]:
        sig = self.signature(direction, pairs)
        for entry in self.data["favorites"]:
            if entry.get("sig") == sig:
                return entry
        return None

    def toggle_favorite(self, direction: str, pairs: List[dict], title: str = "") -> bool:
        """保存したら True / 削除したら False。"""
        sig = self.signature(direction, pairs)
        existing = self.favorite_for(direction, pairs)
        if existing:
            self.data["favorites"] = [e for e in self.data["favorites"]
                                      if e.get("sig") != sig]
            self._save()
            return False
        entry = {
            "ts": int(time.time()),
            "sig": sig,
            "direction": direction,
            "title": (title or (pairs[0].get("source") if pairs else "お気に入り"))[:80],
            "pairs": [
                {
                    "source": p.get("source", ""),
                    "target": p.get("target", ""),
                    "source_lang": p.get("source_lang", "ja"),
                    "target_lang": p.get("target_lang", "en"),
                    "para": p.get("para", 0),
                }
                for p in pairs
            ],
        }
        self.data["favorites"].insert(0, entry)
        self.data["favorites"] = self.data["favorites"][: self.LIMIT_FAVORITES]
        self._save()
        return True

    def clear_favorites(self):
        self.data["favorites"] = []
        self._save()

    def remove_favorite(self, sig: str):
        self.data["favorites"] = [e for e in self.data["favorites"] if e.get("sig") != sig]
        self._save()
