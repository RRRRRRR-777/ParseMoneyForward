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
