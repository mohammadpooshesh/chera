# Data model — `.chera/twin.json`

The twin is a single JSON document, version 1. All timestamps are ISO-8601 with timezone.

```jsonc
{
  "version": 1,
  "generator": "chera 0.1.0",
  "project": {
    "name": "myapp",
    "root": "/home/me/myapp",
    "scanned_at": "2026-07-15T12:00:00+00:00",
    "head": "abc123…",                 // HEAD sha at scan time (null for empty repos)
    "commit_count": 214,
    "session_count": 37,
    "files_now": 180,
    "sessions_fingerprint": [["sess.jsonl", 1720000000.0, 8123], …]  // freshness check
  },
  "eras": [
    { "id": "era-1", "title": "Era 1 · 2026-01", "start": "…", "end": "…",
      "episode_ids": ["ep-1", "ep-2"] }
  ],
  "episodes": [
    {
      "id": "ep-1",
      "title": "add redis caching layer",
      "kind": "feature",              // feature | fix | refactor | docs | chore | other
      "start": "…", "end": "…",
      "commit_shas": ["…"],
      "session_ids": ["sess-1"],
      "files": ["cache.py"],
      "why": {
        "class": "documented",        // documented | hypothesis | unknown | anomaly
        "confidence": 70,              // 0–100, honest heuristic
        "text": "…",                   // heuristic or LLM narration
        "quotes": [ { "source": "session:sess-1", "text": "…" },
                    { "source": "commit:abc123de", "text": "…" } ],
        "anomaly": false,
        "narrated": false              // true once an LLM narrated it (preserved on rescan)
      }
    }
  ],
  "decisions": [
    {
      "id": "dec-0001",
      "title": "add redis caching layer",
      "episode_id": "ep-1",
      "why": { /* mirrors the episode's why */ },
      "evidence": {
        "commits": [ { "sha": "…", "subject": "…", "date": "…" } ],
        "sessions": ["sess-1"],
        "files": ["cache.py"]
      },
      "files": ["cache.py"],
      "status_now": "dead",           // active | partial | dead (vs today's tree)
      "edges": [ { "type": "supersedes", "target": "dec-0000" } ]
    }
  ],
  "commits": [ { "sha": "…", "author": "…", "email": "…", "date": "…",
                 "subject": "…", "body": "…", "files": [["A", "cache.py"]] } ],
  "sessions": [ { "id": "sess-1", "path": "…", "cwd": "…", "start": "…", "end": "…",
                  "first_prompt": "…", "user_messages": 12, "quotes": ["…"] } ]
}
```

## Why classes

| Class | Meaning | Confidence |
|---|---|---|
| `documented` | A recorded reason exists and is quoted verbatim | `min(90, 40 + 15×quotes)` |
| `hypothesis` | chera infers a likely reason from commit subjects; labeled as a guess | 35 |
| `unknown` | No usable evidence; chera says so | 10 |
| `anomaly` | Reverts / suspicious churn; needs human attention | 25 |

## Status semantics

`status_now` compares the files an episode *intended to leave in the tree* (its final
non-deleted files) with `git ls-files` today:

- **active** — all surviving files still exist
- **partial** — some survived
- **dead** — none survived (the work was later removed or rewritten)

`supersedes` edges connect a later decision to earlier decisions when it rewrites ≥ 50%
of their files.

## Freshness

`needs_rescan` is true when HEAD moved or the session fingerprint
(name, mtime, size of each session file) changed. Rescans rebuild all structure but
carry over LLM narration for episodes whose commit/session sets are identical.
