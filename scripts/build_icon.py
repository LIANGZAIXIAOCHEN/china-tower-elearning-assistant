# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary

from __future__ import annotations

from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "assets" / "icon"
SVG = ICON_DIR / "app.svg"
PNG = ICON_DIR / "app.png"
ICO = ICON_DIR / "app.ico"
FAVICON = ROOT / "course_assistant" / "web" / "favicon.ico"


def main() -> None:
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1024, "height": 1024})
        page.goto(SVG.resolve().as_uri(), wait_until="load")
        page.screenshot(path=str(PNG), omit_background=True)
        browser.close()

    image = Image.open(PNG).convert("RGBA")
    image.save(ICO, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    image.resize((48, 48), Image.Resampling.LANCZOS).save(
        FAVICON, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)]
    )
    image.resize((512, 512), Image.Resampling.LANCZOS).save(ICON_DIR / "app-512.png")
    print(PNG)
    print(ICO)
    print(FAVICON)


if __name__ == "__main__":
    main()
