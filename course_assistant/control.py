# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import threading


class Control:
    def __init__(self) -> None:
        self._pause = threading.Event()
        self._stop = threading.Event()
        self._login_confirmed = threading.Event()

    def reset(self) -> None:
        self._pause.clear()
        self._stop.clear()
        self._login_confirmed.clear()

    @property
    def pause_requested(self) -> bool:
        return self._pause.is_set()

    @property
    def stop_requested(self) -> bool:
        return self._stop.is_set()

    @property
    def login_confirmed(self) -> bool:
        return self._login_confirmed.is_set()

    def pause(self) -> None:
        self._pause.set()

    def resume(self) -> None:
        self._pause.clear()

    def stop(self) -> None:
        self._stop.set()
        self._pause.clear()
        self._login_confirmed.set()

    def confirm_login(self) -> None:
        self._login_confirmed.set()
