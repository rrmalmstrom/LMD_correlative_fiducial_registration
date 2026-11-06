"""Tests for reporting.py (plan Section 3.8, REVISED to accept a
`plot_paths` dict for all three Section 3.7 plots plus a per-fiducial
residual table -- see PROGRESS.md's 2026-11-06 Notes entries for the full
design-review session that produced this revision).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lmd_fiducial_matching.qc import CheckResult, QCResult


def _make_check(
    passed: bool, severity: str, message: str, details: dict | None = None
) -> CheckResult:
    return CheckResult(
        passed=passed, severity=severity, message=message, details=details or {}
    )


def _all_pass_qc_result() -> QCResult:
    checks = [
        _make_check(
            True,
            "fail",
            "Overall residual RMS (2.1) is within threshold.",
            details={
                "rms": 2.1,
                "outlier_name": None,
                "per_point_residuals": {
                    "m0": 1.0,
                    "m1": 2.0,
                    "m2": 1.5,
                    "m3": 2.5,
                    "m4": 1.2,
                },
            },
        ),
        _make_check(True, "fail", "Full-fit residual RMS within tolerance."),
        _make_check(True, "warn", "5 target/ROI point(s) found."),
        _make_check(True, "fail", "LOO-CV estimated interior error within tolerance."),
        _make_check(True, "fail", "Transform parameters look plausible."),
        _make_check(True, "warn", "Flip detection matches expected_flip."),
        _make_check(True, "fail", "Fiducial geometry is well-conditioned."),
        _make_check(True, "fail", "All targets fall within the expanded hull."),
        _make_check(
            True, "warn", "Fiducial correspondence matched naive positional order."
        ),
        _make_check(True, "fail", "Measured-vs-intended fiducial check passed."),
    ]
    return QCResult(
        overall_passed=True,
        checks=checks,
        accuracy_estimate={"full_fit_rms": 2.1, "loo_cv_center_error": 3.4},
    )


def _mixed_qc_result() -> QCResult:
    checks = [
        _make_check(
            False,
            "fail",
            "Residual outlier detected at fiducial 'm2' -- excluding it decisively improves the fit.",
            details={
                "rms": 25.0,
                "outlier_name": "m2",
                "per_point_residuals": {
                    "m0": 1.0,
                    "m1": 2.0,
                    "m2": 45.0,
                    "m3": 2.5,
                    "m4": 1.2,
                },
            },
        ),
        _make_check(True, "fail", "Full-fit residual RMS within tolerance."),
        _make_check(False, "warn", "No target/ROI points were found."),
        _make_check(True, "fail", "LOO-CV estimated interior error within tolerance."),
        _make_check(True, "fail", "Transform parameters look plausible."),
        _make_check(True, "warn", "Flip detection matches expected_flip."),
        _make_check(True, "fail", "Fiducial geometry is well-conditioned."),
        _make_check(True, "fail", "All targets fall within the expanded hull."),
        _make_check(
            True, "warn", "Fiducial correspondence matched naive positional order."
        ),
        _make_check(True, "fail", "Measured-vs-intended fiducial check passed."),
    ]
    return QCResult(
        overall_passed=False,
        checks=checks,
        accuracy_estimate={"full_fit_rms": 25.0, "loo_cv_center_error": 40.0},
    )


def _plot_paths(tmp_path: Path) -> dict:
    # The plots don't need to actually exist on disk for these tests --
    # generate_qc_report only needs the PATHS to embed as Markdown image
    # links; it doesn't open/validate the image files themselves.
    return {
        "overview": tmp_path / "overview.png",
        "residuals": tmp_path / "residuals.png",
        "targets": tmp_path / "targets.png",
    }


def test_generate_qc_report_all_pass_contains_expected_sections(tmp_path):
    from lmd_fiducial_matching.reporting import generate_qc_report

    qc_result = _all_pass_qc_result()
    report = generate_qc_report(
        qc_result=qc_result,
        plot_paths=_plot_paths(tmp_path),
        run_metadata={"lmd_fiducials_path": "lmd.txt", "instrument_path": "inst.csv"},
    )

    assert isinstance(report, str)
    # Overall PASS banner.
    assert "PASS" in report
    # Quantified accuracy estimate, both keys.
    assert "2.1" in report
    assert "3.4" in report
    # Embedded plot references.
    assert "overview.png" in report
    assert "residuals.png" in report
    assert "targets.png" in report
    # Per-fiducial residual table.
    assert "m0" in report and "m1" in report and "m2" in report
    # Run metadata.
    assert "lmd.txt" in report
    assert "inst.csv" in report


def test_generate_qc_report_mixed_contains_fail_banner_and_check_messages(tmp_path):
    from lmd_fiducial_matching.reporting import generate_qc_report

    qc_result = _mixed_qc_result()
    report = generate_qc_report(
        qc_result=qc_result,
        plot_paths=_plot_paths(tmp_path),
        run_metadata={},
    )

    assert "FAIL" in report
    # The specific outlier check's message should appear verbatim.
    assert "m2" in report
    assert "decisively improves the fit" in report
    # The warning check's message should appear too (warnings log).
    assert "No target/ROI points were found." in report


def test_generate_qc_report_per_check_table_lists_severity_and_passed(tmp_path):
    from lmd_fiducial_matching.reporting import generate_qc_report

    qc_result = _all_pass_qc_result()
    report = generate_qc_report(
        qc_result=qc_result,
        plot_paths=_plot_paths(tmp_path),
        run_metadata={},
    )

    # Every check's severity category should be represented somewhere.
    assert "fail" in report.lower()
    assert "warn" in report.lower()


def test_generate_qc_report_includes_extra_notes_when_provided(tmp_path):
    """`extra_notes` (ADDED for item 3.8.1 -- see PROGRESS.md) lets a
    caller surface prominent free-text notes (e.g. the lmd-preview-qc
    entry point's "this is an estimate, not final" caveat) without
    requiring a dedicated QCResult field -- shared, reusable mechanism for
    any future caller with similar needs, not preview-specific plumbing
    baked into generate_qc_report itself.
    """
    from lmd_fiducial_matching.reporting import generate_qc_report

    qc_result = _all_pass_qc_result()
    report = generate_qc_report(
        qc_result=qc_result,
        plot_paths=_plot_paths(tmp_path),
        run_metadata={},
        extra_notes="CAVEAT: this is a preview estimate, not final.",
    )
    assert "CAVEAT: this is a preview estimate, not final." in report


def test_generate_qc_report_omits_notes_section_when_not_provided(tmp_path):
    from lmd_fiducial_matching.reporting import generate_qc_report

    qc_result = _all_pass_qc_result()
    report = generate_qc_report(
        qc_result=qc_result,
        plot_paths=_plot_paths(tmp_path),
        run_metadata={},
    )
    assert "CAVEAT" not in report
