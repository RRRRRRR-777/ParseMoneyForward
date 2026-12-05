import os

# main.py は import 時に LineRelay を生成するため、ダミー値を先に設定する
os.environ.setdefault("LINE_ACCESS_LOG_RELAY_TOKEN", "dummy")
os.environ.setdefault("USER_ID", "dummy")

from datetime import datetime

import pytest

from parsemoneyforward.store import ROW_DEFS, Row, Store

OWNER = "Uowner"
NOW = datetime(2026, 12, 5, 12, 0, 0)

# 表の既定の金額。符号は行ごとの既定どおり(資産が正、ほかは負)
DEFAULT_AMOUNTS = {
    "food": -30000,
    "fixed": -20000,
    "rent": -85000,
    "next_card": 0,
    "this_card": -50000,
    "savings": -10000,
    "rakuten": 200000,
    "house_bank": 100000,
    "bank": 500000,
}


def make_rows(amounts=None):
    values = dict(DEFAULT_AMOUNTS, **(amounts or {}))
    return [
        Row(d.key, i, d.name, values[d.key], d.default_sign)
        for i, d in enumerate(ROW_DEFS)
    ]


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "test.db"))
    yield s
    s.close()


@pytest.fixture
def seeded(store):
    store.save_table("2026-12", make_rows(), "2026-11-25", "test")
    return store


def owner_event(**kwargs):
    event = {"source": {"type": "user", "userId": OWNER}, "replyToken": "tok"}
    event.update(kwargs)
    return event


def postback_event(data):
    return owner_event(type="postback", postback={"data": data})


def text_event(text):
    return owner_event(type="message", message={"type": "text", "text": text})
