"""Tests for the version stamp (item 15).

Every run prints, and every QC report contains, one line saying which code
made the result:

    Version: abc1234 (2026-12-16)

If the folder has changes that are not saved in git, the line says so. If git
cannot be read, the line says UNKNOWN. In every case the run still goes ahead:
the line is a label, not a gate.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from lmd_fiducial_matching.version import packages_line, version_line

_REPO = Path(__file__).resolve().parent.parent

_UNKNOWN = "Version: UNKNOWN (could not read git)"


def _git(folder, *args):
    environment = dict(os.environ)
    environment.update(
        {
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "GIT_AUTHOR_DATE": "2026-12-16T12:00:00",
            "GIT_COMMITTER_DATE": "2026-12-16T12:00:00",
        }
    )
    subprocess.run(
        ["git", *args],
        cwd=folder,
        check=True,
        capture_output=True,
        env=environment,
    )


@pytest.fixture
def small_repo(tmp_path):
    folder = tmp_path / "repo"
    folder.mkdir()
    _git(folder, "init", "-q")
    (folder / "a.txt").write_text("one\n")
    _git(folder, "add", "a.txt")
    _git(folder, "commit", "-q", "-m", "first")
    return folder


def test_clean_repo_gives_short_id_and_commit_date(small_repo):
    line = version_line(small_repo)
    assert re.fullmatch(r"Version: [0-9a-f]{7,} \(2026-12-16\)", line), line


def test_unsaved_change_to_a_tracked_file_is_labelled(small_repo):
    (small_repo / "a.txt").write_text("changed\n")
    line = version_line(small_repo)
    assert line.startswith("Version: "), line
    assert line.endswith(", with UNSAVED CHANGES"), line


def test_folder_that_is_not_a_git_folder_says_unknown(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert version_line(plain) == _UNKNOWN


def test_git_not_installed_says_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))  # a folder with no git in it
    assert version_line(_REPO) == _UNKNOWN


def test_packages_line_names_every_package_with_its_installed_version():
    import numpy

    line = packages_line()
    assert line.startswith("Packages: "), line
    for name in ("python", "numpy", "scipy", "scikit-image", "matplotlib", "pyyaml"):
        assert re.search(rf"\b{name} \d+\.\d+", line), (name, line)
    assert f"numpy {numpy.__version__}" in line


def test_a_package_that_is_not_installed_is_named_as_such_not_skipped(monkeypatch):
    import importlib.metadata as metadata

    real_version = metadata.version

    def fake_version(name):
        if name == "scipy":
            raise metadata.PackageNotFoundError(name)
        return real_version(name)

    monkeypatch.setattr(metadata, "version", fake_version)
    line = packages_line()
    assert "scipy NOT INSTALLED" in line, line
    assert "numpy " in line  # the others are still listed


# That the line really is the FIRST thing on screen and is in the QC report is
# proved, through the real engine, by tests/test_webapp_pages.py
# (test_the_real_engine_through_the_page_writes_the_same_files).
