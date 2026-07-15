from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from helpers import build_sample_repo

from chera.cli import main
from chera.core.store import scan
from chera.learn import build_learn, build_report


class TestCli(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = build_sample_repo(Path(self.tmp.name) / "repo")

    def _run(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_scan_then_timeline(self) -> None:
        code, out, _ = self._run("scan", "--path", str(self.repo))
        self.assertEqual(code, 0)
        self.assertIn("episodes", out)

        code, out, _ = self._run("timeline", "--path", str(self.repo), "--depth", "decision")
        self.assertEqual(code, 0)
        self.assertIn("Era 1", out)
        self.assertIn("ep-1", out)
        self.assertIn("dec-", out)

    def test_timeline_filters(self) -> None:
        self._run("scan", "--path", str(self.repo))
        code, out, _ = self._run("timeline", "--path", str(self.repo), "--since", "2026-02-01")
        self.assertEqual(code, 0)
        self.assertIn("memcached", out.lower())
        self.assertNotIn("initial scaffold", out.lower())

    def test_ask_found_and_not_found_exit_codes(self) -> None:
        self._run("scan", "--path", str(self.repo))
        code, out, _ = self._run("ask", "--path", str(self.repo), "why", "redis")
        self.assertEqual(code, 0)
        self.assertIn("redis", out.lower())
        code, out, _ = self._run("why", "--path", str(self.repo), "zeppelin", "quantum")
        self.assertEqual(code, 2)

    def test_learn_and_report_outputs(self) -> None:
        self._run("scan", "--path", str(self.repo))
        code, out, _ = self._run("learn", "--path", str(self.repo))
        self.assertEqual(code, 0)
        learn_dir = self.repo / ".chera" / "learn"
        chapters = sorted(p.name for p in learn_dir.glob("*.md"))
        self.assertIn("00-overview.md", chapters)
        self.assertIn("01-story.md", chapters)

        code, out, _ = self._run("report", "--path", str(self.repo))
        self.assertEqual(code, 0)
        report = (self.repo / ".chera" / "report.md").read_text(encoding="utf-8")
        self.assertIn("Overview", report)
        self.assertIn("The Story", report)

    def test_commands_fail_gracefully_without_twin(self) -> None:
        code, _, err = self._run("timeline", "--path", str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn("chera scan", err)


class TestLearnContent(unittest.TestCase):
    def test_learn_marks_dead_decisions_and_unknowns_honestly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = build_sample_repo(Path(tmp) / "repo")
            twin = scan(repo)
            chapters = build_learn(twin)
            overview = chapters["00-overview.md"]
            self.assertIn("Dead (fully removed later): **1**", overview)
            story = chapters["01-story.md"]
            self.assertIn("redis", story.lower())
            report = build_report(twin)
            self.assertIn("Domain:", report)


if __name__ == "__main__":
    unittest.main()
