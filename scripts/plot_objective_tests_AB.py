"""Swarm/strip plots for Tests A and B of the 40X-vs-63X objective study.

Reads test_input_files/generated_qc_runs/objective_tests_AB.csv (written by
scripts/analyze_objective_tests_AB.py) and draws every individual value as
its own jittered dot -- no RMS or mean is substituted for the raw points
(a mean tick is overlaid only as a visual guide).

Layout follows the first study's plots (scripts/build_calibration_summary.py):
one SEPARATE panel per subset (Test A, Test B), so there is no ambiguity
about which dots belong to which condition. Within each panel, one column
per kind of value, all of them a distance in um between a transformed point
and its ground-truth position:

  - Fiducial full-fit residual   (fiducial WAS used in the fit)
  - Fiducial leave-one-out error (fiducial held out of the fit; the closer
                                  analogue of an ROI, which is never in the fit)
  - ROI circle_center residual   (ROI never in the fit)
  - ROI square_LL residual       (ROI never in the fit; KNOWN ISSUE at
                                  slidepos3, hundreds of um)

Two PNGs are written:
  objective_tests_AB_swarm_linear.png : linear y-axis, square_LL excluded
                                        (the clean comparison)
  objective_tests_AB_swarm_log.png    : log y-axis, all four columns, with
                                        square_LL shown in red

A second figure type shows the signed per-ROI (dx, dy) vectors, because the
earlier analysis found the ROI error has a consistent direction while the
fiducial error does not:
  objective_tests_AB_signed_dxdy.png  : dx and dy dots for fiducials and
                                        circle_center ROIs, per subset

Usage:
    conda run -n lmd-fiducial-matching python scripts/plot_objective_tests_AB.py
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
QC_DIR = REPO_ROOT / "test_input_files" / "generated_qc_runs"
INPUT_CSV = QC_DIR / "objective_tests_AB.csv"
OUT_LINEAR = QC_DIR / "objective_tests_AB_swarm_linear.png"
OUT_LOG = QC_DIR / "objective_tests_AB_swarm_log.png"
OUT_SIGNED = QC_DIR / "objective_tests_AB_signed_dxdy.png"

SUBSETS = [
    ("A", "Test A\nslidepos1 40x (truth) vs slidepos3 40x"),
    ("B", "Test B\nslidepos1 63x (truth) vs slidepos3 40x"),
]

# (csv kind, column label, colour, is_known_issue)
COLUMNS = [
    ("fiducial", "Fiducial\nfull-fit", "steelblue", False),
    ("fiducial_loo", "Fiducial\nLOO-CV", "navy", False),
    ("roi_circle_center", "ROI\ncircle_center", "seagreen", False),
    ("roi_square_LL", "ROI\nsquare_LL", "crimson", True),
]


def _load() -> list[dict]:
    with INPUT_CSV.open() as f:
        return list(csv.DictReader(f))


def _values(rows: list[dict], test: str, kind: str, field: str) -> list[float]:
    return [float(r[field]) for r in rows if r["test"] == test and r["kind"] == kind]


def _swarm_figure(rows: list[dict], log_scale: bool, out_path: Path) -> None:
    columns = COLUMNS if log_scale else [c for c in COLUMNS if not c[3]]
    fig, axes = plt.subplots(
        1, len(SUBSETS), figsize=(4.2 * len(SUBSETS), 5.5), sharey=True
    )
    rng = np.random.default_rng(seed=0)

    all_vals = [
        v
        for test, _ in SUBSETS
        for kind, *_ in columns
        for v in _values(rows, test, kind, "distance_um")
    ]
    if log_scale:
        y_min, y_max = min(all_vals) * 0.5, max(all_vals) * 2
    else:
        y_min, y_max = 0.0, max(all_vals) * 1.15

    for ax, (test, title) in zip(axes, SUBSETS):
        for i, (kind, label, color, _issue) in enumerate(columns):
            vals = _values(rows, test, kind, "distance_um")
            jitter = rng.uniform(-0.08, 0.08, size=len(vals))
            ax.scatter(
                np.full(len(vals), i) + jitter,
                vals,
                s=50,
                alpha=0.8,
                color=color,
                edgecolors="black",
                linewidths=0.5,
                zorder=3,
            )
            ax.hlines(
                statistics.mean(vals),
                i - 0.25,
                i + 0.25,
                colors="black",
                linewidth=1.5,
                zorder=4,
            )
        ax.set_xticks(range(len(columns)))
        ax.set_xticklabels([c[1] for c in columns], fontsize=9)
        ax.set_xlim(-0.6, len(columns) - 0.4)
        if log_scale:
            ax.set_yscale("log")
        ax.set_ylim(y_min, y_max)
        ax.set_title(title, fontsize=10)
        ax.grid(True, axis="y", which="both", linewidth=0.3, alpha=0.5)

    axes[0].set_ylabel(
        "Distance, transformed point vs ground truth (um"
        + (", log scale)" if log_scale else ")")
    )
    note = (
        "square_LL shown in red: known orientation/labelling issue at slidepos3"
        if log_scale
        else "square_LL excluded (known issue at slidepos3, hundreds of um)"
    )
    fig.suptitle(
        "Per-point residuals by subset (each dot = one point; black tick = mean)\n"
        + note,
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _signed_figure(rows: list[dict], out_path: Path) -> None:
    """dx and dy shown separately so direction (sign) is visible."""
    groups = [
        ("fiducial", "Fiducial\nfull-fit", "steelblue"),
        ("roi_circle_center", "ROI\ncircle_center", "seagreen"),
    ]
    fig, axes = plt.subplots(
        2, len(SUBSETS), figsize=(4.2 * len(SUBSETS), 8), sharey="row"
    )
    rng = np.random.default_rng(seed=0)

    for col, (test, title) in enumerate(SUBSETS):
        for row_idx, (field, axis_name) in enumerate(
            [("dx_um", "dx"), ("dy_um", "dy")]
        ):
            ax = axes[row_idx][col]
            for i, (kind, label, color) in enumerate(groups):
                vals = _values(rows, test, kind, field)
                jitter = rng.uniform(-0.08, 0.08, size=len(vals))
                ax.scatter(
                    np.full(len(vals), i) + jitter,
                    vals,
                    s=50,
                    alpha=0.8,
                    color=color,
                    edgecolors="black",
                    linewidths=0.5,
                    zorder=3,
                )
                ax.hlines(
                    statistics.mean(vals),
                    i - 0.25,
                    i + 0.25,
                    colors="black",
                    linewidth=1.5,
                    zorder=4,
                )
            ax.axhline(0, color="gray", linewidth=0.8, zorder=1)
            ax.set_xticks(range(len(groups)))
            ax.set_xticklabels([g[1] for g in groups], fontsize=9)
            ax.set_xlim(-0.6, len(groups) - 0.4)
            ax.grid(True, axis="y", linewidth=0.3, alpha=0.5)
            if row_idx == 0:
                ax.set_title(title, fontsize=10)
            if col == 0:
                ax.set_ylabel(f"{axis_name} (um): transformed - ground truth")

    fig.suptitle(
        "Signed residual components by subset\n"
        "(square_LL excluded; black tick = mean; dots on one side of zero = consistent direction)",
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    rows = _load()
    _swarm_figure(rows, log_scale=False, out_path=OUT_LINEAR)
    _swarm_figure(rows, log_scale=True, out_path=OUT_LOG)
    _signed_figure(rows, OUT_SIGNED)
    for p in (OUT_LINEAR, OUT_LOG, OUT_SIGNED):
        print(f"Wrote {p.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
