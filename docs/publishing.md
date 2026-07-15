# Publishing chera (GitHub + PyPI)

## One-time setup

### 1. GitHub repository

```bash
cd chera
git init -b main
git add -A
git commit -m "feat: chera v0.1.0 — the why of your codebase"
git remote add origin git@github.com:mohammadpooshesh/chera.git
git push -u origin main
```

CI (`.github/workflows/ci.yml`) runs automatically on every push/PR:
lint (ruff) + tests (pytest, Python 3.10–3.13) + a CLI smoke test.

### 2. PyPI trusted publishing (no API tokens!)

1. Create an account at https://pypi.org and verify your email + 2FA.
2. Go to **Your account → Publishing → Add a new pending publisher**:
   - PyPI project name: `chera`
   - Owner: `mohammadpooshesh`
   - Repository: `chera`
   - Workflow name: `publish.yml`
   - Environment name: `pypi`
3. In the GitHub repo: **Settings → Environments → New environment** named `pypi`
   (optionally add yourself as a required reviewer — a manual gate before each release).

That's it — `publish.yml` authenticates with OIDC (`id-token: write`); no secret is
ever stored in the repo.

## Releasing a version

1. Bump the version in **both** places:
   - `pyproject.toml` → `version = "0.1.1"`
   - `src/chera/__init__.py` → `__version__ = "0.1.1"`
2. Update `CHANGELOG.md`.
3. Commit, tag, push:
   ```bash
   git commit -am "release: v0.1.1"
   git tag v0.1.1
   git push && git push --tags
   ```
4. On GitHub: **Releases → Draft a new release → choose tag `v0.1.1` → Publish**.
5. The `publish.yml` workflow builds the sdist + wheel and uploads to PyPI.
   Verify with:
   ```bash
   pip install -U chera && chera --version
   ```

## Manual build (fallback)

```bash
pip install build twine
python -m build          # dist/chera-X.Y.Z.tar.gz + .whl
twine upload dist/*      # requires a PyPI API token if not using trusted publishing
```
