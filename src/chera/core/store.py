"""Build, persist, and incrementally refresh the project twin.

The twin is a single JSON document under ``.chera/twin.json``. Rebuilding the
structure from local evidence is cheap; what is expensive is LLM narration.
So the scan is *narration-incremental*: episodes whose evidence has not
changed keep their previously narrated text.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from chera import __version__
from chera.core.decisions import build_decisions
from chera.core.episodes import build_episodes, build_eras
from chera.errors import CheraError
from chera.ingest.git_ingest import current_files, head_sha, is_git_repo, read_commits
from chera.ingest.sessions import read_sessions, sessions_fingerprint

TWIN_DIR = ".chera"
TWIN_FILE = "twin.json"


def twin_path(root: Path) -> Path:
    return Path(root) / TWIN_DIR / TWIN_FILE


def load_twin(root: Path) -> dict | None:
    path = twin_path(root)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_twin(root: Path, twin: dict) -> Path:
    path = twin_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(twin, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def build_twin(root: Path, commits, sessions) -> dict:
    episodes = build_episodes(commits, sessions)
    eras = build_eras(episodes)
    current = current_files(root)
    commits_by_sha = {commit.sha: commit for commit in commits}
    decisions = build_decisions(episodes, commits_by_sha, current)
    return {
        "version": 1,
        "generator": f"chera {__version__}",
        "project": {
            "name": Path(root).name,
            "root": str(root),
            "scanned_at": datetime.now(timezone.utc).isoformat(),
            "head": head_sha(root),
            "commit_count": len(commits),
            "session_count": len(sessions),
            "files_now": len(current),
            "sessions_fingerprint": sessions_fingerprint(root),
        },
        "eras": eras,
        "episodes": [episode.to_dict() for episode in episodes],
        "decisions": [decision.to_dict() for decision in decisions],
        "commits": [commit.to_dict() for commit in commits],
        "sessions": [session.to_dict() for session in sessions],
    }


def _carry_over_narration(old_twin: dict, new_twin: dict) -> None:
    """Keep narrated why-text for episodes whose evidence did not change."""
    old_by_signature = {}
    for episode in old_twin.get("episodes", []):
        signature = (tuple(episode.get("commit_shas", [])), tuple(episode.get("session_ids", [])))
        old_by_signature[signature] = episode
    for episode in new_twin.get("episodes", []):
        signature = (tuple(episode.get("commit_shas", [])), tuple(episode.get("session_ids", [])))
        old_episode = old_by_signature.get(signature)
        if old_episode and old_episode.get("why", {}).get("narrated"):
            episode["why"] = old_episode["why"]
    # Decisions mirror episode why-blocks.
    episodes_by_id = {episode["id"]: episode for episode in new_twin.get("episodes", [])}
    for decision in new_twin.get("decisions", []):
        episode = episodes_by_id.get(decision.get("episode_id"))
        if episode:
            decision["why"] = episode["why"]


def needs_rescan(root: Path) -> bool:
    """Cheap freshness check used by watch mode."""
    root = Path(root).resolve()
    old = load_twin(root)
    if old is None:
        return True
    project = old.get("project", {})
    if project.get("head") != head_sha(root):
        return True
    return project.get("sessions_fingerprint", []) != sessions_fingerprint(root)


def scan(root: Path, narrate: bool = False, llm=None) -> dict:
    """Full pipeline: ingest -> episodes -> decisions -> twin -> save."""
    root = Path(root).resolve()
    if not is_git_repo(root):
        raise CheraError(
            f"{root} is not a git repository. chera reconstructs history from git, "
            "so run it inside a repository."
        )
    old_twin = load_twin(root)
    commits = read_commits(root)
    sessions = read_sessions(root)
    twin = build_twin(root, commits, sessions)
    if old_twin:
        _carry_over_narration(old_twin, twin)

    if narrate:
        if llm is None:
            from chera.llm import LLM

            llm = LLM.from_env()
        if llm is not None:
            _narrate_episodes(twin, llm)

    save_twin(root, twin)
    return twin


def _narrate_episodes(twin: dict, llm) -> None:
    commits_by_sha = {commit["sha"]: commit for commit in twin.get("commits", [])}
    episodes_by_id = {episode["id"]: episode for episode in twin.get("episodes", [])}
    for episode in twin.get("episodes", []):
        why = episode.get("why", {})
        if why.get("narrated"):
            continue
        subjects = [
            commits_by_sha[sha]["subject"]
            for sha in episode.get("commit_shas", [])
            if sha in commits_by_sha
        ]
        try:
            text = llm.narrate_episode(episode, subjects)
        except Exception:  # noqa: BLE001 - narration must never break a scan
            continue
        if text:
            why["text"] = text
            why["narrated"] = True
    for decision in twin.get("decisions", []):
        episode = episodes_by_id.get(decision.get("episode_id"))
        if episode:
            decision["why"] = episode["why"]
