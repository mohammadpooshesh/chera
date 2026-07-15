from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from helpers import build_sample_repo, make_commit, user_event, write_session

from chera.core.store import load_twin, needs_rescan, scan, save_twin
from chera.errors import CheraError


class TestScanAndDecisions(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = build_sample_repo(self.root / "repo")

    def test_scan_builds_and_persists_twin(self) -> None:
        twin = scan(self.repo)
        self.assertEqual(twin["project"]["commit_count"], 4)
        self.assertEqual(len(twin["episodes"]), 3)
        self.assertEqual(len(twin["decisions"]), 3)
        reloaded = load_twin(self.repo)
        self.assertEqual(reloaded["project"]["head"], twin["project"]["head"])

    def test_status_now_detects_dead_and_supersedes(self) -> None:
        twin = scan(self.repo)
        redis_decision = next(d for d in twin["decisions"] if "redis" in d["title"].lower())
        self.assertEqual(redis_decision["status_now"], "dead")
        replacement = next(d for d in twin["decisions"] if "memcached" in d["title"].lower())
        self.assertEqual(replacement["status_now"], "active")
        targets = [edge["target"] for edge in replacement["edges"] if edge["type"] == "supersedes"]
        self.assertIn(redis_decision["id"], targets)

    def test_scan_uses_sessions_when_present(self) -> None:
        claude = self.root / "claude"
        write_session(
            claude,
            self.repo,
            "sess-redis",
            [user_event("2026-01-12T08:55:00Z", "Add redis caching, the API takes 900ms", str(self.repo))],
        )
        import os

        os.environ["CHERA_CLAUDE_DIR"] = str(claude)
        try:
            twin = scan(self.repo)
        finally:
            del os.environ["CHERA_CLAUDE_DIR"]
        self.assertEqual(twin["project"]["session_count"], 1)
        redis_episode = next(e for e in twin["episodes"] if "redis" in e["title"].lower())
        self.assertIn("sess-redis", redis_episode["session_ids"])

    def test_narration_carry_over_and_needs_rescan(self) -> None:
        twin = scan(self.repo)
        self.assertFalse(needs_rescan(self.repo))

        # Simulate an LLM-narrated episode, then add a new commit.
        twin["episodes"][0]["why"]["text"] = "NARRATED: scaffold explained."
        twin["episodes"][0]["why"]["narrated"] = True
        save_twin(self.repo, twin)

        make_commit(
            self.repo,
            {"api.py": "ROUTES = []\n"},
            "feat: expose http api for the twin",
            "2026-03-01T09:00:00+00:00",
        )
        self.assertTrue(needs_rescan(self.repo))
        updated = scan(self.repo)
        self.assertEqual(updated["project"]["commit_count"], 5)
        self.assertEqual(len(updated["episodes"]), 4)
        self.assertEqual(updated["episodes"][0]["why"]["text"], "NARRATED: scaffold explained.")
        self.assertFalse(needs_rescan(self.repo))

    def test_scan_outside_git_repo_raises_friendly_error(self) -> None:
        plain = self.root / "plain"
        plain.mkdir()
        with self.assertRaises(CheraError):
            scan(plain)


if __name__ == "__main__":
    unittest.main()
