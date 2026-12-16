#!/usr/bin/env python3
"""
sns_simulator_cards.py — スパーリングシミュレーターの「1局面クイズ」画像を作る。

Why: X と Instagram で「この局面ならどうする？」を見せ、答えはシミュレーターで
解いてもらう形で人を呼ぶ。毎回デザインを手で作ると続かないので、
sns/simulator_posts.json の文面から同じ型の画像を作る。投稿はこのスクリプトでは行わない。

出力（sns/simulator_cards/<id>/）:
  ig_1.png  1080x1350  1枚目: 局面と状況（フック）
  ig_2.png  1080x1350  2枚目: 選択肢 A/B/C
  ig_3.png  1080x1350  3枚目: 誘導（答えはシミュレーターで）
  x.png     1200x1350  X 用: 1枚に局面と選択肢

Usage:
  python3 scripts/sns_simulator_cards.py [--only <id>]
Requires: Pillow, Inter フォント（無ければ DejaVu Sans に落とす）
"""

import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "sns", "simulator_posts.json")
OUT_DIR = os.path.join(BASE, "sns", "simulator_cards")

# Wiki と同じ色（wiki-v2.css の --bg / --card / --text / --muted）。強調色は1色だけ足す。
COLOR_BG = "#1c1c1e"
COLOR_CARD = "#27272a"
COLOR_TEXT = "#f5f5f7"
COLOR_MUTED = "#b5b5bd"
COLOR_ACCENT = "#f5b301"

IG_SIZE = (1080, 1350)
X_SIZE = (1200, 1350)
MARGIN = 96
OPTION_LABELS = ("A", "B", "C")

FONT_CANDIDATES = {
    "bold": ["/usr/share/fonts/opentype/inter/Inter-Bold.otf",
             "/Library/Fonts/Inter-Bold.otf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "regular": ["/usr/share/fonts/opentype/inter/Inter-Regular.otf",
                "/Library/Fonts/Inter-Regular.otf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
}


def load_font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES[weight]:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    sys.exit(f"font not found for {weight}: install Inter or DejaVu Sans")


def wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    """単語単位で折り返す（英語の文面だけを想定）。"""
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_lines(draw, lines, font, x, y, fill, line_gap=1.25) -> int:
    """複数行を描き、次に描ける y を返す。"""
    size = font.size
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        y += int(size * line_gap)
    return y


def header(draw, width, page: str | None):
    small = load_font("bold", 30)
    draw.text((MARGIN, MARGIN), "BJJ SPARRING SIMULATOR", font=small, fill=COLOR_MUTED)
    if page:
        w = draw.textlength(page, font=small)
        draw.text((width - MARGIN - w, MARGIN), page, font=small, fill=COLOR_MUTED)


def footer(draw, size, text: str):
    font = load_font("regular", 30)
    draw.text((MARGIN, size[1] - MARGIN - 30), text, font=font, fill=COLOR_MUTED)


def chip(draw, x, y, text) -> int:
    font = load_font("bold", 34)
    pad_x, pad_y = 28, 16
    w = draw.textlength(text, font=font)
    draw.rounded_rectangle((x, y, x + w + pad_x * 2, y + 34 + pad_y * 2), radius=40, fill=COLOR_CARD)
    draw.text((x + pad_x, y + pad_y - 2), text, font=font, fill=COLOR_TEXT)
    return y + 34 + pad_y * 2


def option_rows(draw, options, x, y, width, font_size=44) -> int:
    font = load_font("regular", font_size)
    label_font = load_font("bold", font_size)
    for label, text in zip(OPTION_LABELS, options):
        lines = wrap(draw, text, font, width - 150)
        row_h = max(1, len(lines)) * int(font_size * 1.25) + 64
        draw.rounded_rectangle((x, y, x + width, y + row_h), radius=28, fill=COLOR_CARD)
        draw.text((x + 40, y + 30), label, font=label_font, fill=COLOR_ACCENT)
        draw_lines(draw, lines, font, x + 120, y + 32, COLOR_TEXT)
        y += row_h + 28
    return y


def ig_hook(post) -> Image.Image:
    img = Image.new("RGB", IG_SIZE, COLOR_BG)
    d = ImageDraw.Draw(img)
    header(d, IG_SIZE[0], "1/3")
    y = chip(d, MARGIN, 300, post["position"]) + 70
    big = load_font("bold", 104)
    y = draw_lines(d, ["What's", "your move?"], big, MARGIN, y, COLOR_ACCENT, 1.1) + 50
    body = load_font("regular", 50)
    draw_lines(d, wrap(d, post["situation"], body, IG_SIZE[0] - MARGIN * 2), body, MARGIN, y, COLOR_TEXT)
    footer(d, IG_SIZE, "Swipe for your options →")
    return img


def ig_options(post) -> Image.Image:
    img = Image.new("RGB", IG_SIZE, COLOR_BG)
    d = ImageDraw.Draw(img)
    header(d, IG_SIZE[0], "2/3")
    title = load_font("bold", 64)
    y = draw_lines(d, ["Pick one."], title, MARGIN, 260, COLOR_TEXT) + 50
    option_rows(d, post["options"], MARGIN, y, IG_SIZE[0] - MARGIN * 2)
    footer(d, IG_SIZE, "Comment A, B or C")
    return img


def ig_cta(post) -> Image.Image:
    img = Image.new("RGB", IG_SIZE, COLOR_BG)
    d = ImageDraw.Draw(img)
    header(d, IG_SIZE[0], "3/3")
    big = load_font("bold", 76)
    y = draw_lines(d, wrap(d, post["teaser"], big, IG_SIZE[0] - MARGIN * 2), big, MARGIN, 300, COLOR_TEXT, 1.15) + 70
    body = load_font("regular", 50)
    if post["tier"] == "free":
        cta = "Play this spot free in the simulator. No signup."
    else:
        cta = "This one is in Simulator Pro. Two spots are free to try."
    y = draw_lines(d, wrap(d, cta, body, IG_SIZE[0] - MARGIN * 2), body, MARGIN, y, COLOR_MUTED) + 60
    link = load_font("bold", 54)
    d.text((MARGIN, y), "Link in bio", font=link, fill=COLOR_ACCENT)
    footer(d, IG_SIZE, "bjj-app.net/simulator")
    return img


def x_card(post) -> Image.Image:
    img = Image.new("RGB", X_SIZE, COLOR_BG)
    d = ImageDraw.Draw(img)
    header(d, X_SIZE[0], None)
    y = chip(d, MARGIN, 200, post["position"]) + 50
    big = load_font("bold", 84)
    y = draw_lines(d, ["What's your move?"], big, MARGIN, y, COLOR_ACCENT) + 20
    body = load_font("regular", 44)
    y = draw_lines(d, wrap(d, post["situation"], body, X_SIZE[0] - MARGIN * 2), body, MARGIN, y, COLOR_TEXT) + 50
    option_rows(d, post["options"], MARGIN, y, X_SIZE[0] - MARGIN * 2, font_size=42)
    footer(d, X_SIZE, "bjj-app.net/simulator")
    return img


def main():
    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]
    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    for post in data["posts"]:
        if only and post["id"] != only:
            continue
        if len(post["options"]) != len(OPTION_LABELS):
            sys.exit(f"{post['id']}: needs exactly 3 options")
        out = os.path.join(OUT_DIR, post["id"])
        os.makedirs(out, exist_ok=True)
        ig_hook(post).save(os.path.join(out, "ig_1.png"), optimize=True)
        ig_options(post).save(os.path.join(out, "ig_2.png"), optimize=True)
        ig_cta(post).save(os.path.join(out, "ig_3.png"), optimize=True)
        x_card(post).save(os.path.join(out, "x.png"), optimize=True)
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
