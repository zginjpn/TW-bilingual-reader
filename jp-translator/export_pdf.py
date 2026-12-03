"""A4 PDF 出力（2文2行 + 図版ノート）。

- 画面と同じ「原文 → 訳文」の順で、A4 縦に組む。
- 表示モード (both / ja / en) をそのまま PDF に反映する。
- 図版ノートがあれば最終ページに追加する。
- 日本語フォントは Windows 標準 (Yu Gothic / MS Gothic) を埋め込む。
"""

from __future__ import annotations

import datetime as _dt
import io as _io
import os
import subprocess
import sys
from typing import List, Optional, Sequence
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, Flowable, Frame, Image, PageBreak, PageTemplate, Paragraph, Spacer,
)

import config

_FONT_CACHE = {}


def _try_ttc(name: str, path: str, subfont: int = 0) -> bool:
    if not os.path.exists(path):
        return False
    try:
        pdfmetrics.registerFont(TTFont(name, path, subfontIndex=subfont))
        return True
    except Exception:
        return False


def register_fonts():
    """返回 (正文日文字体名, 粗体日文字体名)。失败时回退到 CID 字体。"""
    if _FONT_CACHE:
        return _FONT_CACHE["jp"], _FONT_CACHE["jpb"]

    win = os.environ.get("WINDIR", r"C:\Windows")
    fonts = os.path.join(win, "Fonts")
    candidates = [
        ("JP", os.path.join(fonts, "YuGothM.ttc")),
        ("JP", os.path.join(fonts, "msgothic.ttc")),
        ("JP", os.path.join(fonts, "meiryo.ttc")),
        ("JP", os.path.join(fonts, "YuGothR.ttc")),
    ]
    jp = None
    for name, path in candidates:
        if _try_ttc(name, path):
            jp = name
            break
    if not jp:
        pdfmetrics.registerFont(UnicodeCIDFont("HeiseiKakuGo-W5"))
        jp = "HeiseiKakuGo-W5"

    jpb = jp
    for bold_path in (os.path.join(fonts, "YuGothB.ttc"), os.path.join(fonts, "meiryob.ttc")):
        if _try_ttc("JPB", bold_path):
            jpb = "JPB"
            break

    _FONT_CACHE["jp"] = jp
    _FONT_CACHE["jpb"] = jpb
    return jp, jpb


def register_lang_fonts():
    """言語ごとの PDF フォント名。中文/韓国語は Windows 標準フォントを使う。"""
    if "langs" in _FONT_CACHE:
        return _FONT_CACHE["langs"]
    jp, _jpb = register_fonts()
    win = os.environ.get("WINDIR", r"C:\Windows")
    fonts = os.path.join(win, "Fonts")

    def pick(name, candidates, fallback):
        for path in candidates:
            if _try_ttc(name, path):
                return name
        return fallback

    zh = pick("ZH", [
        os.path.join(fonts, "msyh.ttc"),
        os.path.join(fonts, "simsun.ttc"),
        os.path.join(fonts, "YuGothM.ttc"),
    ], None)
    if not zh:
        try:
            pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
            zh = "STSong-Light"
        except Exception:
            zh = jp
    ko = pick("KO", [
        os.path.join(fonts, "malgun.ttf"),
        os.path.join(fonts, "malgunbd.ttf"),
        os.path.join(fonts, "gulim.ttc"),
        os.path.join(fonts, "YuGothM.ttc"),
    ], None)
    if not ko:
        try:
            pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
            ko = "HYSMyeongJo-Medium"
        except Exception:
            ko = jp
    # ベトナム語の声調記号・ポルトガル語のアクセントは Type1 標準フォントでは
    # 欠けることがあるため、Windows 同梱の TTF を埋め込む。
    latin_ext = pick("LATINX", [
        os.path.join(fonts, "arial.ttf"),
        os.path.join(fonts, "segoeui.ttf"),
        os.path.join(fonts, "times.ttf"),
    ], "Times-Roman")
    langs = {
        "ja": jp, "en": "Times-Roman", "zh": zh,
        "ko": ko, "fr": "Times-Roman", "es": "Times-Roman",
        "pt": latin_ext, "vi": latin_ext,
    }
    _FONT_CACHE["langs"] = langs
    return langs


def _styles(font_size: int):
    _jp, jpb = register_fonts()
    fonts = register_lang_fonts()
    leading = font_size * 1.65
    styles = {"src": {}, "tr": {}, "heading": ParagraphStyle(
        "heading", fontName=jpb, fontSize=font_size + 4,
        leading=(font_size + 4) * 1.4, textColor=colors.HexColor("#16181d"),
    )}
    for lang in config.WAKURO_LANG_ORDER:
        font = fonts.get(lang, "Times-Roman")
        wrap = "CJK" if lang in ("ja", "zh", "ko") else "LTR"
        styles["src"][lang] = ParagraphStyle(
            f"src_{lang}", fontName=font, fontSize=font_size, leading=leading,
            wordWrap=wrap, textColor=colors.HexColor("#1d3f5e"),
            backColor=colors.HexColor("#e8f2fb"), borderPadding=2,
            spaceBefore=1, spaceAfter=1,
        )
        styles["tr"][lang] = ParagraphStyle(
            f"tr_{lang}", fontName=font, fontSize=font_size, leading=leading,
            wordWrap=wrap, textColor=colors.HexColor("#7a2e2e"),
            backColor=colors.HexColor("#fdecec"), borderPadding=2,
            spaceBefore=1, spaceAfter=1,
        )
    return styles


class PairFlowable(Flowable):
    """1つの文ペア（原文行 + 訳文行）を、改ページ単位として描く。"""

    def __init__(self, texts: dict, source_lang: str, target_lang: str,
                 mode: str, styles: dict):
        super().__init__()
        self.texts = dict(texts or {})
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.mode = mode
        self.styles = styles
        self._paras = []
        self.width = 0
        self.height = 0

    def _visible(self, lang: str, role: str) -> bool:
        if self.mode == "both":
            return True
        if self.mode == "src":
            return role == "src"
        if self.mode == "tgt":
            return role == "tgt"
        # 旧モード ("ja" / "en") との互換
        return lang == self.mode

    def wrap(self, availWidth, availHeight):
        self.width = availWidth
        self._paras = []
        for lang in (self.source_lang, self.target_lang):
            role = "src" if lang == self.source_lang else "tr"
            text = self.texts.get(lang, "") or ""
            if not text or not self._visible(lang, role):
                continue
            style_map = self.styles.get(role) or self.styles.get("src", {})
            style = style_map.get(lang) or style_map.get("ja")
            body = escape(text).replace(chr(10), "<br/>")
            p = Paragraph(body, style)
            p.wrap(availWidth - 14, availHeight)
            self._paras.append((p, lang))
        self.height = sum(p.height for p, _ in self._paras) + 10
        return self.width, self.height

    def split(self, availWidth, availHeight):
        return [self] if self.height <= availHeight else []

    def draw(self):
        c = self.canv
        c.saveState()
        y = self.height - 5
        for p, _lang in self._paras:
            p.drawOn(c, 12, y - p.height)
            y -= p.height
        c.restoreState()


class NotesFlowable(Flowable):
    """図版ノート（画像 + 手書きストローク）を A4 比率で描く。"""

    def __init__(self, note):
        super().__init__()
        self.note = note
        self.width = 0
        self.height = 0

    def wrap(self, availWidth, availHeight):
        self.width = availWidth
        self.height = availHeight
        return self.width, self.height

    def draw(self):
        c = self.canv
        ratio = config.A4_W / config.A4_H
        w = min(self.width, self.height * ratio)
        h = w / ratio
        x = (self.width - w) / 2
        y = (self.height - h) / 2
        c.saveState()
        c.setFillColor(colors.white)
        c.setStrokeColor(colors.HexColor("#cfd8e3"))
        c.rect(x, y, w, h, stroke=1, fill=1)
        note = self.note
        sx = w / config.A4_W
        sy = h / config.A4_H
        if note.image_path and os.path.exists(note.image_path):
            ix, iy, iw, ih = note.image_rect
            c.drawImage(
                note.image_path,
                x + ix * sx,
                y + h - (iy + ih) * sy,
                iw * sx,
                ih * sy,
                preserveAspectRatio=False,
                mask="auto",
            )
        c.setLineCap(1)
        c.setLineJoin(1)
        for stroke in note.strokes:
            if not stroke.points:
                continue
            c.setStrokeColor(colors.HexColor(stroke.color))
            c.setLineWidth(max(0.5, stroke.width * sx))
            pts = [(x + px * sx, y + h - py * sy) for px, py in stroke.points]
            if len(pts) == 1:
                px, py = pts[0]
                r = max(0.6, stroke.width * sx / 2)
                c.setFillColor(colors.HexColor(stroke.color))
                c.circle(px, py, r, stroke=0, fill=1)
            else:
                path = c.beginPath()
                path.moveTo(*pts[0])
                for pt in pts[1:]:
                    path.lineTo(*pt)
                c.drawPath(path, stroke=1, fill=0)
        c.restoreState()


def image_flowable(data: bytes, max_w: float, max_h: float):
    """画像を A4 の幅・高さに収まる Flowable にする（EPUB の図版用）。

    JPEG は再エンコードせずそのまま埋め込む（PDF が軽くなる）。
    大きすぎる画像は 1600px に縮小してから埋め込む。
    """
    if not data:
        return None
    try:
        from PIL import Image as PILImage
        img = PILImage.open(_io.BytesIO(data))
        img.load()
        fmt = (img.format or "").upper()
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        if max(img.size) > 1600:
            img.thumbnail((1600, 1600), PILImage.LANCZOS)
        w, h = img.size
        if not w or not h:
            return None
        scale = min(max_w / w, max_h / h, 2.0)
        buf = _io.BytesIO()
        if fmt == "JPEG":
            img.save(buf, "JPEG", quality=88)
        else:
            img.save(buf, "PNG")
        buf.seek(0)
        flow = Image(buf, width=w * scale, height=h * scale)
        flow.hAlign = "CENTER"
        return flow
    except Exception:
        return None


def _header_footer(title: str, mode: str):
    def on_page(canvas, doc):
        canvas.saveState()
        jp, _ = register_fonts()
        width, height = A4
        left = 18 * mm
        right = width - 18 * mm
        canvas.setFont(jp, 9)
        canvas.setFillColor(colors.HexColor("#5b6675"))
        canvas.drawString(left, height - 22, title[:60])
        canvas.drawRightString(right, height - 22, _dt.date.today().isoformat())
        canvas.setStrokeColor(colors.HexColor("#d7dfe9"))
        canvas.setLineWidth(0.6)
        canvas.line(left, height - 27, right, height - 27)

        canvas.setFont(jp, 8)
        canvas.setFillColor(colors.HexColor("#8a94a3"))
        canvas.drawString(left, 16, config.APP_NAME)
        mode_label = {
            "both": "原文 + 訳文", "src": "原文のみ", "tgt": "訳文のみ",
            "ja": "日本語のみ", "en": "English only",
        }.get(mode, mode)
        canvas.drawCentredString(width / 2, 16, f"{mode_label}   - {doc.page} -")
        canvas.restoreState()
    return on_page


def default_pdf_name() -> str:
    return config.APP_NAME + "_" + _dt.datetime.now().strftime("%Y%m%d-%H%M") + ".pdf"


def _page_char_limit(font_size: int) -> int:
    """1ページに 2 言語を収めるための、1言語あたりの目安文字数。"""
    text_w = (210 - 2 * config.PDF_MARGIN_MM) * 72 / 25.4
    text_h = (297 - 22 - 18) * 72 / 25.4
    chars_per_line = max(8, int(text_w / (font_size * 0.9)))
    lines = max(4, int(text_h / (font_size * 1.65)))
    return max(60, int(chars_per_line * lines * 0.45))


def _split_long(text: str, limit: int = 400):
    """1文が異常に長い場合の保険。ページに収まる長さに分割する。"""
    text = text or ""
    if len(text) <= limit:
        return [text]
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + limit)
        if end < len(text):
            cut = max(text.rfind("。", start, end), text.rfind(". ", start, end),
                      text.rfind(" ", start, end), text.rfind("、", start, end))
            if cut > start + limit // 2:
                end = cut + 1
        out.append(text[start:end].strip())
        start = end
    return [x for x in out if x] or [""]


def build_pdf(path: str, pairs: List[dict], mode: str = "both",
              title: str = None, note=None, font_size: Optional[int] = None,
              items: Optional[Sequence[dict]] = None, header: bool = True):
    """pairs: [{'source','target','source_lang','target_lang','para'}]"""
    title = title or config.APP_NAME
    font_size = font_size or config.ui_font_size()
    styles = _styles(font_size)
    jp, _ = register_fonts()

    doc = BaseDocTemplate(
        path, pagesize=A4,
        leftMargin=config.PDF_MARGIN_MM * mm,
        rightMargin=config.PDF_MARGIN_MM * mm,
        topMargin=22 * mm,
        bottomMargin=18 * mm,
        title=title,
        author=config.APP_NAME,
        subject="Bilingual two-line document",
    )
    frame = Frame(
        doc.leftMargin, doc.bottomMargin, doc.width, doc.height,
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="main",
    )
    on_page = _header_footer(title, mode) if header else (lambda canvas, doc: None)
    doc.addPageTemplates([PageTemplate(id="main", frames=[frame], onPage=on_page)])

    story = []
    last_para = None
    if items is None:
        units = [{"type": "pair", "pair": p} for p in pairs]
    else:
        units = list(items)
    for unit in units:
        if unit.get("type") == "image":
            flow = image_flowable(unit.get("data") or b"", doc.width, 120 * mm)
            if flow is not None:
                story.append(Spacer(1, 6))
                story.append(flow)
                alt = (unit.get("alt") or "").strip()
                if alt:
                    style = styles["src"]["ja"]
                    story.append(Spacer(1, 2))
                    p = Paragraph(escape(alt), style)
                    p.hAlign = "CENTER"
                    story.append(p)
                story.append(Spacer(1, 8))
            continue
        pair = unit.get("pair") or {}
        src_lang = pair.get("source_lang", "ja")
        tgt_lang = pair.get("target_lang", "en")
        if src_lang not in config.WAKURO_LANGUAGES:
            src_lang = "ja"
        if tgt_lang not in config.WAKURO_LANGUAGES or tgt_lang == src_lang:
            tgt_lang = config.default_target(src_lang)
        source = pair.get("source", "") or ""
        target = pair.get("target", "") or ""
        texts = {src_lang: source, tgt_lang: target}
        para = pair.get("para", 0)
        if last_para is not None and para != last_para:
            story.append(Spacer(1, 10))
        limit = _page_char_limit(font_size)
        chunks = {lang: _split_long(texts.get(lang, ""), limit)
                  for lang in (src_lang, tgt_lang)}
        count = max(len(chunks[src_lang]), len(chunks[tgt_lang]))
        for k in range(count):
            part = {
                lang: (chunks[lang][k] if k < len(chunks[lang]) else "")
                for lang in (src_lang, tgt_lang)
            }
            story.append(PairFlowable(part, src_lang, tgt_lang, mode, styles))
            story.append(Spacer(1, 2))
        last_para = para

    if not story:
        story.append(Paragraph("（内容がありません）", styles["src"]["ja"]))

    if note is not None and note.has_content():
        story.append(PageBreak())
        story.append(Paragraph("図版ノート", styles["heading"]))
        story.append(Spacer(1, 6))
        story.append(NotesFlowable(note))

    doc.build(story)
    return path


def open_pdf(path: str) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def print_pdf(path: str) -> None:
    """Windows: 既定の PDF アプリに印刷を依頼。失敗時は開くだけ。"""
    if os.name == "nt":
        try:
            os.startfile(path, "print")  # type: ignore[attr-defined]
            return
        except OSError:
            pass
    open_pdf(path)
