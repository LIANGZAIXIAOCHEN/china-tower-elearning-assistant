# Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
# SPDX-License-Identifier: LicenseRef-Proprietary
# Independent local utility. Not affiliated with any third-party learning platform.

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .browser import BrowserAdapter, ExamPending, NeedsAttention, SkipCourse
from .config import Settings, load_settings
from .control import Control
from .models import Course
from .notifier import Notifier
from .power import KeepAwake
from .store import StateStore, utc_now


class StopRequested(RuntimeError):
    pass


class RunnerManager:
    def __init__(
        self,
        config_path: str | Path,
        adapter_factory: Callable[[Settings, Path], Any] = BrowserAdapter,
    ) -> None:
        self.config_path = Path(config_path).resolve()
        self.settings, self.base_dir = load_settings(self.config_path)
        self.store = StateStore(self.base_dir / "data")
        self.control = Control()
        self.notifier = Notifier(self.base_dir / "data", self.settings.webhook_url)
        self.adapter_factory = adapter_factory
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def snapshot(self) -> dict[str, Any]:
        value = self.store.snapshot()
        value["active"] = self.active
        value["config"] = self.settings.public_dict()
        return value

    def start(self) -> None:
        with self._lock:
            if self.active:
                raise RuntimeError("任务已在运行")
            self.settings, self.base_dir = load_settings(self.config_path)
            self.settings.course_scope.validate_execution()
            self.control.reset()
            self.store.start_run()
            self._thread = threading.Thread(target=self._worker, name="course-runner", daemon=True)
            self._thread.start()

    def pause(self) -> None:
        if self.active:
            self.control.pause()

    def resume(self) -> None:
        if self.active:
            self.control.resume()

    def stop(self) -> None:
        if self.active:
            self.control.stop()

    def confirm_login(self) -> None:
        if self.active:
            self.control.confirm_login()

    def set_playback_speed(self, speed: float) -> float:
        allowed = {1.0, 1.25, 1.5, 1.75, 2.0}
        value = round(float(speed), 2)
        if value not in allowed:
            raise ValueError("播放倍速仅支持 1、1.25、1.5、1.75、2")
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"读取配置失败: {exc}") from exc
        raw["playback_speed"] = value
        temporary = self.config_path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(temporary, self.config_path)
        self.settings.playback_speed = value
        return value

    def close(self) -> None:
        self.stop()
        if self._thread is not None:
            self._thread.join(timeout=10)
        self.notifier.close()

    def _worker(self) -> None:
        adapter = None
        try:
            adapter = self.adapter_factory(self.settings, self.base_dir)
            with KeepAwake(self.settings.prevent_system_sleep) as power, adapter:
                self.store.set_run(power_keep_awake=power.active)
                adapter.goto_home()
                self._ensure_login(adapter)
                self._run_queue(adapter)
        except StopRequested:
            self.store.set_run(status="stopped", message="已由用户停止", current_course=None)
            self.notifier.notify("stopped", "任务已由用户停止")
        except Exception as exc:
            artifact = adapter.save_error_artifacts() if adapter is not None else ""
            message = f"运行失败: {exc}"
            if artifact:
                message += f"；截图: {artifact}"
            self.store.set_run(status="error", message=message)
            self.notifier.notify("error", message)

    def _ensure_login(self, adapter: Any) -> None:
        announced = False
        while True:
            if self.control.stop_requested:
                raise StopRequested()
            state = adapter.login_state()
            if state is True or (self.control.login_confirmed and state is not False):
                self.store.set_run(status="discovering", message="登录状态已确认，正在读取课程")
                return
            if not announced:
                message = "请在独立浏览器中人工登录；完成后点击控制台“已登录”"
                self.store.set_run(status="waiting_login", message=message)
                self.notifier.notify("login_required", message)
                announced = True
            time.sleep(0.5)

    def _checkpoint(self, adapter: Any) -> None:
        if self.control.stop_requested:
            raise StopRequested()
        if not self.control.pause_requested:
            return
        adapter.pause_media()
        current_status = self.store.snapshot()["run"]["status"]
        if current_status != "needs_attention":
            self.store.set_run(status="paused", message="已暂停；点击恢复后继续")
        while self.control.pause_requested:
            if self.control.stop_requested:
                raise StopRequested()
            time.sleep(0.25)
        self.store.set_run(status="learning", message="已恢复，正在核对当前页面")

    def _recover_course(self, adapter: Any, course: Course, reason: str) -> None:
        self.store.set_run(status="resuming", message=reason)
        self.notifier.notify("resuming", f"{course.title}: {reason}")
        try:
            adapter.recover_after_wake(course)
        except NeedsAttention:
            raise
        except Exception as exc:
            raise SkipCourse(f"自动恢复课程失败，已跳过: {exc}") from exc
        state = self.store.snapshot()["run"]
        self.store.set_run(
            status="learning",
            message=f"已恢复，继续播放: {course.title}",
            resume_count=int(state.get("resume_count") or 0) + 1,
            last_resume_at=utc_now(),
            last_heartbeat=utc_now(),
        )
        self.notifier.notify("resumed", f"已恢复课程: {course.title}")

    def _run_queue(self, adapter: Any) -> None:
        attempted: set[str] = set()
        while True:
            self._checkpoint(adapter)
            if self.store.snapshot()["run"]["completed_this_run"] >= self.settings.course_scope.max_courses:
                self.store.set_run(status="completed", message="已达到本轮课程数量上限", current_course=None)
                return
            adapter.open_course_center()
            courses = adapter.list_courses()
            for course in courses:
                self.store.discover(course)
            candidates = [
                course
                for course in courses
                if not self.store.is_skippable(course.key)
                and course.key not in attempted
                and self.settings.course_scope.allows(course.title, course.url)
                and (
                    course.state == "pending"
                    or (course.state == "unknown" and self.settings.course_scope.process_unknown_status)
                )
            ]
            if not candidates:
                if adapter.next_course_page():
                    continue
                pending_exams = sum(
                    1
                    for record in self.store.snapshot()["courses"].values()
                    if record.get("status") == "exam_pending"
                )
                skipped = sum(
                    1
                    for record in self.store.snapshot()["courses"].values()
                    if record.get("status") == "skipped"
                )
                suffix = ""
                if pending_exams:
                    suffix += f"；另有 {pending_exams} 门视频已完成、待人工考试"
                if skipped:
                    suffix += f"；已跳过 {skipped} 门非视频课程"
                self.store.set_run(
                    status="completed",
                    message=f"本轮没有更多待学视频；共识别 {len(courses)} 门{suffix}",
                    current_course=None,
                )
                self.notifier.notify("run_completed", "本轮视频队列已处理完毕")
                return
            course = candidates[0]
            self.store.set_run(
                status="learning",
                message=f"正在学习: {course.title}",
                current_course=course.to_dict(),
            )
            self.store.mark_course(course, "learning", "进入课程")
            try:
                result = self._learn_course(adapter, course)
                if result == "exam_pending":
                    self.store.mark_course(
                        course, "exam_pending", "视频已完成，等待人工考试"
                    )
                    self.notifier.notify(
                        "exam_pending", f"视频已完成、待考试: {course.title}"
                    )
                    attempted.add(course.key)
                    continue
                self.store.mark_course(course, "completed", "平台课程中心已确认完成", 100)
                self.notifier.notify("course_completed", f"已完成: {course.title}")
                attempted.add(course.key)
            except ExamPending as exc:
                self.store.mark_course(course, "exam_pending", str(exc))
                self.notifier.notify("exam_pending", f"{course.title}: {exc}")
                attempted.add(course.key)
            except SkipCourse as exc:
                self.store.mark_course(course, "skipped", str(exc))
                self.notifier.notify("course_skipped", f"{course.title}: {exc}")
                attempted.add(course.key)
            except NeedsAttention as exc:
                artifact = adapter.save_error_artifacts()
                message = f"{course.title}: {exc}"
                if artifact:
                    message += f"；截图: {artifact}"
                self.store.mark_course(course, "needs_attention", str(exc))
                self.store.set_run(status="needs_attention", message=message)
                self.notifier.notify("attention", message)
                self.control.pause()
                self._checkpoint(adapter)
            except StopRequested:
                raise
            except Exception as exc:
                attempted.add(course.key)
                self.store.mark_course(course, "failed", str(exc))
                self.notifier.notify("course_failed", f"{course.title}: {exc}")

    def _learn_course(self, adapter: Any, course: Course) -> None:
        adapter.open_course(course)
        started = time.monotonic()
        last_wall = time.time()
        last_position = -1.0
        last_movement = started
        saw_media = False
        while True:
            self._checkpoint(adapter)
            now_wall = time.time()
            if now_wall - last_wall > self.settings.wake_gap_seconds:
                self._recover_course(
                    adapter,
                    course,
                    "检测到设备休眠/唤醒，正在按平台原进度恢复",
                )
                last_position = -1.0
                last_movement = time.monotonic()
                saw_media = False
            last_wall = now_wall
            if time.monotonic() - started > self.settings.max_course_seconds:
                raise SkipCourse("单门课程运行超过时限，已跳过")
            if not adapter.page_alive():
                self._recover_course(adapter, course, "浏览器页面已关闭，正在重新打开课程")
                last_position = -1.0
                last_movement = time.monotonic()
                saw_media = False
                continue
            blocker = adapter.detect_blocker()
            if blocker:
                if any(
                    word in blocker
                    for word in ("验证码", "人脸", "登录", "认证", "密码", "账号")
                ):
                    raise NeedsAttention(blocker)
                raise SkipCourse(blocker)
            if adapter.login_state() is False:
                raise NeedsAttention("登录已失效，请重新登录")
            try:
                states = adapter.media_states()
            except Exception as exc:
                if any(word in str(exc).lower() for word in ("closed", "crash", "disconnected")):
                    self._recover_course(adapter, course, "浏览器页面异常，正在重新打开课程")
                    last_position = -1.0
                    last_movement = time.monotonic()
                    saw_media = False
                    continue
                raise
            active = [state for state in states if not state.ended]
            if active:
                saw_media = True
                media = active[0]
                adapter.set_playback_speed(self.settings.playback_speed)
                if media.paused:
                    adapter.play_first()
                if media.current_time > last_position + 0.2:
                    last_position = media.current_time
                    last_movement = time.monotonic()
                elif time.monotonic() - last_movement > self.settings.stall_seconds:
                    raise SkipCourse("视频进度长时间未变化，已跳过当前课程")
                video_percent = None
                if media.duration > 0:
                    video_percent = min(100, int(media.current_time / media.duration * 100))
                media_info = {
                    "current_time": media.current_time,
                    "duration": media.duration,
                    "video_percent": video_percent,
                    "playback_rate": media.playback_rate,
                }
                self.store.update_progress(course, course.progress, media_info)
                current = course.to_dict()
                current["video_percent"] = video_percent
                self.store.set_run(
                    current_course=current,
                    message=f"正在播放: {course.title}",
                    last_heartbeat=utc_now(),
                )
            elif saw_media and states:
                try:
                    moved = adapter.click_next_chapter()
                except ExamPending:
                    if adapter.confirm_course_complete(course):
                        return "completed"
                    return "exam_pending"
                if moved:
                    saw_media = False
                    last_position = -1.0
                    last_movement = time.monotonic()
                else:
                    break
            elif not states and adapter.has_non_video_viewer():
                raise SkipCourse("文档/PPT 等非视频课程，已跳过")
            elif time.monotonic() - started > self.settings.media_grace_seconds:
                if adapter.has_pending_exam():
                    return "exam_pending"
                raise SkipCourse("未找到视频；非视频或特殊页面，已跳过")
            time.sleep(self.settings.poll_seconds)

        exam_pending = adapter.has_pending_exam()
        deadline = time.monotonic() + self.settings.completion_confirm_seconds
        while time.monotonic() < deadline:
            self._checkpoint(adapter)
            if adapter.confirm_course_complete(course):
                return "completed"
            time.sleep(self.settings.poll_seconds)
        if exam_pending:
            return "exam_pending"
        raise SkipCourse("媒体已结束，但课程中心尚未确认完成，已跳过")
