from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from helpers import assistant_event, user_event, write_session

from chera.ingest.sessions import read_sessions, sessions_fingerprint


class TestSessions(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.claude = self.root / "claude"

    def test_reads_claude_style_session(self) -> None:
        write_session(
            self.claude,
            self.repo,
            "sess-1",
            [
                user_event("2026-01-12T08:55:00Z", "Add caching with redis because the API is slow", str(self.repo)),
                assistant_event("2026-01-12T08:56:00Z"),
                user_event("2026-01-12T09:05:00Z", "Great, also add a TTL of one hour"),
            ],
        )
        sessions = read_sessions(self.repo, claude_dir=self.claude)
        self.assertEqual(len(sessions), 1)
        session = sessions[0]
        self.assertEqual(session.id, "sess-1")
        self.assertEqual(session.user_messages, 2)
        self.assertIn("redis", session.first_prompt)
        self.assertIsNotNone(session.start)
        self.assertIsNotNone(session.end)
        self.assertLess(session.start, session.end)

    def test_skips_system_noise_and_bad_lines(self) -> None:
        path = write_session(
            self.claude,
            self.repo,
            "sess-noisy",
            [
                user_event("2026-01-01T10:00:00Z", "<command-name>clear</command-name>"),
                user_event("2026-01-01T10:01:00Z", "Caveat: local commands"),
                user_event("2026-01-01T10:02:00Z", "Build the login page with OTP support"),
            ],
        )
        path.write_text(path.read_text(encoding="utf-8") + "not json at all\n", encoding="utf-8")
        sessions = read_sessions(self.repo, claude_dir=self.claude)
        self.assertEqual(sessions[0].user_messages, 1)
        self.assertIn("OTP", sessions[0].first_prompt)

    def test_missing_dir_is_empty(self) -> None:
        self.assertEqual(read_sessions(self.repo, claude_dir=self.claude), [])
        self.assertEqual(sessions_fingerprint(self.repo, claude_dir=self.claude), [])

    def test_fingerprint_changes_when_session_grows(self) -> None:
        path = write_session(
            self.claude,
            self.repo,
            "sess-1",
            [user_event("2026-01-01T10:00:00Z", "Start building the parser module")],
        )
        import os

        os.environ["CHERA_CLAUDE_DIR"] = str(self.claude)
        try:
            first = sessions_fingerprint(self.repo)
            path.write_text(
                path.read_text(encoding="utf-8")
                + '{"type":"user","timestamp":"2026-01-01T11:00:00Z","message":{"role":"user","content":"more work now"}}\n',
                encoding="utf-8",
            )
            second = sessions_fingerprint(self.repo)
        finally:
            del os.environ["CHERA_CLAUDE_DIR"]
        self.assertNotEqual(first, second)


if __name__ == "__main__":
    unittest.main()
