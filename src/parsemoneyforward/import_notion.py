"""Notion の表を保存先に写す。第5段で消す。Notion は読むだけで、書かない。"""
import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

import requests
from dotenv import load_dotenv

from parsemoneyforward.store import (
    ROW_BY_NAME,
    ROW_DEFS,
    Row,
    Store,
    validate_month,
)

NOTION_VERSION = "2022-06-28"
NOTION_TIMEOUT_SECONDS = 30
PAGE_ID_FILE = "month-page-id.json"
TITLE_PATTERN = re.compile(r"^(\d+)月度")
JST = timezone(timedelta(hours=9))

NotionRow = Dict[str, Any]


class ImportNotionError(Exception):
    """写せない理由。メッセージをそのまま表示して止める。"""


def _sign_of(value: int) -> int:
    return 1 if value > 0 else -1


def build_rows(
    notion_rows: List[NotionRow], env: Mapping[str, str], past: bool = False
) -> List[Row]:
    """Notion の行を、名前で9行の key に結び付け、符号を決める。

    past のときは過去の表を見るだけのため、貯金の行が無ければ0で補い、
    来月の支払いの符号が今月の支払いと逆でも止めない。
    """
    amounts = {}  # type: Dict[str, int]
    for item in notion_rows:
        name = item.get("name")
        if not name:
            raise ImportNotionError("名前の無い行がある")
        definition = ROW_BY_NAME.get(name)
        if definition is None:
            raise ImportNotionError("9行に当たらない名前がある: %s" % name)
        if definition.key in amounts:
            raise ImportNotionError("同じ名前の行が複数ある: %s" % name)
        price = item.get("price")
        if not isinstance(price, int) or isinstance(price, bool):
            raise ImportNotionError("金額が整数でない行がある: %s = %r" % (name, price))
        amounts[definition.key] = price

    if "savings" not in amounts:
        # 貯金の行が無い表もある
        amounts["savings"] = 0 if past else int(env.get("SAVINGS") or 0)
    missing = [d.name for d in ROW_DEFS if d.key not in amounts]
    if missing:
        raise ImportNotionError("行が足りない: %s" % "、".join(missing))

    signs = {}  # type: Dict[str, int]
    for d in ROW_DEFS:
        value = amounts[d.key]
        signs[d.key] = _sign_of(value) if value != 0 else d.default_sign
    # 来月の支払いは値から符号を読めないため、今月の支払いに合わせる
    next_value = amounts["next_card"]
    if past:
        # 過去の表は Notion の値の符号をそのまま残す
        signs["next_card"] = _sign_of(next_value) if next_value != 0 else signs["this_card"]
    elif next_value != 0 and _sign_of(next_value) != signs["this_card"]:
        raise ImportNotionError(
            "来月の支払い(%s円)と今月の支払い(%s円)の符号が逆"
            % (format(next_value, ","), format(amounts["this_card"], ","))
        )
    if not past:
        signs["next_card"] = signs["this_card"]

    return [
        Row(d.key, position, d.name, amounts[d.key], signs[d.key])
        for position, d in enumerate(ROW_DEFS)
    ]


def check_title_month(title: str, month: str) -> None:
    """Notion の題は「12月度のお金」で年が無いため、月の数字だけを比べる。"""
    match = TITLE_PATTERN.match(title)
    if match is None:
        raise ImportNotionError("Notion の表の題から月を読めない: %s" % title)
    if int(match.group(1)) != int(month.split("-")[1]):
        raise ImportNotionError(
            "--month %s と Notion の表の題 %s の月が違う" % (month, title)
        )


def describe(rows: List[Row], notion_total: int) -> str:
    lines = []
    for r in rows:
        lines.append("%s\t%s\t%s円\tsign=%+d" % (r.key, r.name, format(r.amount, ","), r.sign))
    lines.append("Notion の合計\t%s円" % format(notion_total, ","))
    lines.append("写した後の合計\t%s円" % format(sum(r.amount for r in rows), ","))
    return "\n".join(lines)


def import_month(
    store: Store,
    month: str,
    title: str,
    notion_rows: List[NotionRow],
    env: Mapping[str, str],
    replace: bool,
    today: date,
    out: Callable[[str], None] = print,
    past: bool = False,
) -> None:
    validate_month(month)
    if past:
        # 過去の月を写して、最も新しい月の表が入れ替わらないようにする
        newest = store.current_month()
        if newest is None:
            raise ImportNotionError("保存先に表が無いため、過去の月は写せない")
        if month >= newest:
            raise ImportNotionError(
                "--past の月は保存先の最も新しい月 %s より前にする: %s" % (newest, month)
            )
    rows = build_rows(notion_rows, env, past)
    notion_total = sum(
        item["price"] for item in notion_rows if isinstance(item.get("price"), int)
    )
    out(describe(rows, notion_total))
    if store.has_table(month) and not replace:
        raise ImportNotionError(
            "%s の表は既にある。置き換えるなら --replace を付ける" % month
        )
    check_title_month(title, month)
    store.save_table(month, rows, today.isoformat(), "notion_import", replace=replace)
    out("%s の表を保存した" % month)


def _headers(token: str) -> Dict[str, str]:
    return {
        "Authorization": "Bearer %s" % token,
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION,
    }


def fetch_notion_table(token: str, database_id: str) -> Tuple[str, List[NotionRow]]:
    """Notion のデータベースの題と行を読む。読むだけで書かない。"""
    base = "https://api.notion.com/v1/databases/%s" % database_id
    info = requests.get(base, headers=_headers(token), timeout=NOTION_TIMEOUT_SECONDS)
    info.raise_for_status()
    title = "".join(t.get("plain_text", "") for t in info.json().get("title", []))

    rows = []  # type: List[NotionRow]
    cursor = None  # type: Optional[str]
    while True:
        payload = {"start_cursor": cursor} if cursor else {}
        response = requests.post(
            base + "/query",
            headers=_headers(token),
            json=payload,
            timeout=NOTION_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()
        for result in data.get("results", []):
            titles = result["properties"]["名前"]["title"]
            name = titles[0].get("plain_text") if titles else None
            rows.append({"name": name, "price": result["properties"]["金額"].get("number")})
        if not data.get("has_more"):
            return title, rows
        cursor = data.get("next_cursor")


def payday_month(created_time: str) -> str:
    """データベースの作成日時から月の鍵を返す。

    給料日に作られ、月の鍵は日本時間の作成日に1か月を足した月になる。
    created_time は UTC のため、先に日本時間へ直す。
    """
    created = datetime.fromisoformat(created_time.replace("Z", "+00:00")).astimezone(JST)
    year, month = created.year, created.month + 1
    if month == 13:
        year, month = year + 1, 1
    return "%04d-%02d" % (year, month)


def select_past_database(children: List[Dict[str, str]], month: str) -> Dict[str, str]:
    """親ページの子のうち、月の鍵が month になるデータベースを1件だけ選ぶ。"""
    found = [c for c in children if payday_month(c["created_time"]) == month]
    if len(found) != 1:
        listing = "、".join(
            "%s(%s)" % (c.get("title", ""), c["created_time"]) for c in children
        )
        raise ImportNotionError(
            "%s に当たるデータベースが %d 件ある。見つけたデータベース: %s"
            % (month, len(found), listing or "なし")
        )
    return found[0]


def fetch_child_databases(token: str, parent_id: str) -> List[Dict[str, str]]:
    """親ページの子ブロックのうち、データベースの id と題と作成日時を読む。"""
    url = "https://api.notion.com/v1/blocks/%s/children" % parent_id
    children = []  # type: List[Dict[str, str]]
    cursor = None  # type: Optional[str]
    while True:
        params = {"page_size": 100}  # type: Dict[str, Any]
        if cursor:
            params["start_cursor"] = cursor
        response = requests.get(
            url, headers=_headers(token), params=params, timeout=NOTION_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        data = response.json()
        for block in data.get("results", []):
            if block.get("type") == "child_database":
                children.append({
                    "id": block["id"],
                    "title": block["child_database"].get("title", ""),
                    "created_time": block["created_time"],
                })
        if not data.get("has_more"):
            return children
        cursor = data.get("next_cursor")


def main(argv: Optional[Iterable[str]] = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", required=True, help="写す月。2026-12 の形")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--db", default=None)
    parser.add_argument("--past", action="store_true", help="過去の月を親ページの下から探して写す")
    parser.add_argument("--page-id-file", default=PAGE_ID_FILE)
    args = parser.parse_args(list(argv) if argv is not None else None)

    load_dotenv()
    try:
        validate_month(args.month)
        token = os.environ["NOTION_KEY"]
        if args.past:
            children = fetch_child_databases(token, os.environ["NOTION_PAGE_ID"])
            database_id = select_past_database(children, args.month)["id"]
        else:
            with open(args.page_id_file, "r") as f:
                database_id = json.load(f)["page_id"]
        title, notion_rows = fetch_notion_table(token, database_id)
        store = Store(args.db)
        try:
            import_month(
                store, args.month, title, notion_rows, os.environ,
                args.replace, date.today(), past=args.past,
            )
        finally:
            store.close()
    except (ImportNotionError, ValueError) as e:
        sys.exit("写せない: %s" % e)


if __name__ == "__main__":
    main()
