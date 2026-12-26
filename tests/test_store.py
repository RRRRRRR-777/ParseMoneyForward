from datetime import timedelta

import pytest

from conftest import NOW, make_rows
from parsemoneyforward import store as store_module
from parsemoneyforward.store import ROW_DEFS, Row, Store


def test_9行の定義は並びと名前が決まっている():
    assert [d.key for d in ROW_DEFS] == [
        "food", "fixed", "rent", "next_card", "this_card",
        "savings", "rakuten", "house_bank", "bank",
    ]
    assert [d.name for d in ROW_DEFS][3] == "来月の支払い"
    assert {d.key for d in ROW_DEFS if d.default_sign == 1} == {
        "rakuten", "house_bank", "bank",
    }


def test_同じ月の表は二重に作らない(store):
    assert store.save_table("2026-12", make_rows(), "2026-11-25", "test") is True
    other = make_rows({"rent": -1})
    assert store.save_table("2026-12", other, "2026-11-26", "test") is False
    assert {r.key: r.amount for r in store.get_rows("2026-12")}["rent"] == -85000


def test_replaceなら同じ月の表を置き換える(store):
    store.save_table("2026-12", make_rows(), "2026-11-25", "test")
    assert store.save_table(
        "2026-12", make_rows({"rent": -1}), "2026-11-26", "test", replace=True
    ) is True
    assert {r.key: r.amount for r in store.get_rows("2026-12")}["rent"] == -1


def test_途中で失敗したら表も行も残らない(store):
    rows = make_rows()
    rows[-1] = Row("bank", 8, "銀行預金", 1, 0)  # sign の制約に反する
    with pytest.raises(Exception):
        store.save_table("2026-12", rows, "2026-11-25", "test")
    assert store.has_table("2026-12") is False
    assert store.get_rows("2026-12") == []


def test_replaceの途中で失敗したら元の表が残る(seeded):
    rows = make_rows({"rent": -1})
    rows[-1] = Row("bank", 8, "銀行預金", 1, 0)
    with pytest.raises(Exception):
        seeded.save_table("2026-12", rows, "2026-11-26", "test", replace=True)
    assert {r.key: r.amount for r in seeded.get_rows("2026-12")}["rent"] == -85000


def test_9行そろわない表は入れない(store):
    with pytest.raises(ValueError):
        store.save_table("2026-12", make_rows()[:8], "2026-11-25", "test")


def test_月の形が違えば入れない(store):
    with pytest.raises(ValueError):
        store.save_table("2026-1", make_rows(), "2026-11-25", "test")


def test_今月の表はmonthが最も新しい表(store):
    assert store.current_month() is None
    for month in ("2026-11", "2027-01", "2026-12"):
        store.save_table(month, make_rows(), "2026-01-01", "test")
    assert store.current_month() == "2027-01"
    assert store.months_before("2027-01", 12) == ["2026-12", "2026-11"]


def test_行は並び順で返り合計が出る(seeded):
    rows = seeded.get_rows("2026-12")
    assert [r.position for r in rows] == list(range(9))
    assert seeded.get_total("2026-12") == sum(r.amount for r in make_rows())


def test_金額を書き換えられる(seeded):
    seeded.set_amount("2026-12", "rent", -90000)
    assert {r.key: r.amount for r in seeded.get_rows("2026-12")}["rent"] == -90000
    with pytest.raises(KeyError):
        seeded.set_amount("2026-12", "nothing", 1)


def test_処理済みのイベントは2回目に弾く(store):
    assert store.mark_event_processed("e1", NOW) is True
    assert store.mark_event_processed("e1", NOW) is False


def test_7日より古い処理済みイベントは書き込みのついでに消える(store):
    store.mark_event_processed("old", NOW - timedelta(days=7, seconds=1))
    store.mark_event_processed("recent", NOW - timedelta(days=6))
    store.mark_event_processed("new", NOW)
    assert store.mark_event_processed("old", NOW) is True
    assert store.mark_event_processed("recent", NOW) is False


def test_入力待ちは1行だけで期限を過ぎれば消える(store):
    store.set_pending("2026-12", "rent", NOW + timedelta(minutes=10))
    store.set_pending("2026-12", "fixed", NOW + timedelta(minutes=10))
    pending = store.get_pending(NOW)
    assert (pending.month, pending.row_key) == ("2026-12", "fixed")
    assert store.get_pending(NOW + timedelta(minutes=10)) is None
    assert store.get_pending(NOW) is None


def test_最後に取った値は1行だけ(store):
    assert store.get_last_fetch() is None
    store.set_last_fetch(NOW, 100)
    store.set_last_fetch(NOW + timedelta(hours=1), 200)
    fetched = store.get_last_fetch()
    assert fetched.current_expense == 200
    assert fetched.fetched_at == NOW + timedelta(hours=1)


def test_待ち時間は5秒でWALを使わない(tmp_path):
    s = Store(str(tmp_path / "x.db"))
    try:
        assert s._conn.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        assert store_module.BUSY_TIMEOUT_SECONDS == 5
    finally:
        s.close()


def test_print_currentは9行と合計を出す(seeded, capsys):
    store_module.main(["--print-current", "--db", seeded.path])
    out = capsys.readouterr().out
    assert "2026-12 の表" in out
    assert out.count("sign=") == 9
    assert "家賃" in out and "合計" in out


def test_print_currentは表が無ければその旨を出す(tmp_path, capsys):
    store_module.main(["--print-current", "--db", str(tmp_path / "e.db")])
    assert "表がまだ無い" in capsys.readouterr().out


def test_旧版の収支を支出に流用しない(tmp_path):
    import sqlite3

    path = str(tmp_path / "legacy.db")
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE last_fetch (id, fetched_at, current_expense)")
        db.execute("INSERT INTO last_fetch VALUES (1, ?, 381907)", (NOW.isoformat(),))
    db.close()
    store = Store(path)
    try:
        assert store.get_last_fetch() is None
        store.set_last_fetch(NOW, 1554)
        assert store.get_last_fetch().current_expense == 1554
    finally:
        store.close()
