"""Human-readable QC report generation: Markdown document plus terminal
summary, assembled from a QCResult and the three Section 3.7 plot images.

See plans/LMD_fiducial_matching_development_plan.md Section 3.8 (REVISED
to accept a `plot_paths` dict for all three plots, plus a per-fiducial
residual table carrying exact micrometer values deliberately omitted from
`plot_residuals_vs_target_radius`'s own visual design -- see
PROGRESS.md's 2026-11-06 Notes entries for the full design-review
session that produced this revision).
"""

from __future__ import annotations

from pathlib import Path

from .qc import QCResult


def _find_per_point_residuals(qc_result: QCResult) -> dict | None:
    """Pull the per-fiducial residual dict out of whichever CheckResult's
    `details` carries it (currently `check_residuals`'s output, plan
    Section 3.1) -- a thin lookup, not a new computation, since
    `run_qc_checks` (3.6) already assembles this data once and stores it
    in that check's `details`.
    """
    for check in qc_result.checks:
        residuals = check.details.get("per_point_residuals")
        if residuals is not None:
            return residuals
    return None


def _format_check_table(qc_result: QCResult) -> str:
    lines = ["| Check | Severity | Passed | Message |", "|---|---|---|---|"]
    for i, check in enumerate(qc_result.checks, start=1):
        status = "PASS" if check.passed else "FAIL"
        # Escape pipe characters in messages so they don't break the table.
        message = check.message.replace("|", "\\|")
        lines.append(f"| Check {i} | {check.severity} | {status} | {message} |")
    return "\n".join(lines)


def _format_residual_table(per_point_residuals: dict | None) -> str:
    if not per_point_residuals:
        return "_No per-fiducial residual data available._"
    lines = [
        "| Fiducial | Residual (\u00b5m) |",
        "|---|---|",
    ]
    for name, residual in per_point_residuals.items():
        lines.append(f"| {name} | {residual:.3f} |")
    return "\n".join(lines)


def _format_warnings_log(qc_result: QCResult) -> str:
    warning_checks = [c for c in qc_result.checks if c.severity == "warn"]
    if not warning_checks:
        return "_No warnings._"
    lines = [f"- {c.message}" for c in warning_checks]
    return "\n".join(lines)


def generate_qc_report(
    qc_result: QCResult,
    plot_paths: dict[str, Path],
    run_metadata: dict,
    extra_notes: str | None = None,
) -> str:
    """Produce a Markdown QC report document (plan Section 3.8).

    `plot_paths` is a dict keyed by a stable plot identifier -- expected
    keys are `"overview"`, `"residuals"`, `"targets"` (the three Section
    3.7 plot functions: `plot_fiducial_constellation`,
    `plot_residuals_vs_target_radius`, `plot_targets_overview`
    respectively) -- so this function doesn't need to know each plot
    function's internal file-naming scheme. A missing key is tolerated
    (that plot section is simply omitted) rather than raising, since
    `lmd-preview-qc` (Section 3.8.1) may legitimately skip
    `plot_targets_overview` for a zero-target calibration-only run.

    `run_metadata` is a free-form dict of run-identifying information
    (input file paths, timestamps, etc.) rendered verbatim in a "Run
    Information" section.

    `extra_notes` (optional, default None -- ADDED for item 3.8.1) lets a
    caller surface a prominent free-text note/caveat right under the
    PASS/FAIL banner, rendered as a Markdown blockquote. Added so
    `lmd-preview-qc` (Section 3.8.1) can include its "this is an estimate
    based on intended/etched positions, not final LMD-measured positions"
    caveat through the SAME shared report generator, rather than requiring
    a preview-specific QCResult field or a separate ad-hoc formatter. When
    omitted (the common case for the main `lmd-register` entry point, which
    has no such caveat), no notes section is rendered at all.

    Returns the full Markdown document as a string. The caller (CLI
    orchestration) is responsible for writing this to a `.md` file
    alongside the CLI's other output artifacts, and for printing an
    equivalent plain-text summary to the terminal (this function does not
    perform any file I/O itself -- it is a pure string-building function,
    consistent with this project's functional-style conventions, plan
    Section 2.4).
    """
    banner = "# LMD Fiducial Matching -- QC Report\n\n"
    banner += (
        "## Overall Result: "
        + ("PASS" if qc_result.overall_passed else "FAIL")
        + "\n\n"
    )
    if extra_notes:
        banner += "> " + extra_notes.replace("\n", "\n> ") + "\n\n"

    accuracy_section = "## Accuracy Estimate\n\n"
    accuracy_section += (
        f"- Full-fit residual RMS: {qc_result.accuracy_estimate['full_fit_rms']:.4g} \u00b5m\n"
        f"- LOO-CV center-point error (conservative/pessimistic estimate): "
        f"{qc_result.accuracy_estimate['loo_cv_center_error']:.4g} \u00b5m\n\n"
    )

    checks_section = (
        "## Per-Check Results\n\n" + _format_check_table(qc_result) + "\n\n"
    )

    residual_table_section = (
        "## Per-Fiducial Residuals\n\n"
        + _format_residual_table(_find_per_point_residuals(qc_result))
        + "\n\n"
    )

    plots_section = "## Plots\n\n"
    plot_titles = {
        "overview": "Overview of fiducial fit",
        "residuals": "Fiducial fit residuals vs. target radius",
        "targets": "Measured fiducials and transformed target positions",
    }
    for key in ("overview", "residuals", "targets"):
        if key in plot_paths:
            plots_section += f"### {plot_titles[key]}\n\n"
            plots_section += f"![{plot_titles[key]}]({plot_paths[key]})\n\n"

    warnings_section = "## Warnings\n\n" + _format_warnings_log(qc_result) + "\n\n"

    run_info_section = "## Run Information\n\n"
    if run_metadata:
        for key, value in run_metadata.items():
            run_info_section += f"- {key}: {value}\n"
    else:
        run_info_section += "_No run metadata provided._\n"
    run_info_section += "\n"

    return (
        banner
        + accuracy_section
        + checks_section
        + residual_table_section
        + plots_section
        + warnings_section
        + run_info_section
    )
