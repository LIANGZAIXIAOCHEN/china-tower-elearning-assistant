# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any


_COMPLETED_RE = re.compile(r"已完成|已学完|已修完|学习完成")
_PENDING_RE = re.compile(r"未完成|待学习|待学|未学习|学习中|学习进度|继续学习")
_PROGRESS_RE = re.compile(r"(?<!\d)(100|[1-9]?\d)\s*%")


def progress_percent(text: str) -> int | None:
    match = _PROGRESS_RE.search(text or "")
    return int(match.group(1)) if match else None


def learning_state(text: str) -> str:
    """Classify only explicit page text; unknown text is never treated as pending."""
    normalized = re.sub(r"\s+", "", text or "")
    percent = progress_percent(normalized)
    if _COMPLETED_RE.search(normalized) or percent == 100:
        return "completed"
    if _PENDING_RE.search(normalized) or percent is not None:
        return "pending"
    return "unknown"


@dataclass(slots=True)
class Course:
    key: str
    title: str
    status: str
    url: str = ""
    card_index: int = 0
    progress: int | None = None

    @property
    def state(self) -> str:
        return learning_state(self.status)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["state"] = self.state
        return data


@dataclass(slots=True)
class MediaState:
    current_time: float
    duration: float
    paused: bool
    ended: bool
    ready_state: int
    playback_rate: float

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "MediaState":
        return cls(
            current_time=float(value.get("currentTime") or 0),
            duration=float(value.get("duration") or 0),
            paused=bool(value.get("paused", True)),
            ended=bool(value.get("ended", False)),
            ready_state=int(value.get("readyState") or 0),
            playback_rate=float(value.get("playbackRate") or 1),
        )
