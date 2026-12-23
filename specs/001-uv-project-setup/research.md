# Research: uv-Based Project Setup

All findings below were validated by a throwaway prototype (copy of the repo in a scratch
directory, `uv sync` → `hiburn --help` → `./hiburn_app.py --help` → `pytest` → `uv build`) on
2026-12-23 with uv 0.11.14 and CPython 3.14.5.

## R1. Telnet support on Python ≥3.14 (FR-005, Clarification Q1: A)

- **Decision**: Add `standard-telnetlib>=3.13.0` as a runtime dependency.
- **Rationale**: It is the "dead batteries" backport of the removed stdlib module and installs
  under the same import name, so `from telnetlib import Telnet` in
  `hiburn/serial_over_telnet.py` works unchanged. Verified: `import hiburn.serial_over_telnet`
  succeeds on 3.14.5. It emits a `DeprecationWarning` on import; Python hides that by default
  for non-`__main__` modules, so users do not see it during normal runs.
- **Alternatives considered**: `telnetlib-313-and-up` (less widely used fork); rewriting the
  transport on raw sockets (rejected in Q1); lowering `requires-python` (rejected in Q1).

## R2. Runtime dependencies (FR-001)

- **Decision**: `pyserial>=3.5`, `tftpy>=0.8.7`, `standard-telnetlib>=3.13.0`.
- **Rationale**: These are the only third-party imports in `hiburn/` and `hiburn_app.py`
  (`serial`, `tftpy`, `telnetlib`); everything else is stdlib. The lower bounds are the versions uv
  resolved, and all three import cleanly on 3.14.
- **Alternatives considered**: Upper-bound pins: not needed because the lock file gives exact
  versions, and upper bounds in a CLI tool's metadata only cause resolver conflicts.

## R3. Build backend & packaging layout (FR-006, flat layout kept)

- **Decision**: `hatchling` build backend with
  `[tool.hatch.build.targets.wheel] only-include = ["hiburn", "hiburn_app.py"]`, and
  `[project.scripts] hiburn = "hiburn_app:main"`.
- **Rationale**: `main()` already lives in `hiburn_app.py`. Shipping that file as a top-level
  module gives a `hiburn` console script with **zero source changes**, and `./hiburn_app.py` keeps
  working from the repo root. Verified: the wheel contains exactly `hiburn/*.py` + `hiburn_app.py`,
  and both `hiburn --help` and `python hiburn_app.py --help` print identical usage.
- **Alternatives considered**: `uv_build` (prefers `src/` layout or a single module root; awkward
  with a top-level script beside the package); moving `main()` into `hiburn/cli.py` with a shim
  (a cleaner long-term layout, but a refactor outside this packaging-only feature);
  `setuptools` (heavier configuration for the same result).

## R4. Python version pinning

- **Decision**: Keep `requires-python = ">=3.14"` and commit `.python-version` with `3.14`.
- **Rationale**: Matches the Q1 answer and the existing `.venv`. `.python-version` lets uv
  automatically download a matching interpreter on machines that lack one (spec edge case:
  missing Python).
- **Alternatives considered**: No pin file. uv would then pick any interpreter that satisfies the
  range, and installs would be less reproducible.

## R5. Lock file & reproducibility (FR-003, FR-011, SC-003)

- **Decision**: Commit `uv.lock`. CI runs `uv sync --locked`, which fails if the lock is out of
  date relative to `pyproject.toml`.
- **Rationale**: Gives identical versions across machines and catches drift (spec edge case).

## R6. Dev dependencies & test runner (FR-002, FR-007, FR-009)

- **Decision**: Add `[dependency-groups] dev = ["pytest>=9.2.0", "pyyaml>=6.0", "twine>=6.0"]`.
  pyyaml and twine were added in rev. 3: pyyaml for the workflow tests, twine for `check-dist`. uv installs the `dev` group by
  default on `uv sync`/`uv run`; end users can skip it with `uv sync --no-dev`. The Makefile
  `run-tests` target becomes `uv run pytest -r p tests/`. `PYTHONPATH` is no longer needed because
  the project is installed in editable mode.
- **Rationale**: Standard PEP 735 dependency groups, which uv supports natively.

## R7. Pre-existing test failure (SC-004 blocker)

- **Finding**: `tests/test_ymodem.py::test_basic` fails on `master` independently of this
  feature. Commit `7d38600` ("add CRC16 and long-frame modes") made the transmitter use CRC16 when
  the receiver sends `C` (0x43), which is correct YMODEM behaviour. The test still expects the old
  1-byte checksum trailers (`\x1d`, `\xb4`).
- **Verification**: Computed CRC-16/XMODEM (`binascii.crc_hqx(payload, 0)`) of both 128-byte
  payloads independently: `0xa510` and `0x6f7d`. The code emits `\xa5\x10` for frame 0, which
  matches.
- **Second stale element (found during re-planning)**: The fake receiver sends `C`×10 + `NAK` +
  `ACK`×3, which matched the old handshake loop. The current code stops at the first `C` and reads
  the remaining `C`s as non-ACKs, so it retransmits frame 0. Fixing only the trailers still fails:
  `incoming[1]` is a duplicate of frame 0.
- **Decision**: In `test_basic`, use a realistic receiver sequence `C` + `ACK`×3 and CRC16
  trailers `\xa5\x10` and `\x6f\x7d`. Add `test_checksum_mode`, with `NAK` + `ACK`×3 and the
  original checksum trailers `\x1d` and `\xb4`, to keep that path covered. Both were verified
  passing in the prototype. This is a test-only change. Device-facing code is not touched
  (FR-012, Constitution I).
- **Observation (out of scope; not changed)**: Strict YMODEM receivers send `ACK` followed by `C`
  after block 0, and expect EOT/NAK/EOT plus a null end-of-batch block. The transmitter does not
  model either: a post-block-0 `C` would cause one harmless resend of block 1. `upload_y` is
  still a stub. Worth a separate spec, which should start with failing tests.
- **Alternatives considered**: Changing `ymodem.py` back to checksum mode. Rejected: that would
  change device-facing behaviour and regress correct protocol handling.

## R8. `SyntaxWarning` on Python 3.14

- **Finding**: `hiburn/u_boot_client.py:111` uses `"\;"`, an invalid escape sequence that
  triggers `SyntaxWarning` on 3.12+ and will become an error in a future Python.
- **Decision**: Change it to `"\\;"`. The runtime string is byte-for-byte identical (backslash +
  semicolon), so the commands sent to U-Boot do not change. This keeps FR-005 ("starts on every
  supported version") safe against future versions.

## R9. CI (FR-011)

- **Decision**: Keep the existing syntax-check job, bumping its checkout to `@v4`. Add a `test`
  job: `actions/checkout@v4` → `astral-sh/setup-uv@v6` → `make test` (whose `install`
  prerequisite runs `uv sync --locked`) → `make check-dist`. It is triggered on pull requests and
  pushes to `master`. *(Revised in rev. 3 to call Make targets, R17.)*

## R10. Root privileges for TFTP port 69 (edge case, FR-008)

- **Decision**: Document `sudo .venv/bin/hiburn …` (the venv's script runs under root without
  needing uv on root's `PATH`), and keep the existing pointers to `authbind` and `--ymodem`
  mode.
- **Rationale**: Running `uv run` under `sudo` uses root's uv cache and environment, so it is
  unreliable. Calling the venv binary directly is deterministic.

## R11. Version-control hygiene (FR-010)

- **Decision**: Extend `.gitignore` with `.venv/`, `__pycache__/`, `dist/`, `build/` and
  `*.egg-info/`. Keep the existing `*.pyc`.

## R12. Test-first sequencing for a packaging change (Constitution v1.1.0, Principle IV)

- **Decision**: Use three phases: R0 bootstrap (pytest only), R1 red (`tests/test_packaging.py`),
  then G green (packaging changes). See the plan's Test-First Strategy.
- **Verification (prototype)**: With only the bootstrap `pyproject.toml`, all 9 non-lock packaging
  cases failed, each for the expected reason (`ModuleNotFoundError` ×4, `AssertionError` ×2,
  `FileNotFoundError`, `SyntaxWarning`, non-zero exit). After the green changes and the YMODEM
  test correction, the full suite was **12 passed, 0 warnings**.
- **Note**: During the red phase, running the *whole* suite aborts at collection, because
  `test_ymodem.py` imports `hiburn`, which imports `serial`. The red run therefore targets
  `tests/test_packaging.py` explicitly.
- **Alternatives considered**: Writing tests after packaging (violates IV); shell-script checks
  only (not part of the standard test command, and harder to keep in CI).

## R13. Lock freshness cannot be a pytest case under `uv run`

- **Finding**: In the red prototype, a `uv lock --check` test *passed*, because `uv run`
  creates or updates `uv.lock` before pytest starts. A test that can't fail is not a valid check
  under Principle IV.
- **Decision**: Enforce lock freshness with `uv sync --locked` in CI (FR-011). Red evidence is the
  quickstart V2 negative check (edit deps without re-locking → `uv sync --locked` exits non-zero).

## R14. pytest configuration

- **Decision**: Use `[tool.pytest.ini_options]` with `pythonpath = ["."]`,
  `testpaths = ["tests"]` and `filterwarnings = ["ignore:telnetlib was removed:DeprecationWarning"]`.
- **Rationale**: `pythonpath` lets tests import the repo in R0 and R1, before the project is
  installed, and it replaces the Makefile's `PYTHONPATH=`. The filter silences the expected
  notice from the backport, which keeps output clean (verified: 0 warnings).

## R16. Spec amendment: Make targets & PyPI (Q1: A, Q2: A)

The decisions below were all prototyped on 2026-12-23. The red runs failed as predicted, and the
final suite was **33 passed in 1.2 s**.

## R17. Makefile as the single task interface

- **Decision**: Use a self-documenting Makefile, where each public target has a `## description`
  and `help` is the default goal (`grep`/`awk` over `$(MAKEFILE_LIST)`). Targets:
  - `help`
  - `install` (`uv sync --locked`)
  - `test` (depends on `install`; `uv run pytest -r p`)
  - `run-tests` (prerequisite alias of `test`)
  - `build` (depends on `clean`; `uv build --out-dir dist`)
  - `check-dist` (depends on `build`; `twine check --strict` + a clean-env wheel smoke test)
  - `publish-test`
  - `publish`
  - `check-tag`
  - `clean`

  A hidden `check-uv` prerequisite fails with an install link when uv is missing.
- **Rationale**: CI and the release job call the same targets that developers run, so there is
  one source of truth. `install` uses `--locked`, so a stale lock fails locally too (FR-003).
- **Alternatives considered**: `just`, `nox` or `tox` (an extra tool to install, against
  Principle V); calling uv directly in workflows (duplicates the logic and lets it drift).

## R18. Metadata validation & wheel smoke test (`check-dist`, FR-014, SC-008)

- **Decision**: Run `uv run twine check --strict dist/*` (twine is in the locked dev group), then
  `uv run --isolated --no-project --with dist/*.whl hiburn --help`.
- **Rationale**: twine is the reference validator for README rendering and metadata. uv has no
  equivalent check. The isolated run installs **only the built wheel** plus its declared deps, so
  it catches missing modules such as `hiburn_app.py` or an undeclared dependency. Verified: it
  installed 4 packages, and `hiburn --help` succeeded.
- **Alternatives considered**: `uvx twine` (unpinned, so not reproducible); `uv publish --dry-run`
  (doesn't validate rendering).

## R19. Release workflow: trusted publishing on tags (FR-018, Q1: A)

- **Decision**: `.github/workflows/release.yml`, triggered on `push: tags: ["v*"]`.
  - **`build` job:** `make check-tag TAG="$GITHUB_REF_NAME"` → `make test` → `make check-dist`
    → upload the `dist/` artifact.
  - **`publish` job:** `needs: build`, `environment: pypi`, `permissions: id-token: write`.
    It downloads the artifact, then runs `uv publish --trusted-publishing always dist/*`.
- **Rationale**:
  - The OIDC permission is granted only to the job that uploads.
  - The GitHub environment `pypi` acts as a manual gate (optional required reviewers) and is part
    of the trusted-publisher identity.
  - `--trusted-publishing always` fails loudly if OIDC isn't configured, rather than looking for
    a token.
  - There are no `secrets.` references and no hard-coded repository owner, so it works on
    upstream or on the fork (spec assumption). Both are tested.
- **Alternatives considered**: `pypa/gh-action-pypi-publish` (fine, but uv already does the job
  with one less third-party action); a single job (gives OIDC rights to the test steps too).

## R20. Local commands: `publish-test`, `publish`, `check-tag` (FR-015, FR-016, FR-018)

- **`publish-test`**:
  - Checks `TEST_PYPI_TOKEN` **first**. If it is missing, it exits non-zero before building,
    without creating `dist/` (tested).
  - Then runs `make test check-dist`, then
    `UV_PUBLISH_TOKEN=$TEST_PYPI_TOKEN uv publish --trusted-publishing never --publish-url https://test.pypi.org/legacy/`.
  - A dedicated variable name avoids accidentally reusing a real-PyPI token.
- **`publish`**: always exits non-zero, printing
  `git tag v<version> && git push origin v<version>` on stderr. Real uploads can't happen from a
  laptop.
- **`check-tag`**: compares `$(TAG)` with `v$(uv version --short)`. A mismatch fails with
  "does not match" (tested).
- Re-uploading an existing version is rejected by the index itself (immutable versions), so no
  extra guard is needed.

## R21. sdist contents leak

- **Finding**: Hatchling's default sdist includes every file not listed in `.gitignore`. In this
  repo that would publish `.specify/`, `.claude/`, `specs/` and `.idea/` to PyPI. Reproduced in
  the prototype, and caught by `test_sdist_contains_only_project_files`.
- **Decision**: `[tool.hatch.build.targets.sdist] only-include = ["hiburn", "hiburn_app.py",
  "tests", "README.md", "LICENSE", "pyproject.toml"]`. Hatchling always adds `.gitignore` itself,
  which is harmless, so the test allows it.

## R22. PyPI metadata & upstream credit (FR-013, FR-013a, FR-014)

- **Decision**:
  - `name = "hiburn"` (confirmed unclaimed on PyPI and TestPyPI on 2026-12-23).
  - `description`, `readme = "README.md"`, `license = "MIT"` (SPDX), `license-files = ["LICENSE"]`.
  - `authors = [{name = "OpenHisiIpCam team"}]`, keywords, classifiers (Beta, Console, POSIX
    :: Linux, Python 3.14, Embedded Systems).
  - `[project.urls]`: Homepage, Upstream and Issues, all pointing at `github.com/OpenHisiIpCam/hiburn`.
- **Rationale**: Credits upstream and keeps the MIT notice (FR-013a). twine `--strict` passes.
- **Upstream gate (FR-013a)**: This is enforced by process, not code. The PyPI trusted publisher
  and the GitHub `pypi` environment are created only after upstream agrees. Until then, the
  publish job fails at OIDC exchange and nothing uploads. The README gets a "Release" section with
  a line recording the agreement link.

## R23. README rendering on PyPI

- **Finding**: The README uses `<p align="center"><img src="images/...">`, which is a relative
  image path. It won't render on PyPI.
- **Decision**: Change the image `src` to an absolute
  `https://raw.githubusercontent.com/OpenHisiIpCam/hiburn/master/images/hiburn200.png` URL. This
  only affects how the image displays, not metadata validity. Confirm on the TestPyPI project page
  (quickstart V8).

## R24. Version single source (FR-017)

- **Decision**: `[project] version` in `pyproject.toml` is the only definition. Bump it with
  `uv version --bump patch|minor|major` (then re-lock and commit), and tag `v<version>`.
  `check-tag` enforces that the tag matches. Dynamic or VCS versioning is rejected as
  unnecessary (Principle V).

## R15. Test-first evidence in the PR (Constitution workflow gate)

- **Decision**: Commit order on the feature branch:
  1. R0 bootstrap.
  2. R1 red commit: the tests, plus the failing output pasted into the commit message or PR body.
  3. One or more green commits.
  4. README/refactor.

  The PR description links the red commit.
