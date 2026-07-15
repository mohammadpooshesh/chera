from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from helpers import build_sample_repo, make_commit

from chera.core.store import load_twin, scan
from chera.watch import check_once, watch


class TestWatch(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = build_sample_repo(Path(self.tmp.name) / "repo")

    def test_check_once_scans_fresh_repo_then_stays_quiet(self) -> None:
        self.assertTrue(check_once(self.repo))  # first scan
        self.assertFalse(check_once(self.repo))  # nothing changed

    def test_check_once_picks_up_new_commit(self) -> None:
        scan(self.repo)
        make_commit(
            self.repo,
            {"worker.py": "JOBS = []\n"},
            "feat: add background worker queue",
            "2026-03-10T12:00:00+00:00",
        )
        self.assertTrue(check_once(self.repo))
        twin = load_twin(self.repo)
        self.assertEqual(twin["project"]["commit_count"], 5)

    def test_watch_iterations_reports_updates(self) -> None:
        updates = watch(self.repo, interval=0.01, iterations=2)
        self.assertEqual(updates, 1)  # first iteration scans, second sees no change


if __name__ == "__main__":
    unittest.main()
