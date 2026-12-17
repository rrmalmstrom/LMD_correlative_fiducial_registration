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

from lmd_fiducial_matching.cli import run_preview_qc, run_registration
from lmd_fiducial_matching.version import describe_version, version_line

_REPO = Path(__file__).resolve().parent.parent
_D3 = _REPO / "test_input_files" / "refiducialcoordinates_3"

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


def test_id_in_the_line_is_the_real_head_commit(small_repo):
    real = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=small_repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert version_line(small_repo).startswith(f"Version: {real} (")


def test_unsaved_change_to_a_tracked_file_is_labelled(small_repo):
    (small_repo / "a.txt").write_text("changed\n")
    line = version_line(small_repo)
    assert line.startswith("Version: "), line
    assert line.endswith(", with UNSAVED CHANGES"), line


def test_a_new_untracked_file_counts_as_unsaved_change(small_repo):
    (small_repo / "new.txt").write_text("x\n")
    assert version_line(small_repo).endswith(", with UNSAVED CHANGES")


def test_folder_that_is_not_a_git_folder_says_unknown(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert version_line(plain) == _UNKNOWN


def test_git_not_installed_says_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))  # a folder with no git in it
    assert version_line(_REPO) == _UNKNOWN


def test_missing_folder_says_unknown_and_does_not_crash(tmp_path):
    assert version_line(tmp_path / "no_such_folder") == _UNKNOWN


def test_describe_version_returns_none_when_git_cannot_answer(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert describe_version(plain) is None


def test_the_real_tool_folder_gives_a_real_version():
    # The tests run from the repository, so the real folder must be readable.
    line = version_line()
    assert line.startswith("Version: ")
    assert "UNKNOWN" not in line


# ---------------------------------------------------------------------------
# The line reaches the screen and the QC report in both entry points.
# ---------------------------------------------------------------------------


def _copy(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def test_register_screen_and_report_carry_the_version_line(tmp_path, capsys):
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / "lmd.txt")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "scope.txt")
    run_registration(
        lmd_fiducials_path=lmd,
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_path=None,
        output_dir=tmp_path / "out",
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )
    screen = capsys.readouterr().out
    report = (tmp_path / "out" / "lmd_targets_qc_report.md").read_text(encoding="utf-8")
    # On screen it is the very first line, before anything else.
    assert screen.lstrip().startswith("Version: "), screen[:200]
    assert "Version: " in report


def test_preview_screen_and_report_carry_the_version_line(tmp_path, capsys):
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "scope.txt")
    run_preview_qc(
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_dir=tmp_path / "preview",
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )
    screen = capsys.readouterr().out
    report = (tmp_path / "preview" / "preview_qc_report.md").read_text(encoding="utf-8")
    assert screen.lstrip().startswith("Version: "), screen[:200]
    assert "Version: " in report


def test_a_stopped_run_still_shows_the_version_first(tmp_path, capsys):
    """Even when the run stops straight away (bad barcode), the first thing on
    screen says which code was running."""
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / "lmd.txt")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "scope.txt")
    with pytest.raises(ValueError):
        run_registration(
            lmd_fiducials_path=lmd,
            instrument_path=instrument,
            instrument_type="palmrobo",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=None,
            output_path=None,
            output_dir=tmp_path / "out",
            prompt_fn=lambda message: True,
            barcode="NOPE",
        )
    assert capsys.readouterr().out.lstrip().startswith("Version: ")
