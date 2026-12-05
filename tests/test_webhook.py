import base64
import hashlib
import hmac
import http.client
import json
import threading
from datetime import datetime

import pytest

from parsemoneyforward import webhook
from parsemoneyforward.webhook import MAX_BODY_BYTES, WEBHOOK_PATH, WebhookServer

SECRET = "test-secret"


@pytest.fixture
def port(tmp_path):
    server = WebhookServer(
        ("127.0.0.1", 0), SECRET, "Uowner", str(tmp_path / "webhook.db")
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def sign(body: bytes) -> str:
    return base64.b64encode(hmac.new(SECRET.encode(), body, hashlib.sha256).digest()).decode()


def request(port, method, path, body=b"", headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(method, path, body=body if method == "POST" else None, headers=headers or {})
    status = conn.getresponse().status
    conn.close()
    return status


def post(port, body, signature=None, path=WEBHOOK_PATH):
    headers = {}
    if signature is not None:
        headers["x-line-signature"] = signature
    return request(port, "POST", path, body, headers)


def test_正しい署名は200(port):
    body = json.dumps(
        {"events": [{"type": "message", "source": {"type": "user", "userId": "Uowner"}}]}
    ).encode()
    assert post(port, body, sign(body)) == 200


def test_eventsが空でも200(port):
    body = b'{"destination":"U","events":[]}'
    assert post(port, body, sign(body)) == 200


def test_署名不一致は401(port):
    body = b'{"events":[]}'
    assert post(port, body, sign(b"other")) == 401


def test_署名ヘッダー無しは401(port):
    assert post(port, b'{"events":[]}') == 401


def test_別の経路は404(port):
    body = b'{"events":[]}'
    assert post(port, body, sign(body), path="/other") == 404


def test_GETは404(port):
    assert request(port, "GET", WEBHOOK_PATH) == 404


def test_64KB超は413(port):
    body = b"x" * (MAX_BODY_BYTES + 1)
    assert post(port, body, sign(body)) == 413


def test_Content_Length無しは413(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.putrequest("POST", WEBHOOK_PATH)
    conn.endheaders()
    assert conn.getresponse().status == 413
    conn.close()


def test_壊れたJSONでも署名が合えば200(port):
    body = b"not json"
    assert post(port, body, sign(body)) == 200


def owner_event(event_id, data="a=table"):
    return {
        "type": "postback",
        "postback": {"data": data},
        "webhookEventId": event_id,
        "replyToken": "token-" + event_id,
        "source": {"type": "user", "userId": "Uowner"},
    }


def process(events, db_path, replies, errors):
    body = json.dumps({"events": events}).encode()
    webhook.process_events(
        body, str(db_path), "Uowner",
        lambda token, messages: replies.append((token, messages)),
        errors.append,
        datetime(2026, 12, 5, 12, 0),
    )


def test_返信はreplyTokenと一緒に送られる(tmp_path):
    replies, errors = [], []
    process([owner_event("e1", "a=refresh")], tmp_path / "w.db", replies, errors)
    assert [r[0] for r in replies] == ["token-e1"]
    assert "まだ使えない" in replies[0][1][0]["text"]
    assert errors == []


def test_同じwebhookEventIdは1回しか処理しない(tmp_path):
    replies, errors = [], []
    event = owner_event("dup", "a=refresh")
    process([event, event], tmp_path / "w.db", replies, errors)
    process([event], tmp_path / "w.db", replies, errors)
    assert len(replies) == 1


def test_閣下以外のイベントには返信しない(tmp_path):
    replies, errors = [], []
    event = owner_event("e1")
    event["source"]["userId"] = "Uother"
    process([event], tmp_path / "w.db", replies, errors)
    assert replies == []


def test_返信の送信に失敗しても通知して次のイベントへ進む(tmp_path):
    sent, errors = [], []

    def flaky(token, messages):
        if token == "token-e1":
            raise RuntimeError("reply API が 500 を返した")
        sent.append(token)

    body = json.dumps({"events": [
        owner_event("e1", "a=refresh"), owner_event("e2", "a=refresh")]}).encode()
    webhook.process_events(body, str(tmp_path / "w.db"), "Uowner", flaky, errors.append)
    assert sent == ["token-e2"]
    assert len(errors) == 1 and "500" in errors[0]


def test_webhookEventIdやreplyTokenが無くても落ちない(tmp_path):
    replies, errors = [], []
    no_id = owner_event("x")
    del no_id["webhookEventId"]
    no_token = owner_event("y", "a=refresh")
    del no_token["replyToken"]
    process([no_id, no_token, owner_event("z", "a=refresh")], tmp_path / "w.db", replies, errors)
    assert [r[0] for r in replies] == ["token-z"]
    assert errors == []


def test_壊れた本文は通知して終わる(tmp_path):
    errors = []
    webhook.process_events(
        b"not json", str(tmp_path / "w.db"), "Uowner", lambda t, m: None, errors.append)
    assert len(errors) == 1


def test_reply_APIには待ち時間の上限を付けて送る(monkeypatch):
    captured = {}

    class Response:
        status_code = 200
        text = ""

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return Response()

    monkeypatch.setattr(webhook.requests, "post", fake_post)
    webhook.make_reply_sender("TOKEN")("tok", [{"type": "text", "text": "a"}])
    assert captured["url"].endswith("/v2/bot/message/reply")
    assert captured["timeout"] == webhook.REPLY_TIMEOUT_SECONDS
    assert captured["headers"]["Authorization"] == "Bearer TOKEN"
    assert captured["json"]["replyToken"] == "tok"


def test_reply_APIが失敗したら例外にする(monkeypatch):
    class Response:
        status_code = 400
        text = "bad"

    monkeypatch.setattr(webhook.requests, "post", lambda url, **kw: Response())
    with pytest.raises(RuntimeError, match="400"):
        webhook.make_reply_sender("T")("tok", [])
