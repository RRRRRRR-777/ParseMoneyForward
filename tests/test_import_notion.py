from datetime import date

import pytest

from parsemoneyforward import import_notion as imp
from parsemoneyforward.store import ROW_DEFS

ENV = {}


def notion(**overrides):
    values = {
        "お自炊": -30000, "固定費": -20000, "家賃": -85000, "来月の支払い": -3000,
        "今月の支払い": -50000, "貯金": -10000, "楽天銀行": 200000,
        "お家銀行": 100000, "銀行預金": 500000,
    }
    values.update(overrides)
    return [{"name": k, "price": v} for k, v in values.items() if v is not ...]


def by_key(rows):
    return {r.key: r for r in rows}


def test_名前で9行のkeyに結び付き並びは定義どおり():
    rows = imp.build_rows(list(reversed(notion())), ENV)
    assert [r.key for r in rows] == [d.key for d in ROW_DEFS]
    assert [r.position for r in rows] == list(range(9))
    assert by_key(rows)["rent"].amount == -85000


def test_符号は0でなければ値の符号():
    rows = by_key(imp.build_rows(notion(固定費=20000), ENV))
    assert rows["fixed"].sign == 1
    assert rows["rent"].sign == -1
    assert rows["bank"].sign == 1


def test_0の行は資産だけ正になる():
    rows = by_key(imp.build_rows(
        notion(お自炊=0, 楽天銀行=0, お家銀行=0, 銀行預金=0, 貯金=0), ENV))
    assert [rows[k].sign for k in ("food", "rakuten", "house_bank", "bank", "savings")] == [
        -1, 1, 1, 1, -1]


def test_来月の支払いは今月の支払いの符号に合わせる():
    rows = by_key(imp.build_rows(notion(来月の支払い=0), ENV))
    assert rows["next_card"].sign == rows["this_card"].sign == -1
    rows = by_key(imp.build_rows(notion(来月の支払い=0, 今月の支払い=5000), ENV))
    assert rows["next_card"].sign == 1


def test_来月の支払いと今月の支払いの符号が逆なら止まる():
    with pytest.raises(imp.ImportNotionError) as e:
        imp.build_rows(notion(来月の支払い=3000), ENV)
    assert "来月の支払い" in str(e.value) and "今月の支払い" in str(e.value)


def test_貯金の行が無ければ0で作る():
    rows = by_key(imp.build_rows(notion(貯金=...), ENV))
    assert rows["savings"].amount == 0
    assert rows["savings"].sign == -1


def test_貯金の行が無ければSAVINGSの値で作る():
    rows = by_key(imp.build_rows(notion(貯金=...), {"SAVINGS": "7000"}))
    assert rows["savings"].amount == 7000
    assert rows["savings"].sign == 1


def test_9行に当たらない名前があれば止まる():
    items = notion() + [{"name": "謎の行", "price": 1}]
    with pytest.raises(imp.ImportNotionError, match="謎の行"):
        imp.build_rows(items, ENV)


def test_貯金以外の行が足りなければ止まる():
    with pytest.raises(imp.ImportNotionError, match="家賃"):
        imp.build_rows(notion(家賃=...), ENV)


def test_名前の重複と金額の欠けは止まる():
    with pytest.raises(imp.ImportNotionError):
        imp.build_rows(notion() + [{"name": "家賃", "price": 1}], ENV)
    with pytest.raises(imp.ImportNotionError):
        imp.build_rows(notion(家賃=None), ENV)
    with pytest.raises(imp.ImportNotionError):
        imp.build_rows(notion() + [{"name": None, "price": 1}], ENV)


def run(store, month="2026-12", title="12月度のお金", items=None, replace=False):
    out = []
    imp.import_month(store, month, title, items or notion(), ENV, replace,
                     date(2026, 12, 5), out.append)
    return "\n".join(out)


def test_写すと表が保存され9行と合計が表示される(store):
    output = run(store)
    assert store.current_month() == "2026-12"
    assert store.get_total("2026-12") == sum(i["price"] for i in notion())
    assert output.count("sign=") == 9
    assert "Notion の合計" in output and "写した後の合計" in output


def test_同じ月の表があれば止まりreplaceで置き換わる(store):
    run(store)
    with pytest.raises(imp.ImportNotionError, match="--replace"):
        run(store, items=notion(家賃=-1))
    run(store, items=notion(家賃=-1), replace=True)
    assert {r.key: r.amount for r in store.get_rows("2026-12")}["rent"] == -1


def test_monthが題の月と違えば止まり何も保存しない(store):
    with pytest.raises(imp.ImportNotionError, match="月が違う"):
        run(store, month="2027-01")
    assert store.current_month() is None


def test_題から月を読めなければ止まる(store):
    with pytest.raises(imp.ImportNotionError):
        run(store, title="お金")


def test_止まったときは何も保存しない(store):
    with pytest.raises(imp.ImportNotionError):
        run(store, items=notion(来月の支払い=3000))
    assert store.current_month() is None


def child(created_time, title="11月度のお金", id="db"):
    return {"id": id, "title": title, "created_time": created_time}


def test_作成日時に1か月を足した月を鍵にする():
    assert imp.payday_month("2026-10-25T03:00:00.000Z") == "2026-11"
    assert imp.payday_month("2026-12-25T03:00:00.000Z") == "2027-01"


def test_日本時間に直す境目で月が変わる():
    # UTC では 10/31 でも、日本時間では 11/1 になる
    assert imp.payday_month("2026-10-31T14:59:59.000Z") == "2026-11"
    assert imp.payday_month("2026-10-31T15:00:00.000Z") == "2026-12"
    assert imp.payday_month("2026-12-31T15:00:00.000Z") == "2027-02"


def test_作成日時が月に当たるデータベースを選ぶ():
    children = [
        child("2025-10-25T03:00:00.000Z", id="old"),
        child("2026-10-25T03:00:00.000Z", id="target"),
        child("2026-11-25T03:00:00.000Z", id="next"),
    ]
    assert imp.select_past_database(children, "2026-11")["id"] == "target"


def test_当たるものが0件なら止まり見つけた題と作成日時を示す():
    children = [child("2026-10-25T03:00:00.000Z", title="11月度のお金")]
    with pytest.raises(imp.ImportNotionError) as e:
        imp.select_past_database(children, "2026-09")
    assert "0 件" in str(e.value)
    assert "11月度のお金" in str(e.value) and "2026-10-25T03:00:00.000Z" in str(e.value)


def test_当たるものが2件以上なら止まる():
    children = [
        child("2026-10-25T03:00:00.000Z", id="a"),
        child("2026-10-26T03:00:00.000Z", id="b"),
    ]
    with pytest.raises(imp.ImportNotionError, match="2 件"):
        imp.select_past_database(children, "2026-11")


def test_過去の表は貯金の行が無ければSAVINGSでなく0で補う():
    rows = by_key(imp.build_rows(notion(貯金=...), {"SAVINGS": "7000"}, past=True))
    assert rows["savings"].amount == 0
    assert rows["savings"].sign == -1


def test_過去の表は来月の支払いの符号が逆でも値の符号で写す():
    rows = by_key(imp.build_rows(notion(来月の支払い=3000), ENV, past=True))
    assert rows["next_card"].amount == 3000
    assert rows["next_card"].sign == 1
    assert rows["this_card"].sign == -1


def test_過去の表は来月の支払いが0なら今月の支払いの符号にする():
    rows = by_key(imp.build_rows(notion(来月の支払い=0, 今月の支払い=5000), ENV, past=True))
    assert rows["next_card"].sign == 1


def run_past(store, month="2026-11", title="11月度のお金", **kwargs):
    out = []
    imp.import_month(store, month, title, kwargs.pop("items", None) or notion(), ENV,
                     kwargs.pop("replace", False), date(2026, 12, 5), out.append,
                     past=True)
    return "\n".join(out)


def test_過去の月は保存先の最も新しい月より前なら写せる(seeded):
    output = run_past(seeded, items=notion(来月の支払い=3000, 貯金=...))
    assert seeded.has_table("2026-11")
    assert seeded.current_month() == "2026-12"
    assert output.count("sign=") == 9


def test_過去の月が最も新しい月以降なら止まり何も保存しない(seeded):
    for month, title in (("2026-12", "12月度のお金"), ("2027-01", "1月度のお金")):
        with pytest.raises(imp.ImportNotionError, match="より前"):
            run_past(seeded, month=month, title=title)
    assert seeded.current_month() == "2026-12"
    assert seeded.get_total("2026-12") == sum(
        r.amount for r in seeded.get_rows("2026-12"))


def test_過去の月は保存先に表が無ければ止まる(store):
    with pytest.raises(imp.ImportNotionError, match="表が無い"):
        run_past(store)
    assert store.current_month() is None


def test_過去の月も同じ月の表があればreplaceが無い限り止まる(seeded):
    run_past(seeded)
    with pytest.raises(imp.ImportNotionError, match="--replace"):
        run_past(seeded, items=notion(家賃=-1))
    run_past(seeded, items=notion(家賃=-1), replace=True)
    assert {r.key: r.amount for r in seeded.get_rows("2026-11")}["rent"] == -1


def test_過去の月も題の月が違えば止まる(seeded):
    with pytest.raises(imp.ImportNotionError, match="月が違う"):
        run_past(seeded, title="10月度のお金")
    assert not seeded.has_table("2026-11")


def test_過去の月も9行に当たらない名前があれば止まる(seeded):
    with pytest.raises(imp.ImportNotionError, match="謎の行"):
        run_past(seeded, items=notion() + [{"name": "謎の行", "price": 1}])


def test_pastが無ければ最も新しい月以降でも写せる(store):
    run(store)
    assert store.current_month() == "2026-12"
    run(store, month="2027-01", title="1月度のお金")
    assert store.current_month() == "2027-01"


def test_mainのpastは親ページから選んだデータベースを写す(tmp_path, monkeypatch):
    from parsemoneyforward.store import Store

    db = str(tmp_path / "main.db")
    s = Store(db)
    from conftest import make_rows
    s.save_table("2026-12", make_rows(), "2026-11-25", "test")
    s.close()
    calls = []
    monkeypatch.setenv("NOTION_KEY", "k")
    monkeypatch.setenv("NOTION_PAGE_ID", "parent")
    monkeypatch.setattr(imp, "load_dotenv", lambda: None)

    def fake_children(token, parent_id):
        calls.append(("children", parent_id))
        return [child("2025-10-25T03:00:00.000Z", id="old"),
                child("2026-10-25T03:00:00.000Z", id="target")]

    def fake_table(token, database_id):
        calls.append(("table", database_id))
        return "11月度のお金", notion()

    monkeypatch.setattr(imp, "fetch_child_databases", fake_children)
    monkeypatch.setattr(imp, "fetch_notion_table", fake_table)
    imp.main(["--month", "2026-11", "--past", "--db", db])
    assert calls == [("children", "parent"), ("table", "target")]
    s = Store(db)
    try:
        assert s.has_table("2026-11")
    finally:
        s.close()
