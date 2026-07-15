# Contributing to chera

Thanks for helping! chera has one hard rule: **evidence first**. Features that make chera
guess without labeling the guess will not be merged.

## Ground rules

- **Zero runtime dependencies.** The installed package must keep using only the Python
  standard library. Dev tools (pytest, ruff) live in the `dev` extra.
- **Local first.** No telemetry, no network calls at runtime (except the user's own
  opt-in LLM endpoint).
- **Honesty.** Every generated statement must trace back to commits/sessions, or be
  clearly labeled `hypothesis` / `unknown`.

## Dev setup

```bash
git clone https://github.com/mohammadpooshesh/chera
cd chera
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Running checks

```bash
pytest -q               # full test suite (uses temp git repos; needs git installed)
ruff check src tests    # lint
```

Without pytest you can also run the suite with the stdlib:

```bash
PYTHONPATH=src:tests python -m unittest discover -s tests
```

## Pull requests

1. Open an issue first for anything non-trivial.
2. Add tests for every behavior change.
3. Keep functions small; follow the existing module layout (`ingest` → `core` → surfaces).
4. Update `CHANGELOG.md` under an `Unreleased` heading.

## Releases (maintainers)

See [docs/publishing.md](docs/publishing.md). Short version: bump the version in
`pyproject.toml` and `src/chera/__init__.py`, tag, create a GitHub release — the
`publish.yml` workflow builds and uploads to PyPI via trusted publishing.
