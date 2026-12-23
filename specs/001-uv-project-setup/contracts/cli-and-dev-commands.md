# Contract: User-Facing Commands

HiBurn's interface is its CLI. This feature adds an installation and developer command surface
and must not change the existing CLI.

## C1. Install (FR-004)

| Command | Result |
|---------|--------|
| `uv sync` | Creates or updates `.venv/` with runtime + dev deps at locked versions. Exit 0. |
| `uv sync --no-dev` | Same, runtime deps only. |
| `uv sync --locked` | Fails (non-zero) if `uv.lock` is out of date. Used in CI. |

No `sudo` and no system packages are required.

## C2. Run (FR-006)

All of the following MUST produce identical `--help` output (modulo `prog` name) and identical
behaviour:

| Invocation | Context |
|------------|---------|
| `uv run hiburn [args]` | From repo, any shell |
| `.venv/bin/hiburn [args]` | After `uv sync`; also via `sudo` for TFTP port 69 |
| `uv run ./hiburn_app.py [args]` / `uv run python hiburn_app.py [args]` | Legacy script path |
| `uv tool install .` then `hiburn [args]` | Global named command (Story 3) |

**Invariant (FR-012)**: The set of options, actions (`printenv`, `ping`, `download`,
`download_sf`, `upload`, `upload_y`, `boot`), defaults and U-Boot commands is unchanged from
`master`.

## C3. Test (FR-007, FR-009)

| Command | Result |
|---------|--------|
| `make test` / `uv run pytest` | Runs `tests/` (`test_packaging.py`, `test_release.py`, `test_ymodem.py`). All pass (33 in the prototype). |
| `uv run pytest tests/test_packaging.py tests/test_release.py` | Red phase only: failures before the changes (see plan R1). |
| `make run-tests` | Alias of `make test`. |

All Make targets are specified in [make-and-release.md](./make-and-release.md).

## C5. Install from PyPI (Story 5, SC-007)

| Command | Result |
|---------|--------|
| `uv tool install hiburn` / `pipx install hiburn` / `pip install hiburn` | Installs the `hiburn` command |
| `uvx hiburn --help` | Runs once in a throwaway env |
| `uvx --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ hiburn --help` | Same, from TestPyPI |

## C4. CI (FR-011)

On every pull request to `master`: the existing syntax-check job passes, **and** a test job runs
`make test` (which runs `uv sync --locked`) and `make check-dist`, and both pass. See
[make-and-release.md](./make-and-release.md) M2 and M3.
