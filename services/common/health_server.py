"""Minimal process health server for M0 execution-plane stubs."""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable


ReadyFn = Callable[[], dict[str, object]]


def serve(service_name: str, ready_fn: ReadyFn, port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _write(self, status: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/healthz":
                self._write(200, {"status": "ok", "service": service_name})
                return
            if self.path == "/readyz":
                report = ready_fn()
                status = 200 if report.get("status") == "ready" else 503
                self._write(status, report)
                return
            self._write(404, {"error": {"code": "NOT_FOUND", "message": "Not found"}})

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.serve_forever()


def env_port(default: int) -> int:
    return int(os.getenv("PORT", str(default)))
