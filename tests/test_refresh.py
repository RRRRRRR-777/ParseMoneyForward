from datetime import datetime, timedelta

import pytest

from parsemoneyforward import main as pmf
from parsemoneyforward import refresh

START = datetime(2026, 12, 25, 12, 0, 0)
OLD = "12/25 00:22"


class FakeSite:
    """更新が終わるまで時間がかかるマネーフォワードの画面。"""

    def __init__(self, names, duration=20, ignored_clicks=0, never=(), fetched=OLD):
        self.time = 0.0
        self.duration = duration
        self.ignored_clicks = ignored_clicks
        self.never = never
        self.fetched = {n: fetched for n in names}
        self.done_at = {}
        self.clicks = []
        self.loads = 0

    def sleep(self, seconds):
        self.time += seconds

    def now(self):
        return START + timedelta(seconds=self.time)

    def get(self, url):
        self.loads += 1

    def execute_script(self, script, href):
        name = href.rsplit("/", 1)[1]
        self.clicks.append(name)
        if self.ignored_clicks:
            self.ignored_clicks -= 1
        else:
            self.done_at[name] = self.time + self.duration
        return True

    @property
    def page_source(self):
        items = []
        for name in self.fetched:
            done = self.done_at.get(name)
            if done is not None and done <= self.time and name not in self.never:
                self.fetched[name] = self.now().strftime("%m/%d %H:%M")
                del self.done_at[name]
            button = (
                "更新中" if name in self.done_at
                else f'<a href="/aggregation_queue/{name}">更新</a>'
            )
            items.append(
                f'<li class="account"><a href="/accounts/show/{name}">{name}</a>'
                f"<span>取得日時({self.fetched[name]})</span>{button}</li>"
            )
        return (
            '<section id="registered-accounts"><a href="/aggregation_queue">一括更新</a>'
            f'<ul>{"".join(items)}</ul></section>'
        )


def refresh_all(site):
    return refresh.AccountRefresher(
        site, sleep=site.sleep, monotonic=lambda: site.time, now=site.now
    ).refresh_all()


def test_waits_until_every_account_is_updated():
    site = FakeSite(["bank", "stock", "card"])
    assert refresh_all(site) == []
    assert site.clicks == ["bank", "stock", "card"]
    assert OLD not in site.fetched.values()
    # 最初と、残高を読む前の最後に開き直す
    assert site.loads == 2


def test_clicks_again_when_click_is_lost():
    site = FakeSite(["bank"], ignored_clicks=1)
    assert refresh_all(site) == []
    assert site.clicks == ["bank", "bank"]


def test_reports_account_when_clicks_are_always_lost():
    site = FakeSite(["bank"], ignored_clicks=99)
    assert refresh_all(site) == ["bank"]
    assert len(site.clicks) == refresh.MAX_CLICKS


def test_reports_only_account_that_does_not_finish():
    site = FakeSite(["bank", "card"], never=("bank",))
    assert refresh_all(site) == ["bank"]
    assert site.fetched["card"] != OLD


def test_refresh_within_the_same_minute_is_success():
    site = FakeSite(["bank"], duration=5, fetched=START.strftime("%m/%d %H:%M"))
    assert refresh_all(site) == []


def test_raises_when_no_account_is_shown():
    with pytest.raises(RuntimeError):
        refresh_all(FakeSite([]))


def test_error_during_refresh_is_reported_as_all_accounts(monkeypatch):
    site = FakeSite([])
    site.current_url = refresh.TOP_URL
    monkeypatch.setattr(pmf, "driver", site)
    monkeypatch.setattr(pmf.time, "sleep", lambda s: None)
    monkeypatch.setattr(refresh, "LOAD_TIMEOUT", 0)
    assert pmf.click_reloads_selenium() == ["全口座"]
