import base64
import hashlib
import hmac
from datetime import datetime
from typing import Any, Dict, List, Optional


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


def handle_event(
    event: Dict[str, Any],
    store: Optional[Any] = None,
    now: Optional[datetime] = None,
    user_id: str = "",
) -> List[Dict[str, Any]]:
    """返信の一覧を返す。第1段では対象の送信者でも何もしない。"""
    if not is_target_sender(event, user_id):
        return []
    return []
