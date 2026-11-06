"""Tests for plotting.py (plan Section 3.7, REVISED to three distinct plot
functions -- see plans/LMD_fiducial_matching_development_plan.md Section
4.4 item 3.7 and PROGRESS.md's 2026-11-06 Notes entry for the full
interactive design-review session that produced these three designs).

Design note on what these tests can and cannot verify: per this project's
explicit rule (never examine/visually-inspect generated .png output
files), these tests confirm STRUCTURAL correctness only -- the file is
produced, is non-empty, and (where cheaply possible) has the expected
number of rendered elements via matplotlib's own object introspection
(e.g. len(ax.texts), len(ax.patches)) -- never via any pixel-level/visual
inspection of the saved image.
"""

from __future__ import annotations

from pathlib import Path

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


def test_plot_fiducial_constellation_produces_nonempty_png(tmp_path):
    from lmd_fiducial_matching.plotting import plot_fiducial_constellation

    lmd_fiducials = _lmd_points()
    # Predicted == expected (a trivially perfect fit) for this basic
    # smoke test -- the point is confirming the function runs and
    # produces a valid file, not exercising any particular residual
    # scenario.
    predicted_fiducials = _lmd_points()
    per_point_residuals = [0.0] * len(lmd_fiducials)
    rms = 0.0
    output_path = tmp_path / "overview.png"

    plot_fiducial_constellation(
        lmd_fiducials=lmd_fiducials,
        predicted_fiducials=predicted_fiducials,
        per_point_residuals=per_point_residuals,
        rms=rms,
        output_path=output_path,
    )

    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_plot_fiducial_constellation_raises_on_mismatched_lengths(tmp_path):
    from lmd_fiducial_matching.plotting import plot_fiducial_constellation

    lmd_fiducials = _lmd_points()
    predicted_fiducials = _lmd_points()[:-1]  # one short
    per_point_residuals = [0.0] * len(lmd_fiducials)

    with pytest.raises(ValueError, match="same length"):
        plot_fiducial_constellation(
            lmd_fiducials=lmd_fiducials,
            predicted_fiducials=predicted_fiducials,
            per_point_residuals=per_point_residuals,
            rms=0.0,
            output_path=tmp_path / "overview.png",
        )


# ---------------------------------------------------------------------------
# plot_residuals_vs_target_radius
# ---------------------------------------------------------------------------


def test_plot_residuals_vs_target_radius_produces_nonempty_png(tmp_path):
    from lmd_fiducial_matching.plotting import plot_residuals_vs_target_radius

    lmd_fiducials = _lmd_points()
    predicted_fiducials = _lmd_points()
    output_path = tmp_path / "residuals.png"

    plot_residuals_vs_target_radius(
        lmd_fiducials=lmd_fiducials,
        predicted_fiducials=predicted_fiducials,
        target_radius=15.0,
        output_path=output_path,
    )

    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_plot_residuals_vs_target_radius_renders_circle_at_configured_radius(tmp_path):
    """A dedicated test confirming the target-radius reference circle is
    rendered at the EXACT configured radius (not some unrelated constant)
    -- verified via matplotlib's own object introspection (the
    `plt.Circle` patch's `.radius` attribute), never via visual/pixel
    inspection of the saved image.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from lmd_fiducial_matching.plotting import plot_residuals_vs_target_radius

    lmd_fiducials = _lmd_points()
    predicted_fiducials = _lmd_points()
    target_radius = 42.5

    # Capture the figure instead of only checking the saved file, by
    # monkeypatching savefig via a direct call and inspecting the current
    # figure before it's closed -- simplest approach: call the plotting
    # function, then re-open nothing (closed already); instead, inspect
    # patches via plt.gcf() is unreliable post-close. Use a direct,
    # dependency-free approach: call the function, then separately verify
    # by re-invoking with a hook. Simplest robust approach: assert via the
    # function's own side effect on a Figure we create and pass control
    # of -- since plot_residuals_vs_target_radius creates its own figure
    # internally and closes it, we instead verify behavior by checking
    # that a circle patch with the right radius existed at call time via
    # a small monkeypatch of plt.Circle.
    captured_radii = []
    original_circle = plt.Circle

    def _spy_circle(*args, **kwargs):
        patch = original_circle(*args, **kwargs)
        captured_radii.append(patch.radius)
        return patch

    plt.Circle = _spy_circle
    try:
        plot_residuals_vs_target_radius(
            lmd_fiducials=lmd_fiducials,
            predicted_fiducials=predicted_fiducials,
            target_radius=target_radius,
            output_path=tmp_path / "residuals.png",
        )
    finally:
        plt.Circle = original_circle

    assert captured_radii == [target_radius]


def test_plot_residuals_vs_target_radius_raises_on_mismatched_lengths(tmp_path):
    from lmd_fiducial_matching.plotting import plot_residuals_vs_target_radius

    lmd_fiducials = _lmd_points()
    predicted_fiducials = _lmd_points()[:-1]

    with pytest.raises(ValueError, match="same length"):
        plot_residuals_vs_target_radius(
            lmd_fiducials=lmd_fiducials,
            predicted_fiducials=predicted_fiducials,
            target_radius=15.0,
            output_path=tmp_path / "residuals.png",
        )


# ---------------------------------------------------------------------------
# plot_targets_overview
# ---------------------------------------------------------------------------


def test_plot_targets_overview_produces_nonempty_png(tmp_path):
    from lmd_fiducial_matching.plotting import plot_targets_overview

    lmd_fiducials = _lmd_points()
    transformed_targets = [
        Point(name="ROI_1", x=131000.0, y=46000.0, is_fiducial=False),
        Point(name="ROI_2", x=133500.0, y=48000.0, is_fiducial=False),
    ]
    output_path = tmp_path / "targets.png"

    plot_targets_overview(
        lmd_fiducials=lmd_fiducials,
        transformed_targets=transformed_targets,
        output_path=output_path,
    )

    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_plot_targets_overview_handles_zero_targets(tmp_path):
    """A calibration-only run (Section 3.1.1) -- zero targets -- must not
    raise; the plot should still render with fiducials only.
    """
    from lmd_fiducial_matching.plotting import plot_targets_overview

    lmd_fiducials = _lmd_points()
    output_path = tmp_path / "targets_empty.png"

    plot_targets_overview(
        lmd_fiducials=lmd_fiducials,
        transformed_targets=[],
        output_path=output_path,
    )

    assert output_path.exists()
    assert output_path.stat().st_size > 0
