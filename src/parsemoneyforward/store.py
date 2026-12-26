"""家計の表の保存先。標準ライブラリの sqlite3 だけを使う。"""
import argparse
import os
import re
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Iterable, List, Mapping, NamedTuple, Optional, Sequence

DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "parsemoneyforward.db",
)
BUSY_TIMEOUT_SECONDS = 5
EVENT_RETENTION = timedelta(days=7)
MONTH_PATTERN = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")


class RowDef(NamedTuple):
    key: str
    name: str
    # 前の表も環境変数の値も無い(0)ときの符号。資産の行だけが正
    default_sign: int


# 表の9行。並びは position の順
ROW_DEFS = (
    RowDef("food", "お自炊", -1),
    RowDef("fixed", "固定費", -1),
    RowDef("rent", "家賃", -1),
    RowDef("next_card", "来月の支払い", -1),
    RowDef("this_card", "今月の支払い", -1),
    RowDef("savings", "貯金", -1),
    RowDef("rakuten", "楽天銀行", 1),
    RowDef("house_bank", "お家銀行", 1),
    RowDef("bank", "銀行預金", 1),
)
ROW_KEYS = tuple(d.key for d in ROW_DEFS)
ROW_BY_KEY = {d.key: d for d in ROW_DEFS}
ROW_BY_NAME = {d.name: d for d in ROW_DEFS}

SCHEMA = """
CREATE TABLE IF NOT EXISTS monthly_tables (
    month TEXT PRIMARY KEY,
    created_on TEXT NOT NULL,
    origin TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS table_rows (
    month TEXT NOT NULL REFERENCES monthly_tables(month),
    key TEXT NOT NULL,
    position INTEGER NOT NULL,
    name TEXT NOT NULL,
    amount INTEGER NOT NULL,
    sign INTEGER NOT NULL CHECK (sign IN (1, -1)),
    PRIMARY KEY (month, key)
);
CREATE TABLE IF NOT EXISTS expense_fetch (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    fetched_at TEXT NOT NULL,
    current_expense INTEGER NOT NULL CHECK (current_expense >= 0)
);
CREATE TABLE IF NOT EXISTS pending_input (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    month TEXT NOT NULL,
    row_key TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS processed_events (
    webhook_event_id TEXT PRIMARY KEY,
    received_at TEXT NOT NULL
);
"""


class Row(NamedTuple):
    key: str
    position: int
    name: str
    amount: int
    sign: int


class Pending(NamedTuple):
    month: str
    row_key: str
    expires_at: datetime


class LastFetch(NamedTuple):
    fetched_at: datetime
    current_expense: int


def _to_text(value: datetime) -> str:
    return value.isoformat()


def _from_text(value: str) -> datetime:
    return datetime.fromisoformat(value)


def validate_month(month: str) -> str:
    # 最新の月を文字列の大小で決めるため、形を固定する
    if not MONTH_PATTERN.fullmatch(month):
        raise ValueError("month は YYYY-MM の形で指定する: %r" % (month,))
    return month


class Store:
    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or DEFAULT_DB_PATH
        # isolation_level=None にして、トランザクションは BEGIN で明示する
        self._conn = sqlite3.connect(
            self.path, timeout=BUSY_TIMEOUT_SECONDS, isolation_level=None
        )
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    def _transaction(self) -> "_Transaction":
        return _Transaction(self._conn)

    # 表

    def has_table(self, month: str) -> bool:
        cur = self._conn.execute(
            "SELECT 1 FROM monthly_tables WHERE month = ?", (month,)
        )
        return cur.fetchone() is not None

    def current_month(self) -> Optional[str]:
        cur = self._conn.execute("SELECT MAX(month) FROM monthly_tables")
        return cur.fetchone()[0]

    def months_before(self, before: str, limit: int) -> List[str]:
        """before より前の月を新しい順に limit 個返す。"""
        cur = self._conn.execute(
            "SELECT month FROM monthly_tables WHERE month < ? "
            "ORDER BY month DESC LIMIT ?",
            (before, limit),
        )
        return [r[0] for r in cur.fetchall()]

    def save_table(
        self,
        month: str,
        rows: Sequence[Row],
        created_on: str,
        origin: str,
        replace: bool = False,
    ) -> bool:
        """表と9行を1つのトランザクションで入れる。入れたら True。

        同じ月の表が既にあれば、replace でない限り何もしない。
        """
        validate_month(month)
        if sorted(r.key for r in rows) != sorted(ROW_KEYS):
            raise ValueError("表は9行の key がそろっている必要がある")
        with self._transaction():
            if self.has_table(month):
                if not replace:
                    return False
                self._conn.execute("DELETE FROM table_rows WHERE month = ?", (month,))
                self._conn.execute(
                    "DELETE FROM monthly_tables WHERE month = ?", (month,)
                )
            self._conn.execute(
                "INSERT INTO monthly_tables (month, created_on, origin) "
                "VALUES (?, ?, ?)",
                (month, created_on, origin),
            )
            self._conn.executemany(
                "INSERT INTO table_rows (month, key, position, name, amount, sign) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [(month, r.key, r.position, r.name, r.amount, r.sign) for r in rows],
            )
        return True

    def get_rows(self, month: str) -> List[Row]:
        cur = self._conn.execute(
            "SELECT key, position, name, amount, sign FROM table_rows "
            "WHERE month = ? ORDER BY position",
            (month,),
        )
        return [Row(*r) for r in cur.fetchall()]

    def get_total(self, month: str) -> int:
        return table_total(self.get_rows(month))

    def set_amount(
        self, month: str, key: str, amount: int, zero_sign: Optional[int] = None
    ) -> None:
        """0円では明示された符号がなければ元の符号を維持する。"""
        sign = _sign_of(amount, 1) if amount else zero_sign
        with self._transaction():
            cur = self._conn.execute(
                "UPDATE table_rows SET amount = ?, sign = COALESCE(?, sign) "
                "WHERE month = ? AND key = ?",
                (amount, sign, month, key),
            )
            if cur.rowcount != 1:
                raise KeyError("%s の %s の行が無い" % (month, key))

    # 最後に取った値

    def get_last_fetch(self) -> Optional[LastFetch]:
        cur = self._conn.execute(
            "SELECT fetched_at, current_expense FROM expense_fetch WHERE id = 1"
        )
        row = cur.fetchone()
        if row is None:
            return None
        return LastFetch(_from_text(row[0]), row[1])

    def set_last_fetch(self, fetched_at: datetime, current_expense: int) -> None:
        with self._transaction():
            self._conn.execute(
                "INSERT OR REPLACE INTO expense_fetch (id, fetched_at, current_expense) "
                "VALUES (1, ?, ?)",
                (_to_text(fetched_at), current_expense),
            )

    # 入力待ち

    def set_pending(self, month: str, row_key: str, expires_at: datetime) -> None:
        with self._transaction():
            self._conn.execute(
                "INSERT OR REPLACE INTO pending_input (id, month, row_key, expires_at) "
                "VALUES (1, ?, ?, ?)",
                (month, row_key, _to_text(expires_at)),
            )

    def get_pending(self, now: datetime) -> Optional[Pending]:
        """期限内の入力待ちを返す。期限を過ぎていれば消して None を返す。"""
        cur = self._conn.execute(
            "SELECT month, row_key, expires_at FROM pending_input WHERE id = 1"
        )
        row = cur.fetchone()
        if row is None:
            return None
        expires_at = _from_text(row[2])
        if expires_at <= now:
            self.clear_pending()
            return None
        return Pending(row[0], row[1], expires_at)

    def clear_pending(self) -> None:
        with self._transaction():
            self._conn.execute("DELETE FROM pending_input WHERE id = 1")

    # 処理済みのイベント

    def mark_event_processed(self, event_id: str, now: datetime) -> bool:
        """初めてのイベントなら True。処理済みなら False。

        書き込みのついでに、7日より古い行を消す。
        """
        with self._transaction():
            self._conn.execute(
                "DELETE FROM processed_events WHERE received_at < ?",
                (_to_text(now - EVENT_RETENTION),),
            )
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO processed_events (webhook_event_id, received_at) "
                "VALUES (?, ?)",
                (event_id, _to_text(now)),
            )
            return cur.rowcount == 1


class _Transaction:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def __enter__(self) -> None:
        self._conn.execute("BEGIN IMMEDIATE")

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if exc_type is None:
            self._conn.execute("COMMIT")
        else:
            self._conn.execute("ROLLBACK")


class NoTableError(Exception):
    """保存先に表が1つも無い。0 を返すと誤ったラッキーマネーを通知するため例外にする。"""


def table_total(rows: Sequence[Row]) -> int:
    """月初の残高。表の amount の合計。"""
    return sum(r.amount for r in rows)


def lucky_money(total: int, current_expense: int) -> int:
    """月初の残高から当月支出を引く。"""
    return total - current_expense


def _sign_of(value: int, default: int) -> int:
    if value > 0:
        return 1
    if value < 0:
        return -1
    return default


# 前の表が無いときに値を取る環境変数。貯金だけは無くても 0 にする
ENV_KEYS = {
    "food": "FOOD_EXPENSE",
    "fixed": "FIXED_COST",
    "rent": "HOUSE_RENT",
    "rakuten": "RAKUTEN_BANK",
    "house_bank": "HOUSE_BANK",
}


def build_payday_rows(
    previous: Optional[Sequence[Row]],
    card_amount: int,
    bank_amount: int,
    env: Mapping[str, str],
) -> List[Row]:
    """給料日に作る表の9行を組む。

    previous は前の月の行。あれば来月の支払いを除く sign と固定の6行の値を引き継ぐ。
    無ければ環境変数の値を使い、sign は値の符号にする。0 なら行の既定の符号。
    """
    prev = {r.key: r for r in previous} if previous else None
    amounts = {"next_card": -200_000, "this_card": card_amount, "bank": bank_amount}
    for d in ROW_DEFS:
        if d.key in amounts:
            continue
        if prev is not None:
            amounts[d.key] = prev[d.key].amount
        elif d.key == "savings":
            amounts[d.key] = int(env.get("SAVINGS", 0))
        else:
            amounts[d.key] = int(env[ENV_KEYS[d.key]])
    rows = []
    for position, d in enumerate(ROW_DEFS):
        if prev is None or d.key == "next_card":
            sign = _sign_of(amounts[d.key], d.default_sign)
        else:
            sign = prev[d.key].sign
            if d.key in ("this_card", "bank"):
                amounts[d.key] = abs(amounts[d.key]) * sign
        rows.append(Row(d.key, position, d.name, amounts[d.key], sign))
    return rows


def create_payday_table(
    store: Store, month: str, rows: Sequence[Row], created_on: str
) -> bool:
    """給料日の表を作る。同じ月の表が既にあれば何もせず False を返す。"""
    return store.save_table(month, rows, created_on, "payday")


def current_balance(store: Store) -> int:
    """今月の表の合計。表が1つも無ければ NoTableError。"""
    month = store.current_month()
    if month is None:
        raise NoTableError("保存先に表が1つも無い")
    return table_total(store.get_rows(month))


def format_current(store: Store) -> str:
    month = store.current_month()
    if month is None:
        return "表がまだ無い"
    lines = ["%s の表" % month]
    for r in store.get_rows(month):
        lines.append("%s\t%s\t%s円\tsign=%+d" % (r.key, r.name, format(r.amount, ","), r.sign))
    lines.append("合計\t%s円" % format(store.get_total(month), ","))
    return "\n".join(lines)


def main(argv: Optional[Iterable[str]] = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--print-current", action="store_true")
    parser.add_argument("--db", default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.print_current:
        store = Store(args.db)
        try:
            print(format_current(store))
        finally:
            store.close()


if __name__ == "__main__":
    main()
