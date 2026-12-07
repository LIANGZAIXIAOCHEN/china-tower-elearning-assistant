# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

from .config import Settings
from .models import Course, MediaState, progress_percent


class BrowserError(RuntimeError):
    pass


class CalibrationError(BrowserError):
    pass


class NeedsAttention(BrowserError):
    pass


class ExamPending(BrowserError):
    """All supported video sections are done; an exam must be handled manually."""


class SkipCourse(BrowserError):
    """The course/chapter has no playable video and should be skipped."""


class BrowserAdapter:
    """Real-browser adapter. It never writes progress, seeks, speeds up or answers tests."""

    def __init__(self, settings: Settings, base_dir: Path) -> None:
        self.settings = settings
        self.base_dir = base_dir
        self.data_dir = base_dir / "data"
        self.context: Any = None
        self.page: Any = None
        self.list_page: Any = None
        self.course_page = 1
        self._playwright: Any = None

    def __enter__(self) -> "BrowserAdapter":
        from playwright.sync_api import sync_playwright

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = sync_playwright().start()
        channel = self.settings.browser_channel
        self.context = self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.data_dir / "browser-profile"),
            channel=None if channel == "chromium" else channel,
            headless=False,
            no_viewport=True,
            accept_downloads=False,
            args=[
                "--disable-background-timer-throttling",
                "--disable-backgrounding-occluded-windows",
                "--disable-renderer-backgrounding",
            ],
        )
        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        self.page.set_default_timeout(self.settings.page_timeout_seconds * 1000)
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()

    def close(self) -> None:
        self.list_page = None
        if self.context is not None:
            try:
                self.context.close()
            except Exception:
                pass
            self.context = None
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    @staticmethod
    def _page_is_closed(page: Any) -> bool:
        try:
            return page is None or page.is_closed()
        except Exception:
            return True

    def page_alive(self) -> bool:
        return (
            self.context is not None
            and self.page is not None
            and not self._page_is_closed(self.page)
        )

    def _restart_browser(self) -> None:
        self.close()
        self.__enter__()

    def recover_after_wake(self, course: Course) -> None:
        """Reuse the live page when possible; otherwise reopen the course.

        The platform's own saved progress decides the resume point. This method
        never seeks the video or writes progress.
        """
        if not self.page_alive():
            try:
                if self.context is not None:
                    self.page = self.context.new_page()
                    self.page.set_default_timeout(self.settings.page_timeout_seconds * 1000)
                else:
                    self._restart_browser()
            except Exception:
                self._restart_browser()
        try:
            if self.page_alive() and course.title in self.page.locator("body").inner_text():
                self.page.wait_for_timeout(500)
                return
        except Exception:
            pass
        self.goto_home()
        if self.login_state() is False:
            raise NeedsAttention("唤醒后登录已失效，请重新登录")
        self.open_course_center()
        self.open_course(course)

    @staticmethod
    def _values(value: str | Iterable[str]) -> list[str]:
        return [value] if isinstance(value, str) else list(value)

    def _selector(self, name: str) -> list[str]:
        return self._values(self.settings.selectors.get(name, []))

    def _assert_allowed_url(self, url: str) -> None:
        host = urlparse(url).hostname
        if host not in self.settings.allowed_hosts:
            raise NeedsAttention(f"页面跳转到未授权主机，已停止: {host or url}")

    def goto_home(self) -> None:
        self.page.goto(self.settings.target_url, wait_until="domcontentloaded")
        self._assert_allowed_url(self.page.url)

    def _first_visible(self, selectors: Iterable[str], root: Any = None) -> Any:
        root = root or self.page
        for selector in selectors:
            try:
                locator = root.locator(selector).first
                if locator.count() > 0 and locator.is_visible():
                    return locator
            except Exception:
                continue
        return None

    def _click_first(self, selectors: Iterable[str], required: bool = True) -> bool:
        locator = self._first_visible(selectors)
        if locator is None:
            if required:
                raise CalibrationError(f"找不到可见元素，请校准选择器: {list(selectors)}")
            return False
        locator.click()
        self.page.wait_for_timeout(1000)
        self._assert_allowed_url(self.page.url)
        return True

    def login_state(self) -> bool | None:
        if self._first_visible(self._selector("login_form")) is not None:
            return False
        if self._first_visible(self._selector("logged_in")) is not None:
            return True
        return None

    def _wait_for_cards(self, seconds: float | None = None) -> Any:
        deadline = time.monotonic() + (seconds or self.settings.page_timeout_seconds)
        while time.monotonic() < deadline:
            locator = self._card_locator()
            if locator is not None:
                return locator
            self.page.wait_for_timeout(250)
        return None

    def _active_course_page(self) -> int | None:
        for selector in self._selector("course_page_number"):
            try:
                nodes = self.page.locator(selector)
                for index in range(min(nodes.count(), 50)):
                    node = nodes.nth(index)
                    classes = (node.get_attribute("class") or "").split()
                    if "is-active" in classes:
                        text = (node.inner_text() or "").strip()
                        if text.isdigit():
                            return int(text)
            except Exception:
                continue
        return None

    def next_course_page(self) -> bool:
        for selector in self._selector("course_pagination_next"):
            try:
                button = self.page.locator(selector).first
                if button.count() == 0 or not button.is_visible():
                    continue
                if (button.get_attribute("aria-disabled") or "").lower() == "true":
                    return False
                try:
                    if button.is_disabled():
                        return False
                except Exception:
                    pass
                before = self._active_course_page() or self.course_page
                button.click()
                self.page.wait_for_timeout(1000)
                after = None
                for _ in range(20):
                    after = self._active_course_page()
                    if after is not None and after != before:
                        break
                    self.page.wait_for_timeout(250)
                if after is None or after == before:
                    return False
                self.course_page = after
                self._wait_for_cards()
                self.page.wait_for_timeout(500)
                return True
            except Exception:
                continue
        return False

    def go_to_course_page(self, target: int) -> bool:
        current = self._active_course_page() or 1
        if current == target:
            self.course_page = target
            return True
        if current < target:
            for _ in range(target - current):
                if not self.next_course_page():
                    return False
            return True
        for selector in self._selector("course_page_number"):
            try:
                nodes = self.page.locator(selector)
                for index in range(min(nodes.count(), 50)):
                    node = nodes.nth(index)
                    if (node.inner_text() or "").strip() == str(target):
                        node.click()
                        self.page.wait_for_timeout(1000)
                        self.course_page = target
                        self._wait_for_cards()
                        return True
            except Exception:
                continue
        return False

    def open_course_center(self) -> None:
        # Keep the course-center tab stable. Course details open in a popup and
        # can show blocking completion dialogs; closing that tab is safer than
        # trying to click through the dialog.
        had_list_page = self.list_page is not None and not self._page_is_closed(self.list_page)
        if had_list_page:
            if self.page is not self.list_page:
                try:
                    if not self._page_is_closed(self.page):
                        self.page.close()
                except Exception:
                    pass
                self.page = self.list_page
                try:
                    self.page.reload(wait_until="domcontentloaded")
                except Exception:
                    pass
        else:
            self.list_page = None
            self.course_page = 1
        # The real site exposes courses only through the “在线课程” menu. Prefer
        # clicking that menu; use a configured route only as a fallback.
        if self._card_locator() is None:
            self._click_first(self._selector("online_menu"), required=False)
        if self._wait_for_cards() is None:
            self.goto_home()
            self._click_first(self._selector("online_menu"), required=False)
            self._wait_for_cards()
        if self._card_locator() is None and self.settings.course_center_url:
            self._assert_allowed_url(self.settings.course_center_url)
            self.page.goto(self.settings.course_center_url, wait_until="domcontentloaded")
            self._wait_for_cards()
        if self._card_locator() is None:
            self._click_first(self._selector("course_center_link"), required=False)
            self._wait_for_cards()
        if self._card_locator() is None:
            raise CalibrationError(
                "登录后未找到“在线课程”菜单或课程列表；请人工确认入口名称后告诉我"
            )
        if had_list_page and self.course_page > 1:
            self.go_to_course_page(self.course_page)
        self._click_first(self._selector("pending_filter"), required=False)
        self.page.wait_for_timeout(1000)

    def _card_locator(self) -> Any:
        for selector in self._selector("course_card"):
            try:
                locator = self.page.locator(selector)
                if locator.count() > 0:
                    return locator
            except Exception:
                continue
        return None

    def _child_text(self, card: Any, selectors: Iterable[str]) -> str:
        for selector in selectors:
            try:
                child = card.locator(selector).first
                if child.count() > 0:
                    text = child.inner_text().strip()
                    if text:
                        return text
            except Exception:
                continue
        return ""

    def list_courses(self) -> list[Course]:
        cards = self._card_locator()
        if cards is None:
            raise CalibrationError(
                "未识别到课程卡片。请用 inspect 命令保存页面诊断并校准 course_card"
            )
        courses: list[Course] = []
        seen: set[str] = set()
        for index in range(min(cards.count(), 200)):
            card = cards.nth(index)
            try:
                full_text = card.inner_text().strip()
                title = self._child_text(card, self._selector("course_title"))
                if not title:
                    title = next((line.strip() for line in full_text.splitlines() if line.strip()), "")
                if not title:
                    continue
                status = self._child_text(card, self._selector("course_status")) or full_text
                href = ""
                for selector in self._selector("course_link"):
                    link = card.locator(selector).first
                    if link.count() > 0:
                        href = link.get_attribute("href") or ""
                        if href:
                            break
                if not href and card.evaluate("el => el.tagName === 'A'"):
                    href = card.get_attribute("href") or ""
                absolute_url = urljoin(self.page.url, href) if href else ""
                if absolute_url:
                    self._assert_allowed_url(absolute_url)
                data_id = card.get_attribute("data-course-id") or ""
                key = f"id:{data_id}" if data_id else (
                    f"url:{absolute_url}" if absolute_url else f"title:{title}"
                )
                if key in seen:
                    key = f"{key}:#{index}"
                seen.add(key)
                courses.append(
                    Course(
                        key=key,
                        title=title,
                        status=status,
                        url=absolute_url,
                        card_index=index,
                        progress=progress_percent(status),
                    )
                )
            except (NeedsAttention, SkipCourse):
                raise
            except Exception:
                continue
        return courses

    def open_course(self, course: Course) -> None:
        cards = self._card_locator()
        if cards is None:
            raise CalibrationError("打开课程时课程列表消失")
        target = None
        for fresh in self.list_courses():
            if fresh.key == course.key or fresh.title == course.title:
                target = fresh
                break
        if target is None:
            raise SkipCourse(f"课程已不在当前列表，已跳过: {course.title}")
        if target.state == "completed":
            raise SkipCourse(f"课程刚刚已被平台标记为完成，已跳过: {course.title}")
        card = cards.nth(target.card_index)
        link = self._first_visible(self._selector("course_link"), root=card)
        click_target = link if link is not None else card
        previous_page = self.page
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

        try:
            with previous_page.expect_popup(timeout=5000) as popup_info:
                click_target.click()
            self.page = popup_info.value
            self.list_page = previous_page
        except PlaywrightTimeoutError:
            self.list_page = None
        self.page.wait_for_load_state("domcontentloaded")
        try:
            self.page.wait_for_function(
                "(title) => document.body && document.body.innerText.includes(title)",
                arg=course.title,
                timeout=15000,
            )
        except Exception:
            self.page.wait_for_timeout(1500)
        self._assert_allowed_url(self.page.url)
        body = self.page.locator("body").inner_text()
        if course.title not in body:
            raise SkipCourse(f"打开后的页面无法核对课程名称，已跳过: {course.title}")

    def detect_blocker(self) -> str:
        url = self.page.url.lower()
        if any(word in url for word in ("exam", "quiz", "test")):
            return "检测到考试/测验页面，需要人工处理"
        for selector in self._selector("dialog"):
            try:
                dialogs = self.page.locator(selector)
                for index in range(min(dialogs.count(), 10)):
                    dialog = dialogs.nth(index)
                    if not dialog.is_visible():
                        continue
                    text = dialog.inner_text()
                    if any(
                        word in text
                        for word in (
                            "验证码",
                            "人脸",
                            "身份验证",
                            "安全验证",
                            "随堂练习",
                            "课堂测验",
                            "考试",
                            "问卷调查",
                        )
                    ):
                        return f"检测到需要人工处理的弹窗: {text[:120]}"
            except Exception:
                continue
        return ""

    def media_states(self) -> list[MediaState]:
        states: list[MediaState] = []
        for frame in self.page.frames:
            try:
                values = frame.evaluate(
                    """() => Array.from(document.querySelectorAll('video')).map(v => ({
                        currentTime: v.currentTime,
                        duration: Number.isFinite(v.duration) ? v.duration : 0,
                        paused: v.paused,
                        ended: v.ended,
                        readyState: v.readyState,
                        playbackRate: v.playbackRate
                    }))"""
                )
                states.extend(MediaState.from_dict(value) for value in values)
            except Exception:
                continue
        return states

    def set_playback_speed(self, speed: float) -> bool:
        labels = {1.0: "1x", 1.25: "1.25x", 1.5: "1.5x", 1.75: "1.75x", 2.0: "2x"}
        try:
            target = round(float(speed), 2)
        except (TypeError, ValueError):
            return False
        label = labels.get(target)
        if label is None:
            return False
        for frame in self.page.frames:
            try:
                videos = frame.locator("video")
                if videos.count() == 0:
                    continue
                video = videos.first
                if video.evaluate("v => v.ended"):
                    continue
                current = float(video.evaluate("v => v.playbackRate"))
                if abs(current - target) <= 0.01:
                    return True
                button = self._first_visible(self._selector("speed_button"), root=frame)
                if button is None:
                    try:
                        video.hover()
                        self.page.wait_for_timeout(350)
                    except Exception:
                        pass
                    button = self._first_visible(self._selector("speed_button"), root=frame)
                if button is None:
                    video.evaluate("(v, rate) => v.playbackRate = rate", target)
                    return True
                button.hover()
                self.page.wait_for_timeout(300)
                option = None
                for selector in self._selector("speed_option"):
                    options = frame.locator(selector)
                    for index in range(min(options.count(), 20)):
                        candidate = options.nth(index)
                        try:
                            text = (candidate.inner_text() or "").strip().lower()
                            if text == label and candidate.is_visible():
                                option = candidate
                                break
                        except Exception:
                            continue
                    if option is not None:
                        break
                if option is not None:
                    option.click(timeout=3000)
                    self.page.wait_for_timeout(400)
                    current = float(video.evaluate("v => v.playbackRate"))
                if abs(current - target) > 0.01:
                    video.evaluate("(v, rate) => v.playbackRate = rate", target)
                    self.page.wait_for_timeout(200)
                    current = float(video.evaluate("v => v.playbackRate"))
                return abs(current - target) <= 0.05
            except (NeedsAttention, SkipCourse):
                raise
            except Exception:
                continue
        return False

    def play_first(self) -> None:
        self.set_playback_speed(self.settings.playback_speed)
        for frame in self.page.frames:
            try:
                videos = frame.locator("video")
                for index in range(videos.count()):
                    video = videos.nth(index)
                    if video.evaluate("v => v.ended"):
                        continue
                    play = self._first_visible(self._selector("play_button"), root=frame)
                    if play is not None:
                        try:
                            play.click(timeout=5000)
                        except Exception:
                            try:
                                video.click(timeout=3000)
                            except Exception:
                                pass
                    else:
                        try:
                            video.click(timeout=3000)
                        except Exception:
                            pass
                    self.page.wait_for_timeout(400)
                    if video.evaluate("v => v.paused"):
                        video.evaluate("v => v.play()")
                    return
            except (NeedsAttention, SkipCourse):
                raise
            except Exception as exc:
                raise SkipCourse(f"浏览器未能正常播放视频，已跳过: {exc}") from exc
        raise SkipCourse("没有可播放的视频，已跳过")

    def pause_media(self) -> None:
        for frame in self.page.frames:
            try:
                frame.evaluate("() => document.querySelectorAll('video').forEach(v => v.pause())")
            except Exception:
                continue

    def _catalogue_sections(self) -> list[tuple[Any, str, bool]]:
        for item_selector in self._selector("chapter_item"):
            try:
                items = self.page.locator(item_selector)
                count = min(items.count(), 100)
                if count == 0:
                    continue
                sections: list[tuple[Any, str, bool]] = []
                for index in range(count):
                    item = items.nth(index)
                    try:
                        text = item.inner_text()
                    except Exception:
                        continue
                    title = None
                    for title_selector in self._selector("chapter_title"):
                        candidate = item.locator(title_selector).first
                        if candidate.count() > 0:
                            title = candidate
                            break
                    classes = ""
                    if title is not None:
                        classes = title.get_attribute("class") or ""
                    sections.append((title, text, "selected" in classes.split()))
                return sections
            except Exception:
                continue
        return []

    def has_pending_exam(self) -> bool:
        for _title, text, _selected in self._catalogue_sections():
            if ("考试" in text or "测验" in text) and "已完成" not in text:
                return True
        return False

    def has_non_video_viewer(self) -> bool:
        try:
            text = self.page.locator("body").inner_text()
            return "适合页宽" in text or "页宽" in text
        except Exception:
            return False

    def _click_next_catalogue_section(self) -> bool:
        exam_pending = False
        non_video_pending = False
        for title, text, selected in self._catalogue_sections():
            if selected or "已完成" in text:
                continue
            if "考试" in text or "参加考试" in text or "测验" in text:
                exam_pending = True
                continue
            if "视频" not in text:
                non_video_pending = True
                continue
            if title is None:
                continue
            title.click(timeout=5000)
            self.page.wait_for_timeout(1500)
            return True
        if exam_pending:
            raise ExamPending("视频章节已完成，存在待人工考试")
        if non_video_pending:
            raise SkipCourse("剩余章节不是视频，已跳过")
        return False

    def click_next_chapter(self) -> bool:
        try:
            mask = self.page.locator(".course-next-play-mask").first
            if mask.count() > 0 and mask.is_visible():
                text = mask.inner_text()
                if "下一门" in text:
                    return False
        except Exception:
            pass
        for selector in self._selector("next_chapter"):
            try:
                locator = self.page.locator(selector).first
                if locator.count() == 0 or not locator.is_visible():
                    continue
                text = locator.inner_text()
                if "下一门" in text:
                    return False
                if not locator.is_enabled():
                    raise SkipCourse("下一节按钮不可用，已跳过当前课程")
                locator.click()
                self.page.wait_for_timeout(1500)
                return True
            except (NeedsAttention, SkipCourse):
                raise
            except Exception:
                continue
        return self._click_next_catalogue_section()

    def confirm_course_complete(self, course: Course) -> bool:
        self.open_course_center()
        for fresh in self.list_courses():
            if fresh.key == course.key or fresh.title == course.title:
                return fresh.state == "completed"
        return False

    def save_error_artifacts(self) -> str:
        target = self.data_dir / "errors"
        target.mkdir(parents=True, exist_ok=True)
        path = target / f"error-{int(time.time())}.png"
        try:
            self.page.screenshot(path=str(path), full_page=False)
            return str(path)
        except Exception:
            return ""

    def inspect(self) -> Path:
        self.goto_home()
        input("请在独立浏览器中人工登录并进入课程中心，完成后回到这里按 Enter...")
        target = self.data_dir / "inspect"
        target.mkdir(parents=True, exist_ok=True)
        (target / "page.html").write_text(self.page.content(), encoding="utf-8")
        self.page.screenshot(path=str(target / "page.png"), full_page=True)
        counts = {
            selector: self.page.locator(selector).count()
            for selector in self._selector("course_card")
        }
        (target / "selector-counts.json").write_text(
            json.dumps({"url": self.page.url, "course_card_counts": counts}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return target
