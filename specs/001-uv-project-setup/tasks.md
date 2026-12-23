---

description: "Task list for uv Project Setup, Make Targets & PyPI Packaging"
---

# Tasks: uv Project Setup, Make Targets & PyPI Packaging

**Input**: Design documents from `/specs/001-uv-project-setup/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: REQUIRED. Constitution v1.1.0 Principle IV (Test-First, NON-NEGOTIABLE). In every
story, the test tasks come first, are run and **seen to fail**, and are committed with that failing
output (research R15) before any implementation task in that story starts.

**Organization**: Tasks are grouped by user story. Story phases run in dependency order
(US1 → US2 → US3 → US4 → US5), not strictly by priority: US4 (P2) needs the build backend that
US3 (P3) introduces. See Dependencies.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story from spec.md (US1–US5)
- Paths are repo-relative (flat layout: `hiburn/`, `hiburn_app.py` and `tests/` at the root)
- `data-model.md <Entity>.<field>` citations point at the canonical field definitions. Don't
  restate them in code comments.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Branch and the test-tooling bootstrap (plan R0). No runtime behaviour changes.

- [X] T001 Create and switch to branch `001-uv-project-setup` from `master` (git) — *used the existing user-created branch `venv-fix` (identical to `master`) instead*
- [X] T002 [P] Create `.python-version` containing `3.14` (data-model.md Interpreter pin `.python-version`)
- [X] T003 Rewrite `pyproject.toml` to the R0 bootstrap. Keep `project.name`, `project.version` and `project.requires-python`, with `dependencies = []`. Set `[dependency-groups] dev` per data-model.md Project metadata.`dependency-groups.dev`, and add `[tool.pytest.ini_options]` per data-model.md Project metadata.`tool.pytest.ini_options`. Add no `build-system` yet.
- [X] T004 Run `uv sync` to regenerate `.venv/` from the bootstrap and create the first `uv.lock`, then confirm `uv run pytest --version` works (research R12)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: A shared test helper module that the US1–US5 test tasks extend.

**⚠️ CRITICAL**: Complete this before any story's test tasks.

- [X] T005 Create `tests/test_packaging.py` and `tests/test_release.py`. Each gets only its imports, `ROOT = Path(__file__).resolve().parent.parent` and a `needs_uv` skip marker. `tests/test_release.py` also gets the helpers `make(*args, env=None)` (runs `make --no-print-directory` in `ROOT`), `version()` (reads `project.version` via `tomllib`) and `_wf(name)` (loads a workflow YAML and normalises PyYAML's `True` key to `"on"`). Confirm `uv run pytest tests/test_packaging.py tests/test_release.py` collects 0 tests without errors.

**Checkpoint**: The test harness is ready. Story test tasks can now be written.

---

## Phase 3: User Story 1 - One-command install and run (Priority: P1) 🎯 MVP

**Goal**: `uv sync` on a fresh clone gives a complete runtime environment at locked versions.
`./hiburn_app.py --help` works, and so does serial-over-telnet on Python 3.14.

**Independent Test**: quickstart.md V1 and V2. Fresh clone → `uv sync` → `uv run ./hiburn_app.py --help` lists all 7 actions → `import hiburn.serial_over_telnet` succeeds → `uv sync --locked` fails after editing deps without re-locking.

### Tests for User Story 1 (write first, MUST fail) ⚠️

- [X] T006 [US1] Add `test_runtime_modules_import`, parametrized over `serial`, `tftpy`, `telnetlib` and `hiburn.serial_over_telnet`, to `tests/test_packaging.py` (FR-001, FR-005)
- [X] T007 [US1] Add `test_metadata_runtime` to `tests/test_packaging.py`. It asserts data-model.md Project metadata.`project.dependencies` (names `pyserial`, `tftpy`, `standard-telnetlib`) and Project metadata.`project.requires-python` (FR-001, FR-005).
- [X] T008 [US1] Add `test_legacy_script_help` to `tests/test_packaging.py`. It runs `sys.executable hiburn_app.py --help` from `ROOT` and asserts exit 0 and that the output names all 7 actions: `printenv`, `ping`, `download`, `download_sf`, `upload`, `upload_y`, `boot` (FR-006, FR-012).
- [X] T009 [US1] Add `test_sources_compile_without_syntax_warnings` to `tests/test_packaging.py`. It compiles `hiburn_app.py` and `hiburn/*.py` with `SyntaxWarning` promoted to an error (FR-005, research R8).
- [X] T010 [US1] Add `test_env_dir_ignored` to `tests/test_packaging.py`, asserting `git check-ignore -q .venv` exits 0 (FR-010)
- [X] T011 [US1] **Red gate**:
  1. Run `uv run pytest tests/test_packaging.py -q` and confirm all US1 cases fail, each for its expected reason (plan R1 table): `ModuleNotFoundError` ×4, `AssertionError`, non-zero exit, `SyntaxWarning`, `AssertionError`.
  2. Commit T006–T010 with the failing output in the commit message (research R15).

### Implementation for User Story 1

- [X] T012 [US1] Add the runtime deps to `pyproject.toml` per data-model.md Project metadata.`project.dependencies` (research R1–R2). Run `uv lock` to update `uv.lock` (data-model.md Lock record). The import and legacy-help tests should pass.
- [X] T013 [P] [US1] Change `"\;"` to `"\\;"` at `hiburn/u_boot_client.py:111`. The runtime string is identical (research R8, FR-012). This makes `test_sources_compile_without_syntax_warnings` pass.
- [X] T014 [P] [US1] Extend `.gitignore` with `.venv/`, `__pycache__/`, `dist/`, `build/` and `*.egg-info/`, keeping `*.pyc` (research R11). This makes `test_env_dir_ignored` pass.
- [X] T015 [US1] **Green gate**:
  1. Run `uv run pytest tests/test_packaging.py -q`; all US1 tests pass.
  2. Run quickstart.md V2's negative check (add a dummy dep without re-locking → `uv sync --locked` exits non-zero → revert). Record the output as lock-freshness red evidence (research R13).
  3. Commit.

**Checkpoint**: The MVP. Users can install and run HiBurn with one unprivileged command.

---

## Phase 4: User Story 2 - Run the test suite through project tooling (Priority: P2)

**Goal**: One command runs the whole hardware-independent suite green, including the corrected
YMODEM tests. The runtime install doesn't need dev tools.

**Independent Test**: quickstart.md V3. `uv run pytest` runs every module and all pass. `uv sync --no-dev && uv run --no-dev ./hiburn_app.py --help` works.

### Tests for User Story 2 (write first) ⚠️

- [X] T016 [US2] Add `test_dev_group_declared` to `tests/test_packaging.py`. It asserts data-model.md Project metadata.`dependency-groups.dev` contains `pytest`, `pyyaml` and `twine`, and that none of them appear in `project.dependencies` (FR-002).
- [X] T017 [US2] In `tests/test_ymodem.py::test_basic`, change the fake receiver to `b"\x43" + b"\x06" * 3` and the expected trailers to CRC16 `b"\xa5\x10"` (frame 0) and `b"\x6f\x7d"` (frame 1) (research R7)
- [X] T018 [US2] Add `test_checksum_mode` to `tests/test_ymodem.py`. The fake receiver is `b"\x15" + b"\x06" * 3`, with checksum trailers `b"\x1d"` and `b"\xb4"`, and `incoming[2] == b"\x04"` (research R7)
- [X] T019 [US2] **Red gate / characterization record**:
  1. Run `git stash`, then `uv run pytest tests/test_ymodem.py` on the original test, and confirm `test_basic` fails (the stale expectation). Restore with `git stash pop`.
  2. Confirm T016 passes already, because T003 declared the group. This is a characterization test, per plan Complexity Tracking.
  3. Commit with the output.

### Implementation for User Story 2

- [X] T020 [US2] **Green gate**: Run `uv run pytest` (the whole suite) and confirm all tests pass with 0 warnings. Then run `uv sync --no-dev && uv run --no-dev ./hiburn_app.py --help` and confirm it works without dev tools. Run `uv sync` to restore the dev group, then commit. No `hiburn/` source changes are allowed in this story (FR-012).

**Checkpoint**: US1 and US2 both work. The suite is green through one command.

---

## Phase 5: User Story 3 - Installable as a named command (Priority: P3)

**Goal**: The `hiburn` console command exists, pointing at the existing `hiburn_app:main`, and
the built wheel contains the launcher.

**Independent Test**: quickstart.md V4 and V5. `uv run hiburn --help` and `.venv/bin/hiburn --help` work, and so does `uv tool install .` → `cd /tmp && hiburn --help`.

### Tests for User Story 3 (write first, MUST fail) ⚠️

- [X] T021 [US3] Add `test_metadata_entry_point` to `tests/test_packaging.py`. It asserts data-model.md Project metadata.`project.scripts.hiburn` equals `hiburn_app:main` (FR-006).
- [X] T022 [US3] Add `test_entry_point_help` to `tests/test_packaging.py`. It runs `Path(sys.executable).parent / "hiburn" --help` and asserts exit 0 and all 7 actions listed (FR-006, Story 3).
- [X] T023 [US3] **Red gate**: Run `uv run pytest tests/test_packaging.py -k entry_point -q`. Confirm 2 failures (`KeyError`/`AssertionError` and `FileNotFoundError`), then commit with the output.

### Implementation for User Story 3

- [X] T024 [US3] Add `[project.scripts]` (data-model.md Project metadata.`project.scripts.hiburn`), `[build-system]` (data-model.md Project metadata.`build-system`) and `[tool.hatch.build.targets.wheel]` (data-model.md Project metadata.`tool.hatch.build.targets.wheel.only-include`) to `pyproject.toml`. Run `uv sync` so the project is installed (research R3). `hiburn_app.py` stays unchanged.
- [X] T025 [US3] **Green gate** *(V5 sudo check not run: sudo needs an interactive password — run `sudo .venv/bin/hiburn --help` manually)*:
  1. Run `uv run pytest` and confirm the whole suite passes.
  2. Run quickstart.md V4: `uv tool install .` → `hiburn --help` from `/tmp` → `uv tool uninstall hiburn`.
  3. Run V5: `sudo .venv/bin/hiburn --help`.
  4. Commit.

**Checkpoint**: US1–US3 all work. HiBurn is installable as a command.

---

## Phase 6: User Story 4 - Common developer tasks via `make` (Priority: P2)

**Goal**: A self-documenting Makefile wraps uv for install, test, build, check-dist, publish-test,
publish, check-tag and clean. CI runs the same targets.

**Independent Test**: quickstart.md V7. `make` lists 10 targets. `make install`, `make test` and `make build` (2 files in `dist/`) succeed, as does `make check-dist`. `make check-tag TAG=v9.9.9` and `make publish` fail with the documented messages.

### Tests for User Story 4 (write first, MUST fail) ⚠️

- [X] T026 [US4] Add these tests to `tests/test_release.py` (contracts/make-and-release.md M1):
  - `test_help_is_default_and_lists_all_targets`: bare `make` lists `help`, `install`, `test`, `run-tests`, `build`, `check-dist`, `publish-test`, `publish`, `check-tag` and `clean`, each with a description.
  - `test_target_exists`, parametrized over those 10 targets (`make -n <t> TAG=v0` exits 0).
  - `test_run_tests_is_alias_of_test`: the Makefile has a `run-tests:` rule whose prerequisites include `test`.
- [X] T027 [US4] Add `test_check_tag` to `tests/test_release.py`. `make check-tag TAG=v<version()>` exits 0. `TAG=v999.0.0` exits non-zero with "does not match" on stderr (data-model.md Release.Tag).
- [X] T028 [US4] Add these tests to `tests/test_release.py`:
  - `test_publish_refuses_local_upload`: non-zero exit, with "git tag" on stderr.
  - `test_publish_test_requires_token_before_doing_anything`: remove `dist/`, then run with `TEST_PYPI_TOKEN` and `UV_PUBLISH_TOKEN` stripped from the env. Expect non-zero, `TEST_PYPI_TOKEN` named on stderr, and no `dist/` created.

  Requirements: FR-015, FR-016, FR-018, data-model.md Release.Targets.
- [X] T029 [US4] Add `test_build_produces_clean_sdist_and_wheel_with_launcher` to `tests/test_release.py`, marked `needs_uv`. It seeds a stale `dist/hiburn-0.0.0-py3-none-any.whl`, runs `make build`, and asserts `dist/` holds exactly the current-version wheel and sdist. It also asserts the wheel contains `hiburn_app.py` and `hiburn/__init__.py` (data-model.md Distribution packages.Wheel; lifecycle invariant: no stale files).
- [X] T030 [US4] Add `test_ci_workflow_runs_make_test` to `tests/test_release.py`. Some job step in `.github/workflows/main.yml` must run `make test` (FR-011, contracts/make-and-release.md M2) *(Implemented together with the /speckit-analyze D1 additions in `tests/test_release.py`: `test_install_uses_locked`, `test_missing_uv_reports_install_link`, `test_publish_test_runs_test_and_check_dist_first`, `test_check_dist_passes`, `test_clean_removes_outputs`. Red: 21 failed, 1 passed.)*.
- [X] T031 [US4] **Red gate**:
  1. Run `uv run pytest tests/test_release.py -q`. Confirm that every US4 test except `test_target_exists[run-tests]` fails, mostly with "No rule to make target". `test_target_exists[run-tests]` passes because the old target exists; it is a characterization test.
  2. Confirm `make run-tests` fails on the old `pytest-3` recipe.
  3. Commit with the output.

### Implementation for User Story 4

- [X] T032 [US4] Rewrite `Makefile` per contracts/make-and-release.md M1 and research R17/R20:
  - `UV ?= uv`, `.DEFAULT_GOAL := help`, `.PHONY` for all targets, and a hidden `check-uv` prerequisite with an install link.
  - `install`: `uv sync --locked` (data-model.md Lock record).
  - `test`: `uv run pytest -r p`. `run-tests: test`.
  - `build`: depends on `clean`; `uv build --out-dir dist`.
  - `check-dist`: depends on `build`; `uv run twine check --strict dist/*`, then
    `uv run --isolated --no-project --with dist/*.whl hiburn --help`.
  - `publish-test`: check the token first, then `$(MAKE) test check-dist`, then
    `UV_PUBLISH_TOKEN=$$TEST_PYPI_TOKEN uv publish --trusted-publishing never --publish-url https://test.pypi.org/legacy/ dist/*`.
  - `publish`: stderr guidance and `exit 1`.
  - `check-tag`: compare `$(TAG)` with `v$$(uv version --short)`.
  - `clean`.
  - Every public target gets a `## description`.
- [X] T033 [P] [US4] Update `.github/workflows/main.yml` per contracts/make-and-release.md M2:
  - Rename to `CI`, and trigger on `pull_request` and `push` to `master`.
  - Bump the `check_style` checkout to `actions/checkout@v4`.
  - Add a `test` job: `actions/checkout@v4` → `astral-sh/setup-uv@v6` → `make test` → `make check-dist`.
- [X] T034 [US4] **Green gate** *(`test_check_dist_passes` required `project.readme` early, because `twine --strict` rejects a missing long description, so data-model.md Project metadata.`project.readme` was added in US4. Result: 35 passed.)*:
  1. Run `make test`; the whole suite passes.
  2. Run the quickstart.md V7 commands for `make`, `make check-dist`, `make check-tag TAG=v9.9.9`, `make publish` and `env -u TEST_PYPI_TOKEN make publish-test`. Expected outputs match.
  3. Commit.

**Checkpoint**: US1–US4 all work. Every routine task is one `make` target (SC-006).

---

## Phase 7: User Story 5 - Install HiBurn from PyPI (Priority: P3)

**Goal**: PyPI-ready metadata crediting upstream, a tightly scoped sdist, a tag-triggered release
workflow using trusted publishing, and a working TestPyPI dry run. The real PyPI release is gated
on upstream agreement (FR-013a).

**Independent Test**: quickstart.md V7 (sdist listing), V8 (TestPyPI install → `hiburn --help`) and V10 (no credentials). V9 runs only after the upstream agreement.

### Tests for User Story 5 (write first, MUST fail) ⚠️

- [X] T035 [US5] Add `test_metadata_for_pypi` to `tests/test_release.py`. It asserts:
  - data-model.md Project metadata.`project.name` (`hiburn`)
  - Project metadata.`project.readme`
  - Project metadata.`project.license` / `license-files`
  - Project metadata.`project.description`
  - Project metadata.`project.keywords`, `classifiers` (non-empty)
  - Project metadata.`project.authors` (contains "OpenHisiIpCam")
  - Project metadata.`project.urls` (`Upstream` → `github.com/OpenHisiIpCam/hiburn`)

  Requirements: FR-013, FR-013a, FR-014.
- [X] T036 [US5] Add `test_sdist_contains_only_project_files` to `tests/test_release.py`, marked `needs_uv`. It runs `uv build --sdist -o tmp_path` and asserts the tarball's top-level entries are a subset of the data-model.md Project metadata.`tool.hatch.build.targets.sdist.only-include` allow-list plus `PKG-INFO` and `.gitignore` (data-model.md Distribution packages.sdist, research R21).
- [X] T037 [US5] Add `test_release_workflow_trusted_publishing_on_tags` to `tests/test_release.py`, using `_wf("release.yml")` (contracts/make-and-release.md M3; data-model.md Release.Tag, Release.Preconditions). It asserts:
  - the trigger is `push.tags == ["v*"]`
  - the job with `environment: pypi` has `permissions.id-token == "write"` and `needs` includes `build`
  - in the `build` job's `run` steps, `check-tag` comes before `make test`, which comes before `check-dist`
  - the file contains `uv publish`, and has no `secrets.` and no `sujaybhowmick` or `OpenHisiIpCam`
- [X] T038 [US5] Add `test_no_committed_credentials` to `tests/test_release.py`, asserting there is no `.pypirc` at `ROOT` (SC-009). This is a characterization guard that passes from the start.
- [X] T039 [US5] **Red gate**: Run `uv run pytest tests/test_release.py -q -k "pypi or sdist or release_workflow or credentials"`. Confirm that `test_metadata_for_pypi` (`KeyError`), `test_sdist_contains_only_project_files` (`.specify/`/`.claude/`/`specs/`/`.idea/` leak) and `test_release_workflow_trusted_publishing_on_tags` (file missing) fail, and that `test_no_committed_credentials` passes. Commit with the output.

### Implementation for User Story 5

- [X] T040 [US5] Add the PyPI metadata to `pyproject.toml` (research R22, R24): data-model.md Project metadata.`project.description`, `project.readme`, `project.license`/`license-files`, `project.authors`, `project.keywords`/`classifiers`, and a `[project.urls]` table per Project metadata.`project.urls`. Keep `project.version` as the single version source (data-model.md Project metadata.`project.version`, FR-017).
- [X] T041 [US5] Add `[tool.hatch.build.targets.sdist]` to `pyproject.toml` per data-model.md Project metadata.`tool.hatch.build.targets.sdist.only-include` (research R21)
- [X] T042 [P] [US5] Create `.github/workflows/release.yml` per contracts/make-and-release.md M3 and research R19:
  - **`build` job:** checkout@v4, setup-uv@v6, `make check-tag TAG="${GITHUB_REF_NAME}"`, `make test`, `make check-dist`, then `actions/upload-artifact@v4` with name `dist`.
  - **`publish` job:** `needs: build`, `environment: pypi`, `permissions: {id-token: write}`. Steps: `actions/download-artifact@v4`, setup-uv@v6, `uv publish --trusted-publishing always dist/*`.
- [X] T043 [P] [US5] In `README.md`, change the logo `src` to `https://raw.githubusercontent.com/OpenHisiIpCam/hiburn/master/images/hiburn200.png` (research R23)
- [X] T044 [US5] **Green gate**:
  1. Run `make test`; the whole suite passes (33 in the prototype).
  2. Run `make check-dist`. twine `--strict` should report PASSED for both files.
  3. Run `tar tzf dist/hiburn-*.tar.gz` and confirm it holds only allow-listed paths (quickstart.md V7).
  4. Commit.

### Manual release steps (maintainer, outside the repo: contracts/make-and-release.md M4)

- [ ] T045 [US5] TestPyPI dry run (quickstart.md V8):
  1. Export `TEST_PYPI_TOKEN`, then run `make publish-test`.
  2. Install with `uvx --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ hiburn --help`.
  3. Check that the README and logo render on the TestPyPI page.
  4. Re-run with the same version and confirm it is rejected.
  5. Record the results in the PR.
- [ ] T046 [US5] Agree the `hiburn` PyPI name with the upstream OpenHisiIpCam/hiburn maintainers, or open an upstream PR contributing the packaging. Record the issue or PR link in the `README.md` "Releasing" section (FR-013a). **Blocks T047.**
- [ ] T047 [US5] After T046: register a pending PyPI trusted publisher (owner/repo, workflow `release.yml`, environment `pypi`) and create the GitHub environment `pypi`, optionally with required reviewers. Then run quickstart.md V9: a mismatched tag must fail at `check-tag`, and `v0.1.0` must publish. Verify with `uvx hiburn --help` (SC-007).

**Checkpoint**: All five stories are delivered. Real PyPI publishing is enabled once T046 and T047 are done.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Documentation, the final validation pass, the hardware check and the PR.

- [X] T048 Rewrite the `README.md` Installation, Usage and Testing sections (FR-008; contracts/cli-and-dev-commands.md C1–C5):
  - **Install from PyPI:** `uv tool install hiburn` / `uvx hiburn`.
  - **Install from source:** `uv sync` or `make install`.
  - **Run:** `uv run hiburn` / `./hiburn_app.py`.
  - **Root for TFTP port 69:** `sudo .venv/bin/hiburn …`, keeping the `authbind`/`--ymodem` notes (research R10).
  - **Develop:** `make help` and the table of targets.
  - **Releasing:** `uv version --bump …` → `uv lock` → commit → `git tag v<ver>` → push. Note the TestPyPI dry run and the upstream-agreement line (research R24, FR-013a, FR-017).

  Remove the old `apt-get`/`sudo pip3` instructions. An optional `pip install .` fallback may stay.
- [X] T049 Refactor: tidy the section order in `pyproject.toml` (project → urls → scripts → dependency-groups → build-system → tool.*) and the target grouping in `Makefile`. Run `make test` and confirm it is still green.
- [X] T050 Run all of quickstart.md V1–V7 and V10 from a **fresh clone** of the branch (in a temp dir). Time V1 against SC-001 (under 2 min). Record the results in the PR description. *(Done 2026-12-23 from a fresh clone of `venv-fix`. V1: clone → `hiburn --help` in 0.5 s with a warm uv cache. V2 stale-lock check: exit 1. V3: 39 passed. V4: `uv tool install .` OK. V7: twine PASSED ×2, check-dist OK, clean `git status`. V10: 0 token matches. V5 (sudo) not run.)*
- [ ] T051 Hardware smoke test (quickstart.md V6, steps written before implementation per Principle IV): `uv run hiburn --serial <port>:115200 printenv` on a real board. Record the SoC/board and the result in the PR. Also confirm that `git diff master -- hiburn/ hiburn_app.py` shows only the T013 line (FR-012).
- [ ] T052 Open a PR to `master`. In the description, include the red-commit links (T011, T019, T023, T031, T039), the green evidence, the device-safety statement (no device-facing change), and the T050/T051 results (constitution workflow gates, research R15). Confirm both CI jobs pass.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies.
- **Foundational (Phase 2)**: Depends on T003–T004 (pytest and pyyaml must be installed). Blocks all story test tasks.
- **US1 (Phase 3)**: Depends on Phase 2.
- **US2 (Phase 4)**: Depends on US1, because the full suite can't even collect until the runtime deps exist (research R12).
- **US3 (Phase 5)**: Depends on US1 (deps installed, so `main()` can import).
- **US4 (Phase 6)**: Depends on **US3**, because `make build`/`check-dist` need the build backend and the `hiburn` script. This is why US4 (P2) runs after US3 (P3).
- **US5 (Phase 7)**: Depends on US4 (the release workflow and `publish-test` call Make targets). T047 also depends on T046, the external upstream agreement.
- **Polish (Phase 8)**: Depends on US1–US5 implementation (T044). T050–T052 don't wait for T046/T047.

### Within Each User Story

- Test tasks → red gate (confirm failures, commit) → implementation tasks → green gate (commit).
- Tasks that edit the same file are sequential: all `tests/test_packaging.py` tasks, all
  `tests/test_release.py` tasks, and all `pyproject.toml` tasks.

### Story completion order

```text
Setup → Foundational → US1 (MVP) → US2
                           └──→ US3 → US4 → US5 → Polish
                                              └─ T046 (upstream) → T047 (PyPI release)
```

---

## Parallel Opportunities

- **Setup**: T002 (`.python-version`) can run alongside T003 (`pyproject.toml`).
- **US1 implementation**: T013 (`hiburn/u_boot_client.py`) and T014 (`.gitignore`) can run in parallel. T012 (`pyproject.toml` + lock) can start at the same time.
- **US2 and US3**: both can start once US1 is done. US2 touches `tests/test_ymodem.py` and `tests/test_packaging.py`; US3 touches `tests/test_packaging.py` and `pyproject.toml`. They share `tests/test_packaging.py`, so serialize those edits or merge carefully.
- **US4 implementation**: T033 (`main.yml`) can run in parallel with T032 (`Makefile`).
- **US5 implementation**: T042 (`release.yml`) and T043 (`README.md` logo) can run in parallel with each other and with T040/T041 (`pyproject.toml`, sequential with each other).
- **Manual**: T045 (TestPyPI) can run in parallel with T046 (upstream conversation) and with Polish T048–T049.

### Parallel Example: User Story 5 implementation

```bash
# After the T039 red gate is committed:
Task: "T040 + T041 PyPI metadata and sdist allow-list in pyproject.toml"   # sequential pair
Task: "T042 Create .github/workflows/release.yml"                           # [P]
Task: "T043 Absolute logo URL in README.md"                                 # [P]
```

### Parallel Example: User Story 1 implementation

```bash
# After the T011 red gate is committed:
Task: "T012 Runtime deps + uv lock in pyproject.toml/uv.lock"
Task: "T013 Escape fix in hiburn/u_boot_client.py"   # [P]
Task: "T014 .gitignore entries"                      # [P]
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup → Phase 2 Foundational.
2. Phase 3 (US1): red gate T011 → implementation → green gate T015.
3. **STOP and VALIDATE** with quickstart V1/V2. Users can already `uv sync` and run HiBurn.

### Incremental Delivery

1. Add US2: the whole suite is green, with the YMODEM tests corrected.
2. Add US3: the `hiburn` command, installable with `uv tool install .`.
3. Add US4: the `make` interface, with CI running `make test` and `make check-dist`.
4. Add US5: PyPI-ready packaging, the release workflow and the TestPyPI dry run.
5. Polish, then the PR.
6. Real PyPI release after T046/T047.

Each increment ends with a green gate and a commit, so you can stop and ship at any checkpoint.

---

## Notes

- Every story's red gate is mandatory (Constitution IV). If a new test passes the first time,
  fix the test until it fails for the right reason. The exceptions are the characterization tests
  listed in the plan's Complexity Tracking (`test_basic`/`test_checksum_mode` corrections,
  `test_target_exists[run-tests]`, `test_no_committed_credentials`, `test_dev_group_declared`).
- Never commit `TEST_PYPI_TOKEN` or any PyPI token (FR-016, SC-009).
- No task may change device-facing behaviour. T013 is the only `hiburn/` edit (FR-012, Principle I).
- The reference implementation from the prototype (Makefile, workflows, tests, `pyproject.toml`)
  was validated in scratch; research.md R12–R24 records the decisions and the observed outputs.
