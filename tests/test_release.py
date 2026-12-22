"""Make-target and PyPI release checks (spec 001: Stories 4-5).

Written test-first (Constitution IV): each check was run and seen to fail before the
corresponding Makefile / workflow / metadata change was made.
"""
import os
import re
import shutil
import subprocess
import tomllib
import zipfile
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


TARGETS = ["help", "install", "test", "run-tests", "build", "check-dist",
           "publish-test", "publish", "check-tag", "clean"]


# --- User Story 4: common developer tasks via make --------------------------------

def test_help_is_default_and_lists_all_targets():
    """FR-009/SC-006: bare `make` lists every target with a description."""
    result = make()
    assert result.returncode == 0, result.stderr
    for target in TARGETS:
        assert re.search(rf"^\s*{re.escape(target)}\s+\S", result.stdout, re.M), target


@pytest.mark.parametrize("target", TARGETS)
def test_target_exists(target):
    """FR-009: every documented target is defined."""
    assert make("-n", target, "TAG=v0").returncode == 0, target


def test_run_tests_is_alias_of_test():
    """US4-AS3: the legacy `run-tests` target delegates to `test`."""
    assert re.search(r"^run-tests:.*\btest\b", (ROOT / "Makefile").read_text(), re.M)


def test_install_uses_locked():
    """FR-003: `make install` refuses a stale lock file."""
    assert "uv sync --locked" in make("-n", "install").stdout


def test_missing_uv_reports_install_link():
    """Spec edge case: a missing uv is named, with install instructions."""
    result = make("install", "UV=/nonexistent/uv")
    assert result.returncode != 0
    assert "uv" in result.stderr and "docs.astral.sh/uv" in result.stderr


@needs_uv
def test_check_tag():
    """FR-018: the release tag must match the package version."""
    assert make("check-tag", f"TAG=v{version()}").returncode == 0
    result = make("check-tag", "TAG=v999.0.0")
    assert result.returncode != 0 and "does not match" in result.stderr


def test_publish_refuses_local_upload():
    """FR-018: real PyPI uploads are CI-only; `make publish` explains how to tag."""
    result = make("publish")
    assert result.returncode != 0 and "git tag" in result.stderr


def test_publish_test_requires_token_before_doing_anything():
    """FR-016/edge case: a missing TestPyPI token fails before building."""
    shutil.rmtree(ROOT / "dist", ignore_errors=True)
    env = {k: v for k, v in os.environ.items() if k not in ("TEST_PYPI_TOKEN", "UV_PUBLISH_TOKEN")}
    result = subprocess.run(["make", "--no-print-directory", "publish-test"],
                            cwd=ROOT, capture_output=True, text=True, env=env)
    assert result.returncode != 0 and "TEST_PYPI_TOKEN" in result.stderr
    assert not (ROOT / "dist").exists()


def test_publish_test_runs_test_and_check_dist_first():
    """FR-015: TestPyPI uploads only after the suite and check-dist pass."""
    out = make("-n", "publish-test", env={"TEST_PYPI_TOKEN": "dummy"}).stdout
    assert "test check-dist" in out and "uv publish" in out
    assert out.index("test check-dist") < out.index("uv publish")
    assert "test.pypi.org" in out


@needs_uv
def test_build_produces_clean_sdist_and_wheel_with_launcher():
    """FR-009/edge cases: build starts clean; the wheel ships the launcher."""
    stale = ROOT / "dist" / "hiburn-0.0.0-py3-none-any.whl"
    stale.parent.mkdir(exist_ok=True)
    stale.write_text("stale")
    result = make("build")
    assert result.returncode == 0, result.stderr
    files = sorted(p.name for p in (ROOT / "dist").iterdir() if p.suffix in (".whl", ".gz"))
    assert files == [f"hiburn-{version()}-py3-none-any.whl", f"hiburn-{version()}.tar.gz"]
    names = zipfile.ZipFile(ROOT / "dist" / files[0]).namelist()
    assert "hiburn_app.py" in names and "hiburn/__init__.py" in names


@needs_uv
def test_check_dist_passes():
    """FR-014/SC-008: metadata validates and the wheel runs in a clean env."""
    result = make("check-dist")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "check-dist: OK" in result.stdout


def test_clean_removes_outputs():
    """FR-009: `make clean` removes build outputs."""
    (ROOT / "dist").mkdir(exist_ok=True)
    (ROOT / "dist" / "junk").write_text("x")
    assert make("clean").returncode == 0
    assert not (ROOT / "dist").exists()


def test_ci_workflow_runs_make_test():
    """FR-011: CI runs the suite through the same make target as developers."""
    jobs = _wf("main.yml")["jobs"]
    assert any("make test" in step.get("run", "") for job in jobs.values() for step in job["steps"])


# --- User Story 5: install HiBurn from PyPI ----------------------------------------

def test_metadata_for_pypi():
    """FR-013/FR-013a/FR-014: PyPI metadata is complete and credits upstream."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["name"] == "hiburn"
    assert project["readme"] == "README.md"
    assert project["license"] == "MIT" and "LICENSE" in project["license-files"]
    assert project.get("description")
    assert project.get("keywords") and project.get("classifiers")
    assert any("OpenHisiIpCam" in author.get("name", "") for author in project["authors"])
    assert "github.com/OpenHisiIpCam/hiburn" in project["urls"]["Upstream"]


@needs_uv
def test_sdist_contains_only_project_files(tmp_path):
    """FR-014: no repo tooling (.specify/, .claude/, specs/, .idea/) leaks to PyPI."""
    import tarfile
    subprocess.run(["uv", "build", "--sdist", "-o", str(tmp_path)],
                   cwd=ROOT, check=True, capture_output=True)
    names = tarfile.open(next(tmp_path.glob("*.tar.gz"))).getnames()
    top = {name.split("/", 2)[1] for name in names if name.count("/") >= 1}
    allowed = {"hiburn", "hiburn_app.py", "tests", "README.md", "LICENSE", "pyproject.toml",
               "PKG-INFO", ".gitignore"}
    assert top <= allowed, top - allowed


def test_release_workflow_trusted_publishing_on_tags():
    """FR-018/FR-016: tag-triggered release via trusted publishing, no secrets."""
    workflow = _wf("release.yml")
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text()
    assert workflow["on"]["push"]["tags"] == ["v*"]
    publish = next(job for job in workflow["jobs"].values() if job.get("environment") == "pypi")
    assert publish["permissions"]["id-token"] == "write"
    assert "build" in str(publish["needs"])
    runs = " ".join(step.get("run", "") for step in workflow["jobs"]["build"]["steps"])
    assert runs.index("check-tag") < runs.index("make test") < runs.index("check-dist")
    assert "uv publish" in text and "secrets." not in text
    assert "sujaybhowmick" not in text and "OpenHisiIpCam" not in text


def test_no_committed_credentials():
    """SC-009: no PyPI credentials file in the repo."""
    assert not (ROOT / ".pypirc").exists()
