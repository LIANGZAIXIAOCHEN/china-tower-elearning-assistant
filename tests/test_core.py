from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from course_assistant.browser import ExamPending, SkipCourse
from course_assistant.config import ConfigError, CourseScope, Settings, load_settings
from course_assistant.control import Control
from course_assistant.models import Course, MediaState, learning_state
from course_assistant.runner import RunnerManager
from course_assistant.store import StateStore


class ModelAndScopeTests(unittest.TestCase):
    def test_learning_state_requires_explicit_text(self) -> None:
        self.assertEqual(learning_state("已完成"), "completed")
        self.assertEqual(learning_state("学习进度 100%"), "completed")
        self.assertEqual(learning_state("未完成 30%"), "pending")
        self.assertEqual(learning_state("学习中"), "pending")
        self.assertEqual(learning_state("课程简介"), "unknown")

    def test_scope_is_allowlist_and_exclusion_wins(self) -> None:
        scope = CourseScope(include_keywords=["安全"], exclude_keywords=["考试"])
        self.assertTrue(scope.allows("安全培训"))
        self.assertFalse(scope.allows("安全培训考试"))
        self.assertFalse(scope.allows("其他课程"))
        with self.assertRaises(ConfigError):
            CourseScope().validate_execution()

    def test_target_host_must_be_explicitly_allowed(self) -> None:
        with self.assertRaises(ConfigError):
            Settings.from_dict({"target_url": "https://example.com/course"})


class StoreTests(unittest.TestCase):
    def test_completion_survives_restart(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = StateStore(Path(directory))
            course = Course("id:1", "课程一", "学习中", progress=50)
            store.start_run()
            store.mark_course(course, "completed", "平台已确认", 100)
            restored = StateStore(Path(directory))
            self.assertTrue(restored.is_completed("id:1"))
            self.assertEqual(restored.snapshot()["courses"]["id:1"]["page_status"], "学习中")


class FakeAdapter:
    instances: list["FakeAdapter"] = []
    block_first_course = False
    first_course_exam = False
    first_course_skip = False
    first_course_unconfirmed = False

    def __init__(self, settings: Settings, base_dir: Path) -> None:
        self.settings = settings
        self.courses = [
            Course("id:done", "已完成课程", "已完成"),
            Course("id:1", "安全课程一", "未完成 20%", progress=20),
            Course("id:2", "安全课程二", "学习中 60%", progress=60),
            Course("id:other", "范围外课程", "未完成"),
        ]
        self.platform_completed = {"id:done"}
        self.opened: list[str] = []
        self.current: Course | None = None
        self.media_calls: dict[str, int] = {}
        self.blocked = self.block_first_course
        self.pause_calls = 0
        self.instances.append(self)

    def __enter__(self) -> "FakeAdapter":
        return self

    def __exit__(self, *args: object) -> None:
        return

    def goto_home(self) -> None:
        return

    def login_state(self) -> bool:
        return True

    def open_course_center(self) -> None:
        return

    def list_courses(self) -> list[Course]:
        result = []
        for course in self.courses:
            if course.key in self.platform_completed:
                course.status = "已完成"
                course.progress = 100
            result.append(course)
        return result

    def open_course(self, course: Course) -> None:
        self.current = course
        self.opened.append(course.key)

    def detect_blocker(self) -> str:
        if self.blocked:
            self.blocked = False
            return "验证码"
        return ""

    def media_states(self) -> list[MediaState]:
        assert self.current is not None
        count = self.media_calls.get(self.current.key, 0)
        self.media_calls[self.current.key] = count + 1
        if count == 0:
            return [MediaState(1, 100, False, False, 4, 1)]
        if not (
            (self.first_course_exam or self.first_course_skip or self.first_course_unconfirmed)
            and self.current.key == "id:1"
        ):
            self.platform_completed.add(self.current.key)
        return [MediaState(100, 100, False, True, 4, 1)]

    def play_first(self) -> None:
        return

    def set_playback_speed(self, speed: float) -> bool:
        return True

    def page_alive(self) -> bool:
        return True

    def recover_after_wake(self, course: Course) -> None:
        self.opened.append(f"recover:{course.key}")

    def next_course_page(self) -> bool:
        return False

    def pause_media(self) -> None:
        self.pause_calls += 1

    def click_next_chapter(self) -> bool:
        if self.current and self.current.key == "id:1":
            if self.first_course_exam:
                raise ExamPending("exam pending")
            if self.first_course_skip:
                raise SkipCourse("non video")
        return False

    def has_pending_exam(self) -> bool:
        return bool(self.first_course_exam and self.current and self.current.key == "id:1")

    def has_non_video_viewer(self) -> bool:
        return False

    def confirm_course_complete(self, course: Course) -> bool:
        return course.key in self.platform_completed

    def save_error_artifacts(self) -> str:
        return ""


class RunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeAdapter.instances = []
        FakeAdapter.block_first_course = False
        FakeAdapter.first_course_exam = False
        FakeAdapter.first_course_skip = False
        FakeAdapter.first_course_unconfirmed = False
        self.directory = tempfile.TemporaryDirectory()
        self.base = Path(self.directory.name)
        self.config = self.base / "config.json"
        self.config.write_text(
            json.dumps(
                {
                    "target_url": "https://elearning.chinatowercom.cn/new/student/#/home",
                    "poll_seconds": 0.01,
                    "media_grace_seconds": 0.1,
                    "stall_seconds": 1,
                    "max_course_seconds": 5,
                    "completion_confirm_seconds": 0.2,
                    "prevent_system_sleep": False,
                    "wake_gap_seconds": 120,
                    "course_scope": {"include_keywords": ["安全"], "max_courses": 20},
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_order_scope_and_no_repeat_on_second_run(self) -> None:
        manager = RunnerManager(self.config, adapter_factory=FakeAdapter)
        self.addCleanup(manager.close)
        manager._worker()
        state = manager.store.snapshot()
        self.assertEqual(state["run"]["status"], "completed")
        self.assertEqual(state["run"]["completed_this_run"], 2)
        self.assertEqual(FakeAdapter.instances[-1].opened, ["id:1", "id:2"])
        manager.store.start_run()
        manager._worker()
        self.assertEqual(FakeAdapter.instances[-1].opened, [])
        self.assertEqual(manager.store.snapshot()["run"]["completed_this_run"], 0)
        manager.close()

    def test_exam_is_marked_pending_and_next_course_processed(self) -> None:
        FakeAdapter.first_course_exam = True
        manager = RunnerManager(self.config, adapter_factory=FakeAdapter)
        self.addCleanup(manager.close)
        manager._worker()
        state = manager.store.snapshot()
        self.assertEqual(state["courses"]["id:1"]["status"], "exam_pending")
        self.assertEqual(state["courses"]["id:2"]["status"], "completed")
        self.assertEqual(state["run"]["completed_this_run"], 1)
        manager.store.start_run()
        manager._worker()
        self.assertEqual(manager.store.snapshot()["courses"]["id:1"]["status"], "exam_pending")
        manager.close()

    def test_non_video_is_skipped_and_next_course_processed(self) -> None:
        FakeAdapter.first_course_skip = True
        manager = RunnerManager(self.config, adapter_factory=FakeAdapter)
        self.addCleanup(manager.close)
        manager._worker()
        state = manager.store.snapshot()
        self.assertEqual(state["courses"]["id:1"]["status"], "skipped")
        self.assertEqual(state["courses"]["id:2"]["status"], "completed")
        manager.store.start_run()
        manager._worker()
        self.assertEqual(manager.store.snapshot()["courses"]["id:1"]["status"], "skipped")
        manager.close()

    def test_unconfirmed_completion_is_skipped_and_next_course_processed(self) -> None:
        FakeAdapter.first_course_unconfirmed = True
        manager = RunnerManager(self.config, adapter_factory=FakeAdapter)
        self.addCleanup(manager.close)
        manager._worker()
        state = manager.store.snapshot()
        self.assertEqual(state["courses"]["id:1"]["status"], "skipped")
        self.assertEqual(state["courses"]["id:2"]["status"], "completed")
        manager.close()

    def test_attention_pauses_then_resume_finishes(self) -> None:
        FakeAdapter.block_first_course = True
        manager = RunnerManager(self.config, adapter_factory=FakeAdapter)
        self.addCleanup(manager.close)
        manager.start()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            snapshot = manager.store.snapshot()
            if (
                snapshot["run"]["status"] == "needs_attention"
                and manager.control.pause_requested
            ):
                break
            time.sleep(0.02)
        self.assertEqual(manager.store.snapshot()["run"]["status"], "needs_attention")
        manager.resume()
        manager._thread.join(timeout=3)
        self.assertFalse(manager.active)
        self.assertEqual(manager.store.snapshot()["run"]["status"], "completed")
        self.assertGreaterEqual(FakeAdapter.instances[-1].pause_calls, 1)
        manager.close()


class ControlTests(unittest.TestCase):
    def test_pause_resume_stop_and_login(self) -> None:
        control = Control()
        control.pause()
        self.assertTrue(control.pause_requested)
        control.resume()
        self.assertFalse(control.pause_requested)
        control.confirm_login()
        self.assertTrue(control.login_confirmed)
        control.stop()
        self.assertTrue(control.stop_requested)


if __name__ == "__main__":
    unittest.main()
