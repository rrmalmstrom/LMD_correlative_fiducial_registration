"""Tests for plotting.py (plan Section 3.7, REVISED TWICE -- originally a
single plot function, then split into three distinct plot functions via an
interactive design-review session, THEN (this revision) combined into a
single multi-page PDF via `save_qc_plots_pdf`, per explicit user feedback
immediately after item 3.10's manual end-to-end verification. See
PROGRESS.md's 2026-11-06 Notes entries for the full history of both
revisions).

Design note on what these tests can and cannot verify: per this project's
explicit rule (never examine/visually-inspect generated plot output
files), these tests confirm STRUCTURAL correctness only -- the three plot
functions run without error when given an Axes to draw on, and the PDF
orchestrator produces a file with the expected PAGE COUNT (via `pypdf`'s
page-count introspection) -- never via any pixel-level/visual inspection
of rendered content.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

from lmd_fiducial_matching.core import Point

# Real m0-m4 fiducial geometry, consistent with tests/test_core.py's
# _CONSTELLATION_5PT (same real sample values, see that file's own
# comment for provenance).
_NAMES = ["m0", "m1", "m2", "m3", "m4"]
_LMD_XY = [
    (132289.3, 45294.7),
    (137171.9, 43767.2),
    (136843.3, 50678.8),
    (129236.6, 51614.1),
    (130190.1, 42700.1),
]


def _lmd_points():
    return [
        Point(name=n, x=x, y=y, is_fiducial=True) for n, (x, y) in zip(_NAMES, _LMD_XY)
    ]


def _new_ax():
    fig, ax = plt.subplots()
    return fig, ax


# ---------------------------------------------------------------------------
# plot_fiducial_constellation (now draws onto a provided Axes)
# ---------------------------------------------------------------------------


def test_plot_fiducial_constellation_runs_without_error_on_provided_axes():
    from lmd_fiducial_matching.plotting import plot_fiducial_constellation

    fig, ax = _new_ax()
    try:
        lmd_fiducials = _lmd_points()
        predicted_fiducials = _lmd_points()
        per_point_residuals = [0.0] * len(lmd_fiducials)

        plot_fiducial_constellation(
            lmd_fiducials=lmd_fiducials,
            predicted_fiducials=predicted_fiducials,
            per_point_residuals=per_point_residuals,
            rms=0.0,
            ax=ax,
        )
        # Something was actually drawn.
        assert len(ax.collections) > 0 or len(ax.lines) > 0
    finally:
        plt.close(fig)


def test_plot_fiducial_constellation_raises_on_mismatched_lengths():
    from lmd_fiducial_matching.plotting import plot_fiducial_constellation

    fig, ax = _new_ax()
    try:
        lmd_fiducials = _lmd_points()
        predicted_fiducials = _lmd_points()[:-1]  # one short
        per_point_residuals = [0.0] * len(lmd_fiducials)

        with pytest.raises(ValueError, match="same length"):
            plot_fiducial_constellation(
                lmd_fiducials=lmd_fiducials,
                predicted_fiducials=predicted_fiducials,
                per_point_residuals=per_point_residuals,
                rms=0.0,
                ax=ax,
            )
    finally:
        plt.close(fig)


# ---------------------------------------------------------------------------
# plot_residuals_vs_target_radius
# ---------------------------------------------------------------------------


def test_plot_residuals_vs_target_radius_runs_without_error_on_provided_axes():
    from lmd_fiducial_matching.plotting import plot_residuals_vs_target_radius

    fig, ax = _new_ax()
    try:
        lmd_fiducials = _lmd_points()
        predicted_fiducials = _lmd_points()

        plot_residuals_vs_target_radius(
            lmd_fiducials=lmd_fiducials,
            predicted_fiducials=predicted_fiducials,
            target_radius=15.0,
            ax=ax,
        )
        assert len(ax.patches) > 0  # the target-radius reference circle
    finally:
        plt.close(fig)


def test_plot_residuals_vs_target_radius_renders_circle_at_configured_radius():
    """A dedicated test confirming the target-radius reference circle is
    rendered at the EXACT configured radius (not some unrelated constant)
    -- verified via matplotlib's own object introspection (the drawn
    `Circle` patch's `.radius` attribute), never via visual/pixel
    inspection of any rendered output.
    """
    from lmd_fiducial_matching.plotting import plot_residuals_vs_target_radius

    fig, ax = _new_ax()
    try:
        lmd_fiducials = _lmd_points()
        predicted_fiducials = _lmd_points()
        target_radius = 42.5

        plot_residuals_vs_target_radius(
            lmd_fiducials=lmd_fiducials,
            predicted_fiducials=predicted_fiducials,
            target_radius=target_radius,
            ax=ax,
        )

        circles = [p for p in ax.patches if isinstance(p, plt.Circle)]
        assert len(circles) == 1
        assert circles[0].radius == target_radius
    finally:
        plt.close(fig)


def test_plot_residuals_vs_target_radius_raises_on_mismatched_lengths():
    from lmd_fiducial_matching.plotting import plot_residuals_vs_target_radius

    fig, ax = _new_ax()
    try:
        lmd_fiducials = _lmd_points()
        predicted_fiducials = _lmd_points()[:-1]

        with pytest.raises(ValueError, match="same length"):
            plot_residuals_vs_target_radius(
                lmd_fiducials=lmd_fiducials,
                predicted_fiducials=predicted_fiducials,
                target_radius=15.0,
                ax=ax,
            )
    finally:
        plt.close(fig)


# ---------------------------------------------------------------------------
# plot_targets_overview
# ---------------------------------------------------------------------------


def test_plot_targets_overview_runs_without_error_on_provided_axes():
    from lmd_fiducial_matching.plotting import plot_targets_overview

    fig, ax = _new_ax()
    try:
        lmd_fiducials = _lmd_points()
        transformed_targets = [
            Point(name="ROI_1", x=131000.0, y=46000.0, is_fiducial=False),
            Point(name="ROI_2", x=133500.0, y=48000.0, is_fiducial=False),
        ]

        plot_targets_overview(
            lmd_fiducials=lmd_fiducials,
            transformed_targets=transformed_targets,
            ax=ax,
        )
        assert len(ax.collections) > 0
    finally:
        plt.close(fig)


def test_plot_targets_overview_handles_zero_targets():
    """A calibration-only run (Section 3.1.1) -- zero targets -- must not
    raise; the plot should still render with fiducials only.
    """
    from lmd_fiducial_matching.plotting import plot_targets_overview

    fig, ax = _new_ax()
    try:
        lmd_fiducials = _lmd_points()

        plot_targets_overview(
            lmd_fiducials=lmd_fiducials,
            transformed_targets=[],
            ax=ax,
        )
        assert len(ax.collections) > 0  # at least the fiducials were drawn
    finally:
        plt.close(fig)


# ---------------------------------------------------------------------------
# save_qc_plots_pdf (NEW -- combines all three plots into one multi-page
# PDF, per the post-3.10 design correction; see plan Section 3.7)
# ---------------------------------------------------------------------------


def test_save_qc_plots_pdf_produces_three_pages_for_normal_run(tmp_path):
    from lmd_fiducial_matching.plotting import save_qc_plots_pdf

    lmd_fiducials = _lmd_points()
    predicted_fiducials = _lmd_points()
    per_point_residuals = [0.0] * len(lmd_fiducials)
    transformed_targets = [
        Point(name="ROI_1", x=131000.0, y=46000.0, is_fiducial=False),
    ]
    output_path = tmp_path / "output_plots.pdf"

    save_qc_plots_pdf(
        lmd_fiducials=lmd_fiducials,
        predicted_fiducials=predicted_fiducials,
        per_point_residuals=per_point_residuals,
        rms=0.0,
        target_radius=15.0,
        transformed_targets=transformed_targets,
        output_path=output_path,
    )

    assert output_path.exists()
    assert output_path.stat().st_size > 0

    from pypdf import PdfReader

    reader = PdfReader(str(output_path))
    assert len(reader.pages) == 3


def test_save_qc_plots_pdf_produces_two_pages_when_zero_targets(tmp_path):
    """Per Section 3.1.1's zero-targets case, the targets-overview page is
    informationally empty when there are no targets -- mirrored here at
    the page level: a calibration-only run produces a 2-page PDF instead
    of 3.
    """
    from lmd_fiducial_matching.plotting import save_qc_plots_pdf

    lmd_fiducials = _lmd_points()
    predicted_fiducials = _lmd_points()
    per_point_residuals = [0.0] * len(lmd_fiducials)
    output_path = tmp_path / "output_plots.pdf"

    save_qc_plots_pdf(
        lmd_fiducials=lmd_fiducials,
        predicted_fiducials=predicted_fiducials,
        per_point_residuals=per_point_residuals,
        rms=0.0,
        target_radius=15.0,
        transformed_targets=[],
        output_path=output_path,
    )

    from pypdf import PdfReader

    reader = PdfReader(str(output_path))
    assert len(reader.pages) == 2
