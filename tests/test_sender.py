import base64
import hashlib
import hmac
import http.client
import json
import threading
from datetime import datetime

import pytest

from parsemoneyforward.bot import handle_event, is_target_sender
from parsemoneyforward.webhook import WEBHOOK_PATH, WebhookServer

OWNER = "Uowner"


def event(source):
    e = {"type": "message"}
    if source is not None:
        e["source"] = source
    return e


def test_閣下本人は対象():
    assert is_target_sender(event({"type": "user", "userId": OWNER}), OWNER) is True


def test_閣下以外のuserIdは対象外():
    assert is_target_sender(event({"type": "user", "userId": "Uother"}), OWNER) is False


def test_グループとルームは対象外():
    assert is_target_sender(event({"type": "group", "groupId": "G", "userId": OWNER}), OWNER) is False
    assert is_target_sender(event({"type": "room", "roomId": "R", "userId": OWNER}), OWNER) is False


def test_sourceが無いイベントは対象外():
    assert is_target_sender(event(None), OWNER) is False


def test_USER_IDが空なら誰も対象外():
    assert is_target_sender(event({"type": "user", "userId": ""}), "") is False


def test_閣下以外とグループのイベントはhandle_eventが空を返す(seeded):
    now = datetime(2026, 12, 5, 12, 0)
    postback = {"type": "postback", "postback": {"data": "a=table"}}
    for source in (
        {"type": "user", "userId": "Uother"},
        {"type": "group", "groupId": "G", "userId": OWNER},
    ):
        assert handle_event(dict(postback, source=source), seeded, now, OWNER) == []


def test_署名が合わないリクエストは何も処理しない(tmp_path):
    db_path = tmp_path / "sender.db"
    replies = []
    server = WebhookServer(
        ("127.0.0.1", 0), "secret", OWNER, str(db_path),
        send_reply=lambda token, messages: replies.append(messages),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        body = json.dumps({"events": [{
            "type": "postback", "postback": {"data": "a=refresh"},
            "webhookEventId": "e1", "replyToken": "tok",
            "source": {"type": "user", "userId": OWNER},
        }]}).encode()
        wrong = base64.b64encode(hmac.new(b"other", body, hashlib.sha256).digest()).decode()
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("POST", WEBHOOK_PATH, body=body, headers={"x-line-signature": wrong})
        assert conn.getresponse().status == 401
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    assert replies == []
    assert not db_path.exists()
