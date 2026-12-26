"""マネーフォワードの口座を更新し、更新が終わったことまで確かめる。"""
import re
import time
from datetime import datetime
from typing import Any, Callable, List, NamedTuple, Optional

from bs4 import BeautifulSoup

TOP_URL = "https://moneyforward.com/"
FETCHED_AT_PATTERN = re.compile(r"取得日時\s*\(\s*(\d{2}/\d{2} \d{2}:\d{2})\s*\)")
FETCHED_AT_FORMAT = "%m/%d %H:%M"
REFRESH_PATH = "/aggregation_queue/"
SHOW_PATH = "/accounts/show/"

LOAD_TIMEOUT = 30
ACCEPT_TIMEOUT = 10
COMPLETE_TIMEOUT = 120
POLL_INTERVAL = 1
MAX_CLICKS = 2

# 検索とクリックを1回の実行で済ませる。ページは更新が終わると自動で再読み込み
# されるため、要素を先に取得しておくと、押すときには古くなっていることがある
CLICK_SCRIPT = """
if (document.readyState !== 'complete') { return false; }
const link = Array.from(
  document.querySelectorAll('#registered-accounts li.account a')
).find(a => a.getAttribute('href') === arguments[0]);
if (!link) { return false; }
link.click();
return true;
"""


class Account(NamedTuple):
    account_id: str
    name: str
    # 画面の表記のまま持つ。年が無いため日時にはしない
    fetched_at: Optional[str]
    # 更新中はボタンが消えるため None になる
    refresh_href: Optional[str]


def parse_accounts(html: str) -> List[Account]:
    """トップページの口座の一覧を読む。有料会員向けの「一括更新」は含めない。"""
    section = BeautifulSoup(html, "html.parser").find("section", id="registered-accounts")
    if section is None:
        return []
    accounts = []
    for li in section.find_all("li", class_="account"):
        show = li.find("a", href=lambda h: h and h.startswith(SHOW_PATH))
        if show is None:
            continue
        fetched = FETCHED_AT_PATTERN.search(li.get_text(" "))
        button = li.find("a", href=lambda h: h and h.startswith(REFRESH_PATH))
        accounts.append(
            Account(
                show["href"][len(SHOW_PATH):],
                show.get_text(strip=True),
                fetched.group(1) if fetched else None,
                button["href"] if button else None,
            )
        )
    return accounts


class AccountRefresher:
    def __init__(
        self,
        driver: Any,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._driver = driver
        self._sleep = sleep
        self._monotonic = monotonic
        self._now = now

    def refresh_all(self) -> List[str]:
        """口座を1件ずつ更新し、更新を確かめられなかった口座の名前を返す。

        最後にトップページを開き直すので、続けて最新の残高を読める。
        """
        accounts = self._load_accounts()
        if not accounts:
            raise RuntimeError("更新する口座が画面に見つからない")
        failed = []
        for account in accounts:
            if self._refresh(account):
                print(f"  - {account.name} を更新しました")
            else:
                print(f"  - {account.name} の更新を確認できませんでした")
                failed.append(account.name)
        self._load_accounts()
        return failed

    def _load_accounts(self) -> List[Account]:
        self._driver.get(TOP_URL)
        self._wait_until(lambda: bool(self._accounts()), LOAD_TIMEOUT)
        return self._accounts()

    def _accounts(self) -> List[Account]:
        return parse_accounts(self._driver.page_source)

    def _find(self, account_id: str) -> Optional[Account]:
        return next((a for a in self._accounts() if a.account_id == account_id), None)

    def _refresh(self, account: Account) -> bool:
        started = self._now().strftime(FETCHED_AT_FORMAT)

        def is_updated(current: Optional[Account]) -> bool:
            if current is None or current.fetched_at is None:
                return False
            # 表示は分までなので、同じ分のうちの再更新は開始の時刻と比べる
            return current.fetched_at != account.fetched_at or current.fetched_at == started

        def is_accepted() -> bool:
            current = self._find(account.account_id)
            return current is not None and (
                current.refresh_href is None or is_updated(current)
            )

        def is_completed() -> bool:
            current = self._find(account.account_id)
            return (
                current is not None
                and current.refresh_href is not None
                and is_updated(current)
            )

        if not self._request(account, is_accepted):
            return False
        return self._wait_until(is_completed, COMPLETE_TIMEOUT)

    def _request(self, account: Account, is_accepted: Callable[[], bool]) -> bool:
        """更新を頼み、画面が「更新中」に変わるまで確かめる。"""
        if account.refresh_href is None:
            # 開いた時点で既に更新中
            return True
        for _ in range(MAX_CLICKS):
            self._wait_until(
                lambda: bool(
                    self._driver.execute_script(CLICK_SCRIPT, account.refresh_href)
                ),
                ACCEPT_TIMEOUT,
            )
            if self._wait_until(is_accepted, ACCEPT_TIMEOUT):
                return True
            self._load_accounts()
        return False

    def _wait_until(self, condition: Callable[[], bool], timeout: float) -> bool:
        deadline = self._monotonic() + timeout
        while True:
            if condition():
                return True
            if self._monotonic() >= deadline:
                return False
            self._sleep(POLL_INTERVAL)
