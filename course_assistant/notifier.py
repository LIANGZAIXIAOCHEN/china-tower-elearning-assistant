# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from .store import utc_now


class Notifier:
    def __init__(self, data_dir: Path, webhook_url: str = "") -> None:
        self.webhook_url = webhook_url
        log_dir = data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        self.event_path = log_dir / "events.jsonl"
        self.logger = logging.getLogger(f"course_assistant.{id(self)}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        handler = RotatingFileHandler(
            log_dir / "run.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        self.logger.addHandler(handler)
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        self.logger.addHandler(console)

    def notify(self, event: str, message: str, **data: Any) -> None:
        record = {"at": utc_now(), "event": event, "message": message, "data": data}
        with self.event_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.logger.info("%s: %s %s", event, message, data if data else "")
        if not self.webhook_url:
            return
        try:
            body = json.dumps(record, ensure_ascii=False).encode("utf-8")
            request = Request(
                self.webhook_url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request, timeout=8) as response:
                if not 200 <= response.status < 300:
                    self.logger.error("Webhook HTTP %s", response.status)
        except Exception as exc:
            self.logger.error("Webhook 发送失败: %s", exc)

    def close(self) -> None:
        for handler in list(self.logger.handlers):
            handler.close()
            self.logger.removeHandler(handler)
