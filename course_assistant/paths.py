# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "CourseAssistant"
APP_DISPLAY_NAME = "中国铁塔-铁塔e学学习器"


def app_home() -> Path:
    override = os.environ.get("COURSE_ASSISTANT_HOME")
    if override:
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / APP_NAME
        return Path.home() / "AppData" / "Local" / APP_NAME
    return Path(__file__).resolve().parent.parent


def bundled_resource(name: str) -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / name


def resolve_config_path(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    home = app_home()
    home.mkdir(parents=True, exist_ok=True)
    config = home / "config.json"
    if not config.exists():
        template = bundled_resource("config.example.json")
        if not template.exists():
            raise FileNotFoundError(f"缺少默认配置文件: {template}")
        shutil.copyfile(template, config)
    return config
