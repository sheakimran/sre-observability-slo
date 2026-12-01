"""Tiny webhook sink for Alertmanager demos.

Stores the last 100 notifications in memory and prints them as JSON. This is
not a production alert router; replace it with PagerDuty, Slack or Opsgenie.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("alert-sink")

ALERTS: list[dict] = []


class Handler(BaseHTTPRequestHandler):
    server_version = "alert-sink/1.0"

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/healthz":
            self._json(200, {"status": "ok"})
        elif self.path == "/alerts":
            self._json(200, {"count": len(ALERTS), "alerts": ALERTS})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/alerts":
            self._json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            self._json(400, {"error": "invalid json"})
            return

        record = {
            "received_at": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        ALERTS.append(record)
        del ALERTS[:-100]
        logger.info("alert received: %s", json.dumps(payload)[:800])
        self._json(202, {"accepted": True, "stored": len(ALERTS)})

    def log_message(self, fmt: str, *args) -> None:
        logger.info("%s - %s", self.address_string(), fmt % args)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
