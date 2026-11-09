"""Matplotlib diagrams for the QC report.

Three distinct plot functions, each answering a different operator
question (plan Section 4.4 item 3.7 -- REVISED TWICE: originally a single
plot, then split into three via an interactive design-review session,
THEN combined into a single multi-page PDF per explicit post-3.10 user
feedback; see PROGRESS.md's 2026-11-06 Notes entries for the full history
of both revisions):

1. `plot_fiducial_constellation` -- "does my fit land on the real physical
   fiducial marks?" Overview of expected vs. predicted fiducial positions,
   in millimeters, with labeled residual-vector arrows.
2. `plot_residuals_vs_target_radius` -- "will I actually hit each target
   within its radius?" Per-fiducial residual vectors (predicted-expected)
   relative to a common origin, in micrometers, with a target-radius
   reference circle. No numeric magnitude labels on the plot itself --
   exact values belong in the Markdown report's table (Section 3.8).
3. `plot_targets_overview` -- "given this fit, where will my dissection
   targets actually end up, physically, relative to the real fiducial
   constellation?" The 5 measured LMD fiducials plus transformed
   target/ROI positions (numbered by instrument-file order), in
   millimeters. No residuals are computed or shown for targets.

Each of the three functions above draws onto a matplotlib `Axes` PROVIDED
by its caller, rather than saving its own standalone file -- this is what
lets `save_qc_plots_pdf` (below) compose all three as separate PAGES of
ONE multi-page PDF (via `matplotlib.backends.backend_pdf.PdfPages`),
instead of three separate image files. `save_qc_plots_pdf` is the single
entry point `cli.py` actually calls; the three individual plot functions
remain independently unit-testable against a throwaway `Axes`.

IMPORTANT (project-wide convention): nobody -- human or agent -- should
rely on visually inspecting the PDF this module produces via automated
image-analysis tools. Tests in tests/test_plotting.py verify only
structural properties (each plot function runs without error and draws
something; the combined PDF has the expected page count), never pixel
content.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless backend -- this tool has no GUI context
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_pdf import PdfPages

from .core import Point

_MICROMETERS_PER_MILLIMETER = 1000.0


def _xy_array(points: list[Point]) -> np.ndarray:
    if not points:
        return np.empty((0, 2))
    return np.array([[p.x, p.y] for p in points], dtype=float)


def plot_fiducial_constellation(
    lmd_fiducials: list[Point],
    predicted_fiducials: list[Point],
    per_point_residuals: list[float],
    rms: float,
    ax: Axes,
) -> None:
    """Overview plot: LMD-frame expected (measured-at-LMD) fiducial
    positions vs. instrument-frame fiducials after applying the fitted
    transform ("predicted"), with a labeled residual-vector arrow
    (expected -> predicted) for each fiducial. Drawn onto the provided
    `ax` -- this function does not create or save a figure itself.

    Axes are rendered in MILLIMETERS, not micrometers -- a pure
    display-time choice (the real constellation's footprint is several mm
    wide, which reads far more naturally than a 6-digit micrometer
    number); the underlying Point.x/y data and all residual math remain
    micrometers throughout, unaffected by this formatting choice.

    Title is a fixed, production-appropriate string with no scenario-
    specific text -- per explicit design-review direction, a real
    production run never has a "perfect fit (synthetic)"-style label; only
    the quantified full-fit RMS residual varies run to run.

    `lmd_fiducials`, `predicted_fiducials`, and `per_point_residuals` must
    all have the same length and correspond positionally (index i in each
    refers to the same fiducial).
    """
    if not (len(lmd_fiducials) == len(predicted_fiducials) == len(per_point_residuals)):
        raise ValueError(
            "plot_fiducial_constellation requires lmd_fiducials, "
            "predicted_fiducials, and per_point_residuals to all have the "
            f"same length; got {len(lmd_fiducials)}, "
            f"{len(predicted_fiducials)}, {len(per_point_residuals)}."
        )

    expected_xy = _xy_array(lmd_fiducials) / _MICROMETERS_PER_MILLIMETER
    predicted_xy = _xy_array(predicted_fiducials) / _MICROMETERS_PER_MILLIMETER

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

    for i, p in enumerate(lmd_fiducials):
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
            p.name,
            xy=(ex, ey),
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=9,
        )

    ax.set_xlabel("X (mm, LMD frame)")
    ax.set_ylabel("Y (mm, LMD frame)")
    ax.set_title(f"Overview of fiducial fit\nfull-fit RMS residual = {rms:.3f} \u00b5m")
    ax.set_aspect("equal", adjustable="datalim")
    ax.legend(loc="best", fontsize=9)
    ax.grid(True, linestyle=":", alpha=0.5)


def plot_residuals_vs_target_radius(
    lmd_fiducials: list[Point],
    predicted_fiducials: list[Point],
    target_radius: float,
    ax: Axes,
) -> None:
    """Residual-vs-tolerance plot: each fiducial's residual vector
    (predicted - expected, i.e. delta-X/delta-Y) plotted relative to a
    common origin, alongside a reference circle at the operator-supplied
    target radius. Drawn onto the provided `ax`.

    This is a pure accuracy-vs-tolerance view, unrelated to each
    fiducial's actual physical position on the slide (unlike
    plot_fiducial_constellation) -- it answers "will I actually hit each
    target within its radius?"

    Axes are DELTA-X/DELTA-Y in MICROMETERS (not millimeters) -- these are
    much smaller-magnitude quantities than the constellation's own
    footprint, so micrometers is the natural unit here.

    Per explicit design-review direction: NO numeric residual magnitude
    is shown on the plot itself (only each point's fiducial name) -- exact
    values belong in the Markdown report's accompanying table (Section
    3.8), keeping this plot a clean "which fiducials are inside vs.
    outside the tolerance circle, at a glance" visual.

    `lmd_fiducials` and `predicted_fiducials` must have the same length
    and correspond positionally.
    """
    if len(lmd_fiducials) != len(predicted_fiducials):
        raise ValueError(
            "plot_residuals_vs_target_radius requires lmd_fiducials and "
            f"predicted_fiducials to have the same length; got "
            f"{len(lmd_fiducials)} and {len(predicted_fiducials)}."
        )

    expected_xy = _xy_array(lmd_fiducials)
    predicted_xy = _xy_array(predicted_fiducials)
    delta = predicted_xy - expected_xy

    circle = plt.Circle(
        (0, 0),
        target_radius,
        fill=False,
        linestyle="--",
        color="tab:green",
        linewidth=1.5,
        label=f"Target radius ({target_radius:.1f} \u00b5m)",
    )
    ax.add_patch(circle)

    ax.scatter(
        [0], [0], marker="+", s=120, color="black", zorder=3, label="Origin (0,0)"
    )

    if len(delta):
        ax.scatter(
            delta[:, 0],
            delta[:, 1],
            marker="o",
            s=80,
            color="tab:red",
            zorder=4,
            label="Fiducial residual",
        )
        for i, p in enumerate(lmd_fiducials):
            dx, dy = delta[i]
            ax.annotate(
                p.name,
                xy=(dx, dy),
                xytext=(8, 8),
                textcoords="offset points",
                fontsize=9,
            )

    ax.set_xlabel("\u0394X (\u00b5m)")
    ax.set_ylabel("\u0394Y (\u00b5m)")
    ax.set_title("Fiducial fit residuals vs. target radius")
    ax.axhline(0, color="gray", linewidth=0.5)
    ax.axvline(0, color="gray", linewidth=0.5)
    ax.grid(True, linestyle=":", alpha=0.5)

    # Set limits BEFORE fixing aspect="equal" with adjustable="box" (NOT
    # "datalim") -- found during the draft-review session that doing this
    # in the opposite order causes matplotlib to silently override the
    # requested limits to satisfy the data-aspect constraint, which would
    # visually distort the target-radius circle into an ellipse.
    max_extent = (
        max(target_radius, float(np.abs(delta).max()) if len(delta) else 0.0) * 1.3
    )
    ax.set_xlim(-max_extent, max_extent)
    ax.set_ylim(-max_extent, max_extent)
    ax.set_aspect("equal", adjustable="box")

    ax.legend(loc="upper left", fontsize=8)


def plot_targets_overview(
    lmd_fiducials: list[Point],
    transformed_targets: list[Point],
    ax: Axes,
) -> None:
    """Physical-layout sanity plot: the measured LMD fiducial positions
    (NOT the transformed instrument-frame fiducials used by
    plot_fiducial_constellation) plus every transformed target/
    region-of-interest position, numbered by the order those targets
    appeared in the non-LMD instrument's own input file (1, 2, 3, ...) --
    NOT by whatever name string that instrument file used for them. Drawn
    onto the provided `ax`.

    No residual vectors or magnitude calculations are shown for targets --
    unlike fiducials, there is no independent "expected" ground-truth
    target position to compare against.

    Axes in millimeters, consistent with plot_fiducial_constellation.
    Target/ROI number labels are rendered INSIDE each marker (not offset
    beside it); marker size is kept modest (only modestly larger than the
    fiducial markers -- just enough to fit a legible centered digit).

    `transformed_targets` may be empty (a legitimate calibration-only run,
    per Section 3.1.1) -- in that case only the fiducials are plotted.
    """
    fid_xy = _xy_array(lmd_fiducials) / _MICROMETERS_PER_MILLIMETER
    target_xy = _xy_array(transformed_targets) / _MICROMETERS_PER_MILLIMETER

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
    for i, p in enumerate(lmd_fiducials):
        x, y = fid_xy[i]
        ax.annotate(
            p.name,
            xy=(x, y),
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=9,
            color="tab:blue",
        )

    if len(target_xy):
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
                xytext=(0, -2),  # nudge down: a "^" marker's visual
                # centroid sits slightly above its (x,y) anchor point.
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
    ax.set_title("Measured fiducials and transformed target positions")
    ax.set_aspect("equal", adjustable="datalim")
    ax.legend(loc="best", fontsize=9)
    ax.grid(True, linestyle=":", alpha=0.5)


def save_qc_plots_pdf(
    lmd_fiducials: list[Point],
    predicted_fiducials: list[Point],
    per_point_residuals: list[float],
    rms: float,
    target_radius: float,
    transformed_targets: list[Point],
    output_path: Path,
) -> None:
    """Combine all three Section 3.7 plots into ONE multi-page PDF (plan
    Section 3.7's THIRD design correction -- see PROGRESS.md for the full
    discussion). This is the single entry point `cli.py` actually calls
    (both `lmd-register` and, per Section 3.8.1, `lmd-preview-qc`) --
    the three individual plot functions above remain separately callable
    (and separately unit-tested) against a throwaway `Axes`, but their own
    file-writing responsibility was removed in favor of this shared
    orchestrator owning the single output file.

    Produces exactly 3 pages for a normal run (overview, residuals,
    targets) or exactly 2 pages when `transformed_targets` is empty (a
    calibration-only run, per Section 3.1.1) -- the targets-overview page
    is informationally empty in that case and is skipped entirely, rather
    than rendering a page with no targets on it.
    """
    with PdfPages(output_path) as pdf:
        fig1, ax1 = plt.subplots(figsize=(7, 7))
        plot_fiducial_constellation(
            lmd_fiducials=lmd_fiducials,
            predicted_fiducials=predicted_fiducials,
            per_point_residuals=per_point_residuals,
            rms=rms,
            ax=ax1,
        )
        fig1.tight_layout()
        pdf.savefig(fig1)
        plt.close(fig1)

        fig2, ax2 = plt.subplots(figsize=(6, 6))
        plot_residuals_vs_target_radius(
            lmd_fiducials=lmd_fiducials,
            predicted_fiducials=predicted_fiducials,
            target_radius=target_radius,
            ax=ax2,
        )
        fig2.tight_layout()
        pdf.savefig(fig2)
        plt.close(fig2)

        if transformed_targets:
            fig3, ax3 = plt.subplots(figsize=(7, 7))
            plot_targets_overview(
                lmd_fiducials=lmd_fiducials,
                transformed_targets=transformed_targets,
                ax=ax3,
            )
            fig3.tight_layout()
            pdf.savefig(fig3)
            plt.close(fig3)
