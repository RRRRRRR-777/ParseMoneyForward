import base64
import hashlib
import hmac
import re
import unicodedata
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs

from parsemoneyforward import flex
from parsemoneyforward.store import ROW_BY_KEY, Store

PENDING_LIFETIME = timedelta(minutes=10)
AMOUNT_PATTERN = re.compile(r"([+−-]?)([0-9]{1,9})")


def verify_signature(
    channel_secret: str, body: bytes, signature_header: Optional[str]
) -> bool:
    if not signature_header:
        return False
    digest = hmac.new(channel_secret.encode("utf-8"), body, hashlib.sha256).digest()
    expected = base64.b64encode(digest).decode("ascii")
    return hmac.compare_digest(expected.encode("ascii"), signature_header.encode("utf-8"))


def is_target_sender(event: Dict[str, Any], user_id: str) -> bool:
    source = event.get("source")
    if not isinstance(source, dict):
        return False
    if source.get("type") != "user":
        return False
    sender = source.get("userId")
    return bool(user_id) and isinstance(sender, str) and hmac.compare_digest(
        sender.encode("utf-8"), user_id.encode("utf-8")
    )


def normalize_amount_text(text: str) -> str:
    """全角を半角にそろえ、前後の空白とカンマを除く。"""
    return unicodedata.normalize("NFKC", text).strip().replace(",", "")


def parse_amount(text: str) -> Optional[Tuple[int, Optional[int]]]:
    """金額と指定された符号を返す。符号なしなら従来の符号を使う。"""
    match = AMOUNT_PATTERN.fullmatch(normalize_amount_text(text))
    if not match:
        return None
    prefix, digits = match.groups()
    return int(digits), {"+": 1, "-": -1, "−": -1}.get(prefix)


def _table_reply(store: Store, month: Optional[str]) -> List[Dict[str, Any]]:
    current = store.current_month()
    if current is None:
        return [flex.text_message("表がまだ無い")]
    target = month or current
    if not store.has_table(target):
        return [flex.text_message("その月の表は無い")]
    return [
        flex.build_table_message(
            target,
            store.get_rows(target),
            store.get_last_fetch(),
            is_current=target == current,
        )
    ]


def _months_reply(store: Store, before: Optional[str]) -> List[Dict[str, Any]]:
    current = store.current_month()
    if current is None:
        return [flex.text_message("表がまだ無い")]
    upper = before or current
    # 次のページの有無を知るため、1つ多く読む
    found = store.months_before(upper, flex.MONTHS_PER_PAGE + 1)
    if not found:
        return [flex.text_message("過去の月はまだ無い")]
    has_older = len(found) > flex.MONTHS_PER_PAGE
    return [flex.build_months_message(found, has_older)]


def _ask_amount(name: str, amount: int) -> List[Dict[str, Any]]:
    text = "%s 今は %s 金額を送る（+50000、-50000、数字のみなら符号を維持）" % (name, flex.format_yen(amount))
    return [flex.text_message(text, flex.quick_reply_cancel())]


def _handle_edit(
    store: Store, now: datetime, month: Optional[str], row_key: Optional[str]
) -> List[Dict[str, Any]]:
    current = store.current_month()
    if current is None:
        return [flex.text_message("表がまだ無い")]
    # 給料日をまたいだ古い表のボタンは、直さずに今月の表を返す
    if month != current or row_key not in ROW_BY_KEY:
        return _table_reply(store, None)
    row = next(r for r in store.get_rows(current) if r.key == row_key)
    store.set_pending(current, row.key, now + PENDING_LIFETIME)
    return _ask_amount(row.name, row.amount)


def _handle_postback(
    data: str, store: Store, now: datetime
) -> List[Dict[str, Any]]:
    params = {k: v[0] for k, v in parse_qs(data).items()}
    action = params.get("a")
    # どのボタンを押しても、金額の入力待ちは取り消す
    store.clear_pending()
    if action == "table":
        return _table_reply(store, params.get("m"))
    if action == "months":
        return _months_reply(store, params.get("before"))
    if action == "edit":
        return _handle_edit(store, now, params.get("m"), params.get("r"))
    if action == "cancel":
        return [flex.text_message("取り消した")]
    if action == "refresh":
        return [flex.text_message("更新はまだ使えない")]
    return []


def _handle_text(text: str, store: Store, now: datetime) -> List[Dict[str, Any]]:
    pending = store.get_pending(now)
    if pending is None:
        return [flex.text_message("表のボタンから行を選ぶ")]
    row = next(
        (r for r in store.get_rows(pending.month) if r.key == pending.row_key), None
    )
    if row is None:
        store.clear_pending()
        return [flex.text_message("表のボタンから行を選ぶ")]
    value = parse_amount(text)
    if value is None:
        # 入力待ちと期限はそのままにして、もう一度聞く
        hint = "数字で送る（例 +50000、-50000）"
        message = "%s 今は %s %s" % (row.name, flex.format_yen(row.amount), hint)
        return [flex.text_message(message, flex.quick_reply_cancel())]
    amount, prefix_sign = value
    sign = prefix_sign if prefix_sign is not None else row.sign
    store.set_amount(pending.month, row.key, amount * sign, zero_sign=prefix_sign)
    store.clear_pending()
    return _table_reply(store, pending.month)


def handle_event(
    event: Dict[str, Any],
    store: Store,
    now: datetime,
    user_id: str = "",
) -> List[Dict[str, Any]]:
    """返信のメッセージの一覧を返す。HTTP は呼ばない。"""
    if not is_target_sender(event, user_id):
        return []
    event_type = event.get("type")
    if event_type == "postback":
        data = (event.get("postback") or {}).get("data")
        if isinstance(data, str):
            return _handle_postback(data, store, now)
    elif event_type == "message":
        message = event.get("message") or {}
        text = message.get("text")
        if message.get("type") == "text" and isinstance(text, str):
            return _handle_text(text, store, now)
    return []
