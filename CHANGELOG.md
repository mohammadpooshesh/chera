# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-07-15

### Added
- `chera scan` — build the project twin from git history + Claude Code sessions.
- Episode clustering by time proximity; era grouping; why-classification with four honest
  evidence classes (documented / hypothesis / unknown / anomaly) and confidence scores.
- Decision graph with present-day status (active / partial / dead) and supersedes edges.
- `chera ui` — local web app (Story, Twin, Time-travel, Ask) served by the stdlib HTTP
  server; auto-refreshes when the twin changes.
- `chera watch` — living twin: rescan automatically on new commits/sessions, preserving
  LLM narration for unchanged episodes.
- `chera ask` / `chera why` — grounded Q&A that refuses to answer without evidence.
- `chera timeline` — terminal timeline with era/episode/decision depth and filters.
- `chera learn` / `chera report` — chaptered Markdown course and single-file report.
- Optional BYOK LLM narration through any OpenAI-compatible endpoint (`--narrate`).
- Zero runtime dependencies; Python 3.10+; MIT license.
