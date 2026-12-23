# Data Model: uv Project Setup, Make Targets & PyPI Packaging

This feature has no runtime data. The entities are the packaging and release artifacts.

## Project metadata (`pyproject.toml`)

| Field | Value | Source |
|-------|-------|--------|
| `project.name` | `hiburn` | FR-013 (Q2: A) |
| `project.version` | `0.1.0`. This is the **only** version definition. | FR-017, R24 |
| `project.description` | Deploy automation tool for HiSilicon IP camera modules (U-Boot, TFTP, YMODEM) | FR-014 |
| `project.readme` | `README.md` | FR-014 |
| `project.license` / `license-files` | `MIT` / `["LICENSE"]` | FR-013a, FR-014 |
| `project.authors` | `[{name = "OpenHisiIpCam team"}]` | FR-013a |
| `project.keywords`, `classifiers` | hisilicon, u-boot, …; Beta, Console, POSIX :: Linux, Python 3.14, Embedded Systems | FR-014, R22 |
| `project.urls` | Homepage, Upstream, Issues → `github.com/OpenHisiIpCam/hiburn` | FR-013a, R22 |
| `project.requires-python` | `>=3.14` | FR-005 |
| `project.dependencies` | `pyserial>=3.5`, `standard-telnetlib>=3.13.0`, `tftpy>=0.8.7` | FR-001, R1–R2 |
| `project.scripts.hiburn` | `hiburn_app:main` | FR-006, R3 |
| `dependency-groups.dev` | `pytest>=9.2.0`, `pyyaml>=6.0`, `twine>=6.0` | FR-002, R6 |
| `build-system` | `hatchling` | R3 |
| `tool.hatch.build.targets.wheel.only-include` | `["hiburn", "hiburn_app.py"]` | R3 |
| `tool.hatch.build.targets.sdist.only-include` | `["hiburn", "hiburn_app.py", "tests", "README.md", "LICENSE", "pyproject.toml"]` | R21 |
| `tool.pytest.ini_options` | `pythonpath=["."]`, `testpaths=["tests"]`, telnetlib warning filter | R14 |

**Validation**:

- `tests/test_packaging.py::test_metadata` and `tests/test_release.py::test_metadata_for_pypi`
  check these fields.
- `twine check --strict` passes.

## Lock record (`uv.lock`) and interpreter pin (`.python-version`)

- `uv.lock` is committed and must stay consistent with `pyproject.toml`. `make install` and CI
  run `uv sync --locked`, which fails if it is stale.
- `.python-version` contains `3.14`.

## Project environment (`.venv/`)

- Created by `make install` / `uv sync`. Disposable and git-ignored.

## Distribution packages (`dist/`)

| Artifact | Name | Contents rule |
|----------|------|---------------|
| Wheel | `hiburn-<version>-py3-none-any.whl` | Only `hiburn/` + `hiburn_app.py` (+ dist-info, LICENSE) |
| sdist | `hiburn-<version>.tar.gz` | Only the R21 allow-list (+ PKG-INFO, `.gitignore`) |

- **Lifecycle**: `make clean` → (no `dist/`) → `make build` → (exactly 2 files for the current
  version) → `make check-dist` (validated) → uploaded. Once uploaded, a version is immutable.
- **Invariant**: `dist/` never contains files from an older version, because `build` depends on
  `clean`.

## Release

| Field | Rule |
|-------|------|
| Tag | `v<project.version>`. `make check-tag` / the release job fail on a mismatch. |
| Targets | TestPyPI (manual, `make publish-test`, `TEST_PYPI_TOKEN`) and PyPI (CI only, trusted publishing, environment `pypi`) |
| Preconditions | `make test` + `make check-dist` pass in the same run (FR-015). For PyPI: the upstream agreement is recorded (FR-013a) and the trusted publisher is registered. |

**State transitions:**

1. Version bumped (`uv version --bump …`, re-lock, commit).
2. *(optional)* TestPyPI upload.
3. Tag pushed.
4. CI `build` job (check-tag → test → check-dist).
5. `publish` job, after the `pypi` environment's approval if it requires one.
6. Released.

A failure at any step stops the release, and nothing is uploaded.
