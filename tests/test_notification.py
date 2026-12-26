import datetime

import pytest

from conftest import make_rows
from parsemoneyforward import main as pmf
from parsemoneyforward import store as st

# make_rows の既定の合計
DEFAULT_TOTAL = -30000 - 20000 - 85000 + 0 - 50000 - 10000 + 200000 + 100000 + 500000


class FakeDriver:
    def quit(self):
        pass


@pytest.fixture
def run(monkeypatch, tmp_path):
    """main() を、取得と送信を差し替えて動かす。送った文面と LogRelay の呼び出しを返す。"""
    db_path = str(tmp_path / "test.db")
    monkeypatch.setattr(st, "DEFAULT_DB_PATH", db_path)
    monkeypatch.setattr(pmf, "load_dotenv", lambda **kw: None)
    monkeypatch.setenv("EMAIL", "e")
    monkeypatch.setenv("PASSWORD", "p")
    monkeypatch.delenv("NOTION_KEY", raising=False)
    monkeypatch.delenv("NOTION_PAGE_ID", raising=False)

    sent = []
    relayed = []
    monkeypatch.setattr(pmf, "create_webdriver", lambda: FakeDriver())
    monkeypatch.setattr(pmf, "ensure_logged_in", lambda e, p: None)
    monkeypatch.setattr(pmf, "click_reloads_selenium", lambda: None)
    monkeypatch.setattr(
        pmf,
        "get_all_amount",
        lambda: {
            "証券": [{"bank_name": "SBI証券", "number": 1234567}],
            "銀行": [],
        },
    )
    monkeypatch.setattr(pmf, "get_current_month_expense", lambda: -12345)
    monkeypatch.setattr(pmf, "send_line_message", lambda text: sent.append(text))
    monkeypatch.setattr(
        pmf.line_relay, "send_message", lambda text: relayed.append(text)
    )
    monkeypatch.setattr(
        pmf.CreateMonthlyBalancePage, "is_payday", lambda self: False
    )

    def seed():
        s = st.Store(db_path)
        s.save_table("2026-12", make_rows(), "2026-11-25", "test")
        s.close()

    def read_store():
        return st.Store(db_path)

    return sent, relayed, seed, read_store


def test_reads_balance_from_store_and_keeps_message_format(run):
    sent, relayed, seed, _ = run
    seed()

    pmf.main()

    balance = DEFAULT_TOTAL - 12345
    assert relayed == []
    assert sent == [
        "[ラッキーマネー]\n{:,}円\n\n[現在の支出]\n-12,345\n\n[証券口座]\nSBI証券: 1,234,567円".format(
            balance
        )
    ]


def test_writes_last_fetch_each_run(run):
    sent, _, seed, read_store = run
    seed()

    before = datetime.datetime.now()
    pmf.main()

    s = read_store()
    try:
        fetch = s.get_last_fetch()
    finally:
        s.close()
    assert fetch.current_expense == -12345
    assert before <= fetch.fetched_at <= datetime.datetime.now()


def test_missing_table_is_relayed_and_nothing_is_notified(run):
    sent, relayed, _, read_store = run

    pmf.main()

    assert sent == []
    assert any("表が1つも無い" in m for m in relayed)
    s = read_store()
    try:
        assert s.get_last_fetch() is None
    finally:
        s.close()


def test_lucky_money_matches_between_flex_and_notification(run):
    sent, _, seed, read_store = run
    seed()
    pmf.main()

    s = read_store()
    try:
        month = s.current_month()
        total = st.table_total(s.get_rows(month))
        assert st.current_balance(s) == total
        assert st.lucky_money(total, -12345) == DEFAULT_TOTAL - 12345
    finally:
        s.close()


def test_warns_when_account_was_not_refreshed(run, monkeypatch):
    sent, relayed, seed, _ = run
    seed()
    monkeypatch.setattr(pmf, "click_reloads_selenium", lambda: ["三井住友銀行"])

    pmf.main()

    assert len(sent) == 1
    assert len(relayed) == 1
    assert "三井住友銀行" in relayed[0]
