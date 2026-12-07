# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import copy
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import Course


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class StateStore:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "state.json"
        self._lock = threading.RLock()
        self._state = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty()
        try:
            value = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(value, dict) or "courses" not in value:
                raise ValueError("invalid state")
            return value
        except (OSError, ValueError, json.JSONDecodeError):
            backup = self.path.with_suffix(".corrupt.json")
            if self.path.exists():
                self.path.replace(backup)
            return self._empty()

    @staticmethod
    def _empty() -> dict[str, Any]:
        return {
            "version": 1,
            "run": {
                "status": "idle",
                "message": "尚未运行",
                "current_course": None,
                "started_at": None,
                "updated_at": utc_now(),
                "completed_this_run": 0,
                "resume_count": 0,
                "last_heartbeat": None,
            },
            "courses": {},
            "history": [],
        }

    def _save(self) -> None:
        self._state["run"]["updated_at"] = utc_now()
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self._state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temporary, self.path)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._state)

    def start_run(self) -> None:
        with self._lock:
            completed = self._state["courses"]
            for record in completed.values():
                if record.get("status") not in {"completed", "exam_pending", "skipped"}:
                    record["status"] = "pending"
            self._state["run"] = {
                "status": "starting",
                "message": "正在启动独立浏览器",
                "current_course": None,
                "started_at": utc_now(),
                "updated_at": utc_now(),
                "completed_this_run": 0,
                "resume_count": 0,
                "last_heartbeat": None,
            }
            self._save()

    def set_run(self, **values: Any) -> None:
        with self._lock:
            self._state["run"].update(values)
            self._save()

    def discover(self, course: Course) -> None:
        with self._lock:
            record = self._state["courses"].get(course.key, {})
            previous_status = record.get("status")
            if previous_status != "completed":
                record.update(course.to_dict())
                record["page_status"] = course.status
                if course.state == "completed":
                    record["status"] = "completed"
                elif previous_status in {"exam_pending", "skipped"}:
                    record["status"] = previous_status
                else:
                    record["status"] = "pending"
            record["last_seen_at"] = utc_now()
            self._state["courses"][course.key] = record
            self._save()

    def is_completed(self, key: str) -> bool:
        with self._lock:
            return self._state["courses"].get(key, {}).get("status") == "completed"

    def is_skippable(self, key: str) -> bool:
        with self._lock:
            return self._state["courses"].get(key, {}).get("status") in {
                "completed",
                "exam_pending",
                "skipped",
            }

    def update_progress(
        self, course: Course, progress: int | None, media: dict[str, Any]
    ) -> None:
        with self._lock:
            record = self._state["courses"].get(course.key, {})
            record.update(course.to_dict())
            record["page_status"] = course.status
            record["status"] = "learning"
            if progress is not None:
                record["progress"] = progress
            record["media"] = media
            record["updated_at"] = utc_now()
            self._state["courses"][course.key] = record
            self._save()

    def mark_course(
        self,
        course: Course,
        status: str,
        message: str = "",
        progress: int | None = None,
    ) -> None:
        with self._lock:
            record = self._state["courses"].get(course.key, {})
            record.update(course.to_dict())
            record["page_status"] = course.status
            record["status"] = status
            record["message"] = message
            if progress is not None:
                record["progress"] = progress
            record["updated_at"] = utc_now()
            self._state["courses"][course.key] = record
            if status == "completed" and record.get("completion_recorded") is not True:
                self._state["run"]["completed_this_run"] += 1
                record["completion_recorded"] = True
            self._state["history"].append(
                {
                    "at": utc_now(),
                    "course_key": course.key,
                    "title": course.title,
                    "status": status,
                    "message": message,
                    "progress": progress,
                }
            )
            self._state["history"] = self._state["history"][-500:]
            self._save()
