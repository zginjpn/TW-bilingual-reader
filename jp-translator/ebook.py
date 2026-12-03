"""書籍・文書（EPUB / PDF / Word / HTML / テキスト）の読み込み。

本文（段落）と画像を「本に載っている順番」で取り出す。
スキャンした PDF（画像だけ）は未対応。

    book = load_book("book.epub")
    for block in book.blocks:
        block.kind  # "text" / "image"
"""

from __future__ import annotations

import hashlib
import os
import re
import zipfile
from html.parser import HTMLParser
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List
from urllib.parse import unquote, urlparse

try:                       # PDF 用（無くても EPUB / テキストは動く）
    import fitz  # PyMuPDF
except Exception:          # noqa: BLE001
    fitz = None


class EbookError(RuntimeError):
    """EPUB を読めなかったときの、そのまま表示できるメッセージ。"""


BLOCK_TAGS = {
    "p", "h1", "h2", "h3", "h4", "h5", "h6",
    "li", "blockquote", "pre", "figcaption", "td", "th",
    "div", "section", "article", "header", "footer", "aside",
}
SKIP_TAGS = {"script", "style", "nav", "head", "title", "meta", "link"}


@dataclass
class Block:
    kind: str                 # "text" / "image"
    text: str = ""
    data: bytes = b""
    name: str = ""
    alt: str = ""


@dataclass
class Ebook:
    title: str
    blocks: List[Block] = field(default_factory=list)
    source_path: str = ""

    @property
    def text_blocks(self):
        return [b for b in self.blocks if b.kind == "text"]

    @property
    def image_blocks(self):
        return [b for b in self.blocks if b.kind == "image"]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _clean(text: str) -> str:
    text = (text or "").replace("\u3000", " ").replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return text.strip()


def _join(base: str, href: str) -> str:
    href = unquote(urlparse(href or "").path)
    path = os.path.normpath(os.path.join(base, href)).replace("\\", "/")
    return path.lstrip("./")


def _attr_href(el) -> str:
    for key, value in el.attrib.items():
        if _local(key) in ("href", "src"):
            return value or ""
    return ""


class _BlockParser(HTMLParser):
    """壊れた HTML（<img> が閉じていない等）でも読める、ゆるい本文抽出。"""

    def __init__(self, base: str, load_image, out: List[Block]):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.load_image = load_image
        self.out = out
        self.skip_depth = 0
        self.buf: List[str] = []

    def flush(self):
        text = _clean("".join(self.buf))
        self.buf = []
        if text:
            self.out.append(Block("text", text=text))

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in ("script", "style", "head", "nav", "title"):
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag == "br":
            self.buf.append(" ")
            return
        if tag in ("img", "image"):
            self.flush()
            attrs = dict((k.lower(), v or "") for k, v in attrs)
            src = attrs.get("src") or attrs.get("href") or ""
            if src:
                path = _join(self.base, src)
                try:
                    data = self.load_image(path)
                except Exception:
                    data = None
                if data and len(data) >= 200:
                    self.out.append(Block("image", data=data, name=path,
                                          alt=_clean(attrs.get("alt", ""))))
            return
        if tag in BLOCK_TAGS:
            self.flush()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("script", "style", "head", "nav", "title"):
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth:
            return
        if tag in BLOCK_TAGS:
            self.flush()

    def handle_data(self, data):
        if not self.skip_depth:
            self.buf.append(data)


def _parse_html_tolerant(raw: bytes, base: str, load_image) -> List[Block]:
    out: List[Block] = []
    parser = _BlockParser(base, load_image, out)
    try:
        parser.feed(raw.decode("utf-8", "replace"))
        parser.close()
    except Exception:
        pass
    parser.flush()
    return out


def _parse_xhtml(raw: bytes, base: str, load_image) -> List[Block]:
    """XHTML から本文と画像を順番どおりに取り出す。

    load_image(path) は画像バイト列（無ければ None）を返す関数。
    EPUB では zip から、HTML ではディスクから読む。
    """
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        # HTML5（<img> 未閉鎖など）はゆるいパーサで読む
        return _parse_html_tolerant(raw, base, load_image)

    out: List[Block] = []

    def add_image(el):
        src = _attr_href(el)
        if not src:
            return
        path = _join(base, src)
        try:
            data = load_image(path)
        except Exception:
            data = None
        if not data or len(data) < 200:     # 壊れた画像・極小アイコンは捨てる
            return
        out.append(Block("image", data=data, name=path,
                         alt=_clean(el.get("alt", "") or "")))

    def walk(el):
        tag = _local(el.tag)
        if tag in SKIP_TAGS:
            return
        if tag in ("img", "image"):
            add_image(el)
            return
        if tag in BLOCK_TAGS:
            has_block_child = any(
                _local(child.tag) in BLOCK_TAGS for child in el.iter() if child is not el
            )
            if not has_block_child:
                text = _clean("".join(el.itertext()))
                if text:
                    out.append(Block("text", text=text))
                for child in el.iter():
                    if child is el:
                        continue
                    if _local(child.tag) in ("img", "image"):
                        add_image(child)
                return
        for child in list(el):
            walk(child)

    body = None
    for el in root.iter():
        if _local(el.tag) == "body":
            body = el
            break
    walk(body if body is not None else root)
    return out


def load_pdf(path: str) -> Ebook:
    """文字が埋め込まれた PDF を、本文と画像の順番で取り出す。

    スキャンした本（画像だけの PDF）は文字が無いので翻訳できない。
    """
    if fitz is None:
        raise EbookError("PDF を読む部品（PyMuPDF）が見つかりません。")
    try:
        doc = fitz.open(path)
    except Exception as e:                      # noqa: BLE001
        raise EbookError("PDF を開けませんでした：" + str(e)[:160]) from e
    blocks: List[Block] = []
    seen = set()
    try:
        title = ((doc.metadata or {}).get("title") or "").strip()
        for page in doc:
            height = page.rect.height or 1.0
            items = []
            try:
                data = page.get_text("dict")
            except Exception:                   # noqa: BLE001
                data = {"blocks": []}
            for b in data.get("blocks", []):
                bbox = b.get("bbox") or [0, 0, 0, 0]
                y, x = float(bbox[1]), float(bbox[0])
                if b.get("type") == 0:
                    lines = []
                    for line in b.get("lines", []):
                        text = "".join(sp.get("text", "") for sp in line.get("spans", []))
                        if text.strip():
                            lines.append(text.strip())
                    text = _clean(" ".join(lines))
                    if not text:
                        continue
                    compact = text.replace(" ", "")
                    if ((y < height * 0.055 or y > height * 0.95)
                            and len(compact) <= 5 and compact.isdigit()):
                        continue
                    items.append((y, x, "text", text))
                elif b.get("type") == 1:
                    raw = b.get("image")
                    if not raw or len(raw) < 500:
                        continue
                    key = hashlib.md5(raw).hexdigest()
                    if key in seen:
                        continue
                    seen.add(key)
                    items.append((y, x, "image", raw))
            items.sort(key=lambda it: (round(it[0], 1), it[1]))
            for _y, _x, kind, payload in items:
                if kind == "text":
                    blocks.append(Block("text", text=payload))
                else:
                    blocks.append(Block("image", data=payload, name="pdf", alt=""))
    finally:
        doc.close()
    if not any(b.kind == "text" for b in blocks):
        raise EbookError(
            "この PDF は文字が入っていない（スキャンした本）ため翻訳できません。" + chr(10) +
            "OCR（文字認識）が必要です。"
        )
    return Ebook(title=title or os.path.splitext(os.path.basename(path))[0],
                 blocks=blocks, source_path=path)


def _read_text_file(path: str) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp932", "utf-16", "euc-jp"):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def load_text(path: str, title: str = "") -> Ebook:
    text = _read_text_file(path)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    blocks = []
    for para in paragraphs:
        para = _clean(" ".join(line.strip() for line in para.splitlines()))
        if para:
            blocks.append(Block("text", text=para))
    if not blocks:
        raise EbookError("このテキストは空です。")
    return Ebook(title=title or os.path.splitext(os.path.basename(path))[0],
                 blocks=blocks, source_path=path)


def _docx_images(element, doc):
    """Word の段落/表セル内のインライン画像を、出現順に取り出す。"""
    from docx.oxml.ns import qn

    out = []
    for blip in element.iter(qn("a:blip")):
        rid = blip.get(qn("r:embed")) or blip.get(qn("r:link"))
        if not rid:
            continue
        part = None
        try:
            part = doc.part.related_parts.get(rid)
        except Exception:
            part = None
        blob = getattr(part, "blob", None)
        if blob is None:
            blob = getattr(getattr(part, "image", None), "blob", None)
        if not blob or len(blob) < 200:
            continue
        alt = ""
        node = blip
        while node is not None:
            if node.tag in (qn("wp:inline"), qn("wp:anchor")):
                docpr = node.find(qn("wp:docPr"))
                if docpr is not None:
                    alt = docpr.get("descr") or docpr.get("title") or ""
                break
            node = node.getparent()
        name = str(getattr(part, "partname", "") or rid)
        out.append((blob, name, alt))
    return out


def load_docx(path: str, title: str = "") -> Ebook:
    """Word (.docx) の本文・表・画像を、文書内の順番で取り出す。"""
    try:
        from docx import Document as WordDocument
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as e:
        raise EbookError("Word を読む部品（python-docx）が見つかりません。") from e
    try:
        doc = WordDocument(path)
    except Exception as e:                      # noqa: BLE001
        raise EbookError("Word を開けませんでした：" + str(e)[:160]) from e

    def add_paragraph_text(element):
        text = _clean((element.text or "").strip())
        if text:
            blocks.append(Block("text", text=text))

    blocks: List[Block] = []
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag.endswith("}p"):
            para = Paragraph(child, doc)
            add_paragraph_text(para)
            for data, name, alt in _docx_images(child, doc):
                blocks.append(Block("image", data=data, name=name, alt=alt))
        elif child.tag.endswith("}tbl"):
            table = Table(child, doc)
            for row in table.rows:
                cells = [_clean((c.text or "").strip()) for c in row.cells]
                cells = [c for c in cells if c]
                if cells:
                    blocks.append(Block("text", text=" | ".join(cells)))
                for cell in row.cells:
                    for data, name, alt in _docx_images(cell._tc, doc):
                        blocks.append(Block("image", data=data, name=name, alt=alt))

    if not blocks:
        raise EbookError("この Word ファイルには本文がありません（画像だけの文書は未対応です）。")
    if not title:
        try:
            title = (doc.core_properties.title or "").strip()
        except Exception:
            title = ""
    return Ebook(title=title or os.path.splitext(os.path.basename(path))[0],
                 blocks=blocks, source_path=path)


def load_html(path: str, title: str = "") -> Ebook:
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise EbookError("ファイルを開けませんでした：" + str(e)) from e
    base = os.path.dirname(os.path.abspath(path))

    def read_image(p):
        try:
            with open(p, "rb") as f:
                return f.read()
        except OSError:
            return None

    blocks = _parse_xhtml(raw, base, read_image)
    if not blocks:
        raise EbookError("この HTML から本文を取り出せませんでした。")
    if not title:
        m = re.search(rb"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
        if m:
            title = _clean(m.group(1).decode("utf-8", "replace"))
    return Ebook(title=title or os.path.splitext(os.path.basename(path))[0],
                 blocks=blocks, source_path=path)


def _sniff(path: str) -> str:
    """拡張子ではなく中身で形式を判定する。"""
    try:
        with open(path, "rb") as f:
            head = f.read(512)
    except OSError as e:
        raise EbookError("ファイルを開けませんでした：" + str(e)) from e
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
                if "word/document.xml" in names:
                    return "docx"
                if "META-INF/container.xml" in names:
                    return "epub"
        except Exception:
            pass
        return "zip"
    if head.startswith(b"BOOKMOBI") or b"BOOKMOBI" in head[:100]:
        return "mobi"
    lower = head.lower()
    if b"<!doctype html" in lower or b"<html" in lower:
        return "html"
    if b"\x00" in head:
        return "unknown"
    return "text"


def load_book(path: str) -> Ebook:
    """形式を判定して読み込む（EPUB / PDF / テキスト / HTML）。"""
    ext = os.path.splitext(path)[1].lower()
    kind = _sniff(path)
    if kind == "pdf":
        return load_pdf(path)
    if kind == "epub":
        return load_epub(path)
    if kind == "docx":
        return load_docx(path)
    if kind == "mobi":
        raise EbookError(
            "Kindle 形式（MOBI / AZW3）は未対応です。" + chr(10) +
            "Calibre で EPUB に変換してから開いてください。")
    if kind == "zip":
        raise EbookError(
            "この ZIP は EPUB ではありません。" + chr(10) +
            "EPUB ファイル（.epub）を選んでください。")
    if kind == "html" or ext in (".html", ".htm", ".xhtml"):
        return load_html(path)
    if kind == "text":
        return load_text(path)
    raise EbookError(
        "対応していない形式です。" + chr(10) +
        "EPUB / PDF / テキスト（.txt, .md, .html）が使えます。")


def load_epub(path: str) -> Ebook:
    try:
        zf = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        raise EbookError("EPUB を開けませんでした：" + str(e)) from e
    with zf:
        names = set(zf.namelist())
        opf_path = None
        container = "META-INF/container.xml"
        if container in names:
            try:
                croot = ET.fromstring(zf.read(container))
                for el in croot.iter():
                    if _local(el.tag) == "rootfile" and el.get("full-path"):
                        opf_path = el.get("full-path")
                        break
            except ET.ParseError:
                pass
        if not opf_path:
            opf_path = next((n for n in sorted(names) if n.lower().endswith(".opf")), None)
        if not opf_path or opf_path not in names:
            raise EbookError("EPUB の構成ファイル（OPF）が見つかりません。")

        try:
            opf = ET.fromstring(zf.read(opf_path))
        except ET.ParseError as e:
            raise EbookError("EPUB の構成ファイルを解析できません。") from e

        base = os.path.dirname(opf_path)
        title = ""
        manifest = {}
        spine = []
        for el in opf.iter():
            tag = _local(el.tag)
            if tag == "title" and el.text and not title:
                title = el.text.strip()
            elif tag == "item":
                iid, href = el.get("id"), el.get("href")
                if iid and href:
                    manifest[iid] = {
                        "href": href,
                        "type": (el.get("media-type") or "").lower(),
                        "props": (el.get("properties") or "").lower(),
                    }
            elif tag == "itemref":
                idref = el.get("idref")
                if idref:
                    spine.append(idref)

        order = [manifest[i] for i in spine if i in manifest]
        if not order:
            order = [m for m in manifest.values() if "html" in m["type"]]
        if not order:
            raise EbookError("EPUB に本文（HTML）が見つかりません。")

        blocks: List[Block] = []
        for item in order:
            doc_path = _join(base, item["href"])
            if doc_path not in names:
                continue
            blocks.extend(_parse_xhtml(
                zf.read(doc_path), os.path.dirname(doc_path),
                lambda p: zf.read(p) if p in names else None))

        # 表紙（spine 外）があれば先頭に置く
        for item in manifest.values():
            if "cover-image" in item["props"]:
                p = _join(base, item["href"])
                if p in names:
                    blocks.insert(0, Block("image", data=zf.read(p), name=p, alt="表紙"))
                    break

    if not title:
        title = os.path.splitext(os.path.basename(path))[0]
    if not any(b.kind == "text" for b in blocks) and not any(b.kind == "image" for b in blocks):
        raise EbookError("この EPUB から本文を取り出せませんでした（DRM 付きの可能性があります）。")
    return Ebook(title=title, blocks=blocks, source_path=path)
