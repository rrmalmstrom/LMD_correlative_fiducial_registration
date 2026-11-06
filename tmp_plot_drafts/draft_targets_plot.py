"""DRAFT / scratch script for designing the THIRD plot type (plot 3 of 3
being designed interactively for plan Section 3.7) -- NOT part of the
shipped package, NOT committed (tmp_plot_drafts/*.png is gitignored).

Per user direction: unlike plot #1 (which overlays expected vs.
transform-predicted FIDUCIAL positions), this plot shows:
  - the 5 MEASURED fiducial positions only (m0..m4, LMD frame -- NOT the
    transformed instrument coordinates, just where they actually are on
    the slide)
  - the transformed region-of-interest (target) positions, labeled
    1, 2, 3, ... in the order they appeared in the non-LMD instrument's
    input file
  - NO residual calculations/arrows for the targets (there is no "ground
    truth" target position to compare against -- only fiducials have an
    expected vs. predicted pair)

This answers yet another different question than plots #1/#2: "given the
fit I just computed, where will my actual dissection targets end up,
physically, relative to the real fiducial constellation on the slide?" --
a final, practical "does this look like a sane place to cut" sanity view.

Generates ONE example PNG (no perfect/imperfect variants needed, since
there's no residual concept to vary for targets):
  draft_targets_overview.png

Run with:
  conda run -n lmd-fiducial-matching python tmp_plot_drafts/draft_targets_plot.py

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
    fit_affine_transform,
)

OUT_DIR = Path(__file__).parent

_FIDUCIAL_NAMES = ["m0", "m1", "m2", "m3", "m4"]
_LMD_FIDUCIAL_XY = np.array(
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


def plot_targets_draft(
    lmd_fiducials: list[Point],
    transformed_targets: list[Point],
    title: str,
    output_path: Path,
) -> None:
    """Draft rendering of the third plot type: the 5 measured fiducial
    positions (LMD frame, as actually measured -- not transform output)
    plus the transformed region-of-interest/target positions, labeled by
    their order in the instrument file (1, 2, 3, ...). No residuals shown
    for targets -- there is no expected/ground-truth target position to
    compare against.

    Axes in mm, consistent with plot #1's (overview) design decision.
    """
    fig, ax = plt.subplots(figsize=(7, 7))

    fid_xy = np.array([[p.x, p.y] for p in lmd_fiducials]) / 1000.0
    target_xy = np.array([[p.x, p.y] for p in transformed_targets]) / 1000.0

    ax.scatter(
        fid_xy[:, 0],
        fid_xy[:, 1],
        marker="o",
        s=110,
        facecolors="none",
        edgecolors="tab:blue",
        linewidths=2,
        label="Measured fiducial (LMD frame)",
        zorder=3,
    )
    for i, name in enumerate(_FIDUCIAL_NAMES):
        x, y = fid_xy[i]
        ax.annotate(
            name,
            xy=(x, y),
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=9,
            color="tab:blue",
        )

    if len(target_xy):
        # Per explicit user direction: label each target/ROI with its
        # number DIRECTLY INSIDE the marker itself (not offset beside it),
        # without noticeably enlarging the marker from its previous size.
        # A slightly-larger-than-plot#1's-markers triangle (s=140 vs. the
        # earlier s=70) is used only so a single digit fits legibly
        # centered inside it -- still a modest, non-dominant marker size,
        # not a "much bigger" change.
        ax.scatter(
            target_xy[:, 0],
            target_xy[:, 1],
            marker="^",
            s=140,
            color="tab:orange",
            zorder=3,
            label="Target / ROI (transformed)",
        )
        for i, (x, y) in enumerate(target_xy, start=1):
            ax.annotate(
                str(i),
                xy=(x, y),
                xytext=(0, -2),  # nudge down slightly -- marker's visual
                # centroid for a "^" triangle sits a bit above its (x,y)
                # anchor, so an unshifted label looks high inside it.
                textcoords="offset points",
                fontsize=7,
                color="white",
                fontweight="bold",
                ha="center",
                va="center",
                zorder=4,
            )

    ax.set_xlabel("X (mm, LMD frame)")
    ax.set_ylabel("Y (mm, LMD frame)")
    ax.set_title(title)
    ax.set_aspect("equal", adjustable="datalim")
    ax.legend(loc="best", fontsize=9)
    ax.grid(True, linestyle=":", alpha=0.5)

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Wrote {output_path}")


def make_targets_overview_example():
    """Synthetic instrument frame (exact affine transform of the real LMD
    frame, no noise) plus a handful of target/ROI points scattered near
    the fiducial constellation, labeled 1..N in input-file order.
    """
    true_matrix = _rotation_scale_translation_matrix(
        theta_degrees=12.0, scale=0.0153, tx=-1800.0, ty=-650.0
    )
    inv_matrix = np.linalg.inv(true_matrix)

    lmd_points = _points_from_xy(_LMD_FIDUCIAL_XY, _FIDUCIAL_NAMES)
    instrument_fiducial_xy = _apply_matrix(inv_matrix, _LMD_FIDUCIAL_XY)
    instrument_fiducial_points = _points_from_xy(
        instrument_fiducial_xy, _FIDUCIAL_NAMES
    )

    transform = fit_affine_transform(instrument_fiducial_points, lmd_points)

    # A handful of synthetic ROI/target points, in INSTRUMENT frame, named
    # in the order they'd appear in that instrument's own input file
    # (ROI_1, ROI_2, ... -- actual names are whatever the instrument file
    # calls them; this plot relabels them 1, 2, 3, ... by that same order,
    # per the user's explicit direction).
    centroid = _LMD_FIDUCIAL_XY.mean(axis=0)
    target_offsets_lmd = np.array(
        [
            [300.0, 200.0],
            [-500.0, 600.0],
            [100.0, -700.0],
            [1200.0, 100.0],
            [-900.0, -400.0],
            [50.0, 50.0],
        ]
    )
    target_xy_lmd_true = centroid + target_offsets_lmd
    target_xy_instrument = _apply_matrix(inv_matrix, target_xy_lmd_true)
    target_names = [f"ROI_{i}" for i in range(1, len(target_xy_instrument) + 1)]
    target_points_instrument = _points_from_xy(
        target_xy_instrument, target_names, is_fiducial=False
    )

    transformed_targets = apply_transform(transform, target_points_instrument)

    plot_targets_draft(
        lmd_fiducials=lmd_points,
        transformed_targets=transformed_targets,
        title="Measured fiducials and transformed target positions",
        output_path=OUT_DIR / "draft_targets_overview.png",
    )


if __name__ == "__main__":
    make_targets_overview_example()
