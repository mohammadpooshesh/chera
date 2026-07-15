# Architecture

chera is a pipeline that turns local evidence into a browsable story. Everything runs on
the user's machine with the Python standard library only.

```
           INGEST                 CORE                        SURFACES
┌──────────────────┐   ┌────────────────────┐   ┌────────────────┐
│ git_ingest.py    │   │ episodes.py          │   │ server.py + web/ │
│  git log/ls-files├──▶│  cluster → classify  ├──▶│  Story/Twin/Ask  │
│ sessions.py      │   │ decisions.py         │   │ cli.py           │
│  Claude JSONL    │   │  status_now + edges  │   │  timeline/ask    │
└──────────────────┘   │ store.py → twin.json │   │ learn.py         │
                       └────────────────────┘   └────────────────┘
```

## Modules

| Module | Responsibility |
|---|---|
| `chera.ingest.git_ingest` | Parse `git log --name-status` into `Commit` records (oldest first), plus `head_sha`, `current_files`, `is_git_repo`. Uses record/field sentinels so multi-line commit bodies survive parsing. |
| `chera.ingest.sessions` | Find and parse Claude Code JSONL sessions whose project directory matches the repo (override with `CHERA_CLAUDE_DIR`). Extracts timing, first prompt, and quotable user intent. |
| `chera.core.episodes` | Cluster commits into episodes by time gap (default 6h), attach sessions by time overlap, classify the *why* of each episode, group episodes into eras (gap ≥ 14 days). |
| `chera.core.decisions` | One decision per episode: evidence bundle, `status_now` (active/partial/dead — deletions performed *by* the episode don't count against it), and `supersedes` edges (≥50% file overlap with an earlier decision). |
| `chera.core.store` | Build and persist `.chera/twin.json`; narration-incremental rescans (`_carry_over_narration`); cheap `needs_rescan` check via HEAD + sessions fingerprint. |
| `chera.core.ask` | Keyword-scored, evidence-grounded Q&A with an explicit refusal when evidence is thin. |
| `chera.llm` | Optional BYOK narration via any OpenAI-compatible `/chat/completions` endpoint; injectable transport for tests; failures never break scans. |
| `chera.server` | `ThreadingHTTPServer` on 127.0.0.1 serving the single-file UI plus `/api/twin`, `/api/ask`, `/api/status`; reloads twin.json on mtime change. |
| `chera.watch` | Poll loop that rescans when evidence changed (the “living twin”). |
| `chera.learn` | Markdown learn course + report generation. |
| `chera.cli` | argparse surface: scan / ui / watch / timeline / ask / why / learn / report. |

## Design principles

1. **Evidence first** — no claim without a pointer to commits/sessions; guesses labeled.
2. **Local + BYOK** — no server, no telemetry, LLM strictly optional.
3. **Zero runtime deps** — `pip install chera` can never break another environment.
4. **Narration-incremental** — structure is cheap to rebuild; paid narration is preserved.
5. **The web UI is the product** — the CLI is the engine.
