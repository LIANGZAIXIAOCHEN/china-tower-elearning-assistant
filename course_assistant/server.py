# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import json
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .runner import RunnerManager


class ControlServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], manager: RunnerManager) -> None:
        self.manager = manager
        self.control_token = secrets.token_urlsafe(24)
        self.web_dir = Path(__file__).parent / "web"
        super().__init__(address, RequestHandler)


class RequestHandler(BaseHTTPRequestHandler):
    server: ControlServer

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def _json(self, value: Any, status: int = 200) -> None:
        self._send(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _file(self, name: str, content_type: str, token: bool = False) -> None:
        body = (self.server.web_dir / name).read_bytes()
        if token:
            body = body.replace(b"__CONTROL_TOKEN__", self.server.control_token.encode("ascii"))
        self._send(200, body, content_type)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._file("index.html", "text/html; charset=utf-8", token=True)
        elif path == "/app.js":
            self._file("app.js", "text/javascript; charset=utf-8")
        elif path == "/style.css":
            self._file("style.css", "text/css; charset=utf-8")
        elif path == "/favicon.ico":
            self._file("favicon.ico", "image/x-icon")
        elif path == "/api/status":
            self._json(self.server.manager.snapshot())
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        if self.headers.get("X-Control-Token") != self.server.control_token:
            self._json({"error": "invalid control token"}, 403)
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/speed":
            try:
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                speed = self.server.manager.set_playback_speed(float(payload.get("speed", 1)))
                self._json({"ok": True, "speed": speed})
            except Exception as exc:
                self._json({"error": str(exc)}, 409)
            return
        actions = {
            "/api/start": self.server.manager.start,
            "/api/pause": self.server.manager.pause,
            "/api/resume": self.server.manager.resume,
            "/api/stop": self.server.manager.stop,
            "/api/confirm-login": self.server.manager.confirm_login,
        }
        action = actions.get(path)
        if action is None:
            self._json({"error": "not found"}, 404)
            return
        try:
            action()
            self._json({"ok": True})
        except Exception as exc:
            self._json({"error": str(exc)}, 409)


def serve(config_path: str, host: str = "127.0.0.1", port: int = 8765, open_page: bool = False) -> None:
    if host != "127.0.0.1":
        raise ValueError("为保护账号与控制接口，只允许监听 127.0.0.1")
    manager = RunnerManager(config_path)
    server = ControlServer((host, port), manager)
    url = f"http://{host}:{port}/"
    print(f"中国铁塔-铁塔e学学习器控制台: {url}")
    print("课程在独立浏览器窗口运行；请勿手动关闭该窗口，停止请使用控制台。")
    if open_page:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        manager.close()
