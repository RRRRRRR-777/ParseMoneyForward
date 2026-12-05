"""リッチメニューの画像を作る。Mac で動かし、deploy/richmenu.png に書く。"""
import json
import os
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

FONT_PATH = "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"
FONT_SIZE = 280
BACKGROUNDS = ("#2f6f5e", "#3a7ca5", "#6a5a9c")
SEPARATOR_COLOR = "#ffffff"
TEXT_COLOR = "#ffffff"
SEPARATOR_WIDTH = 6
MAX_BYTES = 1024 * 1024
DEPLOY_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deploy"
)
DEFINITION = os.path.join(DEPLOY_DIR, "richmenu.json")
OUTPUT = os.path.join(DEPLOY_DIR, "richmenu.png")


def load_definition() -> dict:
    with open(DEFINITION, encoding="utf-8") as f:
        return json.load(f)


def zones(definition: dict) -> List[Tuple[str, int, int]]:
    """richmenu.json の各ボタンから、名前と左右の端を読む。"""
    result = []
    for area in definition["areas"]:
        bounds = area["bounds"]
        result.append(
            (
                area["action"]["displayText"],
                bounds["x"],
                bounds["x"] + bounds["width"],
            )
        )
    return result


def make_image(definition: dict) -> Image.Image:
    width = definition["size"]["width"]
    height = definition["size"]["height"]
    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT_PATH, FONT_SIZE)
    for i, (label, left, right) in enumerate(zones(definition)):
        draw.rectangle([left, 0, right, height], fill=BACKGROUNDS[i])
        # 文字を箱の中央に置く
        draw.text(
            ((left + right) / 2, height / 2),
            label,
            font=font,
            fill=TEXT_COLOR,
            anchor="mm",
        )
        if i > 0:
            draw.rectangle(
                [left - SEPARATOR_WIDTH // 2, 0, left + SEPARATOR_WIDTH // 2, height],
                fill=SEPARATOR_COLOR,
            )
    return image


def main() -> None:
    image = make_image(load_definition())
    image.save(OUTPUT, optimize=True)
    size = os.path.getsize(OUTPUT)
    if size > MAX_BYTES:
        raise SystemExit("画像が1MBを超えた: %d バイト" % size)
    print("%s %dx%d %d バイト" % (OUTPUT, image.width, image.height, size))


if __name__ == "__main__":
    main()
