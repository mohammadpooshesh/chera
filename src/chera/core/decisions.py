"""Derive decision nodes from episodes and check their present-day status.

Every decision is evidence-first: it always points back to the commits,
sessions, and files it was derived from. ``status_now`` records whether the
work still exists in the current tree: ``active``, ``partial``, or ``dead``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from chera.core.episodes import Episode
from chera.ingest.git_ingest import Commit

SUPERSEDE_OVERLAP = 0.5


@dataclass
class Decision:
    id: str
    title: str
    episode_id: str
    why: dict
    evidence: dict
    files: list[str]
    status_now: str
    edges: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "episode_id": self.episode_id,
            "why": self.why,
            "evidence": self.evidence,
            "files": self.files,
            "status_now": self.status_now,
            "edges": self.edges,
        }


def _status_for(files: list[str], current: set[str]) -> str:
    if not files:
        return "active"
    present = sum(1 for path in files if path in current)
    if present == len(files):
        return "active"
    if present == 0:
        return "dead"
    return "partial"


def _surviving_files(episode: Episode, commits_by_sha: dict[str, Commit]) -> list[str]:
    """Files the episode intended to leave in the tree.

    A file whose *final* action within the episode was a deletion was removed
    on purpose, so it must not count against the decision's liveness.
    """
    final_status: dict[str, str] = {}
    for sha in episode.commit_shas:
        commit = commits_by_sha.get(sha)
        if commit is None:
            continue
        for status, path in commit.files:
            final_status[path] = status
    return [path for path, status in final_status.items() if not status.startswith("D")]


def build_decisions(
    episodes: list[Episode],
    commits_by_sha: dict[str, Commit],
    current: set[str],
) -> list[Decision]:
    decisions: list[Decision] = []
    for episode in episodes:
        commit_evidence = []
        for sha in episode.commit_shas:
            commit = commits_by_sha.get(sha)
            if commit is not None:
                commit_evidence.append(
                    {"sha": commit.sha, "subject": commit.subject, "date": commit.date.isoformat()}
                )
        decisions.append(
            Decision(
                id=f"dec-{len(decisions) + 1:04d}",
                title=episode.title,
                episode_id=episode.id,
                why=episode.why,
                evidence={
                    "commits": commit_evidence,
                    "sessions": list(episode.session_ids),
                    "files": list(episode.files),
                },
                files=list(episode.files),
                status_now=_status_for(_surviving_files(episode, commits_by_sha), current),
                edges=[],
            )
        )

    # Link later decisions that rewrite most of an earlier decision's files.
    for later_index in range(len(decisions)):
        later = decisions[later_index]
        later_files = set(later.files)
        for earlier_index in range(later_index):
            earlier = decisions[earlier_index]
            earlier_files = set(earlier.files)
            if not earlier_files:
                continue
            overlap = len(earlier_files & later_files) / len(earlier_files)
            if overlap >= SUPERSEDE_OVERLAP:
                later.edges.append({"type": "supersedes", "target": earlier.id})
    return decisions
