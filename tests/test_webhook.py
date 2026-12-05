import base64
import hashlib
import hmac
import http.client
import json
import threading

import pytest

from parsemoneyforward.webhook import MAX_BODY_BYTES, WEBHOOK_PATH, WebhookServer

SECRET = "test-secret"


@pytest.fixture
def port():
    server = WebhookServer(("127.0.0.1", 0), SECRET, "Uowner")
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
