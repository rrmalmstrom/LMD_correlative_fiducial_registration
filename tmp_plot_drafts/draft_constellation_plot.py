"""DRAFT / scratch script for designing plot_fiducial_constellation()
(plan Section 3.7) -- NOT part of the shipped package, NOT committed
(tmp_plot_drafts/*.png is gitignored).

Generates two example PNGs for interactive design review:
  1. draft_perfect_fit.png   -- synthetic case, zero residual everywhere.
  2. draft_imperfect_fit.png -- synthetic case, one fiducial (m2) is
                                  noticeably off, so there's a visible gap
                                  between its "expected" (measured-at-LMD)
                                  position and its "predicted" (instrument
                                  + affine-fit) position.

Uses the project's real core functions (fit_affine_transform,
apply_transform, compute_residuals) so the draft's behavior matches what
the real pipeline will actually produce -- not a hand-faked picture.

Run with:
  conda run -n lmd-fiducial-matching python tmp_plot_drafts/draft_constellation_plot.py

IMPORTANT: per project convention, nobody (human or agent) should rely on
visually inspecting the produced .png files via automated image analysis
tools here -- these are for the human operator's own visual review only.
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from lmd_fiducial_matching.core import (
    Point,
    apply_transform,
    compute_residuals,
    fit_affine_transform,
)

OUT_DIR = Path(__file__).parent

# Real m0-m4 fiducial geometry (LMD frame, micrometers) -- the same
# reference constellation used throughout the test suite, taken directly
# from simplified_PALM_import_export_format.txt.
_NAMES = ["m0", "m1", "m2", "m3", "m4"]
_LMD_XY = np.array(
    [
        [132289.3, 45294.7],  # m0 -- closest to centroid
        [137171.9, 43767.2],  # m1
        [136843.3, 50678.8],  # m2
        [129236.6, 51614.1],  # m3
        [130190.1, 42700.1],  # m4
    ]
)


def _rotation_scale_translation_matrix(theta_degrees, scale, tx, ty):
    theta = math.radians(theta_degrees)
    c, s = math.cos(theta), math.sin(theta)
    return np.array(
        [
            [scale * c, -scale * s, tx],
            [scale * s, scale * c, ty],
            [0.0, 0.0, 1.0],
        ]
    )


def _apply_matrix(matrix, xy):
    homo = np.column_stack([xy, np.ones(len(xy))])
    return (matrix @ homo.T).T[:, :2]


def _points_from_xy(xy, names, is_fiducial=True):
    return [
        Point(name=n, x=float(x), y=float(y), is_fiducial=is_fiducial)
        for n, (x, y) in zip(names, xy)
    ]


def plot_fiducial_constellation_draft(
    lmd_fiducials: list[Point],
    predicted_fiducials: list[Point],
    per_point_residuals: list[float],
    rms: float,
    title: str,
    output_path: Path,
) -> None:
    """Draft rendering of the eventual plot_fiducial_constellation().

    Shows the LMD-frame "expected" (measured-at-LMD) fiducial positions
    and the "predicted" (instrument positions run through the fitted
    affine transform) positions overlaid, with a labeled residual arrow
    connecting expected->predicted for each fiducial, and each point
    labeled by its fiducial name (m0..m4).

    Axes are in millimeters (the underlying data/model is always
    micrometers internally -- Point.x/y, residuals, etc. -- this is purely
    a display/formatting choice for this overview plot, since the whole
    constellation's physical footprint is several mm wide and mm reads
    more naturally at that scale than a 6-digit micrometer number).
    """
    fig, ax = plt.subplots(figsize=(7, 7))

    expected_xy_um = np.array([[p.x, p.y] for p in lmd_fiducials])
    predicted_xy_um = np.array([[p.x, p.y] for p in predicted_fiducials])
    expected_xy = expected_xy_um / 1000.0
    predicted_xy = predicted_xy_um / 1000.0

    ax.scatter(
        expected_xy[:, 0],
        expected_xy[:, 1],
        marker="o",
        s=90,
        facecolors="none",
        edgecolors="tab:blue",
        linewidths=2,
        label="Expected (measured at LMD)",
        zorder=3,
    )
    ax.scatter(
        predicted_xy[:, 0],
        predicted_xy[:, 1],
        marker="x",
        s=90,
        color="tab:red",
        linewidths=2,
        label="Predicted (instrument + affine fit)",
        zorder=3,
    )

    for i, name in enumerate(_NAMES):
        ex, ey = expected_xy[i]
        px, py = predicted_xy[i]
        ax.annotate(
            "",
            xy=(px, py),
            xytext=(ex, ey),
            arrowprops=dict(arrowstyle="->", color="gray", lw=1.5),
            zorder=2,
        )
        ax.annotate(
            f"{name}  (res={per_point_residuals[i]:.2f} µm)",
            xy=(ex, ey),
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=9,
        )

    ax.set_xlabel("X (mm, LMD frame)")
    ax.set_ylabel("Y (mm, LMD frame)")
    ax.set_title(f"Overview of fiducial fit\nfull-fit RMS residual = {rms:.3f} µm")
    ax.set_aspect("equal", adjustable="datalim")
    ax.legend(loc="best", fontsize=9)
    ax.grid(True, linestyle=":", alpha=0.5)

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Wrote {output_path}")


def make_perfect_fit_example():
    """Synthetic instrument frame that is an EXACT affine transform of the
    real LMD frame (no noise at all) -- after fitting, predicted ==
    expected for every fiducial, residual ~0 everywhere.
    """
    # True instrument->LMD relationship (arbitrary but plausible: a
    # rotation + uniform scale + translation).
    true_matrix = _rotation_scale_translation_matrix(
        theta_degrees=12.0, scale=0.0153, tx=-1800.0, ty=-650.0
    )
    # Instrument-frame coordinates are the INVERSE of that transform
    # applied to the real LMD positions, so that fitting
    # instrument->LMD recovers true_matrix exactly.
    inv_matrix = np.linalg.inv(true_matrix)
    instrument_xy = _apply_matrix(inv_matrix, _LMD_XY)

    lmd_points = _points_from_xy(_LMD_XY, _NAMES)
    instrument_points = _points_from_xy(instrument_xy, _NAMES)

    transform = fit_affine_transform(instrument_points, lmd_points)
    predicted_points = apply_transform(transform, instrument_points)
    per_point_residuals, rms = compute_residuals(
        transform, instrument_points, lmd_points
    )

    plot_fiducial_constellation_draft(
        lmd_fiducials=lmd_points,
        predicted_fiducials=predicted_points,
        per_point_residuals=per_point_residuals,
        rms=rms,
        title="Example 1: Perfect fit (synthetic, noise-free)",
        output_path=OUT_DIR / "draft_perfect_fit.png",
    )


def make_imperfect_fit_example():
    """Same setup as the perfect-fit example, but fiducial m2's LMD
    (expected) position is nudged by a LARGE, unmistakably visible amount
    to simulate a clearly-bad measurement -- producing an obvious
    expected/predicted gap concentrated near m2, with the least-squares
    fit absorbing some of that error across the other points too
    (consistent with the real behavior already observed/documented for
    this 5-point constellation in PROGRESS.md).

    The real constellation spans roughly 8000x8900 micrometers, so a
    perturbation needs to be on the order of several hundred micrometers
    (a few percent of the constellation's own footprint) to be clearly,
    unambiguously visible on an equal-aspect plot showing the whole
    constellation -- a 40um nudge (an earlier draft) was far too small to
    see at this scale.
    """
    true_matrix = _rotation_scale_translation_matrix(
        theta_degrees=12.0, scale=0.0153, tx=-1800.0, ty=-650.0
    )
    inv_matrix = np.linalg.inv(true_matrix)
    instrument_xy = _apply_matrix(inv_matrix, _LMD_XY)

    lmd_xy_perturbed = _LMD_XY.copy()
    # Nudge m2 (index 2) by a LARGE, unmistakably visible amount (~500um,
    # several percent of the constellation's ~8000-8900um footprint).
    lmd_xy_perturbed[2] += np.array([500.0, -350.0])

    lmd_points = _points_from_xy(lmd_xy_perturbed, _NAMES)
    instrument_points = _points_from_xy(instrument_xy, _NAMES)

    transform = fit_affine_transform(instrument_points, lmd_points)
    predicted_points = apply_transform(transform, instrument_points)
    per_point_residuals, rms = compute_residuals(
        transform, instrument_points, lmd_points
    )

    plot_fiducial_constellation_draft(
        lmd_fiducials=lmd_points,
        predicted_fiducials=predicted_points,
        per_point_residuals=per_point_residuals,
        rms=rms,
        title="Example 2: m2 measured slightly off (synthetic)",
        output_path=OUT_DIR / "draft_imperfect_fit.png",
    )


if __name__ == "__main__":
    make_perfect_fit_example()
    make_imperfect_fit_example()
