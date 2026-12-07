# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


DEFAULT_SELECTORS: dict[str, Any] = {
    "online_menu": [
        ".menus .menu-link:has-text('在线课程')",
        "nav .menu-link:has-text('在线课程')",
        "a:has-text('在线课程')",
        "button:has-text('在线课程')",
    ],
    "course_center_link": [
        "a:has-text('课程中心')",
        "button:has-text('课程中心')",
    ],
    "pending_filter": ["button:has-text('未完成')", "a:has-text('未完成')"],
    "course_pagination_next": [
        ".pagination .btn-next",
        ".el-pagination .btn-next",
        "button[aria-label='下一页']",
    ],
    "course_page_number": [".pagination .el-pager li.number", ".el-pager li.number"],
    "course_card": [".course-card", ".course-item", "[data-course-id]"],
    "course_title": [".course-title", ".title", "[data-course-title]"],
    "course_status": [".course-status", ".status", ".progress"],
    "course_link": ["a[href]"],
    "play_button": [
        ".file-preview-container img.cursor-pointer",
        ".file-preview-container .z-10",
        ".custom-video-controls .play-btn",
        "button.play-btn",
        ".vjs-big-play-button",
        "button[aria-label='Play']",
        ".play",
    ],
    "next_chapter": ["button:has-text('下一节')", "a:has-text('下一节')"],
    "chapter_item": [".catalogue-box .video-info"],
    "chapter_title": [".video-title"],
    "speed_button": [".media-control-item:has-text('倍速') .media-control-btn"],
    "speed_option": [".media-control-menu.speed-menu .media-menu-option"],
    "video": ["video"],
    "logged_in": [".username", ".user-name", ".user-info", ".avatar"],
    "login_form": ["input[type='password']"],
    "dialog": ["[role='dialog']", ".el-dialog", ".ant-modal", ".modal"],
}


class ConfigError(ValueError):
    pass


@dataclass(slots=True)
class CourseScope:
    include_keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    course_urls: list[str] = field(default_factory=list)
    allow_all_pending: bool = False
    max_courses: int = 20
    process_unknown_status: bool = False

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CourseScope":
        scope = cls(**value)
        if not 1 <= scope.max_courses <= 100:
            raise ConfigError("course_scope.max_courses 必须在 1 到 100 之间")
        return scope

    def validate_execution(self) -> None:
        if not (self.allow_all_pending or self.include_keywords or self.course_urls):
            raise ConfigError(
                "课程范围为空：请填写 include_keywords/course_urls，"
                "或明确设置 allow_all_pending=true"
            )

    def allows(self, title: str, url: str = "") -> bool:
        if any(word and word in title for word in self.exclude_keywords):
            return False
        if self.course_urls and url in self.course_urls:
            return True
        if any(word and word in title for word in self.include_keywords):
            return True
        return self.allow_all_pending


@dataclass(slots=True)
class Settings:
    target_url: str
    course_center_url: str = ""
    allowed_hosts: list[str] = field(default_factory=lambda: ["elearning.chinatowercom.cn"])
    browser_channel: str = "msedge"
    playback_speed: float = 1.0
    poll_seconds: float = 5.0
    page_timeout_seconds: int = 30
    media_grace_seconds: int = 45
    stall_seconds: int = 180
    max_course_seconds: int = 14400
    completion_confirm_seconds: int = 60
    prevent_system_sleep: bool = True
    wake_gap_seconds: int = 120
    webhook_url: str = ""
    selectors: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_SELECTORS))
    course_scope: CourseScope = field(default_factory=CourseScope)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Settings":
        raw = dict(value)
        raw["course_scope"] = CourseScope.from_dict(raw.get("course_scope", {}))
        selectors = dict(DEFAULT_SELECTORS)
        selectors.update(raw.get("selectors", {}))
        raw["selectors"] = selectors
        settings = cls(**raw)
        settings.validate()
        return settings

    def validate(self) -> None:
        parsed = urlparse(self.target_url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise ConfigError("target_url 必须是有效的 HTTP(S) 地址")
        if parsed.hostname not in self.allowed_hosts:
            raise ConfigError(f"target_url 主机不在 allowed_hosts 中: {parsed.hostname}")
        if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost"}:
            raise ConfigError("除本机测试外，target_url 必须使用 HTTPS")
        if self.browser_channel not in {"msedge", "chrome", "chromium"}:
            raise ConfigError("browser_channel 仅支持 msedge、chrome 或 chromium")
        if float(self.playback_speed) not in {1.0, 1.25, 1.5, 1.75, 2.0}:
            raise ConfigError("playback_speed 仅支持 1、1.25、1.5、1.75、2")
        if not self.selectors.get("course_card"):
            raise ConfigError("selectors.course_card 不能为空")
        for name in (
            "poll_seconds",
            "media_grace_seconds",
            "stall_seconds",
            "max_course_seconds",
            "completion_confirm_seconds",
            "wake_gap_seconds",
        ):
            if float(getattr(self, name)) <= 0:
                raise ConfigError(f"{name} 必须大于 0")

    def public_dict(self) -> dict[str, Any]:
        return {
            "target_url": self.target_url,
            "browser_channel": self.browser_channel,
            "playback_speed": float(self.playback_speed),
            "course_scope": {
                "include_keywords": self.course_scope.include_keywords,
                "exclude_keywords": self.course_scope.exclude_keywords,
                "course_urls": self.course_scope.course_urls,
                "allow_all_pending": self.course_scope.allow_all_pending,
                "max_courses": self.course_scope.max_courses,
                "process_unknown_status": self.course_scope.process_unknown_status,
            },
            "webhook_configured": bool(self.webhook_url),
            "selectors_configured": bool(self.selectors.get("course_card")),
            "prevent_system_sleep": self.prevent_system_sleep,
            "wake_gap_seconds": self.wake_gap_seconds,
        }


def load_settings(config_path: str | Path) -> tuple[Settings, Path]:
    path = Path(config_path).resolve()
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise ConfigError(f"配置文件不存在: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"配置文件不是有效 JSON: {exc}") from exc
    return Settings.from_dict(raw), path.parent
