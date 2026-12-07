# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import ctypes
import os


class KeepAwake:
    """Prevent system sleep while allowing the display to turn off."""

    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled and os.name == "nt"
        self.active = False

    def __enter__(self) -> "KeepAwake":
        if self.enabled:
            try:
                result = ctypes.windll.kernel32.SetThreadExecutionState(
                    self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED
                )
                self.active = bool(result)
            except Exception:
                self.active = False
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if self.enabled:
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
            except Exception:
                pass
            self.active = False
