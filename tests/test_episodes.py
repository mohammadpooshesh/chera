from __future__ import annotations

import unittest
from datetime import datetime, timezone

from chera.ingest.git_ingest import Commit
from chera.ingest.sessions import Session
from chera.core.episodes import build_episodes, build_eras, classify_why, cluster_commits


def commit(sha: str, day: int, hour: int, subject: str, body: str = "", files=None) -> Commit:
    return Commit(
        sha=sha,
        author="a",
        email="a@example.com",
        date=datetime(2026, 1, day, hour, 0, tzinfo=timezone.utc),
        subject=subject,
        body=body,
        files=files or [("M", "app.py")],
    )


class TestEpisodes(unittest.TestCase):
    def test_clusters_split_on_time_gap(self) -> None:
        commits = [
            commit("a1", 1, 10, "feat: start work on ingestion"),
            commit("a2", 1, 11, "feat: continue ingestion parser"),
            commit("a3", 2, 9, "fix: handle empty files in parser"),
        ]
        groups = cluster_commits(commits, gap_hours=6)
        self.assertEqual([len(g) for g in groups], [2, 1])

    def test_sessions_attach_by_time_overlap(self) -> None:
        commits = [commit("a1", 1, 10, "feat: build caching layer for API")]
        session_in = Session(
            id="s-in",
            path="",
            cwd="",
            start=datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc),
            end=datetime(2026, 1, 1, 10, 30, tzinfo=timezone.utc),
            first_prompt="Add caching because API is slow",
            user_messages=2,
            quotes=["Add caching because API is slow"],
        )
        session_out = Session(
            id="s-out",
            path="",
            cwd="",
            start=datetime(2026, 1, 20, 9, 0, tzinfo=timezone.utc),
            end=datetime(2026, 1, 20, 10, 0, tzinfo=timezone.utc),
            first_prompt="Unrelated later work",
            user_messages=1,
            quotes=[],
        )
        episodes = build_episodes(commits, [session_in, session_out])
        self.assertEqual(episodes[0].session_ids, ["s-in"])
        self.assertEqual(episodes[0].why["class"], "documented")

    def test_why_classes(self) -> None:
        documented = classify_why(
            [commit("a", 1, 10, "feat: add cache", body="API was slow, cache fixes it")], []
        )
        self.assertEqual(documented["class"], "documented")
        self.assertGreaterEqual(documented["confidence"], 40)
        self.assertTrue(documented["quotes"])

        hypothesis = classify_why([commit("b", 1, 10, "feat: add redis caching layer")], [])
        self.assertEqual(hypothesis["class"], "hypothesis")

        unknown = classify_why([commit("c", 1, 10, "wip")], [])
        self.assertEqual(unknown["class"], "unknown")
        self.assertLessEqual(unknown["confidence"], 15)

        anomaly = classify_why([commit("d", 1, 10, 'Revert "feat: add redis caching layer"')], [])
        self.assertEqual(anomaly["class"], "anomaly")
        self.assertTrue(anomaly["anomaly"])

    def test_eras_split_on_long_gaps(self) -> None:
        commits = [
            commit("a1", 1, 10, "feat: first burst of work here"),
            commit("a2", 25, 10, "feat: second burst after a long break"),
        ]
        episodes = build_episodes(commits, [])
        eras = build_eras(episodes, gap_days=14)
        self.assertEqual(len(eras), 2)
        self.assertEqual(eras[0]["episode_ids"], ["ep-1"])
        self.assertEqual(eras[1]["episode_ids"], ["ep-2"])


if __name__ == "__main__":
    unittest.main()
