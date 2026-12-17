"""Tests for the output folder the operator types (item 13).

The page has a text box for the output folder. What is typed is outside input,
so it is checked at the very start of a run, before any other work:
empty -> stop; "~" -> home folder; relative -> made absolute and shown on
screen; an existing FILE -> stop; missing folder -> created; unwritable folder
or weird text -> stop with a clear message naming the path. A tiny test file is
written and removed to prove the folder is really writable.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from lmd_fiducial_matching.cli import run_preview_qc, run_registration
from lmd_fiducial_matching.core import (
    OutputFolderProblem,
    prepare_output_folder,
)
from lmd_fiducial_matching.session import run_captured, stop_message

_REPO = Path(__file__).resolve().parent.parent
_D3 = _REPO / "test_input_files" / "refiducialcoordinates_3"


# ---------------------------------------------------------------------------
# prepare_output_folder
# ---------------------------------------------------------------------------


def test_existing_folder_is_returned_as_an_absolute_path(tmp_path):
    result = prepare_output_folder(str(tmp_path))
    assert result == tmp_path.resolve()
    assert result.is_absolute()


def test_missing_folder_is_created_including_parents(tmp_path):
    target = tmp_path / "a" / "b" / "results"
    result = prepare_output_folder(str(target))
    assert result.is_dir()
    assert result == target.resolve()


def test_tilde_means_the_home_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    result = prepare_output_folder("~/my_results")
    assert result == (tmp_path / "my_results").resolve()
    assert result.is_dir()


def test_relative_path_is_made_absolute_from_the_current_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = prepare_output_folder("results")
    assert result == (tmp_path / "results").resolve()
    assert result.is_absolute()


def test_surrounding_spaces_are_trimmed(tmp_path):
    result = prepare_output_folder(f"  {tmp_path}  ")
    assert result == tmp_path.resolve()


def test_a_path_may_contain_spaces_inside(tmp_path):
    result = prepare_output_folder(str(tmp_path / "my results"))
    assert result.name == "my results"
    assert result.is_dir()


@pytest.mark.parametrize("empty", ["", "   ", "\t", "\n"])
def test_empty_path_is_refused(empty):
    with pytest.raises(OutputFolderProblem, match="empty"):
        prepare_output_folder(empty)


@pytest.mark.parametrize("not_text", [None, 5, 1.5, ["a"], {"a": 1}])
def test_a_non_text_path_is_refused(not_text):
    with pytest.raises(OutputFolderProblem):
        prepare_output_folder(not_text)


def test_a_ready_made_path_object_is_accepted_like_the_same_text(tmp_path):
    assert prepare_output_folder(tmp_path / "x") == (tmp_path / "x").resolve()


@pytest.mark.parametrize("bad", ["a\x00b", "a\x01b", "res\nults"])
def test_control_characters_are_refused(bad, tmp_path):
    with pytest.raises(OutputFolderProblem, match="character"):
        prepare_output_folder(str(tmp_path / bad))


def test_an_absurdly_long_path_is_refused(tmp_path):
    with pytest.raises(OutputFolderProblem, match="long"):
        prepare_output_folder(str(tmp_path / ("x" * 5000)))


def test_a_path_that_is_a_file_is_refused_and_names_the_path(tmp_path):
    a_file = tmp_path / "not_a_folder.txt"
    a_file.write_text("hello")
    with pytest.raises(OutputFolderProblem) as caught:
        prepare_output_folder(str(a_file))
    assert str(a_file.resolve()) in str(caught.value)
    assert "file" in str(caught.value).lower()
    assert a_file.read_text() == "hello"  # untouched


def test_a_folder_inside_a_file_cannot_be_created(tmp_path):
    a_file = tmp_path / "plain.txt"
    a_file.write_text("x")
    with pytest.raises(OutputFolderProblem) as caught:
        prepare_output_folder(str(a_file / "sub"))
    assert "plain.txt" in str(caught.value)


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_a_read_only_folder_is_refused_before_any_work(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        with pytest.raises(OutputFolderProblem) as caught:
            prepare_output_folder(str(locked))
        assert str(locked.resolve()) in str(caught.value)
        assert "write" in str(caught.value).lower()
    finally:
        locked.chmod(stat.S_IRWXU)


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_a_folder_that_cannot_be_created_inside_a_read_only_parent(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        with pytest.raises(OutputFolderProblem) as caught:
            prepare_output_folder(str(locked / "new"))
        assert "locked" in str(caught.value)
    finally:
        locked.chmod(stat.S_IRWXU)


def test_the_write_test_file_is_removed_again(tmp_path):
    prepare_output_folder(str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_existing_files_in_the_folder_are_left_alone(tmp_path):
    keep = tmp_path / "keep.txt"
    keep.write_text("keep me")
    prepare_output_folder(str(tmp_path))
    assert keep.read_text() == "keep me"
    assert [p.name for p in tmp_path.iterdir()] == ["keep.txt"]


def test_a_stale_write_test_file_name_is_not_clobbered(tmp_path):
    """Adversarial: if a file with the probe's likely name already exists it
    must survive; the probe uses a unique name."""
    keep = tmp_path / ".lmd_write_test"
    keep.write_text("mine")
    prepare_output_folder(str(tmp_path))
    assert keep.read_text() == "mine"


def test_problem_is_a_value_error_and_has_a_short_stopped_message():
    problem = OutputFolderProblem("Output folder is empty.")
    assert isinstance(problem, ValueError)
    text, code = stop_message(problem)
    assert code == 1
    assert text.startswith("Stopped: Output folder is empty.")
    assert "Traceback" not in text


# ---------------------------------------------------------------------------
# Wired into the runs
# ---------------------------------------------------------------------------


def _copy(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _register(tmp_path, folder, **kwargs):
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / "S001_lmd.txt")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "S001_scope.txt")
    return run_registration(
        lmd_fiducials_path=lmd,
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_path=None,
        output_dir=folder,
        target_radius=15,
        prompt_fn=lambda message: True,
        barcode="S001",
        **kwargs,
    )


def test_register_shows_the_full_output_folder_on_screen(tmp_path, capsys):
    folder = tmp_path / "results"
    _register(tmp_path, str(folder))
    assert f"Output folder: {folder.resolve()}" in capsys.readouterr().out


def test_register_with_a_relative_output_dir_shows_the_resolved_path(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    _register(tmp_path, "rel_results")
    assert f"Output folder: {(tmp_path / 'rel_results').resolve()}" in (
        capsys.readouterr().out
    )
    assert (tmp_path / "rel_results" / "S001_lmd_targets.txt").exists()


def test_register_with_an_empty_output_dir_stops_before_any_work(tmp_path):
    with pytest.raises(OutputFolderProblem):
        _register(tmp_path, "   ")


def test_register_stops_when_the_output_dir_is_a_file(tmp_path):
    a_file = tmp_path / "taken.txt"
    a_file.write_text("x")
    with pytest.raises(OutputFolderProblem):
        _register(tmp_path, str(a_file))


def test_a_folder_problem_comes_out_of_run_captured_as_short_text(tmp_path):
    a_file = tmp_path / "taken.txt"
    a_file.write_text("x")
    out = run_captured(lambda: _register(tmp_path, str(a_file)))
    assert out.exit_code == 1
    # The version line (item 15) comes first; the short stop message follows
    # it and is the last thing on screen.
    assert out.text.lstrip().startswith("Version: ")
    assert out.text.rstrip().splitlines()[-1].startswith("Stopped: ")
    assert "taken.txt" in out.text


def test_preview_creates_and_announces_the_folder_too(tmp_path, capsys):
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "scope.txt")
    run_preview_qc(
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_dir=str(tmp_path / "pv"),
        target_radius=15,
        prompt_fn=lambda message: True,
    )
    assert f"Output folder: {(tmp_path / 'pv').resolve()}" in capsys.readouterr().out


def test_preview_refuses_an_output_dir_that_is_a_file(tmp_path):
    a_file = tmp_path / "taken.txt"
    a_file.write_text("x")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "scope.txt")
    with pytest.raises(OutputFolderProblem):
        run_preview_qc(
            instrument_path=instrument,
            instrument_type="palmrobo",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=None,
            output_dir=str(a_file),
            target_radius=15,
            prompt_fn=lambda message: True,
        )


def test_the_output_path_option_still_works_without_the_folder_check(tmp_path):
    """--output (a file path) keeps its old behaviour."""
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / "S001_lmd.txt")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "S001_scope.txt")
    run_registration(
        lmd_fiducials_path=lmd,
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_path=tmp_path / "o" / "mine.txt",
        target_radius=15,
        prompt_fn=lambda message: True,
        barcode="S001",
    )
    assert (tmp_path / "o" / "mine.txt").exists()
