from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

from course_assistant.server import ControlServer
from course_assistant.runner import RunnerManager


class ServerTests(unittest.TestCase):
    def test_local_api_requires_control_token(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "config.json"
            config.write_text(
                json.dumps(
                    {
                        "target_url": "https://elearning.chinatowercom.cn/new/student/#/home",
                        "course_scope": {"include_keywords": ["授权课程"]},
                    }
                ),
                encoding="utf-8",
            )
            manager = RunnerManager(config)
            server = ControlServer(("127.0.0.1", 0), manager)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(f"{base}/api/status", timeout=3) as response:
                    self.assertEqual(response.status, 200)
                    payload = json.loads(response.read())
                    self.assertIn("run", payload)
                with urllib.request.urlopen(f"{base}/", timeout=3) as response:
                    self.assertIn(b"china tower e-learning", response.read().lower())
                request = urllib.request.Request(
                    f"{base}/api/pause", data=b"", method="POST"
                )
                with self.assertRaises(urllib.error.HTTPError) as exc_info:
                    urllib.request.urlopen(request, timeout=3)
                self.assertEqual(exc_info.exception.code, 403)
                authorized = urllib.request.Request(
                    f"{base}/api/pause",
                    data=b"",
                    method="POST",
                    headers={"X-Control-Token": server.control_token},
                )
                with urllib.request.urlopen(authorized, timeout=3) as response:
                    self.assertEqual(response.status, 200)
                speed_request = urllib.request.Request(
                    f"{base}/api/speed",
                    data=json.dumps({"speed": 1.5}).encode("utf-8"),
                    method="POST",
                    headers={
                        "X-Control-Token": server.control_token,
                        "Content-Type": "application/json",
                    },
                )
                with urllib.request.urlopen(speed_request, timeout=3) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["speed"], 1.5)
                self.assertEqual(manager.settings.playback_speed, 1.5)
                saved = json.loads(config.read_text(encoding="utf-8"))
                self.assertEqual(saved["playback_speed"], 1.5)
            finally:
                server.shutdown()
                server.server_close()
                manager.close()


class TargetConfigTests(unittest.TestCase):
    def test_example_contains_public_static_selectors(self) -> None:
        config = Path(__file__).parents[1] / "config.example.json"
        raw = json.loads(config.read_text(encoding="utf-8-sig"))
        self.assertEqual(raw["course_center_url"], "https://elearning.chinatowercom.cn/new/student/#/online")
        selectors = raw["selectors"]
        self.assertIn(".course-list-grid .videoItem", selectors["course_card"])
        self.assertIn(".video-title .name", selectors["course_title"])
        self.assertIn(".video-cover .status", selectors["course_status"])
        self.assertEqual(raw["playback_speed"], 1.0)


if __name__ == "__main__":
    unittest.main()
