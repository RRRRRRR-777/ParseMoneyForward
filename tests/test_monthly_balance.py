import datetime

import pytest

from conftest import make_rows
from parsemoneyforward import main as pmf
from parsemoneyforward import store as st

PAYDAY = datetime.date(2026, 12, 25)

ENV = {
    "HOUSE_BANK": "100",
    "RAKUTEN_BANK": "200",
    "HOUSE_RENT": "-300",
    "FIXED_COST": "-40",
    "FOOD_EXPENSE": "-5",
}
ENV_TOTAL = 100 + 200 - 300 - 40 - 5


@pytest.fixture
def page(monkeypatch, store):
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("SAVINGS", raising=False)

    p = pmf.CreateMonthlyBalancePage(store)
    monkeypatch.setattr(p, "today", lambda: PAYDAY)
    monkeypatch.setattr(p, "is_payday", lambda: True)
    return p


def all_amount(card_number=1000):
    card = {"bank_name": "三井住友カード", "number": card_number}
    return {
        "銀行": [{"bank_name": "三井住友銀行", "number": 5000}],
        "カード": [card],
    }


def amounts(store, month):
    return {r.key: r.amount for r in store.get_rows(month)}


def test_second_run_on_payday_does_not_create_again(page, store):
    first = page.main(all_amount())
    store.set_amount("2027-01", "rent", -1)
    second = page.main(all_amount(card_number=9999))

    assert first == 5000 + 1000 + ENV_TOTAL - 200000
    assert second == first + 300 - 1
    assert amounts(store, "2027-01")["this_card"] == 1000


def test_creates_table_for_next_month(page, store):
    page.main(all_amount())

    assert store.current_month() == "2027-01"
    assert store.has_table("2027-01")


def test_creates_when_previous_table_exists(page, store):
    store.save_table("2026-12", make_rows(), "2026-11-25", "test")

    page.main(all_amount())

    assert store.has_table("2027-01")
    assert store.has_table("2026-12")


def test_creates_from_env_when_no_previous_table(page, store):
    total = page.main(all_amount())

    assert amounts(store, "2027-01") == {
        "food": -5,
        "fixed": -40,
        "rent": -300,
        "next_card": -200000,
        "this_card": 1000,
        "savings": 0,
        "rakuten": 200,
        "house_bank": 100,
        "bank": 5000,
    }
    assert total == 5000 + 1000 + ENV_TOTAL - 200000


def test_next_payment_is_negative_and_included_in_sum(page, store):
    total = page.main(all_amount(card_number=1000))

    assert amounts(store, "2027-01")["next_card"] == -200000
    assert total == st.current_balance(store) == 5000 + 1000 + ENV_TOTAL - 200000


def test_savings_is_carried_over_and_summed(page, store):
    store.save_table(
        "2026-12", make_rows({"savings": -50}), "2026-11-25", "test"
    )

    total = page.main(all_amount())

    assert amounts(store, "2027-01")["savings"] == -50
    assert total == 5000 - 1000 - 200000 + 200000 + 100000 - 30000 - 20000 - 85000 - 50


def test_savings_from_env_when_no_previous_table(page, store, monkeypatch):
    monkeypatch.setenv("SAVINGS", "-50")

    total = page.main(all_amount())

    assert amounts(store, "2027-01")["savings"] == -50
    assert total == 5000 + 1000 + ENV_TOTAL - 200000 - 50


def test_savings_defaults_to_zero(page, store):
    page.main(all_amount())

    assert amounts(store, "2027-01")["savings"] == 0


def test_card_number_none_does_not_fail(page, store):
    total = page.main(all_amount(card_number=None))

    assert amounts(store, "2027-01")["this_card"] == 0
    assert total == 5000 + ENV_TOTAL - 200000


def test_failed_read_creates_nothing_and_rerun_creates_once(page, store):
    with pytest.raises(KeyError):
        page.main({})

    assert store.current_month() is None

    page.main(all_amount())

    assert store.has_table("2027-01")


def test_failed_write_leaves_nothing_and_rerun_creates_once(page, store):
    # 銀行の値が無いと、表の行の途中で NOT NULL に反して書き込みが失敗する
    broken = all_amount()
    broken["銀行"][0]["number"] = None
    with pytest.raises(Exception):
        page.main(broken)

    assert store.current_month() is None

    page.main(all_amount())

    assert store.has_table("2027-01")


def test_not_payday_without_table_raises(page, monkeypatch):
    monkeypatch.setattr(page, "is_payday", lambda: False)

    with pytest.raises(st.NoTableError):
        page.main(all_amount())


def test_not_payday_returns_current_total(page, store, monkeypatch):
    store.save_table("2026-12", make_rows(), "2026-11-25", "test")
    monkeypatch.setattr(page, "is_payday", lambda: False)

    assert page.main({}) == sum(
        r.amount for r in store.get_rows("2026-12")
    )
    assert store.current_month() == "2026-12"


def test_carries_over_values_and_signs_of_fixed_rows(page, store):
    previous = [
        st.Row("food", 0, "お自炊", 0, 1),
        st.Row("fixed", 1, "固定費", -7, -1),
        st.Row("rent", 2, "家賃", 0, -1),
        st.Row("next_card", 3, "来月の支払い", 123, 1),
        st.Row("this_card", 4, "今月の支払い", -999, 1),
        st.Row("savings", 5, "貯金", 0, 1),
        st.Row("rakuten", 6, "楽天銀行", 11, -1),
        st.Row("house_bank", 7, "お家銀行", 0, -1),
        st.Row("bank", 8, "銀行預金", 22, 1),
    ]
    store.save_table("2026-12", previous, "2026-11-25", "test")

    total = page.main(all_amount())

    rows = {r.key: r for r in store.get_rows("2027-01")}
    expected = {
        "food": (0, 1),
        "fixed": (-7, -1),
        "rent": (0, -1),
        "next_card": (-200000, -1),
        "this_card": (1000, 1),
        "savings": (0, 1),
        "rakuten": (11, -1),
        "house_bank": (0, -1),
        "bank": (5000, 1),
    }
    assert {k: (r.amount, r.sign) for k, r in rows.items()} == expected
    assert total == sum(a for a, _ in expected.values())


# 実際の is_payday で、給料日の前日、当日、翌日の表の作成と月の鍵を確かめる。
# 2026-07-25 は土曜で 24 日が給料日。2026-12-25 は金曜。2027-12-25 は土曜で 24 日が給料日
@pytest.mark.parametrize(
    "today, creates, month",
    [
        (datetime.date(2026, 7, 23), False, None),
        (datetime.date(2026, 7, 24), True, "2026-08"),
        (datetime.date(2026, 7, 25), False, None),
        (datetime.date(2026, 12, 24), False, None),
        (datetime.date(2026, 12, 25), True, "2027-01"),
        (datetime.date(2026, 12, 26), False, None),
        (datetime.date(2027, 12, 23), False, None),
        (datetime.date(2027, 12, 24), True, "2028-01"),
        (datetime.date(2027, 12, 25), False, None),
    ],
)
def test_real_is_payday_decides_creation_and_month_key(
    monkeypatch, store, today, creates, month
):
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    store.save_table("2000-01", make_rows(), "2000-01-01", "test")
    p = pmf.CreateMonthlyBalancePage(store)
    monkeypatch.setattr(p, "today", lambda: today)

    p.main(all_amount())

    assert store.current_month() == (month if creates else "2000-01")
