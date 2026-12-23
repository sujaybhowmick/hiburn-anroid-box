"""Packaging checks for the uv-based project (spec 001: Stories 1-3).

Written test-first (Constitution IV): each check was run and seen to fail before the
corresponding packaging change was made.
"""
import importlib
import shutil
import subprocess
import sys
import tomllib
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
needs_uv = pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
ACTIONS = ["printenv", "ping", "download", "download_sf", "upload", "upload_y", "boot"]


def _project():
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]


def _dep_names(deps):
    """'pyserial>=3.5' -> 'pyserial'."""
    names = set()
    for dep in deps:
        for sep in "<>=!~; [":
            dep = dep.split(sep)[0]
        names.add(dep.strip().lower())
    return names


def _assert_help_lists_actions(cmd):
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    for action in ACTIONS:
        assert action in result.stdout, action


# --- User Story 1: one-command install and run ------------------------------------

@pytest.mark.parametrize("module", ["serial", "tftpy", "telnetlib", "hiburn.serial_over_telnet"])
def test_runtime_modules_import(module):
    """FR-001/FR-005: every runtime import resolves on the supported Python."""
    importlib.import_module(module)


def test_metadata_runtime():
    """FR-001/FR-005: runtime deps and supported Python range are declared."""
    project = _project()
    assert {"pyserial", "tftpy", "standard-telnetlib"} <= _dep_names(project["dependencies"])
    assert project["requires-python"] == ">=3.14"


def test_legacy_script_help():
    """FR-006/FR-012: ./hiburn_app.py keeps working and lists every action."""
    _assert_help_lists_actions([sys.executable, "hiburn_app.py", "--help"])


def test_sources_compile_without_syntax_warnings():
    """FR-005: no invalid escape sequences that future Pythons will reject."""
    for path in [ROOT / "hiburn_app.py", *sorted((ROOT / "hiburn").glob("*.py"))]:
        with warnings.catch_warnings():
            warnings.simplefilter("error", SyntaxWarning)
            compile(path.read_text(), str(path), "exec")


def test_env_dir_ignored():
    """FR-010: the local environment is never committed."""
    assert subprocess.run(["git", "check-ignore", "-q", ".venv"], cwd=ROOT).returncode == 0


# --- User Story 2: tests through project tooling ---------------------------------

def test_dev_group_declared():
    """FR-002: dev-only tools are separate from runtime dependencies."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    dev = _dep_names(pyproject["dependency-groups"]["dev"])
    assert {"pytest", "pyyaml", "twine"} <= dev
    assert not dev & _dep_names(pyproject["project"]["dependencies"])


# --- User Story 3: installable as a named command ---------------------------------

def test_metadata_entry_point():
    """FR-006: the `hiburn` console script points at the existing main()."""
    assert _project().get("scripts", {}).get("hiburn") == "hiburn_app:main"


def test_entry_point_help():
    """FR-006/Story 3: the installed `hiburn` command lists every action."""
    _assert_help_lists_actions([str(Path(sys.executable).parent / "hiburn"), "--help"])
