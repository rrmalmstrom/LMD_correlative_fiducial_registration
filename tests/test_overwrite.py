"""Tests for the overwrite question (item 14).

If files with the output names already exist (a rerun for the same barcode),
the tool asks BEFORE any work. Only an explicit yes continues; at that moment
the old files are deleted, so a new FAIL report can never sit next to an old
PASS LMD file. No, a blank answer, or no answer stops the run and leaves
everything untouched. Files of other barcodes and unrelated files are never
asked about and never touched.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lmd_fiducial_matching.cli import run_preview_qc, run_registration
from lmd_fiducial_matching.core import (
    OperatorStop,
    confirm_overwrite,
    existing_outputs,
    output_names,
)
from lmd_fiducial_matching.session import run_captured

_REPO = Path(__file__).resolve().parent.parent
_D3 = _REPO / "test_input_files" / "refiducialcoordinates_3"


# ---------------------------------------------------------------------------
# existing_outputs
# ---------------------------------------------------------------------------


def test_no_existing_outputs_in_an_empty_folder(tmp_path):
    assert existing_outputs(output_names(tmp_path, "S001", "register")) == []


def test_existing_outputs_lists_only_the_files_that_are_there(tmp_path):
    names = output_names(tmp_path, "S001", "register")
    names.report.write_text("old")
    assert existing_outputs(names) == [names.report]


def test_existing_outputs_skips_the_lmd_file_in_preview_mode(tmp_path):
    names = output_names(tmp_path, "S001", "preview")
    names.plots.write_text("old")
    assert existing_outputs(names) == [names.plots]


def test_a_folder_with_an_output_name_counts_as_existing(tmp_path):
    """Adversarial: something odd (a folder) sits at an output name. It must be
    reported, not silently ignored or deleted."""
    names = output_names(tmp_path, "S001", "register")
    names.report.mkdir()
    assert names.report in existing_outputs(names)


# ---------------------------------------------------------------------------
# confirm_overwrite
# ---------------------------------------------------------------------------


def _old_files(tmp_path, barcode="S001", mode="register"):
    names = output_names(tmp_path, barcode, mode)
    for path in (names.lmd_file, names.report, names.plots):
        if path is not None:
            path.write_text("old")
    return names


def test_no_old_files_means_no_question(tmp_path):
    asked = []
    confirm_overwrite(
        output_names(tmp_path, "S001", "register"),
        lambda message: asked.append(message) or True,
    )
    assert asked == []


def test_yes_deletes_all_old_files_and_nothing_else(tmp_path):
    names = _old_files(tmp_path)
    other = tmp_path / "keep_me.txt"
    other.write_text("unrelated")
    other_barcode = _old_files(tmp_path, barcode="S002")

    confirm_overwrite(names, lambda message: True)

    assert not names.lmd_file.exists()
    assert not names.report.exists()
    assert not names.plots.exists()
    assert other.read_text() == "unrelated"
    assert other_barcode.lmd_file.read_text() == "old"  # other slide untouched


def test_the_question_lists_the_files_and_is_asked_once(tmp_path):
    names = _old_files(tmp_path)
    asked = []
    confirm_overwrite(names, lambda message: asked.append(message) or True)
    assert len(asked) == 1
    for path in (names.lmd_file, names.report, names.plots):
        assert path.name in asked[0]
    assert "overwrite" in asked[0].lower()


def test_no_stops_the_run_and_deletes_nothing(tmp_path):
    names = _old_files(tmp_path)
    with pytest.raises(OperatorStop) as caught:
        confirm_overwrite(names, lambda message: False)
    assert "overwrite" in str(caught.value).lower()
    for path in (names.lmd_file, names.report, names.plots):
        assert path.read_text() == "old"


def test_a_missing_question_function_is_an_error_not_a_default(tmp_path):
    names = _old_files(tmp_path)
    with pytest.raises(ValueError, match="prompt_fn"):
        confirm_overwrite(names, None)
    assert names.lmd_file.read_text() == "old"


def test_closed_input_stops_and_deletes_nothing(tmp_path):
    names = _old_files(tmp_path)

    def closed(message):
        raise EOFError

    with pytest.raises(EOFError):
        confirm_overwrite(names, closed)
    assert names.lmd_file.read_text() == "old"


def test_an_output_name_that_is_a_folder_is_never_deleted(tmp_path):
    """Adversarial: refuse rather than delete a folder."""
    names = output_names(tmp_path, "S001", "register")
    names.report.mkdir()
    (names.report / "precious.txt").write_text("data")
    with pytest.raises(OperatorStop, match="folder"):
        confirm_overwrite(names, lambda message: True)
    assert (names.report / "precious.txt").read_text() == "data"


# ---------------------------------------------------------------------------
# Whole runs
# ---------------------------------------------------------------------------


def _copy(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _register(tmp_path, folder, prompt_fn, **kwargs):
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
        prompt_fn=prompt_fn,
        barcode="S001",
        **kwargs,
    )


def test_a_rerun_asks_first_and_replaces_the_old_files_on_yes(tmp_path):
    folder = tmp_path / "results"
    _register(tmp_path, folder, lambda message: True)  # first run

    questions = []

    def prompt_fn(message):
        questions.append(message)
        return True

    first_lmd = (folder / "S001_lmd_targets.txt").read_text()
    (folder / "S001_lmd_targets.txt").write_text("MARKER")
    _register(tmp_path, folder, prompt_fn)  # rerun

    overwrite_questions = [q for q in questions if "overwrite" in q.lower()]
    assert len(overwrite_questions) == 1
    assert questions[0] == overwrite_questions[0]  # asked BEFORE anything else
    assert (folder / "S001_lmd_targets.txt").read_text() == first_lmd  # replaced


def test_a_rerun_answered_no_changes_nothing(tmp_path):
    folder = tmp_path / "results"
    _register(tmp_path, folder, lambda message: True)
    for path in folder.iterdir():
        path.write_text("MARKER")

    def prompt_fn(message):
        return False if "overwrite" in message.lower() else True

    out = run_captured(lambda: _register(tmp_path, folder, prompt_fn))

    assert out.exit_code == 1
    assert "Stopped:" in out.text
    assert all(p.read_text() == "MARKER" for p in folder.iterdir())
    assert len(list(folder.iterdir())) == 3


def test_the_overwrite_question_comes_before_the_out_of_bounds_questions(tmp_path):
    folder = tmp_path / "results"
    _register(tmp_path, folder, lambda message: True)
    questions = []

    def prompt_fn(message):
        questions.append(message)
        return True

    _register(tmp_path, folder, prompt_fn)
    assert "overwrite" in questions[0].lower()
    assert len(questions) == 3  # overwrite + the two out-of-bounds questions


def test_a_stale_pass_file_cannot_survive_a_failed_rerun(tmp_path):
    """The reason for deleting up front: after yes, a rerun that then fails
    (here: the operator declines a later question) leaves NO old LMD file."""
    folder = tmp_path / "results"
    _register(tmp_path, folder, lambda message: True)
    assert (folder / "S001_lmd_targets.txt").exists()

    def prompt_fn(message):
        return "overwrite" in message.lower()  # yes to overwrite, no to the rest

    out = run_captured(lambda: _register(tmp_path, folder, prompt_fn))

    assert out.exit_code == 1
    assert not (folder / "S001_lmd_targets.txt").exists()


def test_first_run_in_a_fresh_folder_asks_no_overwrite_question(tmp_path):
    questions = []

    def prompt_fn(message):
        questions.append(message)
        return True

    _register(tmp_path, tmp_path / "fresh", prompt_fn)
    assert not any("overwrite" in q.lower() for q in questions)


def test_output_path_runs_get_the_same_protection(tmp_path):
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / "S001_lmd.txt")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "S001_scope.txt")
    target = tmp_path / "out" / "mine.txt"
    target.parent.mkdir()
    target.write_text("OLD")

    def run(prompt_fn):
        return run_registration(
            lmd_fiducials_path=lmd,
            instrument_path=instrument,
            instrument_type="palmrobo",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=None,
            output_path=target,
            target_radius=15,
            prompt_fn=prompt_fn,
            barcode="S001",
        )

    out = run_captured(
        lambda: run(lambda m: False if "overwrite" in m.lower() else True)
    )
    assert out.exit_code == 1
    assert target.read_text() == "OLD"

    run(lambda message: True)
    assert target.read_text() != "OLD"


def test_preview_rerun_asks_and_a_no_leaves_the_old_report(tmp_path):
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "S001_scope.txt")
    folder = tmp_path / "pv"

    def run(prompt_fn):
        return run_preview_qc(
            instrument_path=instrument,
            instrument_type="palmrobo",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=None,
            output_dir=folder,
            target_radius=15,
            prompt_fn=prompt_fn,
            barcode="S001",
        )

    run(lambda message: True)
    report = folder / "S001_preview_qc_report.md"
    report.write_text("OLD")

    out = run_captured(lambda: run(lambda m: False))
    assert out.exit_code == 1
    assert report.read_text() == "OLD"

    run(lambda message: True)
    assert report.read_text() != "OLD"
