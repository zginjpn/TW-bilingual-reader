"""Word (.docx) 出力（2文2行 + 図版）。

- A4 縦。原文のすぐ下に訳文を置く。
- 原文=淡い青 / 訳文=淡い赤。Word 上でそのまま編集・コピーできる。
- EPUB / PDF の図版も、順番どおりに挿入する。
- 表示モード (both / src / tgt) を反映する。
"""

from __future__ import annotations

import datetime as _dt
import io as _io
import os
import subprocess
import sys
from typing import List, Optional, Sequence

from docx import Document as WordDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

import config

_SOURCE_FILL = "E8F2FB"
_TARGET_FILL = "FDECEC"
_SOURCE_INK = RGBColor(0x1D, 0x3F, 0x5E)
_TARGET_INK = RGBColor(0x7A, 0x2E, 0x2E)
_MUTED = RGBColor(0x6B, 0x74, 0x82)


def _font_names(lang: str):
    """(Latin font, East Asian font) for a language."""
    if lang == "zh":
        return "Microsoft YaHei", "Microsoft YaHei"
    if lang == "ko":
        return "Malgun Gothic", "Malgun Gothic"
    if lang == "ja":
        return "Yu Gothic", "Yu Gothic"
    if lang == "vi":
        # ベトナム語の声調記号に対応したフォント
        return "Arial", "Yu Gothic"
    return "Georgia", "Yu Gothic"


def _set_run_font(run, lang: str, size: float, bold: bool = False,
                  color: Optional[RGBColor] = None):
    latin, east = _font_names(lang)
    run.font.name = latin
    run.font.size = Pt(size)
    run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), latin)
    rfonts.set(qn("w:hAnsi"), latin)
    rfonts.set(qn("w:eastAsia"), east)


def _shade(paragraph, fill: str):
    ppr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    ppr.append(shd)


def _write_line(doc, text: str, lang: str, role: str, font_size: float,
                keep_with_next: bool = False):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.line_spacing = 1.12
    p.paragraph_format.keep_together = True
    p.paragraph_format.keep_with_next = keep_with_next
    if role == "src":
        _shade(p, _SOURCE_FILL)
        color = _SOURCE_INK
    else:
        _shade(p, _TARGET_FILL)
        color = _TARGET_INK
    run = p.add_run(text or "")
    _set_run_font(run, lang, font_size, color=color)
    return p


def _add_image(doc, data: bytes, alt: str, width_mm: float = 155.0):
    if not data:
        return False
    try:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run()
        try:
            run.add_picture(_io.BytesIO(data), width=Mm(width_mm))
        except Exception:
            # WEBP など python-docx が直接読めない形式は PNG に変換して入れる。
            from PIL import Image as PILImage
            img = PILImage.open(_io.BytesIO(data))
            img.load()
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            buf = _io.BytesIO()
            img.save(buf, "PNG")
            buf.seek(0)
            run.add_picture(buf, width=Mm(width_mm))
        if (alt or "").strip():
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap.paragraph_format.space_after = Pt(4)
            cr = cap.add_run(alt.strip())
            _set_run_font(cr, "ja", 9, color=_MUTED)
        return True
    except Exception:
        return False


def _visible(lang: str, role: str, mode: str) -> bool:
    if mode == "both":
        return True
    if mode == "src":
        return role == "src"
    if mode == "tgt":
        return role == "tgt"
    return lang == mode


def _setup_page(doc, title: str):
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.left_margin = Mm(18)
    section.right_margin = Mm(18)
    section.top_margin = Mm(20)
    section.bottom_margin = Mm(18)

    # ページヘッダー: タイトル + 日付
    header = section.header.paragraphs[0]
    header.text = f"{title[:60]}    {_dt.date.today().isoformat()}"
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for run in header.runs:
        _set_run_font(run, "ja", 9, color=_MUTED)

    # フッター: アプリ名 + ページ番号
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run(config.APP_NAME + "   ")
    _set_run_font(run, "en", 8, color=_MUTED)
    _add_page_field(footer)


def _add_page_field(paragraph):
    run = paragraph.add_run()
    _set_run_font(run, "en", 8, color=_MUTED)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(end)


def default_word_name() -> str:
    return config.APP_NAME + "_" + _dt.datetime.now().strftime("%Y%m%d-%H%M") + ".docx"


def build_word(path: str, pairs: List[dict], mode: str = "both",
               title: str = None, font_size: float = 11.0,
               items: Optional[Sequence[dict]] = None):
    """pairs を Word (.docx) に書き出す。

    items を渡すと、電子書籍の図版を本文の順番どおりに挿入する。
    """
    title = title or config.APP_NAME
    doc = WordDocument()
    _setup_page(doc, title)

    # 本文の既定スタイル
    normal = doc.styles["Normal"]
    normal.font.name = "Yu Gothic"
    normal.font.size = Pt(font_size)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Yu Gothic")

    # タイトル（本文先頭）
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(title)
    _set_run_font(run, "ja", font_size + 4, bold=True)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(10)
    run = p.add_run(_dt.date.today().isoformat())
    _set_run_font(run, "en", 9, color=_MUTED)

    units = list(items) if items is not None else [
        {"type": "pair", "pair": pair} for pair in pairs
    ]
    last_para = None
    for unit in units:
        if unit.get("type") == "image":
            _add_image(doc, unit.get("data") or b"", unit.get("alt") or "")
            continue
        pair = unit.get("pair") or {}
        src_lang = pair.get("source_lang", "ja")
        tgt_lang = pair.get("target_lang", "en")
        if src_lang not in config.WAKURO_LANGUAGES:
            src_lang = "ja"
        if tgt_lang not in config.WAKURO_LANGUAGES or tgt_lang == src_lang:
            tgt_lang = config.default_target(src_lang)
        para = pair.get("para", 0)
        if last_para is not None and para != last_para:
            gap = doc.add_paragraph()
            gap.paragraph_format.space_after = Pt(0)
            gap.paragraph_format.line_spacing = 0.5
        source = pair.get("source", "") or ""
        target = pair.get("target", "") or ""
        wrote = False
        if source and _visible(src_lang, "src", mode):
            _write_line(doc, source, src_lang, "src", font_size,
                        keep_with_next=bool(target and _visible(tgt_lang, "tgt", mode)))
            wrote = True
        if target and _visible(tgt_lang, "tgt", mode):
            p = _write_line(doc, target, tgt_lang, "tr", font_size)
            p.paragraph_format.space_after = Pt(5)
            wrote = True
        if wrote:
            last_para = para

    doc.core_properties.title = title
    doc.core_properties.author = config.APP_NAME
    doc.core_properties.subject = "Bilingual two-line document"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    doc.save(path)
    return path


def open_word(path: str) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
