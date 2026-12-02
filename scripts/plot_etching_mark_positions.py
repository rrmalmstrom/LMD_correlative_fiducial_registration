"""Plot the actual raw (x, y) positions of the separately-etched
10X/40X/63X sub-marks, for both patterns (cross_center, circle_center), at
each of the 5 fiducial locations -- a direct visual version of the
numeric distance analysis in scripts/analyze_etching_mark_scatter.py.

Per this project's standing rule, the agent that writes this script does
NOT open/inspect the generated .png itself -- only the human operator
reviews it. All plotting logic here is grounded directly in the known
input coordinates (verified via analyze_etching_mark_scatter.py's own
printed numbers), not any visual inspection of the output file.

Produces ONE PNG with 5 subplots (one per fiducial M0-M4), each showing,
in LOCAL coordinates (centered on that fiducial's own centroid across all
6 marks, so the plot reads as "relative scatter" rather than requiring
6-digit absolute stage coordinates):
  - the cross_center 10X/40X/63X marks (one color/marker family)
  - the circle_center 10X/40X/63X marks (a different color/marker family)
each labeled by which objective etched it, using slide position 1's data
(the only slide position with complete 10X/40X/63X coverage for BOTH
patterns -- see test_input_files/generated/README.md).

Usage:
    conda run -n lmd-fiducial-matching python scripts/plot_etching_mark_positions.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_FILE = (
    REPO_ROOT
    / "test_input_files"
    / "refiducialcoordinates"
    / "20261120_slidepos1_fiducial_coordinates_reexport261201.txt"
)
OUTPUT_PNG = (
    REPO_ROOT
    / "test_input_files"
    / "generated_qc_runs"
    / "etching_mark_positions_slidepos1.png"
)

FIDUCIAL_NAMES = ["M0", "M1", "M2", "M3", "M4"]
OBJECTIVES = ["10X", "40X", "63X"]

CROSS_COLOR = "tab:blue"
CIRCLE_COLOR = "tab:orange"
OBJECTIVE_MARKERS = {"10X": "o", "40X": "s", "63X": "^"}


def main() -> None:
    points = parse_palmrobo(SOURCE_FILE)
    by_name = {p.name.rstrip("."): (p.x, p.y) for p in points}

    fig, axes = plt.subplots(1, 5, figsize=(22, 4.5))

    for ax, marker_name in zip(axes, FIDUCIAL_NAMES):
        all_xy = []
        cross_xy = {}
        circle_xy = {}
        for objective in OBJECTIVES:
            cname = f"{marker_name}_cross_center_{objective}"
            kname = f"{marker_name}_circle_center_{objective}"
            if cname in by_name:
                cross_xy[objective] = by_name[cname]
                all_xy.append(by_name[cname])
            if kname in by_name:
                circle_xy[objective] = by_name[kname]
                all_xy.append(by_name[kname])

        cx = sum(p[0] for p in all_xy) / len(all_xy)
        cy = sum(p[1] for p in all_xy) / len(all_xy)

        for objective, (x, y) in cross_xy.items():
            ax.scatter(
                x - cx,
                y - cy,
                c=CROSS_COLOR,
                marker=OBJECTIVE_MARKERS[objective],
                s=120,
                edgecolors="black",
                linewidths=0.8,
                label=f"cross {objective}" if marker_name == "M0" else None,
                zorder=3,
            )
        for objective, (x, y) in circle_xy.items():
            ax.scatter(
                x - cx,
                y - cy,
                c=CIRCLE_COLOR,
                marker=OBJECTIVE_MARKERS[objective],
                s=120,
                edgecolors="black",
                linewidths=0.8,
                label=f"circle {objective}" if marker_name == "M0" else None,
                zorder=3,
            )

        ax.axhline(0, color="gray", linewidth=0.5, zorder=0)
        ax.axvline(0, color="gray", linewidth=0.5, zorder=0)
        ax.set_title(marker_name)
        ax.set_xlabel("local \u0394x (\u00b5m)")
        ax.set_aspect("equal", adjustable="datalim")
        ax.grid(True, linewidth=0.3, alpha=0.5)

    axes[0].set_ylabel("local \u0394y (\u00b5m)")
    fig.suptitle(
        "Relative positions of the 10X/40X/63X-etched cross and circle marks, "
        "per fiducial (slide position 1, local coordinates centered on each "
        "fiducial's own 6-mark centroid)"
    )
    fig.legend(loc="lower center", ncol=6, bbox_to_anchor=(0.5, -0.05))
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))

    OUTPUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PNG, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {OUTPUT_PNG}")


if __name__ == "__main__":
    main()
