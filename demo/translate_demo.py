"""デモ絵本を翻訳して、図版入り A4 PDF を作る。"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "jp-translator"))

import config
from docmodel import Document, build_document
from ebook import load_book
from engines import GoogleWebTranslator, translate_document
from glossary import Glossary
from export_pdf import build_pdf
from export_word import build_word


def translate(epub_path, direction, out_pdf, title, out_word=None):
    book = load_book(epub_path)
    src, tgt = direction.split("-", 1)
    doc = Document(source_text="", source_lang=src, target_lang=tgt, direction=direction)
    for bi, block in enumerate(book.blocks):
        if block.kind != "text":
            continue
        sub = build_document(block.text, direction)
        for seg in sub.segments:
            seg.sid = len(doc.segments)
            seg.para = bi
            doc.segments.append(seg)
    print(f"[{title}] blocks={len(book.blocks)} text={len(book.text_blocks)} "
          f"images={len(book.image_blocks)} sentences={len(doc.segments)}")
    glossary = Glossary.load(config.GLOSSARY_PATH)
    engine = GoogleWebTranslator(workers=3)
    t0 = time.time()

    def prog(done, total):
        if done == total or done % 20 == 0:
            print(f"  {done}/{total}  {time.time()-t0:.1f}s", flush=True)

    result = translate_document(doc, engine, glossary, cache=None, progress=prog)
    print(f"  done {result.total} sentences / {result.elapsed:.1f}s / terms {result.applied}")
    by_block = {}
    for i, pair in enumerate(result.pairs):
        by_block.setdefault(pair.get("para"), []).append(i)
    items = []
    for bi, block in enumerate(book.blocks):
        if block.kind == "image":
            items.append({"type": "image", "data": block.data, "alt": block.alt})
        else:
            for i in by_block.get(bi, []):
                items.append({"type": "pair", "pair": result.pairs[i]})
    os.makedirs(os.path.dirname(out_pdf), exist_ok=True)
    build_pdf(out_pdf, result.pairs, "both", title=title, items=items)
    print(f"  PDF: {out_pdf} ({os.path.getsize(out_pdf)/1e6:.2f} MB)")
    if out_word:
        build_word(out_word, result.pairs, "both", title=title, items=items)
        print(f"  Word: {out_word} ({os.path.getsize(out_word)/1e6:.2f} MB)")
    return result


if __name__ == "__main__":
    books = os.path.join(HERE, "books")
    out = os.path.join(HERE, "output")
    translate(os.path.join(books, "デモ絵本_図形の本_ja.epub"), "ja-en",
              os.path.join(out, "図形の本_日英対訳.pdf"), "図形の本（日英2行）",
              os.path.join(out, "図形の本_日英対訳.docx"))
    translate(os.path.join(books, "The_Tale_of_Peter_Rabbit_en.epub"), "en-ja",
              os.path.join(out, "Peter_Rabbit_日英対訳.pdf"),
              "The Tale of Peter Rabbit（英日2行）",
              os.path.join(out, "Peter_Rabbit_日英対訳.docx"))
