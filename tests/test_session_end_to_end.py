"""End-to-end proof that a whole run works WITHOUT a terminal.

A browser interface will call `run_registration` / `run_preview_qc` through
`run_captured` with its own `prompt_fn`. These tests do exactly that against
the real example data, so any remaining direct use of the terminal (an `input()`
the browser could not answer, a `sys.exit` that would kill the program) fails
here instead of in front of an operator.

Real data: test_input_files/refiducialcoordinates_3 (see QUICKSTART.txt).
"""

from __future__ import annotations

import sys
from pathlib import Path

from lmd_fiducial_matching.cli import (
    _RULE,
    run_preview_qc,
    run_registration,
    print_qc_report,
)
from lmd_fiducial_matching.session import run_captured

_REPO = Path(__file__).resolve().parent.parent
_D3 = _REPO / "test_input_files" / "refiducialcoordinates_3"
_CONFIG = _REPO / "config" / "qc_thresholds.example.yaml"


def _register(tmp_path, prompt_fn):
    return lambda: run_registration(
        lmd_fiducials_path=_D3 / "20261211_fiducial_measurement2.txt",
        instrument_path=_D3 / "20261211_ROI_marks.txt",
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=_CONFIG,
        output_path=tmp_path / "out" / "lmd_targets.txt",
        target_radius=15,
        prompt_fn=prompt_fn,
        ignore_barcode=True,
    )


def test_full_register_run_inside_run_captured_with_a_fake_prompt(tmp_path):
    asked = []

    def prompt_fn(message):
        asked.append(message)
        return True

    out = run_captured(_register(tmp_path, prompt_fn))

    assert out.exit_code == 0
    assert len(asked) == 2  # the two out-of-bounds questions (QUICKSTART step 3)
    assert "QC REPORT" in out.text
    assert "Overall Result: PASS" in out.text
    assert (tmp_path / "out" / "lmd_targets.txt").exists()


def test_declining_a_question_inside_run_captured_returns_text_not_exit(tmp_path):
    out = run_captured(_register(tmp_path, lambda message: False))

    assert out.exit_code == 1
    assert (
        "Stopped: you chose not to proceed past 2 out-of-bounds target(s)" in out.text
    )
    assert "No LMD file was written" in out.text
    assert not (tmp_path / "out" / "lmd_targets.txt").exists()


def test_a_prompt_that_cannot_be_answered_is_a_clean_stop_not_a_hang(tmp_path):
    """Adversarial: the browser closed mid-question. The question function
    signals that with EOFError; the run must end with the standard message."""

    def prompt_fn(message):
        raise EOFError

    out = run_captured(_register(tmp_path, prompt_fn))

    assert out.exit_code == 1
    assert "no way to answer it" in out.text


def test_missing_input_file_inside_run_captured_is_a_clean_stop(tmp_path):
    def body():
        run_registration(
            lmd_fiducials_path=tmp_path / "no_such_lmd.txt",
            instrument_path=_D3 / "20261211_ROI_marks.txt",
            instrument_type="palmrobo",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=_CONFIG,
            output_path=tmp_path / "out" / "lmd_targets.txt",
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )

    out = run_captured(body)
    assert out.exit_code == 1
    assert "could not find the file" in out.text
    assert "no_such_lmd.txt" in out.text


def test_run_captured_never_reads_the_terminal(tmp_path, monkeypatch):
    """The browser has no keyboard: if anything still calls input() it would
    block forever. Make that a loud test failure instead."""

    def no_input(prompt=""):
        raise AssertionError("input() was called; the engine must use prompt_fn")

    monkeypatch.setattr("builtins.input", no_input)
    out = run_captured(_register(tmp_path, lambda message: True))
    assert out.exit_code == 0


def test_preview_run_inside_run_captured_shows_the_same_report_banner(tmp_path):
    def body():
        report = run_preview_qc(
            instrument_path=_D3 / "20261211_ROI_marks.txt",
            instrument_type="palmrobo",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=_CONFIG,
            output_dir=tmp_path / "preview",
            target_radius=15,
            prompt_fn=lambda message: True,
        )
        print_qc_report(report)

    out = run_captured(body)
    assert out.exit_code == 0
    assert f"\n\n{_RULE}\n  QC REPORT\n{_RULE}\n" in out.text
    assert f"\n{_RULE}\n  END OF QC REPORT\n{_RULE}\n" in out.text
    assert "Overall Result: PASS" in out.text
    assert (tmp_path / "preview" / "preview_qc_report.md").exists()


def test_print_qc_report_matches_the_command_line_framing(capsys):
    """The terminal output is unchanged by the refactor: banner, report text,
    closing banner, exactly as before."""
    print_qc_report("REPORT BODY")
    assert capsys.readouterr().out == (
        f"\n\n{_RULE}\n  QC REPORT\n{_RULE}\n\nREPORT BODY\n\n{_RULE}\n"
        f"  END OF QC REPORT\n{_RULE}\n\n"
    )


def test_sys_exit_is_never_called_by_the_engine_functions(tmp_path, monkeypatch):
    def forbidden(code=0):
        raise AssertionError("sys.exit was called inside the engine")

    monkeypatch.setattr(sys, "exit", forbidden)
    out = run_captured(_register(tmp_path, lambda message: False))
    assert out.exit_code == 1
