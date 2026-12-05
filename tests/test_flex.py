import json

from conftest import NOW, make_rows
from parsemoneyforward import flex
from parsemoneyforward.store import LastFetch


def texts(node):
    """Flex の中の text をすべて集める。"""
    found = []
    if isinstance(node, dict):
        if node.get("type") == "text":
            found.append(node["text"])
        for v in node.values():
            found.extend(texts(v))
    elif isinstance(node, list):
        for v in node:
            found.extend(texts(v))
    return found


def actions(node):
    found = []
    if isinstance(node, dict):
        if "action" in node:
            found.append(node["action"])
        for v in node.values():
            found.extend(actions(v))
    elif isinstance(node, list):
        for v in node:
            found.extend(actions(v))
    return found


def current(last_fetch=None, rows=None):
    return flex.build_table_message("2026-12", rows or make_rows(), last_fetch, True)


def test_見出しと9行の名前と金額が出る():
    shown = texts(current())
    assert shown[0] == "12月度の表"
    for name in ("お自炊", "固定費", "家賃", "来月の支払い", "今月の支払い",
                 "貯金", "楽天銀行", "お家銀行", "銀行預金"):
        assert name in shown
    assert "-85,000円" in shown
    assert "0円" in shown


def test_9行それぞれの箱にpostbackが付き直すが9個ある():
    message = current()
    assert texts(message).count("直す") == 9
    edits = [a["data"] for a in actions(message)]
    assert edits == [
        "a=edit&m=2026-12&r=%s" % k
        for k in ("food", "fixed", "rent", "next_card", "this_card",
                  "savings", "rakuten", "house_bank", "bank")
    ]
    assert all(a["type"] == "postback" for a in actions(message))


def test_区切りの下に4項目が出る():
    total = sum(r.amount for r in make_rows())
    message = current(LastFetch(NOW, -12345))
    shown = texts(message)
    assert shown[-8:] == [
        "月初の残高", "%s円" % format(total, ","),
        "ラッキーマネー", "%s円" % format(total - 12345, ","),
        "現在の支出", "-12,345円",
        "取得時刻", "12/05 12:00",
    ]
    body = message["contents"]["body"]["contents"]
    assert body[9]["type"] == "separator"


def test_last_fetchが無ければ未取得():
    shown = texts(current(None))
    assert shown.count("未取得") == 3
    assert "月初の残高" in shown


def test_過去の月は直すと下の3項目が無く月初の残高だけが出る():
    rows = make_rows()
    total = sum(r.amount for r in rows)
    message = flex.build_table_message("2026-11", rows, LastFetch(NOW, -1), False)
    shown = texts(message)
    assert "直す" not in shown
    assert actions(message) == []
    for label in ("ラッキーマネー", "現在の支出", "取得時刻"):
        assert label not in shown
    assert shown[0] == "11月度の表"
    assert shown[-2:] == ["月初の残高", "%s円" % format(total, ",")]
    assert len(shown) == 1 + 9 * 2 + 2
    body = message["contents"]["body"]["contents"]
    assert body[9]["type"] == "separator"
    assert len(body) == 11


def test_最大の金額でも30KB以内でdataは300文字以内():
    rows = make_rows({k: -999999999 for k in (
        "food", "fixed", "rent", "next_card", "this_card",
        "savings", "rakuten", "house_bank", "bank")})
    message = current(LastFetch(NOW, -999999999), rows)
    size = len(json.dumps(message, ensure_ascii=False).encode("utf-8"))
    assert size <= 30000
    assert all(len(a["data"]) <= 300 for a in actions(message))


def test_textは空でなくaltTextがある():
    message = current()
    assert message["altText"]
    assert all(t for t in texts(message))


def _summary_text(message, label):
    for box in message["contents"]["body"]["contents"]:
        contents = box.get("contents") or []
        if contents and contents[0].get("text") == label:
            return contents[0]
    raise AssertionError(label)


def test_月初の残高とラッキーマネーは9行より大きく太い():
    rows = make_rows()
    fetch = LastFetch(NOW, -500)
    current = flex.build_table_message("2026-12", rows, fetch, is_current=True)
    past = flex.build_table_message("2026-11", rows, None, is_current=False)
    for message, label in [(current, "月初の残高"), (current, "ラッキーマネー"), (past, "月初の残高")]:
        node = _summary_text(message, label)
        assert node["size"] == "lg"
        assert node["weight"] == "bold"
        # 名前を切らないため、名前の幅は文字に合わせる
        assert node["flex"] == 0
    assert _summary_text(current, "現在の支出")["size"] == "sm"
