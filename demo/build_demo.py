"""デモ用の絵本（EPUB）を作る。

1) パブリックドメインの絵本（The Tale of Peter Rabbit, Gutenberg #14838）から
   Gutenberg の定型文を除いて、図版つきの EPUB に組み直す。
2) 日本語の図形の絵本を、PIL で図を描いて作る。
"""
import io
import os
import re
import zipfile
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "source")
OUT = os.path.join(HERE, "books")
os.makedirs(OUT, exist_ok=True)
os.makedirs(SRC, exist_ok=True)


def write_epub(path, title, author, lang, blocks, cover=None):
    """blocks: [(kind, payload)] kind=text/image"""
    items = []
    images = []
    for i, (kind, payload) in enumerate(blocks):
        if kind == "image":
            name = f"images/img{i:03d}.jpg"
            data, alt = payload
            images.append((name, data, alt))
    html = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>',
            escape(title), '</title></head><body>']
    ii = 0
    for kind, payload in blocks:
        if kind == "text":
            text = re.sub(r"\s+", " ", payload).strip()
            if text:
                html.append("<p>" + escape(text) + "</p>")
        else:
            data, alt = payload
            name = images[ii][0]
            html.append(f'<p class="fig"><img src="{name}" alt="{escape(alt or "")}"/></p>')
            ii += 1
    html.append("</body></html>")

    opf = f'''<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="id">demo-{escape(title)}</dc:identifier>
<dc:title>{escape(title)}</dc:title>
<dc:creator>{escape(author)}</dc:creator>
<dc:language>{lang}</dc:language>
</metadata>
<manifest>
<item id="ch" href="ch.xhtml" media-type="application/xhtml+xml"/>
{"".join(f'<item id="i{n}" href="{name}" media-type="image/jpeg"/>' for n, (name, _d, _a) in enumerate(images))}
</manifest>
<spine><itemref idref="ch"/></spine>
</package>'''

    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?><container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                   '<rootfile full-path="OEBPS/content.opf" '
                   'media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/ch.xhtml", "\n".join(html))
        for name, data, _alt in images:
            z.writestr("OEBPS/" + name, data)
    print("wrote", path, len(blocks), "blocks")


def clean_peter_rabbit():
    from ebook import load_epub
    src = os.path.join(SRC, "peter_rabbit.epub")
    book = load_epub(src)
    # Gutenberg の定型文を落とす
    start = end = None
    for i, b in enumerate(book.blocks):
        if b.kind != "text":
            continue
        if start is None and "START OF THE PROJECT GUTENBERG EBOOK" in b.text.upper():
            start = i
        if "END OF THE PROJECT GUTENBERG EBOOK" in b.text.upper():
            end = i
            break
    cover = next((b for b in book.blocks if b.kind == "image" and "cover" in b.name.lower()), None)
    body = book.blocks[(start + 1 if start is not None else 0):(end if end is not None else len(book.blocks))]
    blocks = []
    if cover is not None:
        blocks.append(("image", (cover.data, cover.alt or "cover")))
    for b in body:
        if b.kind == "image":
            blocks.append(("image", (b.data, b.alt)))
        elif b.text.strip():
            blocks.append(("text", b.text))
    write_epub(os.path.join(OUT, "The_Tale_of_Peter_Rabbit_en.epub"),
               "The Tale of Peter Rabbit", "Beatrix Potter", "en", blocks)
    return blocks


def japanese_book():
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/YuGothM.ttc", 30)
        small = ImageFont.truetype("C:/Windows/Fonts/YuGothM.ttc", 24)
    except Exception:
        font = small = None
    BLUE = (29, 63, 94)
    RED = (170, 50, 50)
    GRAY = (110, 120, 130)

    def canvas():
        img = Image.new("RGB", (900, 520), (255, 255, 255))
        return img, ImageDraw.Draw(img)

    def save(img, name):
        p = os.path.join(HERE, name)
        img.save(p, "JPEG", quality=92)
        return open(p, "rb").read(), ""

    figures = []

    img, d = canvas()
    d.ellipse((230, 60, 670, 500), outline=BLUE, width=6)
    d.line((230, 280, 670, 280), fill=RED, width=6)
    d.text((390, 300), "直径", fill=RED, font=font)
    d.text((560, 120), "半円", fill=BLUE, font=font)
    d.text((60, 40), "円を直径で2つに分ける", fill=GRAY, font=small)
    figures.append(save(img, "_fig1.jpg"))

    img, d = canvas()
    d.polygon([(450, 60), (170, 450), (730, 450)], outline=BLUE, width=6)
    d.text((420, 470), "底辺", fill=GRAY, font=small)
    d.text((300, 150), "辺", fill=RED, font=font)
    d.text((560, 150), "辺", fill=RED, font=font)
    figures.append(save(img, "_fig2.jpg"))

    img, d = canvas()
    d.rectangle((180, 90, 720, 430), outline=BLUE, width=6)
    d.line((180, 90, 720, 430), fill=RED, width=4)
    d.line((180, 430, 720, 90), fill=RED, width=4)
    d.text((390, 450), "長方形", fill=GRAY, font=small)
    d.text((400, 250), "対角線", fill=RED, font=font)
    figures.append(save(img, "_fig3.jpg"))

    img, d = canvas()
    # 立方体
    d.polygon([(300, 160), (560, 160), (700, 240), (440, 240)], outline=BLUE, width=5)
    d.polygon([(300, 160), (300, 400), (440, 480), (440, 240)], outline=BLUE, width=5)
    d.polygon([(560, 160), (560, 400), (700, 480), (700, 240)], outline=BLUE, width=5)
    d.polygon([(440, 240), (700, 240), (700, 480), (440, 480)], outline=BLUE, width=5)
    d.polygon([(300, 400), (560, 400), (700, 480), (440, 480)], outline=BLUE, width=5)
    d.text((360, 500), "立方体（6つの正方形）", fill=GRAY, font=small)
    figures.append(save(img, "_fig4.jpg"))

    blocks = [
        ("text", "図形ってなんだろう"),
        ("text", "身のまわりには、いろいろな形があります。まるい時計、さんかくの標識、しかくい窓。これらを形の名前で呼ぶと、友だちに正しく伝えることができます。"),
        ("text", "第1章 半円と直径"),
        ("text", "円を直径で2つに分けると、それぞれの形は半円になります。直径は円の中心を通るまっすぐな線で、円をちょうど半分に分けます。"),
        ("image", figures[0]),
        ("text", "半円の弧の長さは、円周のちょうど半分になります。この関係は、小学校の算数で最初に学ぶ図形の性質のひとつです。"),
        ("text", "第2章 三角形"),
        ("text", "3本の直線で囲まれた形を三角形といいます。三角形の3つの角を合わせると、180度になります。"),
        ("image", figures[1]),
        ("text", "三角形は、屋根や橋、標識など、丈夫さが求められる場所に多く使われています。"),
        ("text", "第3章 長方形"),
        ("text", "4つの角がすべて直角の四角形を長方形といいます。向かい合う辺の長さは同じです。"),
        ("image", figures[2]),
        ("text", "長方形の対角線は、どちらも同じ長さになります。ノートや教科書のページも、長方形です。"),
        ("text", "第4章 立方体"),
        ("text", "6つの正方形の面で囲まれた立体を立方体といいます。さいころは、立方体の形をしています。"),
        ("image", figures[3]),
        ("text", "立方体の辺の数は12本、頂点の数は8つです。立体を言葉で説明すると、形の理解が深まります。"),
        ("text", "おわりに"),
        ("text", "図形の名前と性質を知ると、身のまわりのものを言葉で説明できるようになります。日本語と英語で同じ内容を並べて読むと、英語の表現も自然に身につきます。"),
    ]
    write_epub(os.path.join(OUT, "デモ絵本_図形の本_ja.epub"),
               "図形の本 — 半円・三角形・長方形・立方体", "TW デモ", "ja", blocks)


if __name__ == "__main__":
    clean_peter_rabbit()
    japanese_book()
