import json
import logging
import os
import sys
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Callable, Dict, List, Optional

import requests
from dotenv import load_dotenv
from logrelay.line_relay import LineRelay

from parsemoneyforward.bot import handle_event, verify_signature
from parsemoneyforward.store import Store

WEBHOOK_PATH = "/line/webhook"
HOST = "127.0.0.1"
DEFAULT_PORT = 8787
MAX_BODY_BYTES = 64 * 1024
TIMEOUT_SECONDS = 10
REPLY_URL = "https://api.line.me/v2/bot/message/reply"
REPLY_TIMEOUT_SECONDS = 10

ReplySender = Callable[[str, List[Dict[str, Any]]], None]
ErrorNotifier = Callable[[str], None]

logger = logging.getLogger("parsemoneyforward.webhook")


def make_reply_sender(access_token: str) -> ReplySender:
    """reply API で返信を送る関数を作る。push は使わない。"""

    def send(reply_token: str, messages: List[Dict[str, Any]]) -> None:
        response = requests.post(
            REPLY_URL,
            headers={"Authorization": "Bearer %s" % access_token},
            json={"replyToken": reply_token, "messages": messages},
            timeout=REPLY_TIMEOUT_SECONDS,
        )
        if not 200 <= response.status_code < 300:
            raise RuntimeError(
                "reply API が %d を返した: %s" % (response.status_code, response.text)
            )

    return send


def process_events(
    body: bytes,
    db_path: Optional[str],
    user_id: str,
    send_reply: ReplySender,
    notify_error: ErrorNotifier,
    now: Optional[datetime] = None,
) -> None:
    """署名の確認が済んだ本文のイベントを順に処理する。

    1つのイベントの失敗は知らせるだけにして、次のイベントへ進む。
    """
    try:
        events = json.loads(body).get("events", [])
        store = Store(db_path)
    except Exception:
        _report(notify_error, "イベントの処理を始められなかった")
        return
    try:
        for event in events:
            try:
                _process_one(event, store, user_id, send_reply, now or datetime.now())
            except Exception:
                _report(notify_error, "イベントの処理に失敗した")
    finally:
        store.close()


def _process_one(
    event: Dict[str, Any],
    store: Store,
    user_id: str,
    send_reply: ReplySender,
    now: datetime,
) -> None:
    event_id = event.get("webhookEventId")
    if not isinstance(event_id, str) or not store.mark_event_processed(event_id, now):
        return
    messages = handle_event(event, store, now, user_id)
    reply_token = event.get("replyToken")
    if messages and isinstance(reply_token, str):
        send_reply(reply_token, messages)


def _report(notify_error: ErrorNotifier, summary: str) -> None:
    logger.exception(summary)
    try:
        notify_error("%s\n%s" % (summary, traceback.format_exc()))
    except Exception:
        logger.exception("エラーの通知に失敗した")


class WebhookServer(HTTPServer):
    def __init__(
        self,
        address: Any,
        channel_secret: str,
        user_id: str,
        db_path: Optional[str] = None,
        send_reply: Optional[ReplySender] = None,
        notify_error: Optional[ErrorNotifier] = None,
    ) -> None:
        super().__init__(address, WebhookHandler)
        self.channel_secret = channel_secret
        self.user_id = user_id
        self.db_path = db_path
        self.send_reply = send_reply or (lambda token, messages: None)
        self.notify_error = notify_error or (lambda message: None)


class WebhookHandler(BaseHTTPRequestHandler):
    server: WebhookServer
    # 接続の待ち時間。読み取りが止まった接続を切る
    timeout = TIMEOUT_SECONDS

    def _respond(self, status: int) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def do_GET(self) -> None:
        self._respond(404)

    do_PUT = do_DELETE = do_PATCH = do_HEAD = do_GET

    def do_POST(self) -> None:
        if self.path != WEBHOOK_PATH:
            self._respond(404)
            return

        length = self._content_length()
        if length is None or length > MAX_BODY_BYTES:
            self._respond(413)
            return

        body = self.rfile.read(length)
        signature = self.headers.get("x-line-signature")
        if not verify_signature(self.server.channel_secret, body, signature):
            logger.warning("署名が一致しないリクエストを拒否した")
            self._respond(401)
            return

        self._respond(200)
        self._dispatch(body)

    def _content_length(self) -> Optional[int]:
        raw = self.headers.get("Content-Length")
        if raw is None or not raw.isdigit():
            return None
        return int(raw)

    def _dispatch(self, body: bytes) -> None:
        process_events(
            body,
            self.server.db_path,
            self.server.user_id,
            self.server.send_reply,
            self.server.notify_error,
        )

    def log_message(self, format: str, *args: Any) -> None:
        # 標準のアクセスログは出さない
        pass


def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    channel_secret = os.getenv("LINE_CHANNEL_SECRET")
    if not channel_secret:
        sys.exit("LINE_CHANNEL_SECRET が設定されていない")
    user_id = os.getenv("USER_ID", "")
    access_token = os.getenv("LINE_ACCESS_PARSE_MONEY_FORWORD_TOKEN")
    if not access_token:
        sys.exit("LINE_ACCESS_PARSE_MONEY_FORWORD_TOKEN が設定されていない")
    line_relay = LineRelay(os.getenv("LINE_ACCESS_LOG_RELAY_TOKEN"), user_id)
    port = int(os.getenv("WEBHOOK_PORT", str(DEFAULT_PORT)))
    server = WebhookServer(
        (HOST, port),
        channel_secret,
        user_id,
        send_reply=make_reply_sender(access_token),
        notify_error=line_relay.send_message,
    )
    logger.info("待ち受け開始 %s:%d", HOST, port)
    server.serve_forever()


if __name__ == "__main__":
    main()
