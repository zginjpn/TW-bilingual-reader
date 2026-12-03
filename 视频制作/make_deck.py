"""TW 紹介スライド（PPT風）を 1920x1080 の MP4 にする。

- 実画面スクリーンショット / 出力 PDF / 設定ダイアログを使用
- 右側に日本語の説明、左側にビジュアル
- 30fps / H.264 / BGM 付き
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import wave
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
STATES = HERE / "states"
OUT = HERE / "deck"
OUT.mkdir(exist_ok=True)
LIVE = HERE / "live"
LIVE_META = json.loads((LIVE / "live_meta.json").read_text(encoding="utf-8"))
LIVE_CURSOR = {
    "live1": json.loads((LIVE / "cursor1.json").read_text(encoding="utf-8")),
    "live2": json.loads((LIVE / "cursor2.json").read_text(encoding="utf-8")),
}
LIVE_ORIGIN = (9, 38)
LIVE_TRIM = {"live1": 0.4, "live2": 0.4}
# 2 回目のクリック位置（画面座標）。live1 は原文行、live2 は英語の原文行。
LIVE_SECOND_CLICK = {
    "live1": (229, 263),
    "live2": (264, 446),
}
# live1 の 1 回目は録画時に訳文行をクリックしているため、原文行に補正する。
LIVE_FIRST_CLICK = {
    "live1": (229, 221),
}

W, H = 1920, 1080
FPS = 30
VIS_W, VIS_H = 1024, 790
VIS_X, VIS_Y = 88, 158

BG = (246, 242, 234)
BG_BOTTOM = (239, 233, 222)
INK = (28, 32, 40)
INK_SOFT = (95, 90, 82)
MUTED = (139, 132, 121)
LINE = (226, 219, 206)
CARD = (255, 253, 249)
TEAL = (15, 111, 102)
TEAL_DARK = (11, 90, 83)
TEAL_LIGHT = (224, 240, 236)
VERMILION = (201, 70, 61)
AMBER = (242, 179, 61)
AMBER_LIGHT = (255, 243, 214)
BLUE_LIGHT = (232, 242, 251)
RED_LIGHT = (253, 236, 236)
WHITE = (255, 255, 255)

FONT_B = "C:/Windows/Fonts/YuGothB.ttc"
FONT_M = "C:/Windows/Fonts/YuGothM.ttc"
FONT_R = "C:/Windows/Fonts/YuGothR.ttc"
FONT_SERIF = "C:/Windows/Fonts/yumin.ttf"


@lru_cache(maxsize=128)
def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def measure(draw: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont) -> float:
    return draw.textlength(text, font=f)


def wrap_text(draw, text: str, f, max_w: float) -> list[str]:
    """日本語は文字単位、英数字は単語単位で折り返す。"""
    tokens: list[str] = []
    buf = ""
    for ch in text:
        if ch == "\n":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append("\n")
            continue
        if ch == " ":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(" ")
            continue
        if ord(ch) < 128 and (ch.isalnum() or ch in "-_/.,:;'!?"):
            buf += ch
            continue
        if buf:
            tokens.append(buf)
            buf = ""
        tokens.append(ch)
    if buf:
        tokens.append(buf)

    lines: list[str] = []
    cur = ""
    no_start = "、。，．！？）」』】〉》・：；"
    for tok in tokens:
        if tok == "\n":
            lines.append(cur.rstrip())
            cur = ""
            continue
        trial = cur + tok
        if measure(draw, trial, f) <= max_w or not cur:
            cur = trial
        else:
            if tok and tok[0] in no_start and cur:
                cur += tok
                continue
            lines.append(cur.rstrip())
            cur = tok.lstrip() if tok != " " else ""
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [""]


def rrect_layer(size, box, radius, fill) -> Image.Image:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=radius, fill=fill)
    return layer


def add_shadow(base: Image.Image, box, radius=20, blur=26, alpha=70, offset=(0, 14)) -> None:
    x0, y0, x1, y1 = box
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(
        (x0 + offset[0], y0 + offset[1], x1 + offset[0], y1 + offset[1]),
        radius=radius, fill=(18, 26, 38, alpha),
    )
    base.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def paste_card(base: Image.Image, img: Image.Image, box, radius=18, border=(255, 255, 255, 220), shadow_alpha=70):
    """box=(x,y,w,h) に画像を角丸で貼る。"""
    x, y, w, h = box
    add_shadow(base, (x, y, x + w, y + h), radius=radius,
               blur=max(14, radius), alpha=shadow_alpha)
    img = img.convert("RGB").resize((w, h), Image.LANCZOS)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    base.paste(img, (x, y), mask)
    if border:
        d = ImageDraw.Draw(base)
        d.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=radius,
                            outline=border, width=2)
    return base


def draw_chip(base: Image.Image, xy, text, fg=WHITE, bg=TEAL, f=None, pad=(16, 9), radius=10, icon=None):
    d = ImageDraw.Draw(base)
    f = f or font(FONT_B, 20)
    tw = measure(d, text, f)
    th = f.size
    x, y = xy
    w, h = tw + pad[0] * 2, th + pad[1] * 2
    d.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=bg)
    d.text((x + pad[0], y + pad[1] - 1), text, font=f, fill=fg)
    return (x, y, w, h)


def callout(base: Image.Image, box, color=AMBER, label=None, label_pos="top", f=None):
    """半透明のハイライト + 角丸枠 + ラベル。"""
    x, y, w, h = box
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.rounded_rectangle((x, y, x + w, y + h), radius=12,
                        fill=(*color, 38), outline=(*color, 255), width=5)
    base.alpha_composite(overlay)
    if label:
        f = f or font(FONT_B, 19)
        d = ImageDraw.Draw(base)
        tw = measure(d, label, f)
        if label_pos == "top":
            lx, ly = x + 10, y - 36
        elif label_pos == "bottom":
            lx, ly = x + 10, y + h + 8
        else:
            lx, ly = x + w + 10, y
        ly = max(2, ly)
        d.rounded_rectangle((lx, ly, lx + tw + 20, ly + 32), radius=8,
                            fill=(*AMBER, 255))
        d.text((lx + 10, ly + 4), label, font=f, fill=(48, 36, 12))


def arrow(draw, start, end, color=AMBER, width=5, head=14):
    draw.line([start, end], fill=color, width=width)
    ang = math.atan2(end[1] - start[1], end[0] - start[0])
    pts = [
        end,
        (end[0] - head * math.cos(ang - 0.42), end[1] - head * math.sin(ang - 0.42)),
        (end[0] - head * math.cos(ang + 0.42), end[1] - head * math.sin(ang + 0.42)),
    ]
    draw.polygon(pts, fill=color)


def cursor_icon(base: Image.Image, xy, scale=1.0):
    x, y = xy
    pts = [(0, 0), (0, 30), (8, 23), (13, 35), (19, 32), (14, 21), (24, 21)]
    pts = [(x + px * scale, y + py * scale) for px, py in pts]
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon([(px + 2, py + 3) for px, py in pts], fill=(0, 0, 0, 90))
    base.alpha_composite(layer)
    d = ImageDraw.Draw(base)
    d.polygon(pts, fill=WHITE, outline=(20, 24, 30, 255), width=2)


def click_ripple(base: Image.Image, xy, r=26):
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x, y = xy
    for rr, a in ((r, 90), (max(4, r - 8), 130), (max(3, r - 15), 180)):
        d.ellipse((x - rr, y - rr, x + rr, y + rr), outline=(255, 255, 255, a), width=2)
    d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(255, 255, 255, 220))
    base.alpha_composite(layer)


# ---------------------------------------------------------------- background / chrome
def background() -> Image.Image:
    top = np.array(BG, dtype=np.float32)
    bot = np.array(BG_BOTTOM, dtype=np.float32)
    ramp = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    arr = (top[None, :] * (1 - ramp) + bot[None, :] * ramp).astype(np.uint8)
    arr = np.repeat(arr[:, None, :], W, axis=1)
    img = Image.fromarray(arr, "RGB").convert("RGBA")

    # うっすらしたドット方眼
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(dots)
    for y in range(48, H, 40):
        for x in range(48, W, 40):
            d.point((x, y), fill=(120, 108, 88, 16))
    img = Image.alpha_composite(img, dots)

    # 右上の淡い色面
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(glow)
    d.ellipse((W - 720, -300, W + 260, 620), fill=(15, 111, 102, 16))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    return Image.alpha_composite(img, glow)


def chrome(img: Image.Image, kicker: str, idx: int, total: int):
    d = ImageDraw.Draw(img)
    f = font(FONT_B, 18)
    d.text((88, 54), "TW  /  " + kicker, font=f, fill=MUTED)
    f2 = font(FONT_M, 20)
    num = f"{idx:02d} / {total:02d}"
    tw = measure(d, num, f2)
    d.text((W - 88 - tw, 52), num, font=f2, fill=MUTED)
    d.line((88, 1006, W - 88, 1006), fill=LINE, width=2)
    d.text((88, 1022), "TW — Bilingual Reader & Word Processor", font=font(FONT_R, 17), fill=MUTED)
    right = "v3.5 / 2026"
    d.text((W - 88 - measure(d, right, font(FONT_R, 17)), 1022), right,
           font=font(FONT_R, 17), fill=MUTED)


def progress(img: Image.Image, frac: float):
    d = ImageDraw.Draw(img)
    y = H - 6
    d.rectangle((0, y, W, H), fill=(226, 219, 206, 255))
    d.rectangle((0, y, int(W * min(1.0, max(0.0, frac))), H), fill=TEAL)


# ---------------------------------------------------------------- visuals
def load_state(name: str) -> Image.Image:
    return Image.open(STATES / f"{name}.png").convert("RGB")


def cursor_at(clip: str, t: float):
    pts = LIVE_CURSOR.get(clip) or []
    if not pts:
        return (0, 0)
    if t <= pts[0][0]:
        return (pts[0][1], pts[0][2])
    for a, b in zip(pts, pts[1:]):
        if a[0] <= t <= b[0]:
            f = (t - a[0]) / max(1e-6, b[0] - a[0])
            return (a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f)
    return (pts[-1][1], pts[-1][2])


def click_ring(base: Image.Image, xy, r=24, color=VERMILION):
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x, y = xy
    for rr, a in ((r, 70), (max(3, r - 7), 120), (max(2, r - 14), 200)):
        d.ellipse((x - rr, y - rr, x + rr, y + rr),
                  outline=(*color, a), width=3)
    d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(*color, 230))
    base.alpha_composite(layer)


META = json.loads((STATES / "states.json").read_text(encoding="utf-8"))


def smeta(name: str) -> dict:
    return META["states"][name]


def srect(name: str, key: str):
    return smeta(name).get("rects", {}).get(key)


def vis_full(name: str, highlight=None, chips=(), zoom_buttons=False) -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    shot = load_state(name)
    card_w = 1024
    card_h = round(card_w * shot.height / shot.width)
    paste_card(layer, shot, (0, 18, card_w, card_h), radius=16)
    sx = card_w / shot.width
    sy = card_h / shot.height

    if zoom_buttons:
        cb = srect(name, "convert")
        if cb:
            pad = 8
            crop = load_state(name).crop((cb[0] - pad, cb[1] - pad,
                                          cb[0] + cb[2] + pad, cb[1] + cb[3] + pad))
            bw = 500
            bh = round(crop.height * bw / crop.width)
            crop = crop.resize((bw, bh), Image.LANCZOS)
            y = 18 + card_h + 18
            x = (1024 - bw) // 2
            paste_card(layer, crop, (x, y, bw, bh), radius=12)
            draw_chip(layer, (x, y + bh + 10), "② 変換ボタンを押す",
                      bg=VERMILION, f=font(FONT_B, 19))

    y = 18 + card_h + 18
    if chips and not zoom_buttons:
        x = 0
        for text, bg in chips:
            box = draw_chip(layer, (x, y), text, bg=bg, f=font(FONT_B, 19))
            x += box[2] + 10
    return layer


def vis_result_full() -> Image.Image:
    layer = vis_full("result")
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((0, 606, 34, 610), radius=2, fill=TEAL)
    d.text((48, 586), "原文のすぐ下に、訳文。", font=font(FONT_R, 26), fill=INK_SOFT)
    return layer


def vis_result_crop() -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    crop_x, crop_y = 80, 170
    shot = load_state("result").crop((crop_x, crop_y, 1104, 795))  # 1024x625
    paste_card(layer, shot, (0, 34, 1024, 625), radius=16)
    # 色の凡例
    y = 34 + 625 + 24
    draw_chip(layer, (0, y), "原文", fg=(30, 60, 110), bg=(232, 242, 251), f=font(FONT_B, 19))
    draw_chip(layer, (96, y), "訳文", fg=(130, 46, 40), bg=(253, 236, 236), f=font(FONT_B, 19))
    draw_chip(layer, (192, y), "クリックで読み上げ", bg=TEAL, f=font(FONT_B, 19))
    return layer


def vis_ebook_shapes() -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    crop_x, crop_y = 420, 310
    shot = load_state("ebook_shapes_1").crop((crop_x, crop_y, 1500, 1035))
    sc = 1024 / shot.width
    shot = shot.resize((1024, round(shot.height * sc)), Image.LANCZOS)
    h = shot.height
    paste_card(layer, shot, (0, 24, 1024, h), radius=16)
    y = 24 + h + 20
    draw_chip(layer, (0, y), "図版は原書の順番", bg=AMBER, fg=(48, 36, 12), f=font(FONT_B, 19))
    draw_chip(layer, (230, y), "文字 + 図版 + キャプション", bg=TEAL, f=font(FONT_B, 19))
    return layer


def vis_ebook_peter() -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    crop_x, crop_y = 380, 175
    shot = load_state("ebook_peter_0").crop((crop_x, crop_y, 1540, 980))
    sc = 1024 / shot.width
    shot = shot.resize((1024, round(shot.height * sc)), Image.LANCZOS)
    h = shot.height
    paste_card(layer, shot, (0, 20, 1024, h), radius=16)
    y = 20 + h + 16
    draw_chip(layer, (0, y), "挿絵 29点", bg=AMBER, fg=(48, 36, 12), f=font(FONT_B, 19))
    draw_chip(layer, (150, y), "英語 → 日本語", bg=TEAL, f=font(FONT_B, 19))
    draw_chip(layer, (330, y), "訳文クリックで読み上げ", bg=(85, 80, 70), f=font(FONT_B, 19))
    return layer


def vis_pdf_single() -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    page = Image.open(STATES / "fig_shapes_1.png").convert("RGB")
    ph = 700
    pw = round(page.width * ph / page.height)
    x = (VIS_W - pw) // 2
    paste_card(layer, page, (x, 18, pw, ph), radius=4, shadow_alpha=90)
    y = 18 + ph + 24
    draw_chip(layer, (60, y), "Word（.docx）", bg=(43, 87, 154), f=font(FONT_B, 19))
    draw_chip(layer, (250, y), "PDF（A4縦）", bg=VERMILION, f=font(FONT_B, 19))
    draw_chip(layer, (430, y), "文字がコピーできる", bg=TEAL, f=font(FONT_B, 19))
    return layer


def vis_pdf_pair() -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    p1 = Image.open(STATES / "fig_shapes_1.png").convert("RGB")
    p2 = Image.open(STATES / "fig_shapes_2.png").convert("RGB")
    ph = 700
    w1 = round(p1.width * ph / p1.height)
    w2 = round(p2.width * (ph - 40) / p2.height)
    paste_card(layer, p2, (537, 60, w2, ph - 40), radius=4, shadow_alpha=55)
    paste_card(layer, p1, (20, 20, w1, ph), radius=4, shadow_alpha=85)
    draw_chip(layer, (20, 20 + ph + 16), "6ページ / 図版4点", bg=TEAL, f=font(FONT_B, 21))
    draw_chip(layer, (290, 20 + ph + 16), "文字・図版・注釈を一緒に", bg=(85, 80, 70), f=font(FONT_B, 19))
    return layer


def vis_features() -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    # ひらがな
    shot = load_state("hiragana").crop((70, 170, 1100, 520))  # 1030x350
    paste_card(layer, shot, (0, 8, 1020, 347), radius=14)
    draw_chip(layer, (16, 22), "あ ひらがな", bg=TEAL, f=font(FONT_B, 19))
    # .tw.json カード
    file_card = Image.new("RGBA", (480, 250), (0, 0, 0, 0))
    d = ImageDraw.Draw(file_card)
    d.rounded_rectangle((0, 0, 479, 249), radius=18, fill=(255, 253, 249, 255),
                        outline=(228, 221, 208, 255), width=2)
    d.rounded_rectangle((28, 34, 96, 116), radius=10, fill=(*TEAL_LIGHT, 255))
    d.polygon([(78, 34), (96, 52), (78, 52)], fill=(*TEAL, 255))
    d.rectangle((44, 62, 78, 74), fill=(*TEAL, 255))
    d.rectangle((44, 82, 82, 92), fill=(*TEAL, 190))
    d.rectangle((44, 98, 72, 108), fill=(*TEAL, 150))
    d.text((120, 38), "demo.tw.json", font=font(FONT_B, 26), fill=INK)
    d.text((120, 78), "保存 → 開くだけ", font=font(FONT_M, 20), fill=INK_SOFT)
    d.text((120, 112), "再翻訳なし", font=font(FONT_M, 20), fill=INK_SOFT)
    d.text((28, 150), "原文・訳文・図版をひとつに", font=font(FONT_R, 20), fill=MUTED)
    d.text((28, 184), "クリックですぐ読み上げ", font=font(FONT_R, 20), fill=MUTED)
    paste_card(layer, file_card.convert("RGB"), (0, 390, 480, 250), radius=18)
    # 用語集カード
    term_card = Image.new("RGBA", (504, 250), (0, 0, 0, 0))
    d = ImageDraw.Draw(term_card)
    d.rounded_rectangle((0, 0, 503, 249), radius=18, fill=(255, 253, 249, 255),
                        outline=(228, 221, 208, 255), width=2)
    d.text((26, 26), "用語集", font=font(FONT_B, 20), fill=(150, 110, 40))
    d.text((26, 64), "ラストベルト", font=font(FONT_B, 30), fill=INK)
    d.text((26, 108), "→  Rust Belt", font=font(FONT_B, 30), fill=TEAL)
    d.text((26, 160), "専門用語を、決まった訳語で", font=font(FONT_R, 19), fill=INK_SOFT)
    d.text((26, 190), "次回の変換から反映", font=font(FONT_R, 19), fill=MUTED)
    paste_card(layer, term_card.convert("RGB"), (520, 390, 504, 250), radius=18)
    return layer


def vis_offline() -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    dlg = Image.open(STATES / "dialog_settings.png").convert("RGB")
    w = 720
    h = round(dlg.height * w / dlg.width)
    x = (VIS_W - w) // 2
    paste_card(layer, dlg, (x, 20, w, h), radius=14, shadow_alpha=80)
    draw_chip(layer, (x, h + 40), "設定 → 翻訳エンジン", bg=TEAL, f=font(FONT_B, 20))
    draw_chip(layer, (x, h + 88), "オフライン M2M100", bg=VERMILION, f=font(FONT_B, 20))
    # 鍵アイコン
    d = ImageDraw.Draw(layer)
    cx, cy = x + w - 80, h + 56
    d.ellipse((cx - 26, cy - 26, cx + 26, cy + 26), fill=(*TEAL_LIGHT, 255))
    d.arc((cx - 13, cy - 12, cx + 13, cy + 14), 180, 360, fill=TEAL, width=5)
    d.rounded_rectangle((cx - 16, cy - 2, cx + 16, cy + 22), radius=5, fill=TEAL)
    return layer


def vis_compare() -> Image.Image:
    layer = Image.new("RGBA", (VIS_W, VIS_H), (0, 0, 0, 0))
    card = Image.new("RGBA", (1024, 700), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, 1023, 699), radius=20, fill=(255, 253, 249, 255),
                        outline=(228, 221, 208, 255), width=2)
    d.text((54, 40), "対応", font=font(FONT_B, 28), fill=TEAL)
    d.text((560, 40), "非対応", font=font(FONT_B, 28), fill=VERMILION)
    d.line((512, 40, 512, 640), fill=(232, 225, 212), width=2)

    ok = ["EPUB", "PDF（文字入り）", "Word（.docx）", "テキスト（.txt）"]
    ng = ["スキャンPDF", "旧 .doc", "Kindle（MOBI / AZW3）", "画像の中の文字"]
    for i, text in enumerate(ok):
        y = 120 + i * 108
        d.ellipse((54, y + 2, 90, y + 38), fill=(*TEAL_LIGHT, 255))
        d.line((62, y + 21, 71, y + 30, 84, y + 12), fill=TEAL, width=4)
        d.text((108, y), text, font=font(FONT_M, 27), fill=INK)
    for i, text in enumerate(ng):
        y = 120 + i * 108
        d.ellipse((560, y + 2, 596, y + 38), fill=(*RED_LIGHT, 255))
        d.line((571, y + 13, 585, y + 27), fill=VERMILION, width=4)
        d.line((585, y + 13, 571, y + 27), fill=VERMILION, width=4)
        d.text((614, y), text, font=font(FONT_M, 27), fill=INK)
    d.line((54, 612, 970, 612), fill=(232, 225, 212), width=2)
    d.text((54, 632), "OCR・旧形式・Kindle は対象外です", font=font(FONT_R, 21), fill=MUTED)
    paste_card(layer, card.convert("RGB"), (0, 30, 1024, 700), radius=20)
    return layer


# ---------------------------------------------------------------- text panel
def text_panel(img: Image.Image, kicker: str, heading: str, bullets, note: str = "",
               point: str = "", accent=TEAL):
    d = ImageDraw.Draw(img)
    x = 1188
    max_w = 644
    d.text((x, 150), kicker, font=font(FONT_B, 18), fill=accent)
    # heading
    hf = font(FONT_B, 48)
    lines = wrap_text(d, heading, hf, max_w)
    y = 186
    for line in lines[:2]:
        d.text((x, y), line, font=hf, fill=INK)
        y += 62
    y += 8
    d.rounded_rectangle((x, y, x + 64, y + 5), radius=3, fill=accent)
    y += 36

    bf = font(FONT_M, 28)
    line_h = 41
    for b in bullets:
        if isinstance(b, tuple):
            lead, rest = b
        else:
            lead, rest = None, b
        d.rounded_rectangle((x + 1, y + 14, x + 10, y + 23), radius=2, fill=accent)
        tx = x + 30
        if lead:
            lf = font(FONT_B, 28)
            d.text((tx, y), lead, font=lf, fill=INK)
            lw = measure(d, lead, lf)
            for j, line in enumerate(wrap_text(d, rest, bf, max_w - 30 - lw)):
                d.text((tx + (lw if j == 0 else 0), y), line, font=bf, fill=INK)
                y += line_h
            y += 5
        else:
            for line in wrap_text(d, rest, bf, max_w - 30):
                d.text((tx, y), line, font=bf, fill=INK)
                y += line_h
            y += 5

    if point:
        py = 646
        pf = font(FONT_M, 25)
        plines = wrap_text(d, point, pf, max_w - 56)[:3]
        ph = 58 + len(plines) * 34
        d.rounded_rectangle((x, py, x + max_w, py + ph), radius=14,
                            fill=CARD, outline=LINE, width=2)
        d.rectangle((x, py + 12, x + 6, py + ph - 12), fill=accent)
        d.text((x + 26, py + 16), "POINT", font=font(FONT_B, 16), fill=accent)
        for j, line in enumerate(plines):
            d.text((x + 26, py + 44 + j * 34), line, font=pf, fill=INK)

    if note:
        ny = max(884, y + 18)
        d.line((x, ny, x + max_w, ny), fill=(226, 219, 206), width=2)
        d.text((x, ny + 16), "※ " + note, font=font(FONT_R, 20), fill=MUTED)


# ---------------------------------------------------------------- slides
def slide_title(idx: int) -> Image.Image:
    img = background()
    d = ImageDraw.Draw(img)
    d.rectangle((96, 148, 104, 340), fill=TEAL)
    d.text((130, 118), "TW", font=font(FONT_B, 188), fill=INK)
    d.text((138, 330), "Bilingual Reader & Word Processor",
           font=font(FONT_R, 27), fill=INK_SOFT)
    d.text((130, 430), "貼って、押すだけ。", font=font(FONT_B, 62), fill=INK)
    d.text((130, 524), "絵本も資料も、そのまま対訳に。", font=font(FONT_B, 42), fill=TEAL)
    x = 130
    for label in ("Python 不要", "APIキー不要", "Windows 10 / 11"):
        box = draw_chip(img, (x, 650), label, fg=INK, bg=(255, 253, 249),
                        f=font(FONT_B, 20))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((x, 650, x + box[2], 650 + box[3]), radius=10,
                            outline=(226, 219, 206), width=2)
        x += box[2] + 12
    d.text((130, 780), "PRODUCT DEMO  /  v3.5  /  2026", font=font(FONT_B, 18), fill=MUTED)
    d.text((130, 810), "TW は TOSHI-Words の略称です。", font=font(FONT_R, 18), fill=MUTED)
    d.text((130, 842), "Presented by  LCC株式会社", font=font(FONT_R, 22), fill=INK_SOFT)

    # コラージュ: PDF ページ + アプリ画面
    page = Image.open(STATES / "fig_peter_2.png").convert("RGB")
    ph = 620
    pw = round(page.width * ph / page.height)
    paste_card(img, page, (1258, 96, pw, ph), radius=4, shadow_alpha=95)
    shot = load_state("result")
    cw = 858
    ch = round(cw * shot.height / shot.width)
    paste_card(img, shot, (856, 356, cw, ch), radius=16, shadow_alpha=85)
    draw_chip(img, (880, 320), "2文2行", bg=TEAL, f=font(FONT_B, 20))
    draw_chip(img, (1258, 54), "Word / PDF 出力", bg=VERMILION, f=font(FONT_B, 20))
    progress(img, 0.0)
    return img


def slide_end(idx: int, total: int) -> Image.Image:
    img = Image.new("RGBA", (W, H), (*TEAL_DARK, 255))
    d = ImageDraw.Draw(img)
    # 淡い円
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-400, 500, 900, 1500), fill=(255, 255, 255, 14))
    gd.ellipse((1300, -300, 2300, 700), fill=(255, 255, 255, 10))
    glow = glow.filter(ImageFilter.GaussianBlur(100))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)

    d.text((110, 132), "SUMMARY", font=font(FONT_B, 18), fill=(180, 220, 214))
    d.text((110, 178), "読む・訳す・聴く・", font=font(FONT_B, 64), fill=WHITE)
    d.text((110, 258), "書き出す。", font=font(FONT_B, 64), fill=WHITE)
    d.text((110, 356), "TW ひとつで、対訳づくりが完結します。",
           font=font(FONT_M, 30), fill=(224, 240, 236))
    d.text((110, 398), "TW は TOSHI-Words の略称です。",
           font=font(FONT_R, 18), fill=(180, 220, 214))

    y = 460
    for label in ("貼って押すだけの 2文2行", "絵本は図版ごと、そのまま", "Word / PDF ですぐ配れる"):
        d.ellipse((112, y + 4, 142, y + 34), fill=(255, 255, 255, 28))
        d.line((119, y + 19, 126, y + 26, 135, y + 12), fill=(255, 255, 255), width=3)
        d.text((158, y), label, font=font(FONT_M, 27), fill=WHITE)
        y += 58

    # CTA
    cta = "ダウンロードは概要欄から"
    cf = font(FONT_B, 28)
    tw = measure(d, cta, cf)
    d.rounded_rectangle((110, 700, 110 + tw + 64, 770), radius=35, fill=AMBER)
    d.text((142, 716), cta, font=cf, fill=(45, 34, 10))
    d.text((112, 820), "チャンネル登録もよろしくお願いします。",
           font=font(FONT_R, 22), fill=(190, 224, 219))
    d.line((110, 860, 380, 860), fill=(120, 175, 168), width=2)
    d.text((110, 874), "Presented by", font=font(FONT_R, 15), fill=(180, 220, 214))
    d.text((110, 894), "LCC株式会社", font=font(FONT_B, 38), fill=WHITE)

    shot = load_state("ebook_peter_0")
    cw = 700
    ch = round(cw * shot.height / shot.width)
    paste_card(img, shot, (1090, 250, cw, ch), radius=16, shadow_alpha=110)
    draw_chip(img, (1090, 210), "TW v3.5", bg=AMBER, fg=(45, 34, 10), f=font(FONT_B, 21))
    d.text((1090, 250 + ch + 26), "The Tale of Peter Rabbit / Public Domain",
           font=font(FONT_R, 18), fill=(190, 224, 219))
    d.text((110, 990), "TW — Bilingual Reader & Word Processor", font=font(FONT_R, 17), fill=(190, 224, 219))
    progress(img, 1.0)
    return img


def slide_body(idx: int, total: int, spec: dict) -> Image.Image:
    img = background()
    chrome(img, "対訳リーダー & ワープロ", idx, total)
    visual = spec["visual"]()
    img.alpha_composite(visual, (VIS_X, VIS_Y))
    text_panel(img, spec["kicker"], spec["heading"], spec["bullets"],
               spec.get("note", ""), spec.get("point", ""))
    progress(img, (idx - 1) / max(1, total - 1))
    return img


# ---------------------------------------------------------------- content
SLIDES = [
    {"kind": "title", "dur": 8.5},
    {
        "kind": "body", "dur": 11.0,
        "kicker": "WHAT IT DOES", "heading": "一文ずつ、対訳にする。",
        "bullets": [
            ("原文 → 訳文", "を、すぐ下の行に"),
            "絵本は図版の位置も順番もそのまま",
            "Word / PDF へ、レイアウトごと",
        ],
        "note": "日本語 ↔ 英語（ほか多言語）",
        "point": "同じ紙の上に、原文と訳文が並びます。",
        "visual": vis_result_full,
    },
    {
        "kind": "body", "dur": 10.0,
        "kicker": "GET STARTED", "heading": "インストール不要。",
        "bullets": [
            "TW.exe をダブルクリック",
            "Python も API キーも不要",
            "初回は SmartScreen で「詳細情報 → 実行」",
        ],
        "note": "Windows 10 / 11（64bit）",
        "point": "配布するだけで、すぐ使えます。",
        "visual": lambda: vis_full("result", chips=[("Python 不要", (85, 80, 70)), ("APIキー不要", VERMILION), ("オフライン可", TEAL)]),
    },
    {
        "kind": "body", "dur": 12.0,
        "kicker": "STEP 01", "heading": "貼って、押すだけ。",
        "bullets": [
            "原文を貼り付け（または「サンプル」）",
            "「変換して2文2行に」を押す",
            "1〜3秒で、対訳が完成",
        ],
        "note": "オフライン時は M2M100 で翻訳",
        "point": "貼って、押す。これだけです。",
        "visual": lambda: vis_full("input", highlight="input", zoom_buttons=True),
    },
    {
        "kind": "live", "dur": 11.5, "clip": "live1", "start": 0.4,
        "kicker": "LIVE DEMO 01", "heading": "押すだけで、変わります。",
        "bullets": [
            ("① サンプル", "をクリック"),
            ("② 変換", "をクリック"),
            ("③ 原文 → 訳文", "を順にクリック（日英）"),
        ],
        "note": "日本語 → 英語の順に読み上げ",
        "point": "キャッシュ利用時は0.0秒。通信環境で変動します。",
        "caption": "マウス操作：サンプル → 変換 → 原文 → 訳文",
    },
    {
        "kind": "body", "dur": 12.5,
        "kicker": "STEP 02", "heading": "読みながら、整える。",
        "bullets": [
            "原文＝淡い青／訳文＝淡い赤",
            "行をクリックすると読み上げ",
            "「両方 / 原文 / 訳文」で表示切替",
            "「編集」で訳文をその場で修正",
        ],
        "note": "訳文はあとから直せます",
        "point": "読む・直す・聴くが、1画面で。",
        "visual": vis_result_crop,
    },
    {
        "kind": "body", "dur": 10.5,
        "kicker": "STEP 03", "heading": "そのまま、Word / PDF に。",
        "bullets": [
            "Word：配色もレイアウトも保持",
            "PDF：A4縦・文字がコピーできる",
            "図版も本文の順番どおり",
        ],
        "note": "印刷して配布できます",
        "point": "Word は編集用、PDF は配布用。",
        "visual": vis_pdf_single,
    },
    {
        "kind": "body", "dur": 11.0,
        "kicker": "E-BOOK", "heading": "絵本も、図版ごと。",
        "bullets": [
            "EPUB / PDF（文字入り）/ Word / テキスト",
            "図版は原書の順番のまま中央に",
            "図版の下にキャプションも",
        ],
        "note": "スキャンPDFは非対応",
        "point": "図版の位置も順番も、崩れません。",
        "visual": vis_ebook_shapes,
    },
    {
        "kind": "body", "dur": 10.5,
        "kicker": "OUTPUT", "heading": "6ページ、図版4点。",
        "bullets": [
            "文字・図版・キャプションを一緒に",
            "A4縦のPDF / 編集できるWord",
            "そのまま配布・印刷できる",
        ],
        "note": "元の本の流れを保ちます",
        "point": "元の本の流れを、そのまま保ちます。",
        "visual": vis_pdf_pair,
    },
    {
        "kind": "body", "dur": 11.5,
        "kicker": "PICTURE BOOK", "heading": "29点の挿絵も、そのまま。",
        "bullets": [
            "英語 → 日本語の絵本対訳",
            "挿絵の位置も順番も崩れない",
            "訳文をクリックすれば読み上げ",
        ],
        "note": "The Tale of Peter Rabbit（公版）",
        "point": "絵本を、対訳で読み返せます。",
        "visual": vis_ebook_peter,
    },
    {
        "kind": "live", "dur": 11.2, "clip": "live2", "start": 0.4,
        "kicker": "LIVE DEMO 02", "heading": "絵本も、マウスで。",
        "bullets": [
            "ホイールで挿絵までスクロール",
            "訳文 → 原文を順にクリック（日英）",
            "挿絵は原書の順番のまま",
        ],
        "note": "日本語 → 英語の順に読み上げ",
        "point": "マウスだけで、絵本を対訳で読めます。",
        "caption": "マウス操作：スクロール → 訳文 → 原文",
    },
    {
        "kind": "body", "dur": 12.0,
        "kicker": "MORE", "heading": "細かいところも、実用的。",
        "bullets": [
            "「あ ひらがな」で読みやすく",
            ".tw.json 保存 → 開くだけで再表示",
            "用語集で専門用語を固定",
            "履歴・お気に入りも",
        ],
        "note": "クリックで読み上げ",
        "point": "保存すれば、次回は開くだけ。",
        "visual": vis_features,
    },
    {
        "kind": "body", "dur": 10.5,
        "kicker": "OFFLINE", "heading": "ネットがなくても。",
        "bullets": [
            "設定 → オフライン M2M100",
            "原文は PC の外に出ない",
            "モデル約500MB／初回だけ読み込み",
        ],
        "note": "品質は Google より控えめです",
        "point": "外部に送信せず、PC 内で完結。",
        "visual": vis_offline,
    },
    {
        "kind": "body", "dur": 9.5,
        "kicker": "NOTES", "heading": "できないことも、正直に。",
        "bullets": [
            "対応形式を先に確認",
            "非対応は代替方法をご案内",
        ],
        "note": "EPUB / PDF（文字入り）/ .docx / .txt",
        "point": "非対応は、先に明記しています。",
        "visual": vis_compare,
    },
    {"kind": "end", "dur": 9.0},
]


# ---------------------------------------------------------------- live slides
def render_live(spec: dict, idx: int, total: int, start: float, total_dur: float):
    clip = spec["clip"]
    files = sorted((LIVE / f"{clip}_frames").glob("*.jpg"))
    if not files:
        raise RuntimeError(f"missing live frames: {clip}")
    n = int(round(spec["dur"] * FPS))
    base = background()
    chrome(base, "対訳リーダー & ワープロ", idx, total)
    text_panel(base, spec["kicker"], spec["heading"], spec["bullets"],
               spec.get("note", ""), spec.get("point", ""))
    meta = LIVE_META[clip]
    clicks = [meta["t_read"]] if clip == "live2" else [meta["t_sample"], meta["t_convert"], meta["t_read"]]
    if meta.get("t_read2"):
        clicks.append(meta["t_read2"])
    first = LIVE_FIRST_CLICK.get(clip) or cursor_at(clip, meta["t_read"])
    second = LIVE_SECOND_CLICK.get(clip)
    frames = []
    for f in range(n):
        img = base.copy()
        frame = Image.open(files[min(f, len(files) - 1)]).convert("RGB")
        paste_card(img, frame, (VIS_X, VIS_Y, 1024, 555), radius=16, shadow_alpha=75)
        t = spec.get("start", 0.4) + f / FPS
        sx, sy = cursor_at(clip, t)
        if t >= meta["t_read"] - 0.35:
            sx, sy = first
        if second and meta.get("t_read2") and t >= meta["t_read2"] - 0.55:
            a = min(1.0, max(0.0, (t - (meta["t_read2"] - 0.55)) / 0.55))
            sx = first[0] + (second[0] - first[0]) * a
            sy = first[1] + (second[1] - first[1]) * a
        cx = (sx - LIVE_ORIGIN[0]) * 1024 / 1920 + VIS_X
        cy = (sy - LIVE_ORIGIN[1]) * 555 / 1040 + VIS_Y
        cx = min(max(cx, VIS_X + 4), VIS_X + 1020)
        cy = min(max(cy, VIS_Y + 4), VIS_Y + 551)
        for ct in clicks:
            age = t - ct
            if -0.04 <= age <= 0.32:
                click_ring(img, (cx, cy), r=int(10 + max(0.0, age) * 55))
        cursor_icon(img, (cx - 6, cy - 4), 1.05)
        draw_chip(img, (VIS_X, VIS_Y + 555 + 16), "● LIVE",
                  bg=VERMILION, f=font(FONT_B, 19))
        draw_chip(img, (VIS_X + 102, VIS_Y + 555 + 16), spec["caption"],
                  bg=(85, 80, 70), f=font(FONT_B, 18))
        progress(img, (start + f / FPS) / total_dur)
        frames.append(img)
    mid = frames[len(frames) // 2]
    mid.convert("RGB").save(OUT / f"slide_{idx:02d}.png")
    print("live", idx, clip, len(frames))
    return frames


# ---------------------------------------------------------------- render
def render_slides():
    total = len(SLIDES)
    starts = []
    acc = 0.0
    for spec in SLIDES:
        starts.append(acc)
        acc += spec["dur"]
    total_dur = acc
    items = []
    for i, spec in enumerate(SLIDES, start=1):
        if spec["kind"] == "title":
            img = slide_title(i)
        elif spec["kind"] == "end":
            img = slide_end(i, total)
        elif spec["kind"] == "live":
            frames = render_live(spec, i, total, starts[i - 1], total_dur)
            items.append(frames)
            continue
        else:
            img = slide_body(i, total, spec)
        img = img.convert("RGB")
        path = OUT / f"slide_{i:02d}.png"
        img.save(path)
        print("slide", i, path.name)
        items.append(img)
    return items, starts, total_dur


def zoom_frame(img: Image.Image, z: float) -> Image.Image:
    if abs(z - 1.0) < 1e-4:
        return img
    cw, ch = W / z, H / z
    x = (W - cw) / 2
    y = (H - ch) / 2
    return img.resize((W, H), Image.LANCZOS, box=(x, y, x + cw, y + ch))


def make_bgm(duration: float, path: Path) -> None:
    sr = 44100
    n = int(duration * sr)
    t = np.arange(n, dtype=np.float32) / sr
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    chords = [
        [174.61, 220.00, 261.63, 329.63],   # Fmaj7
        [130.81, 164.81, 196.00, 246.94],   # Cmaj7
        [146.83, 174.61, 220.00, 261.63],   # Dm7
        [116.54, 146.83, 174.61, 220.00],   # Bbmaj7
    ]
    bar = 8.0
    for i in range(int(duration / bar) + 1):
        start = i * bar
        if start >= duration:
            break
        chord = chords[i % len(chords)]
        seg = min(bar, duration - start)
        m = int(seg * sr)
        s0 = int(start * sr)
        tt = np.arange(m, dtype=np.float32) / sr
        env = np.minimum(tt / 2.2, 1.0) * np.minimum((seg - tt) / 2.6, 1.0)
        env = np.clip(env, 0, 1) ** 1.4
        for k, f0 in enumerate(chord):
            for det, amp in ((0.0, 0.5), (0.7, 0.28), (-0.6, 0.22)):
                phase = 2 * np.pi * (f0 + det) * tt + k * 0.8
                wave_ = np.sin(phase) * 0.6 + np.sin(phase * 2) * 0.12
                pan = 0.5 + 0.18 * (k - 1.5)
                e0 = min(n, s0 + m)
                left[s0:e0] += (wave_ * env * amp * (1 - pan) * 0.05)[:e0 - s0]
                right[s0:e0] += (wave_ * env * amp * pan * 0.05)[:e0 - s0]

    # 疎なピアノ風の音
    rng = np.random.default_rng(7)
    for start in np.arange(0, duration - 2, 2.0):
        chord = chords[int(start / bar) % len(chords)]
        f0 = chord[rng.integers(0, len(chord))] * 2
        m = int(2.8 * sr)
        tt = np.arange(m, dtype=np.float32) / sr
        env = np.exp(-tt * 1.8) * (1 - np.exp(-tt * 90))
        tone = (np.sin(2 * np.pi * f0 * tt) * 0.6
                + np.sin(2 * np.pi * f0 * 2 * tt) * 0.22
                + np.sin(2 * np.pi * f0 * 3 * tt) * 0.08)
        pan = rng.uniform(0.25, 0.75)
        s = int(start * sr)
        e = min(n, s + m)
        left[s:e] += (tone * env * (1 - pan) * 0.045)[:e - s]
        right[s:e] += (tone * env * pan * 0.045)[:e - s]

    # 軽いローパス
    def lowpass(x, alpha=0.22):
        y = np.zeros_like(x)
        acc = 0.0
        for i in range(len(x)):
            acc += alpha * (x[i] - acc)
            y[i] = acc
        return y

    left = lowpass(left)
    right = lowpass(right)
    fade = np.minimum(t / 2.0, 1.0) * np.minimum((duration - t) / 3.0, 1.0)
    left *= fade
    right *= fade
    peak = max(1e-6, float(np.max(np.abs(np.concatenate([left, right])))))
    gain = 0.34 / peak
    data = np.stack([left * gain, right * gain], axis=1)
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print("bgm", path, f"{duration:.1f}s")


TTS_VOICES = {
    "ja": "ja-JP-NanamiNeural",
    "en": "en-US-AriaNeural",
    "zh": "zh-CN-XiaoxiaoNeural",
    "ko": "ko-KR-SunHiNeural",
    "fr": "fr-FR-DeniseNeural",
    "es": "es-ES-ElviraNeural",
    "pt": "pt-BR-FranciscaNeural",
    "vi": "vi-VN-HoaiMyNeural",
}
TTS_GAP = 0.32


def _read_wav(path: Path):
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        n = wf.getnframes()
        data = np.frombuffer(wf.readframes(n), dtype="<i2")
    return sr, data.reshape(-1, 2).astype(np.float32) / 32768.0


def _write_wav(path: Path, sr: int, data: np.ndarray):
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _make_tts(text: str, mp3: Path, lang: str = "ja"):
    import asyncio
    import edge_tts

    voice = TTS_VOICES.get(lang, TTS_VOICES["en"])

    async def go():
        comm = edge_tts.Communicate(text, voice, rate="-3%")
        await comm.save(str(mp3))

    asyncio.run(go())


def _utterances_for_clip(meta: dict):
    """live_meta.json から、読み上げる (text, lang) の並びを作る。"""
    items = []
    text = str(meta.get("tts") or "").strip()
    if text:
        items.append((text, str(meta.get("tts_lang") or "ja")))
    text = str(meta.get("tts2") or "").strip()
    if text:
        items.append((text, str(meta.get("tts2_lang") or "en")))
    return items


def _prepare_tts(tag: str, utterances, ffmpeg: str):
    """読み上げ音声を生成・無音トリムして [(text, lang, sr, audio), ...] を返す。"""
    tracks = []
    total = len(utterances)
    for i, (text, lang) in enumerate(utterances):
        stem = (f"tts_{tag}" if total == 1
                else f"tts_{tag}_{i + 1}_{lang}")
        mp3 = LIVE / f"{stem}.mp3"
        wav = LIVE / f"{stem}.wav"
        side = LIVE / f"{stem}.txt"
        expected = f"{lang}\n{text}"
        if side.exists() and side.read_text(encoding="utf-8") != expected:
            mp3.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)
        side.write_text(expected, encoding="utf-8")
        if not mp3.exists():
            _make_tts(text, mp3, lang)
        subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                        "-i", str(mp3), "-ar", "44100", "-ac", "2",
                        "-sample_fmt", "s16", str(wav)], check=True)
        tsr, tts = _read_wav(wav)
        amp = np.max(np.abs(tts), axis=1)
        idx = np.where(amp > 0.008)[0]
        if len(idx):
            a = max(0, idx[0] - int(0.05 * tsr))
            b = min(len(tts), idx[-1] + int(0.18 * tsr))
            tts = tts[a:b]
        # short fade to avoid clicks
        m = min(len(tts), int(0.03 * tsr))
        if m:
            tts[:m] *= np.linspace(0, 1, m)[:, None]
            tts[-m:] *= np.linspace(1, 0, m)[:, None]
        tracks.append((text, lang, tsr, tts))
        print("tts", stem, f"{len(tts)/tsr:.2f}s", lang)
    return tracks


def _tracks_span(tracks) -> float:
    if not tracks:
        return 0.0
    audio = sum(len(audio) / sr for _text, _lang, sr, audio in tracks)
    return audio + TTS_GAP * (len(tracks) - 1)


def mix_audio(bgm_path: Path, out_path: Path, duration: float, events):
    """events: [(開始秒, [(text, lang, sr, audio), ...], ラベル), ...]"""
    sr, bgm = _read_wav(bgm_path)
    n = len(bgm)
    tracks = []
    for t, utt_tracks, label in events:
        cursor = t
        for j, (_text, lang, tsr, audio) in enumerate(utt_tracks):
            tracks.append((cursor, audio))
            print("tts", label, j + 1, lang,
                  f"{len(audio)/tsr:.1f}s", f"at {cursor:.1f}s")
            cursor += len(audio) / tsr + TTS_GAP

    duck = np.ones(n, dtype=np.float32)
    for t, tts in tracks:
        s = max(0, int((t - 0.16) * sr))
        e = min(n, int((t + len(tts) / sr + 0.28) * sr))
        duck[s:e] = np.minimum(duck[s:e], 0.38)
    bgm *= duck[:, None]

    for t, tts in tracks:
        s = int(t * sr)
        e = min(n, s + len(tts))
        if s >= n:
            continue
        bgm[s:e] += tts[:e - s] * 0.95

    peak = float(np.max(np.abs(bgm)))
    bgm *= 0.88 / max(1e-6, peak)
    _write_wav(out_path, sr, bgm)
    print("mix", out_path, f"{n/sr:.1f}s", "peak", round(float(np.max(np.abs(bgm))), 3))


def main() -> int:
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    # 先に読み上げ音声を用意し、実機デモの秒数を「日本語 + 英語」に合わせて延ばす。
    tts_ready = {}
    for clip in ("live1", "live2"):
        meta = LIVE_META.get(clip) or {}
        utterances = _utterances_for_clip(meta)
        if utterances:
            tts_ready[clip] = _prepare_tts(clip, utterances, ffmpeg)
            if len(tts_ready[clip]) >= 2:
                _text, _lang, sr, audio = tts_ready[clip][0]
                LIVE_META[clip]["t_read2"] = (
                    LIVE_META[clip]["t_read"] + len(audio) / sr + TTS_GAP)
    for spec in SLIDES:
        clip = spec.get("clip")
        if clip not in tts_ready:
            continue
        meta = LIVE_META[clip]
        need = ((meta["t_read"] - spec.get("start", 0.4))
                + _tracks_span(tts_ready[clip]) + 0.7)
        old = spec["dur"]
        spec["dur"] = max(old, math.ceil(need * 10) / 10)
        if spec["dur"] != old:
            print("live duration", clip, old, "->", spec["dur"])

    items, starts, total_dur = render_slides()
    total = len(SLIDES)
    durations = [s["dur"] for s in SLIDES]
    print("total", total_dur)

    bgm = OUT / "bgm.wav"
    make_bgm(total_dur + 1.0, bgm)

    events = []
    for i, spec in enumerate(SLIDES):
        clip = spec.get("clip")
        if clip in tts_ready:
            m = LIVE_META[clip]
            events.append((starts[i] + (m["t_read"] - spec["start"]),
                           tts_ready[clip], clip))
    mix = OUT / "mix.wav"
    mix_audio(bgm, mix, total_dur, events)

    video = OUT / "video_noaudio.mp4"
    cmd = [
        ffmpeg, "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-an", "-loglevel", "error", "-vcodec", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE)
    assert proc.stdin is not None

    prev_last = items[0] if isinstance(items[0], Image.Image) else items[0][-1]
    fade_frames = int(0.55 * FPS)
    for i, (item, dur) in enumerate(zip(items, durations)):
        live = isinstance(item, list)
        frames = item if live else [item]
        n = int(round(dur * FPS))
        for f in range(n):
            cur = frames[min(f, len(frames) - 1)].convert("RGB")
            if not live:
                z = 1.0 + 0.028 * (f / max(1, n - 1))
                cur = zoom_frame(cur, z)
            if i > 0 and f < fade_frames:
                alpha = (f + 1) / fade_frames
                cur = Image.blend(prev_last, cur, alpha)
            frac = (starts[i] + f / FPS) / total_dur
            progress(cur, frac)
            proc.stdin.write(cur.tobytes())
        prev_last = frames[-1].convert("RGB")
        print("encoded", i + 1, "/", total, flush=True)
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", "ignore") if proc.stderr else ""
    code = proc.wait()
    if code != 0:
        print(err[-3000:])
        return code

    final = HERE / "TW_紹介スライド_日本語_1080p.mp4"
    cmd2 = [
        ffmpeg, "-y", "-i", str(video), "-i", str(mix),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(final),
    ]
    subprocess.run(cmd2, check=True)
    print("DONE", final)
    return 0


if __name__ == "__main__":
    sys.exit(main())
