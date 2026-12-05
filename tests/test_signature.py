import base64
import hashlib
import hmac

from parsemoneyforward.bot import handle_event, verify_signature

SECRET = "test-secret"


def sign(body: bytes, secret: str = SECRET) -> str:
    return base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()


def test_正しい署名は通る():
    body = b'{"events":[]}'
    assert verify_signature(SECRET, body, sign(body)) is True


def test_1文字違いの署名は通らない():
    body = b'{"events":[]}'
    good = sign(body)
    bad = ("A" if good[0] != "A" else "B") + good[1:]
    assert verify_signature(SECRET, body, bad) is False


def test_本文が違えば通らない():
    assert verify_signature(SECRET, b"x", sign(b"y")) is False


def test_ヘッダー無しと空は通らない():
    assert verify_signature(SECRET, b"{}", None) is False
    assert verify_signature(SECRET, b"{}", "") is False


def test_空のイベントは何も返さない():
    assert handle_event({}, None, None, "U1") == []
