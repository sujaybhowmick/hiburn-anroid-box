# Implementation Plan: uv Project Setup, Make Targets & PyPI Packaging

**Branch**: `001-uv-project-setup` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)
**Constitution**: v1.1.0 (Principle IV: Test-First) | **Revision**: 3. Adds the spec amendment for
Make targets and PyPI publishing (Q1: CI trusted publishing + manual TestPyPI; Q2: `hiburn`, after
upstream agreement).

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Turn HiBurn into a uv-managed, PyPI-publishable Python project:

1. **Environment (Stories 1–3):**
   - `pyproject.toml` with the runtime deps `pyserial`, `tftpy` and `standard-telnetlib`.
   - A `hiburn` console script pointing at the existing `hiburn_app:main`.
   - The hatchling backend, a committed `uv.lock` and `.python-version`.
2. **Make interface (Story 4):** a self-documenting Makefile wrapping uv, with targets `help`
   (default), `install`, `test`, `run-tests`, `build`, `check-dist`, `publish-test`, `publish`,
   `check-tag` and `clean`.
3. **PyPI (Story 5):**
   - Full PyPI metadata crediting upstream.
   - Tightly scoped sdist and wheel contents.
   - `check-dist`: `twine check --strict` plus a smoke test of the wheel in a clean environment.
   - A tag-triggered `release.yml`: check-tag → test → check-dist, then a separate `publish` job
     using **trusted publishing**, with no stored secrets.
   - `make publish-test` uploads to TestPyPI with `TEST_PYPI_TOKEN`.
   - `make publish` refuses to upload locally and prints the tag-based release steps.

Delivery is **test-first** (Constitution IV). Two new test modules encode every requirement and
are seen to fail before any change is made. The whole cycle was prototyped:

- Packaging checks: 9 of 9 cases red, then green.
- Release and Make checks: 18 of 20 red (2 are characterization tests).
- An sdist-contents check: red, then green.
- Final suite: **33 passed**.

See [research.md](./research.md) R12 and R16–R24.

## Technical Context

**Language/Version**: Python ≥3.14 (pinned `3.14` via `.python-version`; uv auto-provisions)

**Primary Dependencies**: runtime: pyserial ≥3.5, tftpy ≥0.8.7, standard-telnetlib ≥3.13.0. dev: pytest ≥9.2.0, pyyaml ≥6.0 (workflow tests), twine ≥6.0 (metadata check). build: hatchling. tooling: uv ≥0.11, GNU Make.

**Storage**: N/A

**Testing**: pytest via `make test`, which runs `uv run pytest`. `pythonpath = ["."]`. Packaging and release checks use `tomllib`, `yaml`, `subprocess` (make/uv) and `zipfile`/`tarfile`. Hardware-independent.

**Target Platform**: GNU/Linux hosts. CI and release run on GitHub Actions `ubuntu-latest`.

**Project Type**: CLI tool, published to PyPI as `hiburn` (single project, flat layout)

**Performance Goals**: Clone to `--help` in under 2 min (SC-001); PyPI install to `--help` in under 1 min (SC-007); test suite under 5 s (prototype: 1.2 s)

**Constraints**:
- No sudo.
- No device-behaviour change (FR-012).
- No credentials in the repo (FR-016).
- Real PyPI uploads happen only from CI on tags (FR-018), and only after the upstream name
  agreement (FR-013a).
- A failing check precedes every change (Constitution IV).

**Scale/Scope**: About 12 repo files touched; 3 test modules (about 33 cases); 2 workflows

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Pre-research | Post-design |
|-----------|------|--------------|-------------|
| I. Device Safety First | No change to RAM/flash behaviour or U-Boot commands | ✅ Packaging/tooling only | ✅ Only source edit is `"\;"`→`"\\;"` (identical runtime string, R8). YMODEM changes are test-only (R7). |
| II. CLI-First Automation | CLI unchanged; automation scriptable; non-zero exit on error | ✅ | ✅ The `hiburn` entry point reuses `main()`. Every Make target's exit code reflects its result; `publish`, `check-tag` and `publish-test` fail loudly on stderr (tested). |
| III. Transport & Protocol Abstraction | No coupling introduced | ✅ | ✅ The telnet backport is a drop-in. No transport code changes. |
| IV. Test-First (NON-NEGOTIABLE) | Failing check before each change; tests ordered first | ✅ planned | ✅ Phases R0 → R1 (red) → G (green) defined below. All red runs verified in the prototype. Lock freshness is enforced through `uv sync --locked` because it can't be a pytest case (R13). One justified deviation: see Complexity Tracking. |
| IV. Hardware-independent | Runs without hardware, in CI | ✅ | ✅ `make test` in CI and in the release build job |
| V. Simplicity & Minimal Deps | Deps justified; single install | ✅ | ✅ 3 runtime deps (each an existing import). The 2 added dev deps (pyyaml, twine) are each needed by a specific check, are locked, and are not shipped to users. |
| Tech Constraints | Declared min Python; no privilege escalation | ⚠️ `telnetlib` on 3.14 | ✅ R1. Publishing needs no elevated rights. |
| Workflow gates | README updated; CI tests; test-first evidence in PR | ✅ | ✅ The README gains Install / Develop (`make help`) / Release sections. Red commits come before green (R15). |
| Security (spec FR-016, SC-009) | No secrets in repo | ✅ | ✅ The release workflow has no `secrets.` references (tested) and uses an OIDC `id-token: write` permission scoped to the publish job only. The TestPyPI token comes from the environment. |

**Result**: PASS. The one deviation is justified in Complexity Tracking.

## Test-First Strategy

### R0: Bootstrap test tooling (no behaviour change)

Minimal `pyproject.toml`:

- `dependencies = []`
- `[dependency-groups] dev = ["pytest", "pyyaml", "twine"]`
- `[tool.pytest.ini_options]`: `pythonpath`, `testpaths`, and the telnetlib warning filter

Also add `.python-version`.

### R1: Red. Failing checks first (commit with output, R15)

**`tests/test_packaging.py`** (Stories 1–3; verified 9 of 9 red):

| Test | Requirement | Expected red failure |
|------|-------------|----------------------|
| `test_runtime_modules_import[serial\|tftpy\|telnetlib\|hiburn.serial_over_telnet]` | FR-001, FR-005 | `ModuleNotFoundError` |
| `test_metadata` (deps, `requires-python`, `scripts.hiburn`) | FR-001/2/5/6 | `AssertionError` |
| `test_legacy_script_help` and `test_entry_point_help` (7 actions listed) | FR-006, FR-012 | non-zero exit / `FileNotFoundError` |
| `test_sources_compile_without_syntax_warnings` | FR-005 | `SyntaxWarning` |
| `test_env_dir_ignored` | FR-010 | `AssertionError` |

**`tests/test_release.py`** (Stories 4–5; verified 18 of 20 red, plus the sdist check red):

| Test | Requirement | Expected red failure |
|------|-------------|----------------------|
| `test_help_is_default_and_lists_all_targets` | FR-009, SC-006 | targets missing |
| `test_target_exists[<10 targets>]` | FR-009 | `No rule to make target` (`run-tests` already exists, so it is a characterization test) |
| `test_run_tests_is_alias_of_test` | US4-AS3 | recipe is not an alias |
| `test_check_tag` (match → 0; mismatch → non-zero + "does not match") | FR-018, edge case | no target |
| `test_publish_refuses_local_upload` (non-zero + "git tag") | FR-018 | no target |
| `test_publish_test_requires_token_before_doing_anything` (no `dist/` created) | FR-015/016, edge case | no target |
| `test_build_produces_clean_sdist_and_wheel_with_launcher` (stale file removed; wheel has `hiburn_app.py`) | FR-009, edge cases | no target |
| `test_sdist_contains_only_project_files` | FR-014, hygiene | `.specify/`, `.claude/`, `specs/`, `.idea/` leak (R21) |
| `test_metadata_for_pypi` (readme, license, license-files, classifiers, upstream author/URL) | FR-013a, FR-014 | `KeyError` |
| `test_release_workflow_trusted_publishing_on_tags` (`v*` tags; `pypi` env; `id-token: write`; check-tag → test → check-dist order; no `secrets.`; no hard-coded owner) | FR-018, FR-016, assumptions | file missing |
| `test_ci_workflow_runs_make_test` | FR-011 | `AssertionError` |
| `test_no_committed_credentials` | SC-009 | passes from the start (characterization guard) |

**`tests/test_ymodem.py`**: correct the stale handshake and trailers, and add
`test_checksum_mode` (R7).

**Non-pytest red evidence:**

- `make run-tests` fails on the old recipe.
- `uv sync --locked` fails after editing deps without re-locking (quickstart V2).

### G: Green. One requirement group at a time

1. Runtime deps + `uv lock` → import and legacy-help tests pass.
2. `[project.scripts]` + hatch wheel config → entry-point test passes.
3. `"\;"` → `"\\;"` → syntax-warning test passes.
4. `.gitignore` → ignore test passes.
5. Makefile (all targets) → Make tests pass.
6. PyPI metadata + `[project.urls]` + sdist `only-include` → metadata and sdist tests pass.
7. `main.yml` test job + `release.yml` → workflow tests pass. CI goes green on the PR.
8. README: Install / Develop / Release sections, plus a placeholder for the upstream-agreement
   record (FR-013a). This is documentation, reviewed manually.

### Refactor

Tidy the Makefile and `pyproject.toml` ordering with the suite still green.

### Outside the repo (manual, maintainer)

1. Create a TestPyPI account and token, then run `make publish-test` once (V8).
2. Agree the `hiburn` name with upstream, and record it in the README (FR-013a).
3. On PyPI, register a pending trusted publisher (owner/repo, `release.yml`, environment `pypi`).
   Create the GitHub environment `pypi`, optionally with required reviewers.
4. Push the `v0.1.0` tag.

## Project Structure

### Documentation (this feature)

```text
specs/001-uv-project-setup/
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R24
├── data-model.md        # Phase 1: packaging & release artifacts
├── quickstart.md        # Phase 1: validation scenarios V0–V10
├── contracts/
│   ├── cli-and-dev-commands.md   # Install/run/test/CI contract
│   └── make-and-release.md       # Make targets + release workflow contract
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
pyproject.toml              # MODIFY: deps, dev group, metadata, urls, scripts, hatch wheel+sdist, pytest cfg
uv.lock                     # NEW (generated, committed)
.python-version             # NEW: "3.14"
.gitignore                  # MODIFY: + .venv/ __pycache__/ dist/ build/ *.egg-info/
Makefile                    # REWRITE: help install test run-tests build check-dist publish-test publish check-tag clean
README.md                   # MODIFY: Install (uv / PyPI), Develop (make), Release, upstream credit
.github/workflows/main.yml  # MODIFY: keep syntax check; add `test` job (make test + make check-dist)
.github/workflows/release.yml  # NEW: on v* tags → build job → publish job (trusted publishing)
hiburn/u_boot_client.py     # MODIFY (1 line): "\;" → "\\;"
hiburn_app.py               # UNCHANGED (main() is the `hiburn` entry point)
tests/
├── test_packaging.py       # NEW
├── test_release.py         # NEW
└── test_ymodem.py          # MODIFY (test-only correction)
```

**Structure Decision**: Keep the flat single-project layout (R3). Release automation lives
entirely in the Makefile plus one workflow, so local and CI runs use the same commands (R17).

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Characterization tests that pass without a preceding red step on implementation code: the corrected `test_basic`, `test_checksum_mode`, `test_target_exists[run-tests]` and `test_no_committed_credentials` (Principle IV) | These lock in behaviour that already exists and is correct (YMODEM CRC/checksum, the existing `run-tests` target), or guard an invariant that already holds (no `.pypirc`). Red evidence for YMODEM is the failing `test_basic` on `master`. Its correctness rests on an independent CRC-16 computation (R7). | Breaking working code to manufacture a red step would violate Principle I (YMODEM) or be pointless churn. Dropping the tests would lose coverage and regression guards. |
| R0 bootstrap (T003) adds the `dev` dependency group and pytest config (FR-002) before any test exists, and `test_dev_group_declared` (T016) passes as soon as it is written (Principle IV) | A test cannot fail before a test runner exists. Installing pytest (and pyyaml/twine, which the test modules import) is the precondition for *any* red step. Recorded per /speckit-analyze finding D2. | Installing pytest globally or ad hoc (`uvx pytest`) would bypass the locked dev group, breaking reproducibility (FR-003) and Principle V. |
