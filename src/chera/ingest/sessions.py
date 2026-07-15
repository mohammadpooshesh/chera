"""Read coding-agent sessions (Claude Code JSONL format) for a repository.

Claude Code stores sessions under ``~/.claude/projects/<munged-cwd>/*.jsonl``
where the munged directory name is the project path with separators replaced
by dashes. This module is written as an adapter so new agent formats can be
added without touching the rest of the pipeline.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from chera.ingest.git_ingest import parse_date

MAX_QUOTE_CHARS = 280
MAX_QUOTES_PER_SESSION = 3


@dataclass
class Session:
    id: str
    path: str
    cwd: str
    start: datetime | None
    end: datetime | None
    first_prompt: str
    user_messages: int
    quotes: list[str]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "path": self.path,
            "cwd": self.cwd,
            "start": self.start.isoformat() if self.start else None,
            "end": self.end.isoformat() if self.end else None,
            "first_prompt": self.first_prompt,
            "user_messages": self.user_messages,
            "quotes": self.quotes,
        }


def _munge_candidates(repo_root: Path) -> list[str]:
    resolved = str(repo_root.resolve())
    slash_only = resolved.replace("/", "-").replace("\\", "-")
    slash_and_dots = slash_only.replace(".", "-").replace("_", "-")
    candidates = [slash_only]
    if slash_and_dots != slash_only:
        candidates.append(slash_and_dots)
    return candidates


def sessions_dir_for(repo_root: Path, claude_dir: Path | None = None) -> Path | None:
    """Locate the sessions directory for this repo, or None when absent."""
    env_dir = os.environ.get("CHERA_SESSIONS_DIR")
    if env_dir:
        path = Path(env_dir)
        return path if path.is_dir() else None
    base = claude_dir or Path(os.environ.get("CHERA_CLAUDE_DIR", Path.home() / ".claude"))
    projects = base / "projects"
    if not projects.is_dir():
        return None
    for candidate in _munge_candidates(repo_root):
        path = projects / candidate
        if path.is_dir():
            return path
    return None


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text = str(block.get("text", "")).strip()
                if text:
                    parts.append(text)
        return "\n".join(parts).strip()
    return ""


def _is_human_text(text: str) -> bool:
    if not text or len(text) < 8:
        return False
    lowered = text.lstrip()
    if lowered.startswith("<") or lowered.startswith("Caveat:"):
        return False
    return True


def _clip(text: str) -> str:
    text = " ".join(text.split())
    if len(text) > MAX_QUOTE_CHARS:
        return text[: MAX_QUOTE_CHARS - 1] + "\u2026"
    return text


def parse_session_file(path: Path) -> Session | None:
    start: datetime | None = None
    end: datetime | None = None
    cwd = ""
    first_prompt = ""
    quotes: list[str] = []
    user_messages = 0

    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue

        timestamp = record.get("timestamp")
        if isinstance(timestamp, str):
            try:
                moment = parse_date(timestamp)
            except ValueError:
                moment = None
            if moment is not None:
                start = moment if start is None or moment < start else start
                end = moment if end is None or moment > end else end

        if not cwd and isinstance(record.get("cwd"), str):
            cwd = record["cwd"]

        if record.get("type") != "user":
            continue
        message = record.get("message")
        if not isinstance(message, dict):
            continue
        text = _content_text(message.get("content"))
        if not _is_human_text(text):
            continue
        user_messages += 1
        if not first_prompt:
            first_prompt = _clip(text)
        if len(quotes) < MAX_QUOTES_PER_SESSION:
            quotes.append(_clip(text))

    if user_messages == 0 and start is None:
        return None
    return Session(
        id=path.stem,
        path=str(path),
        cwd=cwd,
        start=start,
        end=end,
        first_prompt=first_prompt,
        user_messages=user_messages,
        quotes=quotes,
    )


def read_sessions(repo_root: Path, claude_dir: Path | None = None) -> list[Session]:
    directory = sessions_dir_for(repo_root, claude_dir)
    if directory is None:
        return []
    sessions = []
    for file in sorted(directory.glob("*.jsonl")):
        session = parse_session_file(file)
        if session is not None:
            sessions.append(session)
    sessions.sort(key=lambda s: (s.start is None, s.start))
    return sessions


def sessions_fingerprint(repo_root: Path, claude_dir: Path | None = None) -> list[list]:
    """A cheap change-detection fingerprint of the sessions directory."""
    directory = sessions_dir_for(repo_root, claude_dir)
    if directory is None:
        return []
    fingerprint = []
    for file in sorted(directory.glob("*.jsonl")):
        try:
            stat = file.stat()
        except OSError:
            continue
        fingerprint.append([file.name, int(stat.st_mtime), stat.st_size])
    return fingerprint
