"""Tests for output file naming (item 12).

The web page will give the tool an output FOLDER, not a file path, so the tool
chooses the file names itself, from the slide barcode:

  register, barcode given:   BARCODE_lmd_targets.txt
                             BARCODE_lmd_targets_qc_report.md
                             BARCODE_lmd_targets_plots.pdf
  register, barcode ignored: lmd_targets.txt, lmd_targets_qc_report.md,
                             lmd_targets_plots.pdf
  preview, barcode given:    BARCODE_preview_qc_report.md, BARCODE_preview_plots.pdf
  preview, no barcode:       preview_qc_report.md, preview_plots.pdf

`--output` (a file path) keeps working exactly as before; `--output-dir` is the
new alternative for lmd-register. Giving both, or neither, is an error.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lmd_fiducial_matching.cli import (
    build_arg_parser,
    main,
    run_registration,
)
from lmd_fiducial_matching.core import (
    BarcodeProblem,
    OutputNames,
    output_names,
)

_REPO = Path(__file__).resolve().parent.parent
_D3 = _REPO / "test_input_files" / "refiducialcoordinates_3"


# ---------------------------------------------------------------------------
# output_names
# ---------------------------------------------------------------------------


def test_register_names_with_a_barcode(tmp_path):
    names = output_names(tmp_path, "S001", "register")
    assert names == OutputNames(
        lmd_file=tmp_path / "S001_lmd_targets.txt",
        report=tmp_path / "S001_lmd_targets_qc_report.md",
        plots=tmp_path / "S001_lmd_targets_plots.pdf",
    )


def test_register_names_without_a_barcode_are_the_fixed_names(tmp_path):
    names = output_names(tmp_path, None, "register")
    assert names.lmd_file == tmp_path / "lmd_targets.txt"
    assert names.report == tmp_path / "lmd_targets_qc_report.md"
    assert names.plots == tmp_path / "lmd_targets_plots.pdf"


def test_preview_names_with_a_barcode_and_there_is_no_lmd_file(tmp_path):
    names = output_names(tmp_path, "S001", "preview")
    assert names.lmd_file is None
    assert names.report == tmp_path / "S001_preview_qc_report.md"
    assert names.plots == tmp_path / "S001_preview_plots.pdf"


def test_preview_names_without_a_barcode(tmp_path):
    names = output_names(tmp_path, None, "preview")
    assert names.lmd_file is None
    assert names.report == tmp_path / "preview_qc_report.md"
    assert names.plots == tmp_path / "preview_plots.pdf"


def test_all_names_stay_inside_the_chosen_folder(tmp_path):
    for mode in ("register", "preview"):
        names = output_names(tmp_path, "S001", mode)
        for path in (names.lmd_file, names.report, names.plots):
            if path is not None:
                assert path.parent == tmp_path


@pytest.mark.parametrize(
    "bad", ["../x", "a/b", "a\\b", "..", "", "   ", "a b", "x" * 65, ".hidden"]
)
def test_unsafe_barcode_is_refused_so_no_name_can_escape_the_folder(tmp_path, bad):
    """Adversarial: the barcode is typed by a person and becomes part of a
    path, so it must never be able to change where a file is written."""
    with pytest.raises(BarcodeProblem):
        output_names(tmp_path, bad, "register")


def test_unknown_mode_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="mode"):
        output_names(tmp_path, "S001", "bogus")


def test_barcode_is_trimmed_in_the_names(tmp_path):
    assert output_names(tmp_path, "  S001  ", "register").lmd_file.name == (
        "S001_lmd_targets.txt"
    )


# ---------------------------------------------------------------------------
# --output-dir on lmd-register
# ---------------------------------------------------------------------------

_BASE = [
    "--lmd-fiducials", "lmd.txt",
    "--instrument", "inst.csv",
    "--instrument-type", "generic_csv",
    "--intended-fiducials", "intended.txt",
    "--ignore-barcode",
]  # fmt: skip


def test_register_accepts_output_dir_instead_of_output():
    args = build_arg_parser().parse_args(_BASE + ["--output-dir", "somewhere"])
    assert args.output_dir == "somewhere"
    assert args.output is None


def test_register_still_accepts_output():
    args = build_arg_parser().parse_args(_BASE + ["--output", "out.txt"])
    assert args.output == "out.txt"
    assert args.output_dir is None


def test_register_refuses_output_and_output_dir_together():
    with pytest.raises(SystemExit):
        build_arg_parser().parse_args(
            _BASE + ["--output", "out.txt", "--output-dir", "somewhere"]
        )


def test_register_requires_one_of_output_or_output_dir():
    with pytest.raises(SystemExit):
        build_arg_parser().parse_args(_BASE)


# ---------------------------------------------------------------------------
# Whole runs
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
        **kwargs,
    )


def test_register_with_output_dir_and_barcode_writes_the_three_named_files(tmp_path):
    folder = tmp_path / "results"
    _register(tmp_path, folder, barcode="S001")
    assert sorted(p.name for p in folder.iterdir()) == [
        "S001_lmd_targets.txt",
        "S001_lmd_targets_plots.pdf",
        "S001_lmd_targets_qc_report.md",
    ]


def test_register_with_output_dir_and_ignored_barcode_uses_fixed_names(tmp_path):
    folder = tmp_path / "results"
    _register(tmp_path, folder, ignore_barcode=True)
    assert sorted(p.name for p in folder.iterdir()) == [
        "lmd_targets.txt",
        "lmd_targets_plots.pdf",
        "lmd_targets_qc_report.md",
    ]


def test_register_report_links_to_the_plots_file_with_the_new_name(tmp_path):
    folder = tmp_path / "results"
    _register(tmp_path, folder, barcode="S001")
    report = (folder / "S001_lmd_targets_qc_report.md").read_text(encoding="utf-8")
    assert "S001_lmd_targets_plots.pdf" in report


def test_register_with_output_dir_creates_the_folder_when_missing(tmp_path):
    folder = tmp_path / "a" / "b" / "results"
    _register(tmp_path, folder, barcode="S001")
    assert (folder / "S001_lmd_targets.txt").exists()


def test_register_needs_exactly_one_of_output_path_or_output_dir(tmp_path):
    """Adversarial: calling the engine directly with neither, or both."""
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / "S001_lmd.txt")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "S001_scope.txt")
    common = dict(
        lmd_fiducials_path=lmd,
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )
    with pytest.raises(ValueError, match="output"):
        run_registration(output_path=None, output_dir=None, **common)
    with pytest.raises(ValueError, match="output"):
        run_registration(
            output_path=tmp_path / "x" / "o.txt",
            output_dir=tmp_path / "y",
            **common,
        )
    assert not (tmp_path / "x").exists() and not (tmp_path / "y").exists()


def test_existing_output_path_behaviour_is_unchanged(tmp_path):
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / "S001_lmd.txt")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "S001_scope.txt")
    run_registration(
        lmd_fiducials_path=lmd,
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_path=tmp_path / "out" / "mine.txt",
        target_radius=15,
        prompt_fn=lambda message: True,
        barcode="S001",
    )
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "mine.txt",
        "mine_plots.pdf",
        "mine_qc_report.md",
    ]


def test_preview_with_a_barcode_prefixes_both_output_files(tmp_path):
    from lmd_fiducial_matching.cli import run_preview_qc

    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "S001_scope.txt")
    run_preview_qc(
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_dir=tmp_path / "preview",
        target_radius=15,
        prompt_fn=lambda message: True,
        barcode="S001",
    )
    assert sorted(p.name for p in (tmp_path / "preview").iterdir()) == [
        "S001_preview_plots.pdf",
        "S001_preview_qc_report.md",
    ]
    report = (tmp_path / "preview" / "S001_preview_qc_report.md").read_text(
        encoding="utf-8"
    )
    assert "S001_preview_plots.pdf" in report


def test_preview_without_a_barcode_keeps_the_fixed_names(tmp_path):
    from lmd_fiducial_matching.cli import run_preview_qc

    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "scope.txt")
    run_preview_qc(
        instrument_path=instrument,
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_dir=tmp_path / "preview",
        target_radius=15,
        prompt_fn=lambda message: True,
    )
    assert sorted(p.name for p in (tmp_path / "preview").iterdir()) == [
        "preview_plots.pdf",
        "preview_qc_report.md",
    ]


def test_main_with_output_dir_and_barcode_end_to_end(tmp_path, monkeypatch):
    lmd = _copy(_D3 / "20261211_fiducial_measurement2.txt", tmp_path / "S001_lmd.txt")
    instrument = _copy(_D3 / "20261211_ROI_marks.txt", tmp_path / "S001_scope.txt")
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    main(
        [
            "--lmd-fiducials", str(lmd),
            "--intended-fiducials", str(_D3 / "20261211_fiducial_measurement1.txt"),
            "--instrument", str(instrument),
            "--instrument-type", "palmrobo",
            "--barcode", "S001",
            "--output-dir", str(tmp_path / "results"),
        ]
    )  # fmt: skip
    assert (tmp_path / "results" / "S001_lmd_targets.txt").exists()
