"""図版ノート：画像 + 赤/青ペン + 消しゴム。

座標は A4 論理座標 (794 x 1123, 96dpi 相当) で保持する。
画面 (Tk Canvas) も PDF も同じ座標を拡大/縮小して描くので、
「画面で書いた位置 = PDF の位置」になる。
"""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageOps

import config

Point = Tuple[float, float]


@dataclass
class Stroke:
    color: str = "#d62828"
    width: float = 3.0
    points: List[Point] = field(default_factory=list)


@dataclass
class _Snap:
    image_path: str
    image_rect: Tuple[float, float, float, float]
    strokes: List[Stroke]


class NoteModel:
    def __init__(self):
        self.image_path: str = ""
        self.image_rect: Tuple[float, float, float, float] = (0.0, 0.0, config.A4_W, config.A4_H)
        self.strokes: List[Stroke] = []
        self._current: Optional[Stroke] = None
        self._undo: List[_Snap] = []
        self._pil: Optional[Image.Image] = None

    # ------------------------------------------------------------ snapshot
    def _snapshot(self):
        self._undo.append(_Snap(self.image_path, self.image_rect, copy.deepcopy(self.strokes)))
        if len(self._undo) > 30:
            self._undo.pop(0)

    def can_undo(self) -> bool:
        return bool(self._undo)

    def undo(self) -> bool:
        if not self._undo:
            return False
        snap = self._undo.pop()
        self.image_path = snap.image_path
        self.image_rect = snap.image_rect
        self.strokes = snap.strokes
        self._current = None
        self._pil = None
        return True

    # ------------------------------------------------------------ image
    def load_image(self, path: str) -> None:
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        self._snapshot()
        self.image_path = path
        self._pil = img
        margin = 24.0
        max_w = config.A4_W - margin * 2
        max_h = config.A4_H - margin * 2
        iw, ih = img.size
        scale = min(max_w / iw, max_h / ih)
        w, h = iw * scale, ih * scale
        x = (config.A4_W - w) / 2
        y = (config.A4_H - h) / 2
        self.image_rect = (x, y, w, h)

    def image_pil(self) -> Optional[Image.Image]:
        if self._pil is None and self.image_path and os.path.exists(self.image_path):
            try:
                self._pil = ImageOps.exif_transpose(Image.open(self.image_path)).convert("RGB")
            except OSError:
                self._pil = None
        return self._pil

    # ------------------------------------------------------------ drawing
    def start_stroke(self, x: float, y: float, color: str, width: float) -> None:
        self._snapshot()
        self._current = Stroke(color=color, width=width, points=[(x, y)])
        self.strokes.append(self._current)

    def add_point(self, x: float, y: float) -> None:
        if self._current is not None:
            self._current.points.append((x, y))

    def end_stroke(self) -> None:
        if self._current is not None and not self._current.points:
            self.strokes.remove(self._current)
        self._current = None

    def erase(self, x: float, y: float, radius: float, snapshot: bool = True) -> None:
        """消しゴム: ストロークの点を半径内だけ取り除き、残りを分割する。"""
        if snapshot:
            self._snapshot()
        r2 = radius * radius
        new_strokes: List[Stroke] = []
        for stroke in self.strokes:
            run: List[Point] = []
            for px, py in stroke.points:
                if (px - x) ** 2 + (py - y) ** 2 <= r2:
                    if run:
                        new_strokes.append(Stroke(stroke.color, stroke.width, run))
                        run = []
                else:
                    run.append((px, py))
            if run:
                new_strokes.append(Stroke(stroke.color, stroke.width, run))
        self.strokes = new_strokes
        self._current = None

    def clear_strokes(self) -> None:
        if not self.strokes:
            return
        self._snapshot()
        self.strokes = []
        self._current = None

    def clear_all(self) -> None:
        self._snapshot()
        self.image_path = ""
        self.image_rect = (0.0, 0.0, config.A4_W, config.A4_H)
        self.strokes = []
        self._pil = None
        self._current = None

    def has_content(self) -> bool:
        return bool(self.image_path or self.strokes)

    # ------------------------------------------------------------ export
    def render_png(self, path: str, width: int = 1240) -> None:
        height = int(round(width * config.A4_H / config.A4_W))
        canvas = Image.new("RGB", (width, height), "white")
        sx = width / config.A4_W
        sy = height / config.A4_H
        img = self.image_pil()
        if img is not None:
            ix, iy, iw, ih = self.image_rect
            resample = getattr(Image, "Resampling", Image).LANCZOS
            img2 = img.resize((max(1, int(iw * sx)), max(1, int(ih * sy))), resample)
            canvas.paste(img2, (int(ix * sx), int(iy * sy)))
        draw = ImageDraw.Draw(canvas)
        for stroke in self.strokes:
            if not stroke.points:
                continue
            pts = [(px * sx, py * sy) for px, py in stroke.points]
            width_px = max(1, int(round(stroke.width * sx)))
            if len(pts) == 1:
                x, y = pts[0]
                r = width_px / 2
                draw.ellipse((x - r, y - r, x + r, y + r), fill=stroke.color)
            else:
                draw.line(pts, fill=stroke.color, width=width_px, joint="curve")
        canvas.save(path)
