from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from helpers import build_sample_repo

from chera.core.store import scan
from chera.server import create_server


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = build_sample_repo(Path(cls.tmp.name) / "repo")
        scan(cls.repo)
        cls.server = create_server(cls.repo, port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def _get(self, path: str) -> tuple[int, dict | str]:
        url = f"http://127.0.0.1:{self.port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=10) as response:
                body = response.read().decode("utf-8")
                status = response.status
        except urllib.error.HTTPError as error:  # type: ignore[attr-defined]
            body = error.read().decode("utf-8")
            status = error.code
        if body.lstrip().startswith(("{", "[")):
            return status, json.loads(body)
        return status, body

    def test_serves_ui_html(self) -> None:
        status, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("chera", body)
        self.assertIn("Time-travel", body)

    def test_api_twin(self) -> None:
        status, twin = self._get("/api/twin")
        self.assertEqual(status, 200)
        self.assertEqual(twin["project"]["commit_count"], 4)
        self.assertEqual(len(twin["episodes"]), 3)

    def test_api_status(self) -> None:
        status, payload = self._get("/api/status")
        self.assertEqual(status, 200)
        self.assertTrue(payload["ready"])
        self.assertEqual(payload["commit_count"], 4)

    def test_api_ask_found_and_not_found(self) -> None:
        status, found = self._get("/api/ask?q=why%20redis")
        self.assertEqual(status, 200)
        self.assertTrue(found["found"])
        status, missing = self._get("/api/ask?q=zeppelin%20quantum%20telescope")
        self.assertEqual(status, 200)
        self.assertFalse(missing["found"])
        status, bad = self._get("/api/ask")
        self.assertEqual(status, 400)

    def test_unknown_route_is_404(self) -> None:
        status, _ = self._get("/api/nope")
        self.assertEqual(status, 404)


class TestServerWithoutTwin(unittest.TestCase):
    def test_twin_missing_returns_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            server = create_server(Path(tmp), port=0)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                request = urllib.request.Request(f"http://127.0.0.1:{port}/api/twin")
                try:
                    with urllib.request.urlopen(request, timeout=10) as response:
                        status = response.status
                except urllib.error.HTTPError as error:  # type: ignore[attr-defined]
                    status = error.code
                self.assertEqual(status, 404)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
