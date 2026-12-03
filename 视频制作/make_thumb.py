from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_deck as m
from PIL import Image, ImageDraw

W, H = 1280, 720
img = m.background().resize((W, H), Image.LANCZOS)
d = ImageDraw.Draw(img)
d.rectangle((64, 64, 72, 210), fill=m.TEAL)
d.text((92, 44), "TW", font=m.font(m.FONT_B, 92), fill=m.INK)
d.text((96, 150), "BILINGUAL READER & WORD PROCESSOR", font=m.font(m.FONT_B, 15), fill=m.MUTED)
d.text((92, 226), "絵本が、", font=m.font(m.FONT_B, 76), fill=m.INK)
d.text((92, 316), "そのまま対訳に。", font=m.font(m.FONT_B, 66), fill=m.TEAL)
d.line((96, 424, 520, 424), fill=m.LINE, width=3)
x = 96
for label, bg in (("Python不要", (85, 80, 70)), ("Word / PDF", m.VERMILION), ("オフライン対応", m.TEAL)):
    box = m.draw_chip(img, (x, 456), label, bg=bg, f=m.font(m.FONT_B, 19))
    x += box[2] + 10

page = Image.open(m.STATES / "fig_peter_2.png").convert("RGB")
ph = 500
pw = round(page.width * ph / page.height)
m.paste_card(img, page, (920, 40, pw, ph), radius=3, shadow_alpha=100)
shot = m.load_state("result")
cw = 560
ch = round(cw * shot.height / shot.width)
m.paste_card(img, shot, (650, 360, cw, ch), radius=14, shadow_alpha=95)
m.draw_chip(img, (672, 326), "2文2行", bg=m.TEAL, f=m.font(m.FONT_B, 20))
m.draw_chip(img, (650, 360 + ch + 14), "挿絵もレイアウトも、そのまま", bg=m.AMBER, fg=(48, 36, 12), f=m.font(m.FONT_B, 19))
m.draw_chip(img, (96, 522), "▶ 実機デモ・日英読み上げ", bg=m.VERMILION, f=m.font(m.FONT_B, 19))
d.text((98, 646), "Presented by  LCC株式会社", font=m.font(m.FONT_R, 19), fill=m.INK_SOFT)
img.convert("RGB").save(m.HERE / "TW_サムネイル_1280x720.png")
print("saved", m.HERE / "TW_サムネイル_1280x720.png")
