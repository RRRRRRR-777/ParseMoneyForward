import json
import os
from urllib.parse import parse_qs

from PIL import Image

from conftest import NOW, OWNER, postback_event
from parsemoneyforward import bot

DEPLOY_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deploy")
MAX_BYTES = 1024 * 1024


def load_menu():
    with open(os.path.join(DEPLOY_DIR, "richmenu.json"), encoding="utf-8") as f:
        return json.load(f)


def test_メニューのdataはボットが受ける操作で返事がある(seeded):
    for area in load_menu()["areas"]:
        data = area["action"]["data"]
        assert "a" in parse_qs(data)
        reply = bot.handle_event(postback_event(data), seeded, NOW, OWNER)
        assert reply, data


def test_ボタン名は左から今月最新過去():
    labels = [a["action"]["displayText"] for a in load_menu()["areas"]]
    assert labels == ["今月", "最新", "過去"]


def test_画像はメニューの大きさで1MB以下():
    size = load_menu()["size"]
    path = os.path.join(DEPLOY_DIR, "richmenu.png")
    with Image.open(path) as image:
        assert image.size == (size["width"], size["height"]) == (2500, 843)
    assert os.path.getsize(path) <= MAX_BYTES
