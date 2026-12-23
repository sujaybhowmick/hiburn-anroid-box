# Quickstart Validation: uv-Based Project Setup

Validation scenarios proving the feature works end to end. The commands are specified in
[contracts/cli-and-dev-commands.md](./contracts/cli-and-dev-commands.md).

## Prerequisites

- GNU/Linux host with `uv` installed (`curl -LsSf https://astral.sh/uv/install.sh | sh`).
- No Python 3.14 required; uv provisions it from `.python-version`.

## V0. Red phase evidence (Constitution IV), run before any packaging change

After the bootstrap `pyproject.toml` (pytest only) and the new `tests/test_packaging.py` are in
place:

```console
uv run pytest tests/test_packaging.py -q   # expect: 9 failed (imports, metadata, help, entry point,
                                           #         SyntaxWarning, .venv not ignored)
uv run pytest tests/test_release.py -q     # expect: 19 failed, 2 passed (characterization:
                                           #         run-tests exists, no .pypirc)
make run-tests                             # expect: non-zero (old pytest-3/PYTHONPATH recipe)
```

Paste this output into the red commit message or the PR body (plan R15).

**Hardware smoke test (V6), written before implementation:** run
`hiburn --serial <port>:115200 printenv` on a real board. Expected result: the U-Boot environment
is printed and the exit status is 0. Record the result after the green phase.

## V1. Fresh install & run (Story 1, SC-001, SC-002, SC-005)

```console
git clone <repo> hiburn-check && cd hiburn-check
uv sync                        # expect: exit 0, .venv/ created, no sudo prompt
uv run hiburn --help           # expect: usage listing all 7 actions, exit 0
uv run ./hiburn_app.py --help  # expect: same usage text
uv run python -c "import hiburn.serial_over_telnet"   # expect: exit 0 (telnet backport)
```

Time V1 from clone to the first help output. Target: under 2 minutes.

## V2. Reproducibility (SC-003, FR-003)

```console
uv sync --locked               # expect: exit 0
uv pip freeze > /tmp/a.txt     # on machine A; repeat on machine B → diff is empty
```

Negative check: add a dependency to `pyproject.toml` without re-locking, then run
`uv sync --locked`. Expect a non-zero exit with a message saying the lock is out of date.
Revert afterwards.

## V3. Tests (Story 2, SC-004)

```console
make test                      # expect: all pass (33 in prototype), 0 warnings
make run-tests                 # expect: same (alias)
uv sync --no-dev && uv run --no-dev hiburn --help   # expect: works without pytest installed
```

## V4. Named command (Story 3)

```console
uv tool install . && cd /tmp && hiburn --help   # expect: usage, exit 0
uv tool uninstall hiburn
```

## V5. Root/TFTP path (edge case)

```console
sudo .venv/bin/hiburn --help   # expect: usage, exit 0
```

## V6. No device-behaviour change (FR-012, Constitution I)

- Run `git diff master -- hiburn/ hiburn_app.py`. Expect only the `"\;"` → `"\\;"` escape fix,
  which produces an identical runtime string.
- Optional hardware smoke test: `uv run hiburn --serial /dev/ttyUSB0:115200 printenv` on a real
  device prints the U-Boot environment. Record the SoC/board in the PR.

## V7. Hygiene & distribution checks (FR-010, FR-014, SC-008)

```console
make                           # expect: help listing 10 targets (SC-006)
make check-dist                # expect: twine PASSED for sdist + wheel; "check-dist: OK"
tar tzf dist/hiburn-*.tar.gz   # expect: only hiburn/, hiburn_app.py, tests/, README.md, LICENSE,
                               #         pyproject.toml, PKG-INFO, .gitignore (no .specify/.claude/specs/.idea)
make check-tag TAG=v9.9.9      # expect: non-zero, "does not match"
make publish                   # expect: non-zero, prints "git tag v0.1.0 && git push origin v0.1.0"
env -u TEST_PYPI_TOKEN make publish-test   # expect: non-zero, names TEST_PYPI_TOKEN, no dist/ rebuilt
make clean && git status --porcelain       # expect: no .venv/, __pycache__/, dist/, *.egg-info entries
```

## V8. TestPyPI dry run (Story 5 AS2/AS5), manual, needs a TestPyPI token

```console
export TEST_PYPI_TOKEN=pypi-…           # never commit this
make publish-test                        # expect: tests + check-dist pass, upload succeeds
uvx --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ \
    hiburn --help                        # expect: usage, exit 0 (SC-007: < 1 min)
```

Check that the TestPyPI project page renders the README, including the logo (R23). Re-running
`make publish-test` with the same version must fail with a "file already exists" error (edge case).

## V9. Release workflow (FR-018), after the upstream agreement and PyPI trusted-publisher setup

1. Push a mismatched tag (e.g. `v0.0.0-test`) to a fork → the `build` job fails at
   `check-tag`, and the `publish` job never runs.
2. Push `v0.1.0` → `build` passes → the `publish` job (environment `pypi`, after approval if
   reviewers are configured) uploads through trusted publishing.
3. `uvx hiburn --help` from PyPI → usage, exit 0 (SC-007).

## V10. No credentials committed (SC-009)

```console
git log -p | grep -E "pypi-[A-Za-z0-9_-]{20,}"   # expect: no output
```
