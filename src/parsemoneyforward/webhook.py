import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Optional

from dotenv import load_dotenv

from parsemoneyforward.bot import handle_event, verify_signature

WEBHOOK_PATH = "/line/webhook"
HOST = "127.0.0.1"
DEFAULT_PORT = 8787
MAX_BODY_BYTES = 64 * 1024
TIMEOUT_SECONDS = 10

logger = logging.getLogger("parsemoneyforward.webhook")


class WebhookServer(HTTPServer):
    def __init__(self, address: Any, channel_secret: str, user_id: str) -> None:
        super().__init__(address, WebhookHandler)
        self.channel_secret = channel_secret
        self.user_id = user_id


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
        try:
            events = json.loads(body).get("events", [])
            for event in events:
                handle_event(event, user_id=self.server.user_id)
        except Exception:
            logger.exception("イベントの処理に失敗した")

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
    port = int(os.getenv("WEBHOOK_PORT", str(DEFAULT_PORT)))
    server = WebhookServer((HOST, port), channel_secret, user_id)
    logger.info("待ち受け開始 %s:%d", HOST, port)
    server.serve_forever()


if __name__ == "__main__":
    main()
