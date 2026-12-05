"""LINE に送る表と月選びのメッセージを組む。HTTP は呼ばない。"""
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urlencode

from parsemoneyforward.store import LastFetch, Row, lucky_money, table_total

MONTHS_PER_PAGE = 12
NOT_FETCHED = "未取得"


def format_yen(amount: int) -> str:
    return "%s円" % format(amount, ",")


def month_title(month: str) -> str:
    return "%d月度の表" % int(month.split("-")[1])


def postback_data(**params: str) -> str:
    return urlencode(params)


def _text(text: str, **kwargs: Any) -> Dict[str, Any]:
    return dict({"type": "text", "text": text}, **kwargs)


def _row_box(month: str, row: Row, editable: bool) -> Dict[str, Any]:
    contents = [
        # 名前と「直す」は文字の幅に合わせ、金額に残りを渡す
        _text(row.name, flex=0, size="md", gravity="center"),
        _text(format_yen(row.amount), flex=1, size="md", align="end", gravity="center"),
    ]
    box = {
        "type": "box",
        "layout": "horizontal",
        "paddingAll": "md",
        "contents": contents,
    }  # type: Dict[str, Any]
    if editable:
        contents.append(
            _text("直す", flex=0, size="sm", gravity="center", color="#1a73e8", margin="md")
        )
        # 行の箱そのものに付け、行のどこを押しても入力に進める
        box["action"] = {
            "type": "postback",
            "label": "直す",
            "data": postback_data(a="edit", m=month, r=row.key),
        }
    return box


def _summary_row(label: str, value: str, emphasis: bool = False) -> Dict[str, Any]:
    # 月初の残高とラッキーマネーは表で最も見たい値なので、9行より大きく太く出す
    if emphasis:
        return {
            "type": "box",
            "layout": "horizontal",
            "margin": "md",
            "contents": [
                # 名前は文字の幅に合わせて切らず、金額は入りきらなければ縮める
                _text(label, flex=0, size="lg", weight="bold", gravity="center"),
                _text(
                    value, flex=1, size="lg", weight="bold", align="end",
                    gravity="center", adjustMode="shrink-to-fit", margin="md",
                ),
            ],
        }
    return {
        "type": "box",
        "layout": "horizontal",
        "contents": [
            _text(label, flex=4, size="sm", color="#666666"),
            _text(value, flex=5, size="sm", align="end"),
        ],
    }


def _summary_boxes(
    rows: Sequence[Row], last_fetch: Optional[LastFetch], is_current: bool
) -> List[Dict[str, Any]]:
    total = table_total(rows)
    opening = [
        {"type": "separator", "margin": "md"},
        _summary_row("月初の残高", format_yen(total), emphasis=True),
    ]
    if not is_current:
        return opening
    if last_fetch is None:
        lucky = expense = fetched = NOT_FETCHED
    else:
        lucky = format_yen(lucky_money(total, last_fetch.current_expense))
        expense = format_yen(last_fetch.current_expense)
        fetched = last_fetch.fetched_at.strftime("%m/%d %H:%M")
    return opening + [
        _summary_row("ラッキーマネー", lucky, emphasis=True),
        _summary_row("現在の支出", expense),
        _summary_row("取得時刻", fetched),
    ]


def build_table_message(
    month: str,
    rows: Sequence[Row],
    last_fetch: Optional[LastFetch],
    is_current: bool,
) -> Dict[str, Any]:
    """表の Flex Message。過去の月は「直す」と、区切りの下の月初の残高以外を外す。"""
    body = [_row_box(month, r, editable=is_current) for r in rows]
    body.extend(_summary_boxes(rows, last_fetch, is_current))
    title = month_title(month)
    return {
        "type": "flex",
        "altText": title,
        "contents": {
            "type": "bubble",
            "header": {
                "type": "box",
                "layout": "vertical",
                "contents": [_text(title, weight="bold", size="lg")],
            },
            "body": {"type": "box", "layout": "vertical", "contents": body},
        },
    }


def quick_reply_cancel() -> Dict[str, Any]:
    return {
        "items": [
            {
                "type": "action",
                "action": {
                    "type": "postback",
                    "label": "取り消す",
                    "data": postback_data(a="cancel"),
                },
            }
        ]
    }


def build_months_message(months: Sequence[str], has_older: bool) -> Dict[str, Any]:
    """月を選ぶクイックリプライ。months は新しい順。最大12か月と「前へ」で13個以内。"""
    items = [
        {
            "type": "action",
            "action": {
                "type": "postback",
                "label": "%d年%d月" % (int(m[:4]), int(m[5:])),
                "data": postback_data(a="table", m=m),
            },
        }
        for m in months[:MONTHS_PER_PAGE]
    ]
    if has_older and months:
        items.append(
            {
                "type": "action",
                "action": {
                    "type": "postback",
                    "label": "前へ",
                    "data": postback_data(a="months", before=months[:MONTHS_PER_PAGE][-1]),
                },
            }
        )
    message = _text("見たい月を選ぶ")
    message["quickReply"] = {"items": items}
    return message


def text_message(text: str, quick_reply: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    message = _text(text)
    if quick_reply is not None:
        message["quickReply"] = quick_reply
    return message
