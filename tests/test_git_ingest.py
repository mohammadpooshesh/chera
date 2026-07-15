from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from helpers import build_sample_repo, init_repo, make_commit

from chera.ingest.git_ingest import current_files, head_sha, is_git_repo, read_commits


class TestGitIngest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_reads_commits_oldest_first_with_files(self) -> None:
        repo = build_sample_repo(self.root / "repo")
        commits = read_commits(repo)
        self.assertEqual(len(commits), 4)
        self.assertEqual(commits[0].subject, "feat: initial scaffold for demo app")
        self.assertIn(("A", "app.py"), commits[0].files)
        self.assertIn("caching hot reads", commits[2].body)
        self.assertLess(commits[0].date, commits[-1].date)
        # deletion shows up with D status
        self.assertIn(("D", "cache.py"), commits[3].files)

    def test_since_sha_returns_only_new_commits(self) -> None:
        repo = build_sample_repo(self.root / "repo")
        commits = read_commits(repo)
        newer = read_commits(repo, since_sha=commits[1].sha)
        self.assertEqual([c.sha for c in newer], [c.sha for c in commits[2:]])

    def test_empty_repo_returns_no_commits(self) -> None:
        repo = init_repo(self.root / "empty")
        self.assertEqual(read_commits(repo), [])
        self.assertIsNone(head_sha(repo))
        self.assertTrue(is_git_repo(repo))

    def test_not_a_repo(self) -> None:
        plain = self.root / "plain"
        plain.mkdir()
        self.assertFalse(is_git_repo(plain))

    def test_current_files_tracks_deletions(self) -> None:
        repo = build_sample_repo(self.root / "repo")
        files = current_files(repo)
        self.assertIn("memcache.py", files)
        self.assertNotIn("cache.py", files)

    def test_multiline_body_is_preserved(self) -> None:
        repo = init_repo(self.root / "body")
        make_commit(
            repo,
            {"a.txt": "x"},
            "feat: thing\n\nline one\n\nline two after blank",
            "2026-03-01T08:00:00+00:00",
        )
        commits = read_commits(repo)
        self.assertIn("line one", commits[0].body)
        self.assertIn("line two after blank", commits[0].body)


if __name__ == "__main__":
    unittest.main()
