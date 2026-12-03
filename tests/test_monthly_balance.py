import datetime
import json

import pytest

from parsemoneyforward import main as pmf

PAYDAY = datetime.date(2026, 12, 25)

ENV = {
    "HOUSE_BANK": "100",
    "RAKUTEN_BANK": "200",
    "HOUSE_RENT": "-300",
    "FIXED_COST": "-40",
    "FOOD_EXPENSE": "-5",
}


@pytest.fixture
def page(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "month-page-id.json").write_text("{}")
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("SAVINGS", raising=False)

    p = pmf.CreateMonthlyBalancePage("token", "parent")
    p.created = []
    p.create_calls = 0
    p.existing = [{"name": "x", "price": 777}]

    def create_database():
        p.create_calls += 1
        return "db-1"

    monkeypatch.setattr(p, "today", lambda: PAYDAY)
    monkeypatch.setattr(p, "is_payday", lambda: True)
    monkeypatch.setattr(p, "create_database", create_database)
    monkeypatch.setattr(p, "create_page", lambda db, **kw: p.created.append(kw))
    monkeypatch.setattr(p, "get_database", lambda db: p.existing)
    return p


def all_amount(card_number=1000):
    card = {"bank_name": "三井住友カード", "number": card_number}
    return {
        "銀行": [{"bank_name": "三井住友銀行", "number": 5000}],
        "カード": [card],
    }


def row(page, name):
    return next(r for r in page.created if r["name"] == name)


def test_second_run_on_payday_does_not_create_again(page):
    first = page.main(all_amount())
    second = page.main(all_amount())

    assert page.create_calls == 1
    assert first == 5000 + 1000 + 100 + 200 - 300 - 40 - 5
    assert second == 777


def test_created_on_is_saved(page, tmp_path):
    page.main(all_amount())

    saved = json.loads((tmp_path / "month-page-id.json").read_text())
    assert saved == {"page_id": "db-1", "created_on": "2026-12-25"}


def test_creates_when_created_on_is_yesterday(page, tmp_path):
    (tmp_path / "month-page-id.json").write_text(
        json.dumps({"page_id": "old", "created_on": "2026-12-24"})
    )

    page.main(all_amount())

    assert page.create_calls == 1


def test_creates_when_created_on_is_missing(page, tmp_path):
    (tmp_path / "month-page-id.json").write_text(json.dumps({"page_id": "old"}))

    page.main(all_amount())

    assert page.create_calls == 1


def test_next_payment_is_zero_and_excluded_from_sum(page):
    total = page.main(all_amount(card_number=1000))

    next_row = row(page, "来月の支払い")
    assert next_row["amount"] == 0
    assert next_row["note"] == "Notionで手入力する"
    assert total == 5000 + 1000 + 100 + 200 - 300 - 40 - 5


def test_savings_row_and_sum(page, monkeypatch):
    monkeypatch.setenv("SAVINGS", "-50")

    total = page.main(all_amount())

    savings = row(page, "貯金")
    assert savings["amount"] == -50
    assert savings["categories"] == ["貯金"]
    assert savings["icon_emoji"] == "🐷"
    assert total == 5000 + 1000 + 100 + 200 - 300 - 40 - 5 - 50


def test_savings_defaults_to_zero(page):
    page.main(all_amount())

    assert row(page, "貯金")["amount"] == 0


def test_card_number_none_does_not_fail(page):
    total = page.main(all_amount(card_number=None))

    assert row(page, "今月の支払い")["amount"] == 0
    assert total == 5000 + 100 + 200 - 300 - 40 - 5


def test_failed_read_creates_nothing_and_rerun_creates_once(page, tmp_path):
    with pytest.raises(KeyError):
        page.main({})

    assert page.create_calls == 0
    assert json.loads((tmp_path / "month-page-id.json").read_text()) == {}

    page.main(all_amount())

    assert page.create_calls == 1


def test_failed_page_creation_is_retried_on_rerun(page, monkeypatch, tmp_path):
    def fail(db, **kw):
        raise RuntimeError("notion down")

    monkeypatch.setattr(page, "create_page", fail)
    with pytest.raises(RuntimeError):
        page.main(all_amount())

    saved = json.loads((tmp_path / "month-page-id.json").read_text())
    assert "created_on" not in saved

    monkeypatch.setattr(page, "create_page", lambda db, **kw: page.created.append(kw))
    page.main(all_amount())

    assert page.create_calls == 2
