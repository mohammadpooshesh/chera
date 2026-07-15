"""Shared test helpers: build deterministic git repos and session fixtures."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


def run_git(repo: Path, *args: str, env: dict | None = None) -> str:
    merged = {**os.environ, **(env or {})}
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=merged,
        check=True,
    )
    return proc.stdout


def init_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    run_git(path, "init", "-q", "-b", "main")
    run_git(path, "config", "user.email", "test@example.com")
    run_git(path, "config", "user.name", "Test User")
    run_git(path, "config", "commit.gpgsign", "false")
    return path


def make_commit(
    repo: Path,
    files: dict[str, str | None],
    message: str,
    date_iso: str,
) -> str:
    """Create/update/delete files and commit at a deterministic time.

    A value of ``None`` deletes the file.
    """
    for name, content in files.items():
        target = repo / name
        if content is None:
            target.unlink(missing_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
    run_git(repo, "add", "-A")
    env = {"GIT_AUTHOR_DATE": date_iso, "GIT_COMMITTER_DATE": date_iso}
    run_git(repo, "commit", "-q", "-m", message, "--allow-empty", env=env)
    return run_git(repo, "rev-parse", "HEAD").strip()


def write_session(
    claude_dir: Path,
    repo_root: Path,
    session_id: str,
    events: list[dict],
) -> Path:
    """Write a Claude-Code-style JSONL session for the given repo."""
    munged = str(repo_root.resolve()).replace("/", "-")
    directory = claude_dir / "projects" / munged
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{session_id}.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event) + "\n")
    return path


def user_event(timestamp: str, text: str, cwd: str = "") -> dict:
    return {
        "type": "user",
        "timestamp": timestamp,
        "cwd": cwd,
        "message": {"role": "user", "content": text},
    }


def assistant_event(timestamp: str, text: str = "ok") -> dict:
    return {
        "type": "assistant",
        "timestamp": timestamp,
        "message": {"role": "assistant", "content": [{"type": "text", "text": text}]},
    }


def build_sample_repo(root: Path) -> Path:
    """A small but realistic repo: 3 episodes, one file later deleted."""
    repo = init_repo(root)
    make_commit(
        repo,
        {"app.py": "print('hello')\n", "README.md": "# demo\n"},
        "feat: initial scaffold for demo app",
        "2026-01-05T10:00:00+00:00",
    )
    make_commit(
        repo,
        {"app.py": "print('hello v2')\n"},
        "feat: add greeting output\n\nWe need a friendly greeting for first-time users.",
        "2026-01-05T10:40:00+00:00",
    )
    make_commit(
        repo,
        {"cache.py": "REDIS_URL = 'redis://localhost'\n"},
        "feat: add redis caching layer\n\nAPI latency was 900ms; caching hot reads in redis "
        "brings it under 100ms.",
        "2026-01-12T09:00:00+00:00",
    )
    make_commit(
        repo,
        {"cache.py": None, "memcache.py": "BACKEND = 'memcached'\n"},
        "refactor: replace redis with memcached",
        "2026-02-20T14:00:00+00:00",
    )
    return repo
