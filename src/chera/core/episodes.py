"""Cluster raw evidence (commits + sessions) into episodes and eras.

An *episode* is a burst of related work: commits close together in time,
plus any agent sessions overlapping that window. Every episode carries a
``why`` block with an honesty class:

- ``documented``  — grounded in stored human/agent intent (quotes attached)
- ``hypothesis``  — inferred from commit subjects only
- ``unknown``     — no recorded reason exists (that absence is information)
- ``anomaly``     — the work undoes earlier work with no recorded reason
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from chera.ingest.git_ingest import Commit
from chera.ingest.sessions import Session

DEFAULT_GAP_HOURS = 6.0
SESSION_PAD_HOURS = 2.0
ERA_GAP_DAYS = 14

_CONVENTIONAL = re.compile(r"^(feat|fix|refactor|docs|test|chore|build|ci|perf|style)(\([^)]*\))?!?:\s*", re.I)
_KIND_MAP = {
    "feat": "feature",
    "fix": "fix",
    "refactor": "refactor",
    "perf": "refactor",
    "style": "refactor",
    "docs": "docs",
    "test": "test",
    "chore": "chore",
    "build": "chore",
    "ci": "chore",
}
_BORING_SUBJECTS = {"wip", "fix", "fixes", "update", "updates", "misc", "cleanup", "stuff", "changes"}


@dataclass
class Episode:
    id: str
    title: str
    kind: str
    start: datetime
    end: datetime
    commit_shas: list[str]
    session_ids: list[str]
    files: list[str]
    why: dict

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "kind": self.kind,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "commit_shas": self.commit_shas,
            "session_ids": self.session_ids,
            "files": self.files,
            "why": self.why,
        }


def cluster_commits(commits: list[Commit], gap_hours: float = DEFAULT_GAP_HOURS) -> list[list[Commit]]:
    groups: list[list[Commit]] = []
    current: list[Commit] = []
    for commit in commits:
        if current and (commit.date - current[-1].date).total_seconds() > gap_hours * 3600:
            groups.append(current)
            current = []
        current.append(commit)
    if current:
        groups.append(current)
    return groups


def _strip_prefix(subject: str) -> str:
    return _CONVENTIONAL.sub("", subject).strip()


def _informative(subject: str) -> bool:
    cleaned = _strip_prefix(subject).lower().strip(" .!")
    return len(cleaned) >= 15 and cleaned not in _BORING_SUBJECTS and not cleaned.startswith(("wip", "tmp"))


def make_title(commits: list[Commit]) -> str:
    for commit in commits:
        if _informative(commit.subject):
            title = _strip_prefix(commit.subject)
            break
    else:
        title = _strip_prefix(commits[0].subject) or "Untitled work"
    title = title[0].upper() + title[1:] if title else title
    return title[:72]


def infer_kind(commits: list[Commit]) -> str:
    counts: dict[str, int] = {}
    for commit in commits:
        match = _CONVENTIONAL.match(commit.subject)
        if match:
            kind = _KIND_MAP.get(match.group(1).lower(), "work")
            counts[kind] = counts.get(kind, 0) + 1
    if not counts:
        return "work"
    return max(counts, key=lambda k: counts[k])


def _clip(text: str, limit: int = 280) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


def classify_why(commits: list[Commit], sessions: list[Session]) -> dict:
    quotes: list[dict] = []
    for session in sessions:
        if session.first_prompt:
            quotes.append({"source": f"session:{session.id}", "text": _clip(session.first_prompt)})
    for commit in commits:
        body = commit.body.strip()
        if body:
            quotes.append({"source": f"commit:{commit.sha[:8]}", "text": _clip(body)})

    reverts = [commit for commit in commits if commit.is_revert]
    anomaly = bool(reverts)

    if quotes:
        why_class = "documented"
        confidence = min(90, 40 + 15 * len(quotes))
        text = quotes[0]["text"]
    elif reverts and len(reverts) == len(commits):
        why_class = "anomaly"
        confidence = 25
        text = "This episode undoes earlier work; no explicit reason was recorded."
    elif any(_informative(commit.subject) for commit in commits):
        why_class = "hypothesis"
        confidence = 35
        first = next(commit for commit in commits if _informative(commit.subject))
        text = f"Hypothesis from commit messages: {_strip_prefix(first.subject)}"
    else:
        why_class = "unknown"
        confidence = 10
        text = "No recorded reason was found for this work."

    return {
        "class": why_class,
        "confidence": confidence,
        "text": text,
        "quotes": quotes,
        "anomaly": anomaly,
        "narrated": False,
    }


def build_episodes(
    commits: list[Commit],
    sessions: list[Session],
    gap_hours: float = DEFAULT_GAP_HOURS,
    pad_hours: float = SESSION_PAD_HOURS,
) -> list[Episode]:
    episodes: list[Episode] = []
    pad = timedelta(hours=pad_hours)
    for index, group in enumerate(cluster_commits(commits, gap_hours), start=1):
        start, end = group[0].date, group[-1].date
        matched = [
            session
            for session in sessions
            if session.start is not None
            and session.end is not None
            and session.start <= end + pad
            and session.end >= start - pad
        ]
        files = sorted({path for commit in group for path in commit.paths})
        episodes.append(
            Episode(
                id=f"ep-{index}",
                title=make_title(group),
                kind=infer_kind(group),
                start=start,
                end=end,
                commit_shas=[commit.sha for commit in group],
                session_ids=[session.id for session in matched],
                files=files,
                why=classify_why(group, matched),
            )
        )
    return episodes


def build_eras(episodes: list[Episode], gap_days: int = ERA_GAP_DAYS) -> list[dict]:
    eras: list[dict] = []
    bucket: list[Episode] = []

    def flush() -> None:
        if not bucket:
            return
        index = len(eras) + 1
        start, end = bucket[0].start, bucket[-1].end
        span = start.strftime("%b %Y")
        if end.strftime("%b %Y") != span:
            span += f" \u2013 {end.strftime('%b %Y')}"
        eras.append(
            {
                "id": f"era-{index}",
                "title": f"Era {index} \u00b7 {span}",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "episode_ids": [episode.id for episode in bucket],
            }
        )

    for episode in episodes:
        if bucket and (episode.start - bucket[-1].end).days > gap_days:
            flush()
            bucket = []
        bucket.append(episode)
    flush()
    return eras
