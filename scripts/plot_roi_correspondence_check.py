"""Direct visual check of the ROI naming-correspondence question raised
during review: do "ROI_0".."ROI_3" (and their square_LL/circle_center
sub-marks) refer to the SAME physical target across slide positions 1
and 3, or is there a naming/numbering mismatch?

Per the user's direct request ("draw me plots of these coordinates and
why they're different"), this plots, side by side, the RAW (un-
transformed) fiducial + ROI coordinates from one slidepos1 file and one
slidepos3 file, each in LOCAL coordinates (centered on that file's own
fiducial centroid, so the two slides' very different absolute stage
positions don't obscure the comparison), with every ROI's square_LL and
circle_center sub-marks connected by a line (so their physical adjacency/
pairing is visually obvious) and labeled by ROI number.

This is purely a RAW-coordinate, PRE-transform visualization -- no
affine fit, no residuals computed here -- specifically to let a human
visually judge whether "ROI_1" sits in the same RELATIVE position (same
spot within the fiducial constellation) in both files, which is the
direct way to check whether the naming correspondence is physically
sound without relying on any transform-residual number that could itself
be questioned.

Usage:
    conda run -n lmd-fiducial-matching python scripts/plot_roi_correspondence_check.py
"""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATED_DIR = REPO_ROOT / "test_input_files" / "generated"
OUTPUT_PNG = (
    REPO_ROOT
    / "test_input_files"
    / "generated_qc_runs"
    / "roi_correspondence_check.png"
)

FILES = {
    "slidepos1 (ground truth)": GENERATED_DIR
    / "other_instrument_slidepos1_cross_center_40X_roi63x.txt",
    "slidepos3 (test)": GENERATED_DIR
    / "other_instrument_slidepos3_cross_center_40X.txt",
}

_ROI_NAME_RE = re.compile(r"^(?:R|ROI_)(\d+)_(square_LL|circle_center)$")
_FID_NAME_RE = re.compile(r"^M(\d)_")

ROI_COLORS = {"0": "tab:red", "1": "tab:blue", "2": "tab:green", "3": "tab:purple"}


def main() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(14, 7))

    for ax, (label, path) in zip(axes, FILES.items()):
        points = parse_palmrobo(path)
        fiducials = [p for p in points if _FID_NAME_RE.match(p.name)]
        rois = [p for p in points if _ROI_NAME_RE.match(p.name)]

        cx = sum(p.x for p in fiducials) / len(fiducials)
        cy = sum(p.y for p in fiducials) / len(fiducials)

        # Plot fiducials (gray squares, labeled M0-M4).
        for p in fiducials:
            x, y = p.x - cx, p.y - cy
            ax.scatter(x, y, c="gray", marker="s", s=100, zorder=2)
            fid_num = _FID_NAME_RE.match(p.name).group(1)
            ax.annotate(
                f"M{fid_num}",
                (x, y),
                textcoords="offset points",
                xytext=(6, 6),
                fontsize=9,
                color="gray",
            )

        # Plot ROI sub-marks, grouped/colored by ROI number, connecting
        # the square_LL <-> circle_center pair with a line so their
        # physical pairing is visually obvious.
        by_roi: dict[str, dict[str, tuple[float, float]]] = {}
        for p in rois:
            m = _ROI_NAME_RE.match(p.name)
            roi_num, submark = m.groups()
            by_roi.setdefault(roi_num, {})[submark] = (p.x - cx, p.y - cy)

        for roi_num, submarks in sorted(by_roi.items()):
            color = ROI_COLORS.get(roi_num, "black")
            coords = list(submarks.values())
            if len(coords) == 2:
                xs, ys = zip(*coords)
                ax.plot(xs, ys, color=color, linewidth=1, zorder=1, alpha=0.6)
            for submark, (x, y) in submarks.items():
                marker = "o" if submark == "circle_center" else "^"
                ax.scatter(
                    x,
                    y,
                    c=color,
                    marker=marker,
                    s=90,
                    zorder=3,
                    edgecolors="black",
                    linewidths=0.5,
                )
            # Label once, at the circle_center position if present, else
            # square_LL.
            label_xy = submarks.get("circle_center") or submarks.get("square_LL")
            ax.annotate(
                f"ROI_{roi_num}",
                label_xy,
                textcoords="offset points",
                xytext=(8, -4),
                fontsize=9,
                color=color,
                fontweight="bold",
            )

        ax.set_title(label)
        ax.set_xlabel("local \u0394x (\u00b5m, centered on fiducial centroid)")
        ax.set_ylabel("local \u0394y (\u00b5m)")
        ax.axhline(0, color="lightgray", linewidth=0.5, zorder=0)
        ax.axvline(0, color="lightgray", linewidth=0.5, zorder=0)
        ax.set_aspect("equal", adjustable="datalim")
        ax.grid(True, linewidth=0.3, alpha=0.5)

    fig.suptitle(
        "ROI correspondence check: raw (pre-transform) fiducial + ROI positions,\n"
        "local coordinates centered on each file's own fiducial centroid\n"
        "(circle = circle_center sub-mark, triangle = square_LL sub-mark, "
        "line connects the pair)"
    )
    fig.tight_layout(rect=(0, 0, 1, 0.9))

    OUTPUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PNG, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {OUTPUT_PNG}")


if __name__ == "__main__":
    main()
