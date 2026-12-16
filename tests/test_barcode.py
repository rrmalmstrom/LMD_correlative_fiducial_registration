"""Tests for the barcode check (item 11, plan Section 1.2.4 barcode part).

The operator types the slide's barcode. The tool checks that exact text
(case-sensitive) is in the FILE NAME -- not the folder -- of each covered file:
the LMD fiducials file and the instrument file. The intended-fiducials file is
exempt (a generic pattern reused across slides). A missing barcode stops the
run before any work, naming the file and the expected barcode.

Skipping the check is an explicit choice (--ignore-barcode); when skipped, the
screen and the QC report must say so, so a result can never be mistaken for a
verified one. The barcode will also become part of output file names (item 12),
so an unsafe barcode is refused.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lmd_fiducial_matching.cli import (
    build_arg_parser,
    build_preview_arg_parser,
    run_preview_qc,
    run_registration,
)
from lmd_fiducial_matching.core import check_barcode_in_filenames, check_barcode_is_safe

_REPO = Path(__file__).resolve().parent.parent
_D3 = _REPO / "test_input_files" / "refiducialcoordinates_3"


# ---------------------------------------------------------------------------
# check_barcode_is_safe
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("barcode", ["SLIDE001", "ab-12_CD", "A.B", "x" * 64])
def test_safe_barcodes_are_accepted_and_returned_trimmed(barcode):
    assert check_barcode_is_safe(f"  {barcode}  ") == barcode


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "a/b",
        "a\\b",
        "..",
        "../x",
        "a..b",
        "a b",
        "a\tb",
        "a\nb",
        "a\x00b",
        "x" * 65,
        "caf\u00e9",
        ".hidden",
        "-flag",
        "a:b",
        "a*b",
    ],
)
def test_unsafe_or_odd_barcodes_are_refused_with_a_clear_message(bad):
    with pytest.raises(ValueError, match="[Bb]arcode"):
        check_barcode_is_safe(bad)


def test_non_text_barcode_is_refused():
    with pytest.raises(ValueError, match="[Bb]arcode"):
        check_barcode_is_safe(None)
    with pytest.raises(ValueError, match="[Bb]arcode"):
        check_barcode_is_safe(12345)


# ---------------------------------------------------------------------------
# check_barcode_in_filenames
# ---------------------------------------------------------------------------


def test_barcode_found_in_every_covered_filename_passes():
    check_barcode_in_filenames(
        "SLIDE001",
        {
            "LMD fiducials": "/data/SLIDE001_lmd_fiducials.txt",
            "instrument": "/other/dir/scope_SLIDE001.csv",
        },
    )  # no exception


def test_missing_barcode_names_the_file_and_the_expected_barcode():
    with pytest.raises(ValueError) as caught:
        check_barcode_in_filenames(
            "SLIDE001",
            {
                "LMD fiducials": "/data/SLIDE001_lmd.txt",
                "instrument": "/data/SLIDE002_scope.csv",
            },
        )
    message = str(caught.value)
    assert "instrument" in message
    assert "SLIDE002_scope.csv" in message
    assert "SLIDE001" in message


def test_every_file_missing_the_barcode_is_listed_not_just_the_first():
    with pytest.raises(ValueError) as caught:
        check_barcode_in_filenames(
            "SLIDE001",
            {"LMD fiducials": "a.txt", "instrument": "b.csv"},
        )
    message = str(caught.value)
    assert "a.txt" in message and "b.csv" in message


def test_barcode_check_is_case_sensitive():
    with pytest.raises(ValueError):
        check_barcode_in_filenames("slide001", {"instrument": "SLIDE001_scope.csv"})


def test_barcode_in_the_folder_name_does_not_count():
    with pytest.raises(ValueError):
        check_barcode_in_filenames(
            "SLIDE001", {"instrument": "/data/SLIDE001/scope.csv"}
        )


def test_barcode_check_with_an_empty_file_list_is_an_error_not_a_pass():
    """Adversarial: nothing to check must not look like success."""
    with pytest.raises(ValueError):
        check_barcode_in_filenames("SLIDE001", {})


def test_unsafe_barcode_is_refused_before_any_filename_is_looked_at():
    with pytest.raises(ValueError, match="[Bb]arcode"):
        check_barcode_in_filenames("../x", {"instrument": "../x_scope.csv"})


# ---------------------------------------------------------------------------
# Command-line arguments
# ---------------------------------------------------------------------------

_REGISTER = [
    "--lmd-fiducials", "lmd.txt",
    "--instrument", "inst.csv",
    "--instrument-type", "generic_csv",
    "--intended-fiducials", "intended.txt",
    "--output", "out.txt",
]  # fmt: skip

_PREVIEW = [
    "--intended-fiducials", "intended.txt",
    "--instrument", "inst.csv",
    "--instrument-type", "generic_csv",
    "--output-dir", "out",
]  # fmt: skip


def test_register_requires_barcode_or_an_explicit_ignore():
    with pytest.raises(SystemExit):
        build_arg_parser().parse_args(_REGISTER)


def test_register_accepts_a_barcode():
    args = build_arg_parser().parse_args(_REGISTER + ["--barcode", "SLIDE001"])
    assert args.barcode == "SLIDE001"
    assert args.ignore_barcode is False


def test_register_accepts_an_explicit_ignore():
    args = build_arg_parser().parse_args(_REGISTER + ["--ignore-barcode"])
    assert args.ignore_barcode is True
    assert args.barcode is None


def test_register_refuses_barcode_and_ignore_together():
    with pytest.raises(SystemExit):
        build_arg_parser().parse_args(
            _REGISTER + ["--barcode", "SLIDE001", "--ignore-barcode"]
        )


def test_preview_barcode_is_optional():
    args = build_preview_arg_parser().parse_args(_PREVIEW)
    assert args.barcode is None
    assert args.ignore_barcode is False


def test_preview_accepts_a_barcode():
    args = build_preview_arg_parser().parse_args(_PREVIEW + ["--barcode", "S1"])
    assert args.barcode == "S1"


def test_preview_refuses_barcode_and_ignore_together():
    with pytest.raises(SystemExit):
        build_preview_arg_parser().parse_args(
            _PREVIEW + ["--barcode", "S1", "--ignore-barcode"]
        )


# ---------------------------------------------------------------------------
# Whole runs. Files are copied to names that do / do not contain the barcode.
# ---------------------------------------------------------------------------


def _copy(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _register(tmp_path, lmd_name, instrument_name, **barcode_args):
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / lmd_name)
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / instrument_name)
    return run_registration(
        lmd_fiducials_path=lmd,
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_path=tmp_path / "out" / "lmd_targets.txt",
        target_radius=15,
        prompt_fn=lambda message: True,
        **barcode_args,
    )


def test_register_with_the_barcode_in_both_names_passes_and_report_says_so(tmp_path):
    _register(tmp_path, "S001_lmd.txt", "S001_scope.txt", barcode="S001")
    report = (tmp_path / "out" / "lmd_targets_qc_report.md").read_text(encoding="utf-8")
    assert "Overall Result: PASS" in report
    assert "barcode check: passed" in report.lower()
    assert "S001" in report


def test_register_stops_before_any_output_when_the_instrument_name_lacks_it(
    tmp_path,
):
    with pytest.raises(ValueError) as caught:
        _register(tmp_path, "S001_lmd.txt", "S002_scope.txt", barcode="S001")
    assert "S002_scope.txt" in str(caught.value)
    assert not (tmp_path / "out").exists()  # nothing was produced


def test_register_stops_when_the_lmd_name_lacks_it(tmp_path):
    with pytest.raises(ValueError) as caught:
        _register(tmp_path, "other_lmd.txt", "S001_scope.txt", barcode="S001")
    assert "other_lmd.txt" in str(caught.value)
    assert not (tmp_path / "out").exists()


def test_register_ignoring_the_barcode_says_so_loudly_in_the_report_and_on_screen(
    tmp_path, capsys
):
    _register(tmp_path, "a_lmd.txt", "b_scope.txt", ignore_barcode=True)
    report = (tmp_path / "out" / "lmd_targets_qc_report.md").read_text(encoding="utf-8")
    assert "Barcode check: IGNORED" in report
    assert "not verified" in report.lower()
    assert "barcode check was ignored" in capsys.readouterr().out.lower()


def test_register_with_neither_barcode_nor_ignore_is_an_error_not_a_default(tmp_path):
    """Adversarial: calling the engine directly must not silently skip."""
    with pytest.raises(ValueError, match="[Bb]arcode"):
        _register(tmp_path, "a_lmd.txt", "b_scope.txt")
    assert not (tmp_path / "out").exists()


def test_register_refuses_barcode_and_ignore_together_even_when_called_directly(
    tmp_path,
):
    with pytest.raises(ValueError, match="[Bb]arcode"):
        _register(
            tmp_path,
            "S001_lmd.txt",
            "S001_scope.txt",
            barcode="S001",
            ignore_barcode=True,
        )


def test_register_refuses_an_unsafe_barcode(tmp_path):
    with pytest.raises(ValueError, match="[Bb]arcode"):
        _register(tmp_path, "x_lmd.txt", "x_scope.txt", barcode="../x")


def test_the_intended_fiducials_file_name_is_exempt(tmp_path):
    # intended file keeps its own name (no barcode in it); the run must pass.
    _register(tmp_path, "S001_lmd.txt", "S001_scope.txt", barcode="S001")
    assert (tmp_path / "out" / "lmd_targets.txt").exists()


def _preview(tmp_path, instrument_name, **barcode_args):
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / instrument_name)
    return run_preview_qc(
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_dir=tmp_path / "preview",
        target_radius=15,
        prompt_fn=lambda message: True,
        **barcode_args,
    )


def test_preview_without_a_barcode_runs_and_report_says_not_checked(tmp_path):
    _preview(tmp_path, "scope.txt")
    report = (tmp_path / "preview" / "preview_qc_report.md").read_text(encoding="utf-8")
    assert "Barcode check: NOT CHECKED" in report


def test_preview_with_a_matching_barcode_passes_and_says_so(tmp_path):
    _preview(tmp_path, "S001_scope.txt", barcode="S001")
    # with a barcode the report name starts with it (item 12)
    report = (tmp_path / "preview" / "S001_preview_qc_report.md").read_text(
        encoding="utf-8"
    )
    assert "barcode check: passed" in report.lower()


def test_preview_with_a_barcode_that_the_instrument_name_lacks_fails(tmp_path):
    with pytest.raises(ValueError) as caught:
        _preview(tmp_path, "scope.txt", barcode="S001")
    assert "scope.txt" in str(caught.value)
    assert not (tmp_path / "preview").exists()


def test_preview_ignore_barcode_is_recorded_in_the_report(tmp_path):
    _preview(tmp_path, "scope.txt", ignore_barcode=True)
    report = (tmp_path / "preview" / "preview_qc_report.md").read_text(encoding="utf-8")
    assert "Barcode check: IGNORED" in report
