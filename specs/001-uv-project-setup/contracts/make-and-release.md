# Contract: Make Targets & Release Workflow

## M1. Make targets (FR-009, SC-006)

Every target exits 0 on success and non-zero on failure. Errors go to stderr. The prerequisite
`uv` is checked first; if it is missing, the error names it and links
https://docs.astral.sh/uv/getting-started/installation/.

| Target | Behaviour | Pre-reqs | Tested by |
|--------|-----------|----------|-----------|
| `help` *(default)* | Lists every public target with a one-line description | — | `test_help_is_default_and_lists_all_targets` |
| `install` | `uv sync --locked`. Fails if `uv.lock` is stale. | uv | `test_target_exists[install]`, V2 |
| `test` | Runs the full pytest suite | `install` | `test_target_exists[test]`, CI |
| `run-tests` | Alias of `test` (backward compatible) | `test` | `test_run_tests_is_alias_of_test` |
| `build` | Removes old outputs, then builds the sdist + wheel into `dist/` | `clean` | `test_build_produces_clean_sdist_and_wheel_with_launcher` |
| `check-dist` | `twine check --strict dist/*`, then runs `hiburn --help` from the wheel in an isolated env | `build` | V7, CI |
| `publish-test` | Needs `TEST_PYPI_TOKEN`. Without it: non-zero exit, a message naming the variable, and no `dist/` created. With it: `test` → `check-dist` → upload to TestPyPI. | — | `test_publish_test_requires_token_before_doing_anything`, V8 |
| `publish` | **Never uploads.** Exits non-zero and prints `git tag v<ver> && git push origin v<ver>`. | — | `test_publish_refuses_local_upload` |
| `check-tag TAG=vX.Y.Z` | 0 if `TAG == v<project.version>`. Otherwise non-zero with "does not match". | uv | `test_check_tag` |
| `clean` | Removes `dist/`, `build/`, `*.egg-info`, `.pytest_cache` and `__pycache__` (outside `.venv`) | — | `test_target_exists[clean]` |

## M2. CI workflow (`.github/workflows/main.yml`, FR-011)

- **Triggers:** `pull_request` and `push` to `master`.
- **Jobs:**
  - `check_style`: the existing syntax check.
  - `test`: checkout → setup-uv → `make test` → `make check-dist`.
- Tested by `test_ci_workflow_runs_make_test`.

## M3. Release workflow (`.github/workflows/release.yml`, FR-018)

- **Trigger:** `push` of tags matching `v*`.
- **`build` job:**
  1. `make check-tag TAG=$GITHUB_REF_NAME`
  2. `make test`
  3. `make check-dist`
  4. Upload the `dist` artifact.
- **`publish` job:**
  - `needs: build`, `environment: pypi`, `permissions: {id-token: write}`.
  - Downloads `dist`, then runs `uv publish --trusted-publishing always dist/*`.
- **Invariants** (all tested by `test_release_workflow_trusted_publishing_on_tags`):
  - No `secrets.` references.
  - No hard-coded repository owner.
  - The OIDC permission is granted only to `publish`.
  - The step order is check-tag < test < check-dist.

## M4. External prerequisites (maintainer, out of repo)

| Item | Needed for |
|------|-----------|
| TestPyPI account + API token, exported as `TEST_PYPI_TOKEN` | `make publish-test` |
| Upstream agreement on the `hiburn` name, recorded in the README "Release" section | First PyPI release (FR-013a) |
| PyPI pending trusted publisher (owner/repo, workflow `release.yml`, environment `pypi`) | `publish` job |
| GitHub environment `pypi` (optionally with required reviewers) | `publish` job |
