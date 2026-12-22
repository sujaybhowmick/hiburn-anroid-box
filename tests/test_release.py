"""Make-target and PyPI release checks (spec 001: Stories 4-5).

Written test-first (Constitution IV): each check was run and seen to fail before the
corresponding Makefile / workflow / metadata change was made.
"""
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
needs_uv = pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")


def make(*args, env=None):
    """Run `make` in the repo root and capture its output."""
    full_env = {**os.environ, **(env or {})}
    return subprocess.run(
        ["make", "--no-print-directory", *args],
        cwd=ROOT, capture_output=True, text=True, env=full_env,
    )


def version():
    """The package version: the single source of truth in pyproject.toml."""
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def _wf(name):
    """Load a GitHub workflow; PyYAML parses the bare `on:` key as True."""
    data = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())
    data["on"] = data.get("on", data.get(True))
    return data
