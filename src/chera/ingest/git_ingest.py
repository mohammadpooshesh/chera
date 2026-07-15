"""Read commit history from a local git repository (no third-party deps)."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from chera.errors import CheraError

RECORD_SEP = "\x1e"
FIELD_SEP = "\x1f"
BODY_END = "__CHERA_END_BODY__"


class GitError(CheraError):
    """Raised when a git command fails."""


def parse_date(value: str) -> datetime:
    """Parse an ISO-8601 date and normalize it to UTC (aware)."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class Commit:
    sha: str
    author: str
    email: str
    date: datetime
    subject: str
    body: str
    files: list[tuple[str, str]] = field(default_factory=list)  # (status, path)

    @property
    def paths(self) -> list[str]:
        return [path for _, path in self.files]

    @property
    def is_revert(self) -> bool:
        return self.subject.lower().startswith("revert")

    def to_dict(self) -> dict:
        return {
            "sha": self.sha,
            "author": self.author,
            "email": self.email,
            "date": self.date.isoformat(),
            "subject": self.subject,
            "body": self.body,
            "files": [list(item) for item in self.files],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Commit":
        return cls(
            sha=data["sha"],
            author=data.get("author", ""),
            email=data.get("email", ""),
            date=parse_date(data["date"]),
            subject=data.get("subject", ""),
            body=data.get("body", ""),
            files=[tuple(item) for item in data.get("files", [])],
        )


def _run_git(repo: Path, *args: str) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as exc:  # pragma: no cover - git missing entirely
        raise GitError("git executable not found on PATH") from exc
    if proc.returncode != 0:
        raise GitError(proc.stderr.strip() or f"git {' '.join(args)} failed")
    return proc.stdout


def is_git_repo(repo: Path) -> bool:
    try:
        return _run_git(repo, "rev-parse", "--is-inside-work-tree").strip() == "true"
    except GitError:
        return False


def head_sha(repo: Path) -> str | None:
    try:
        return _run_git(repo, "rev-parse", "HEAD").strip()
    except GitError:
        return None


def current_files(repo: Path) -> set[str]:
    try:
        out = _run_git(repo, "ls-files")
    except GitError:
        return set()
    return {line.strip() for line in out.splitlines() if line.strip()}


def _parse_name_status(chunk: str) -> list[tuple[str, str]]:
    files: list[tuple[str, str]] = []
    for line in chunk.splitlines():
        line = line.rstrip()
        if not line or "\t" not in line:
            continue
        parts = line.split("\t")
        status = parts[0][:1].upper()
        # For renames/copies (R100, C75) the last column is the new path.
        path = parts[-1].strip()
        if status and path:
            files.append((status, path))
    return files


def read_commits(repo: Path, since_sha: str | None = None) -> list[Commit]:
    """Return commits oldest-first. When ``since_sha`` is given, only newer commits."""
    fmt = FIELD_SEP.join(["%H", "%an", "%ae", "%aI", "%s", "%b"]) + FIELD_SEP + BODY_END
    rev_range = f"{since_sha}..HEAD" if since_sha else "HEAD"
    try:
        out = _run_git(
            repo,
            "log",
            rev_range,
            "--reverse",
            "--name-status",
            f"--pretty=format:{RECORD_SEP}{fmt}",
        )
    except GitError as exc:
        message = str(exc).lower()
        if "unknown revision" in message or "ambiguous argument" in message or "bad revision" in message:
            return []  # repository without commits (or unknown since-sha)
        raise

    commits: list[Commit] = []
    for record in out.split(RECORD_SEP):
        if not record.strip():
            continue
        fields = record.split(FIELD_SEP)
        if len(fields) < 7:
            continue
        sha, author, email, date_str, subject, body = fields[0], fields[1], fields[2], fields[3], fields[4], fields[5]
        tail = fields[6]
        name_status = tail[len(BODY_END):] if tail.startswith(BODY_END) else tail
        commits.append(
            Commit(
                sha=sha.strip(),
                author=author.strip(),
                email=email.strip(),
                date=parse_date(date_str.strip()),
                subject=subject.strip(),
                body=body.strip(),
                files=_parse_name_status(name_status),
            )
        )
    return commits
