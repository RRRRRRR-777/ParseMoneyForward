"""リッチメニューの画像を作る。Mac で動かし、deploy/richmenu.png に書く。"""
import os
from typing import Tuple

from PIL import Image, ImageDraw, ImageFont

WIDTH = 2500
HEIGHT = 843
LABELS = ("表", "更新", "過去の月")
FONT_PATH = "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"
FONT_SIZE = 160
BACKGROUNDS = ("#2f6f5e", "#3a7ca5", "#6a5a9c")
SEPARATOR_COLOR = "#ffffff"
TEXT_COLOR = "#ffffff"
SEPARATOR_WIDTH = 6
MAX_BYTES = 1024 * 1024
OUTPUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "deploy",
    "richmenu.png",
)


def zone_bounds(index: int) -> Tuple[int, int]:
    # richmenu.json の bounds と同じ分け方にする
    edges = (0, 833, 1667, WIDTH)
    return edges[index], edges[index + 1]


def make_image() -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), "#ffffff")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT_PATH, FONT_SIZE)
    for i, label in enumerate(LABELS):
        left, right = zone_bounds(i)
        draw.rectangle([left, 0, right, HEIGHT], fill=BACKGROUNDS[i])
        # 文字を箱の中央に置く
        draw.text(
            ((left + right) / 2, HEIGHT / 2),
            label,
            font=font,
            fill=TEXT_COLOR,
            anchor="mm",
        )
        if i > 0:
            draw.rectangle(
                [left - SEPARATOR_WIDTH // 2, 0, left + SEPARATOR_WIDTH // 2, HEIGHT],
                fill=SEPARATOR_COLOR,
            )
    return image


def main() -> None:
    image = make_image()
    image.save(OUTPUT, optimize=True)
    size = os.path.getsize(OUTPUT)
    if size > MAX_BYTES:
        raise SystemExit("画像が1MBを超えた: %d バイト" % size)
    print("%s %dx%d %d バイト" % (OUTPUT, image.width, image.height, size))


if __name__ == "__main__":
    main()
