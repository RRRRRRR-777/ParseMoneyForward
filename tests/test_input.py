from datetime import timedelta

import pytest

from conftest import NOW, OWNER, make_rows, postback_event, text_event
from parsemoneyforward import bot
from test_flex import texts


def handle(store, event, now=NOW):
    return bot.handle_event(event, store, now, OWNER)


def rows(store, month="2026-12"):
    return {r.key: r.amount for r in store.get_rows(month)}


def edit(store, key="rent", month="2026-12", now=NOW):
    return handle(store, postback_event("a=edit&m=%s&r=%s" % (month, key)), now)


def test_行を押すと金額を聞きキャンセルが付く(seeded):
    reply = edit(seeded)
    assert reply[0]["text"] == "家賃 今は -85,000円 金額を送る（+50000、-50000、数字のみなら符号を維持）"
    item = reply[0]["quickReply"]["items"][0]["action"]
    assert (item["label"], item["data"]) == ("取り消す", "a=cancel")
    pending = seeded.get_pending(NOW)
    assert (pending.month, pending.row_key) == ("2026-12", "rent")
    assert pending.expires_at == NOW + timedelta(minutes=10)


def test_金額を送ると行の符号を掛けて保存し直した表を返す(seeded):
    edit(seeded, "rent")
    reply = handle(seeded, text_event("90000"))
    assert rows(seeded)["rent"] == -90000
    assert reply[0]["type"] == "flex"
    assert "-90,000円" in texts(reply[0])
    assert seeded.get_pending(NOW) is None


def test_資産の行は正で保存される(seeded):
    edit(seeded, "bank")
    handle(seeded, text_event("1,234"))
    assert rows(seeded)["bank"] == 1234


@pytest.mark.parametrize("text,expected", [
    ("１２３", 123), ("1,000", 1000), (" 500 ", 500), ("１，２３４", 1234),
    ("999999999", 999999999), ("0", 0), ("００", 0),
])
def test_parse_amountは数字を読む(text, expected):
    assert bot.parse_amount(text) == (expected, None)


@pytest.mark.parametrize("text", [
    "", "abc", "12円", "1.5", "--100", "1234567890", "1 000", "+", "−+100", "٣٤",
])
def test_parse_amountは読めないものをNoneにする(text):
    assert bot.parse_amount(text) is None


def test_全角の数字で保存できる(seeded):
    edit(seeded, "food")
    handle(seeded, text_event("４５，０００"))
    assert rows(seeded)["food"] == -45000


def test_0を送るとその行が0になる(seeded):
    edit(seeded, "rent")
    handle(seeded, text_event("0"))
    assert rows(seeded)["rent"] == 0


@pytest.mark.parametrize("text", ["-100", "－100", "−100"])
def test_signed_edit_and_carry_over(seeded, text):
    from parsemoneyforward.store import build_payday_rows

    for key, entry in [("bank", text), ("rent", "＋50,000"), ("this_card", "+0")]:
        edit(seeded, key)
        handle(seeded, text_event(entry))
    assert rows(seeded)["bank"] == -100
    assert rows(seeded)["rent"] == 50000
    edit(seeded, "rent")
    handle(seeded, text_event("123"))
    following = build_payday_rows(seeded.get_rows("2026-12"), -30, 20, {})
    amounts = {r.key: r.amount for r in following}
    assert amounts["bank"] == -20
    assert amounts["rent"] == 123
    assert amounts["this_card"] == 30


def test_読めない文字は聞き直し入力待ちを残す(seeded):
    edit(seeded, "rent")
    reply = handle(seeded, text_event("たくさん"))
    assert "数字で送る" in reply[0]["text"]
    assert reply[0]["quickReply"]
    assert seeded.get_pending(NOW).row_key == "rent"


def test_入力待ちが無いときの文字には表のボタンを案内する(seeded):
    reply = handle(seeded, text_event("100"))
    assert reply[0]["text"] == "表のボタンから行を選ぶ"
    assert rows(seeded)["rent"] == -85000


def test_取り消すと入力待ちが消える(seeded):
    edit(seeded)
    handle(seeded, postback_event("a=cancel"))
    assert seeded.get_pending(NOW) is None
    assert handle(seeded, text_event("100"))[0]["text"] == "表のボタンから行を選ぶ"


@pytest.mark.parametrize("data", ["a=table", "a=months", "a=refresh"])
def test_リッチメニューのボタンでも入力待ちが消える(seeded, data):
    edit(seeded)
    handle(seeded, postback_event(data))
    assert seeded.get_pending(NOW) is None


def test_別の行を押すと入力待ちが置き換わる(seeded):
    edit(seeded, "rent")
    edit(seeded, "fixed")
    handle(seeded, text_event("100"))
    assert rows(seeded)["fixed"] == -100
    assert rows(seeded)["rent"] == -85000


def test_期限を過ぎた入力は保存されない(seeded):
    edit(seeded)
    late = NOW + timedelta(minutes=10)
    reply = handle(seeded, text_event("100"), late)
    assert reply[0]["text"] == "表のボタンから行を選ぶ"
    assert rows(seeded)["rent"] == -85000


def test_古い表のボタンは直さず今月の表を返す(seeded):
    from conftest import make_rows
    seeded.save_table("2027-01", make_rows(), "2026-12-25", "test")
    reply = edit(seeded, "rent", month="2026-12")
    assert reply[0]["type"] == "flex"
    assert reply[0]["contents"]["header"]["contents"][0]["text"] == "1月度の表"
    assert seeded.get_pending(NOW) is None


def test_過去の月の表は見るだけ(seeded):
    seeded.save_table("2027-01", make_rows(), "2026-12-25", "test")
    reply = handle(seeded, postback_event("a=table&m=2026-12"))
    assert "直す" not in texts(reply[0])


def test_更新はまだ使えないと返す(seeded):
    reply = handle(seeded, postback_event("a=refresh"))
    assert "まだ使えない" in reply[0]["text"]


def test_表が無いときは文字で返す(store):
    assert "表がまだ無い" in handle(store, postback_event("a=table"))[0]["text"]
    assert "表がまだ無い" in handle(store, postback_event("a=months"))[0]["text"]
    assert "表がまだ無い" in edit(store)[0]["text"]


def test_存在しない行や月は何も壊さない(seeded):
    assert edit(seeded, "nothing")[0]["type"] == "flex"
    assert "その月の表は無い" in handle(
        seeded, postback_event("a=table&m=1999-01"))[0]["text"]


def test_閣下以外には何も返さない(seeded):
    event = postback_event("a=table")
    event["source"]["userId"] = "Uother"
    assert bot.handle_event(event, seeded, NOW, OWNER) == []


def test_対象外のイベントや壊れたイベントは空を返す(seeded):
    assert handle(seeded, {"type": "follow", "source": {"type": "user", "userId": OWNER}}) == []
    assert handle(seeded, text_event(None)) == []
    assert handle(seeded, {"type": "postback", "source": {"type": "user", "userId": OWNER}}) == []
    assert handle(seeded, postback_event("a=unknown")) == []
