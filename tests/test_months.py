from conftest import NOW, OWNER, make_rows, postback_event
from parsemoneyforward import bot, flex


def month_list(count):
    # 2026-12 から過去へ count か月
    result = []
    year, month = 2026, 12
    for _ in range(count):
        result.append("%04d-%02d" % (year, month))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return result


def fill(store, count):
    for m in month_list(count):
        store.save_table(m, make_rows(), "2020-01-01", "test")


def items_of(reply):
    return [i["action"] for i in reply[0]["quickReply"]["items"]]


def months(store, data="a=months"):
    return bot.handle_event(postback_event(data), store, NOW, OWNER)


def test_今月を除く過去の月が新しい順に並ぶ(store):
    fill(store, 4)
    items = items_of(months(store))
    assert [i["data"] for i in items] == [
        "a=table&m=2026-11", "a=table&m=2026-10", "a=table&m=2026-09",
    ]


def test_過去の月が12か月以内なら前へは出ない(store):
    fill(store, 13)
    items = items_of(months(store))
    assert len(items) == 12
    assert all(i["data"].startswith("a=table") for i in items)


def test_13か月を超えると12か月と前へで13個になる(store):
    fill(store, 30)
    items = items_of(months(store))
    assert len(items) == 13
    assert items[0]["data"] == "a=table&m=2026-11"
    assert items[11]["data"] == "a=table&m=2025-12"
    assert items[12]["label"] == "前へ"
    assert items[12]["data"] == "a=months&before=2025-12"


def test_前へを辿ると全部の月を選べる(store):
    fill(store, 40)
    expected = set(month_list(40)[1:])
    seen = []
    data = "a=months"
    while data:
        items = items_of(months(store, data))
        assert len(items) <= 13
        assert all(len(i["data"]) <= 300 for i in items)
        seen.extend(i["data"].split("m=")[1] for i in items if i["data"].startswith("a=table"))
        back = [i for i in items if i["label"] == "前へ"]
        data = back[0]["data"] if back else None
    assert len(seen) == len(set(seen))
    assert set(seen) == expected


def test_過去の月が無ければ文字で返す(store):
    fill(store, 1)
    reply = months(store)
    assert reply[0]["text"] == "過去の月はまだ無い"
    assert "quickReply" not in reply[0]


def test_ラベルは年と月で20文字以内(store):
    fill(store, 20)
    assert all(len(i["label"]) <= 20 for i in items_of(months(store)))


def test_月を選ぶと過去の表が返る(store):
    fill(store, 3)
    reply = months(store, "a=table&m=2026-11")
    assert reply[0]["type"] == "flex"
    assert flex.month_title("2026-11") == reply[0]["altText"]
