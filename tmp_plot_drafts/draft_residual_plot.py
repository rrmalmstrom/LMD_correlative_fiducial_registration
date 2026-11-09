"""DRAFT / scratch script for designing the SECOND plot type (plan Section
3.7's plotting.py will eventually hold multiple plot functions -- this is
plot #2 of 3 being designed interactively) -- NOT part of the shipped
package, NOT committed (tmp_plot_drafts/*.png is gitignored).

Per user direction: a residual-only plot, axes labeled "Delta X (um)" /
"Delta Y (um)", each fiducial's residual (predicted - expected) plotted as
a point relative to the origin (0,0), with the origin shown for reference
alongside a circle showing the operator-supplied --target-radius (15um in
this example; a real per-run value in production).

Generates two example PNGs, reusing the SAME two synthetic scenarios as
draft_constellation_plot.py (perfect fit / m2-off-by-500,-350um) so the two
plot types can be reviewed side by side for the same underlying data:
  1. draft_residuals_perfect_fit.png
  2. draft_residuals_imperfect_fit.png

Run with:
  conda run -n lmd-fiducial-matching python tmp_plot_drafts/draft_residual_plot.py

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

_TARGET_RADIUS_UM = 15.0  # example value; a real per-run operator input in production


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


def plot_residuals_draft(
    lmd_fiducials: list[Point],
    predicted_fiducials: list[Point],
    target_radius: float,
    title: str,
    output_path: Path,
) -> None:
    """Draft rendering of the second plot type: per-fiducial residual
    vectors (predicted - expected), all plotted relative to a common
    origin, with a reference circle at --target-radius.

    This answers a different question than the first (overview)  plot:
    not "where are my fiducials physically on the slide," but "how far off
    is my fit landing, in a common reference frame, relative to how
    forgiving my target size actually is."
    """
    expected_xy = np.array([[p.x, p.y] for p in lmd_fiducials])
    predicted_xy = np.array([[p.x, p.y] for p in predicted_fiducials])

    delta = predicted_xy - expected_xy  # (dx, dy) per fiducial

    fig, ax = plt.subplots(figsize=(6, 6))

    # Reference circle at the target radius, centered on the origin.
    circle = plt.Circle(
        (0, 0),
        target_radius,
        fill=False,
        linestyle="--",
        color="tab:green",
        linewidth=1.5,
        label=f"Target radius ({target_radius:.1f} µm)",
    )
    ax.add_patch(circle)

    # Origin reference point.
    ax.scatter(
        [0], [0], marker="+", s=120, color="black", zorder=3, label="Origin (0,0)"
    )

    ax.scatter(
        delta[:, 0],
        delta[:, 1],
        marker="o",
        s=80,
        color="tab:red",
        zorder=4,
        label="Fiducial residual",
    )
    # Per explicit user direction: the visual's job is just "which
    # fiducials are inside vs. outside the target-radius circle, at a
    # glance" -- exact residual magnitudes (e.g. "8.5um") belong in the
    # accompanying Markdown report's table (Section 3.8), not cluttering
    # this plot. Only the fiducial's name is annotated here.
    for i, name in enumerate(_NAMES):
        dx, dy = delta[i]
        ax.annotate(
            name,
            xy=(dx, dy),
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=9,
        )

    ax.set_xlabel("ΔX (µm)")
    ax.set_ylabel("ΔY (µm)")
    ax.set_title(title)
    ax.axhline(0, color="gray", linewidth=0.5)
    ax.axvline(0, color="gray", linewidth=0.5)
    ax.grid(True, linestyle=":", alpha=0.5)

    # Make sure the target-radius circle and all points are comfortably
    # within view regardless of their relative scale. Set limits BEFORE
    # fixing aspect="equal" with adjustable="box" (not "datalim") so the
    # requested limits are actually respected while still rendering the
    # target-radius circle as a true (non-stretched) circle.
    max_extent = max(target_radius, np.abs(delta).max() if len(delta) else 0.0) * 1.3
    ax.set_xlim(-max_extent, max_extent)
    ax.set_ylim(-max_extent, max_extent)
    ax.set_aspect("equal", adjustable="box")

    ax.legend(loc="upper left", fontsize=8)

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Wrote {output_path}")


def make_perfect_fit_example():
    true_matrix = _rotation_scale_translation_matrix(
        theta_degrees=12.0, scale=0.0153, tx=-1800.0, ty=-650.0
    )
    inv_matrix = np.linalg.inv(true_matrix)
    instrument_xy = _apply_matrix(inv_matrix, _LMD_XY)

    lmd_points = _points_from_xy(_LMD_XY, _NAMES)
    instrument_points = _points_from_xy(instrument_xy, _NAMES)

    transform = fit_affine_transform(instrument_points, lmd_points)
    predicted_points = apply_transform(transform, instrument_points)

    plot_residuals_draft(
        lmd_fiducials=lmd_points,
        predicted_fiducials=predicted_points,
        target_radius=_TARGET_RADIUS_UM,
        # Real production title (no parenthetical scenario notes -- those
        # only exist in this draft script's filenames/print statements for
        # the reviewer's benefit).
        title="Fiducial fit residuals vs. target radius",
        output_path=OUT_DIR / "draft_residuals_perfect_fit.png",
    )


def make_imperfect_fit_example():
    true_matrix = _rotation_scale_translation_matrix(
        theta_degrees=12.0, scale=0.0153, tx=-1800.0, ty=-650.0
    )
    inv_matrix = np.linalg.inv(true_matrix)
    instrument_xy = _apply_matrix(inv_matrix, _LMD_XY)

    lmd_xy_perturbed = _LMD_XY.copy()
    lmd_xy_perturbed[2] += np.array([500.0, -350.0])

    lmd_points = _points_from_xy(lmd_xy_perturbed, _NAMES)
    instrument_points = _points_from_xy(instrument_xy, _NAMES)

    transform = fit_affine_transform(instrument_points, lmd_points)
    predicted_points = apply_transform(transform, instrument_points)

    plot_residuals_draft(
        lmd_fiducials=lmd_points,
        predicted_fiducials=predicted_points,
        target_radius=_TARGET_RADIUS_UM,
        title="Fiducial fit residuals vs. target radius",
        output_path=OUT_DIR / "draft_residuals_imperfect_fit.png",
    )


def make_one_fiducial_exceeds_target_radius_example():
    """Hand-crafted (not fit-derived) example per explicit user request:
    4 of the 5 fiducials -- including the center fiducial m0 -- have
    residuals comfortably UNDER the target radius, while exactly ONE
    fiducial (m2) has a residual exactly 2x the target radius.

    Deltas are specified DIRECTLY here (not derived from a real affine fit
    perturbation) so the magnitudes are exact and reviewable at a glance,
    rather than whatever a fit happens to produce -- this is purely for
    reviewing the plot's visual design against a precisely-controlled
    scenario, not a claim about realistic fit behavior.
    """
    target_radius = _TARGET_RADIUS_UM  # 15um in this example

    # (dx, dy) per fiducial, chosen so:
    #   m0 (center), m1, m3, m4 -> magnitude < 15um
    #   m2                      -> magnitude == 30um (exactly 2x)
    deltas = {
        "m0": (5.0, 5.0),  # mag ~7.07um (center fiducial)
        "m1": (-8.0, 3.0),  # mag ~8.54um
        "m2": (30.0 * math.cos(math.radians(40)), 30.0 * math.sin(math.radians(40))),
        "m3": (10.0, -6.0),  # mag ~11.66um
        "m4": (-7.0, -4.0),  # mag ~8.06um
    }

    expected_xy = _LMD_XY.copy()
    predicted_xy = expected_xy + np.array([deltas[n] for n in _NAMES])

    lmd_points = _points_from_xy(expected_xy, _NAMES)
    predicted_points = _points_from_xy(predicted_xy, _NAMES, is_fiducial=False)

    # Sanity-print the magnitudes so the console output documents exactly
    # what was drawn, independent of visual inspection.
    for name in _NAMES:
        dx, dy = deltas[name]
        print(f"  {name}: delta=({dx:.2f}, {dy:.2f}) mag={math.hypot(dx, dy):.2f}um")

    plot_residuals_draft(
        lmd_fiducials=lmd_points,
        predicted_fiducials=predicted_points,
        target_radius=target_radius,
        title="Fiducial fit residuals vs. target radius",
        output_path=OUT_DIR / "draft_residuals_one_exceeds_2x_target.png",
    )


if __name__ == "__main__":
    make_perfect_fit_example()
    make_imperfect_fit_example()
    make_one_fiducial_exceeds_target_radius_example()
