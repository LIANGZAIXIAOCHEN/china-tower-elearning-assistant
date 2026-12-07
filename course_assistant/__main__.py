# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
import webbrowser
from pathlib import Path

from .browser import BrowserAdapter
from .config import ConfigError, load_settings
from .paths import resolve_config_path
from .server import serve
from .store import StateStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="course-assistant", description="合规的本地课程学习辅助工具")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("serve", "inspect", "check", "status"):
        command = sub.add_parser(name)
        command.add_argument("--config", default=None)
        if name == "serve":
            command.add_argument("--port", type=int, default=8765)
            command.add_argument("--open", action="store_true")
    return parser


def _existing_instance(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1.5) as response:
            body = response.read(8192)
        return any(
            marker in body
            for marker in (
                "中国铁塔-铁塔e学学习器".encode("utf-8"),
                "课程学习助手".encode("utf-8"),
                b"china tower e-learning",
            )
        )
    except Exception:
        return False


def main() -> int:
    if len(sys.argv) == 1:
        sys.argv.extend(["serve", "--open"])
    args = build_parser().parse_args()
    try:
        if args.command == "serve":
            config_path = resolve_config_path(args.config)
            if _existing_instance(args.port):
                if args.open:
                    webbrowser.open(f"http://127.0.0.1:{args.port}/")
                print(f"中国铁塔-铁塔e学学习器已在运行: http://127.0.0.1:{args.port}/")
                return 0
            serve(str(config_path), port=args.port, open_page=args.open)
            return 0
        settings, base_dir = load_settings(resolve_config_path(args.config))
        if args.command == "check":
            settings.course_scope.validate_execution()
            print(json.dumps({"ok": True, "config": settings.public_dict()}, ensure_ascii=False, indent=2))
        elif args.command == "status":
            print(json.dumps(StateStore(base_dir / "data").snapshot(), ensure_ascii=False, indent=2))
        elif args.command == "inspect":
            with BrowserAdapter(settings, base_dir) as adapter:
                result = adapter.inspect()
                print(f"诊断文件已保存到: {result}")
        return 0
    except (ConfigError, ValueError) as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
