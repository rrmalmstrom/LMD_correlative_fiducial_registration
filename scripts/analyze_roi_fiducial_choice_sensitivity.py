"""How much does the choice of fiducial pick move the registered ROIs?
Third data set (test_input_files/refiducialcoordinates_3/, 2026-12-11).

Setup
-----
Three independent picks of the same five cross fiducials (M0-M4, 40x, one
mounting, slide never removed): meas1 14:11, meas2 14:16, meas3 14:33. The
ten ROIs (20261211_ROI_marks.txt, 15:15) were measured once, and that file's
first five rows are a fiducial pick identical to meas3, so meas3 is the
fiducial set that belongs to the ROIs. The fourth frame is the mean of the
three picks.

Registration
------------
Source frame: meas3 fiducials (the ROI file's own fiducials).
Target frames T: meas1, meas2, meas3, mean(meas1, meas2, meas3).
For each T, fit the affine transform from the meas3 fiducials onto T's
fiducials and apply it to the ten ROIs (lmd_fiducial_matching.core). The
meas3 target is the identity (meas3 onto itself), so those ROIs do not move:
it is the reference.

Reported, in um:
  1. Per ROI: the registered position under each target frame, as a
     displacement from the ROI's meas3 position; and the spread over the
     four frames (RMS distance of the four positions from their mean).
  2. Distance of each ROI from the fiducial centroid (mean of the five
     fiducials) and from the nearest fiducial.
  3. Summary: mean and maximum movement per target frame, and how the
     movement grows with distance from the centroid (Pearson correlation
     and a straight-line slope in um/mm, with n = 10 ROIs).
  4. The same movement for the FIDUCIALS themselves (the five marks moved
     by the same fits), for comparison with the fiducial LOO baseline of
     about 1.2 um and the full-fit baseline of about 0.5 um.
  5. A plot of ROI movement against distance from the centroid, one marker
     per target frame, saved to
     test_input_files/generated_qc_runs/roi_fiducial_choice_sensitivity.png
     (gitignored directory).

Note on ROI_6: row No. 64 in the ROI file originally had the Comment '.',
most likely ROI_6; the file now names it ROI_6 (edited 2026-12-15). The
"ROI_6?" relabelling below only applies to a '.' comment and no longer fires
for the current file; it is kept so an unedited copy of the file still works.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_roi_fiducial_choice_sensitivity.py
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from lmd_fiducial_matching.core import Point, apply_transform, fit_affine_transform
from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA3 = REPO_ROOT / "test_input_files" / "refiducialcoordinates_3"
OUT_DIR = REPO_ROOT / "test_input_files" / "generated_qc_runs"
OUT_PNG = OUT_DIR / "roi_fiducial_choice_sensitivity.png"

MEAS_FILES = {
    "meas1": DATA3 / "20261211_fiducial_measurement1.txt",
    "meas2": DATA3 / "20261211_fiducial_measurement2.txt",
    "meas3": DATA3 / "20261211_fiducial_measurement3.txt",
}
ROI_FILE = DATA3 / "20261211_ROI_marks.txt"
MARKS = ["M0", "M1", "M2", "M3", "M4"]
FRAMES = ["meas1", "meas2", "meas3", "mean"]
BASELINE_LOO = (
    1.22  # um, fiducial LOO RMS between picks (analyze_repeat_pick_affine.py)
)
BASELINE_FULL = 0.53  # um, fiducial full-fit RMS between picks


def _mark_id(name: str) -> str:
    return name.split("_")[0]


def _is_fiducial(name: str) -> bool:
    return name.startswith("M") and "_cross_center_" in name


def load_fiducials(path: Path) -> list[Point]:
    """Fiducials in M0..M4 order (files are in scrambled row order)."""
    by_mark = {
        _mark_id(p.name): p for p in parse_palmrobo(path) if _is_fiducial(p.name)
    }
    return [by_mark[m]._replace(name=m) for m in MARKS]


def load_rois(path: Path) -> list[Point]:
    out = []
    for p in parse_palmrobo(path):
        if _is_fiducial(p.name):
            continue
        name = "ROI_6?" if p.name.strip() == "." else p.name
        out.append(p._replace(name=name))
    return out


def mean_frame(frames: list[list[Point]]) -> list[Point]:
    out = []
    for i, m in enumerate(MARKS):
        x = float(np.mean([f[i].x for f in frames]))
        y = float(np.mean([f[i].y for f in frames]))
        out.append(Point(m, x, y, True))
    return out


def xy(points: list[Point]) -> np.ndarray:
    return np.array([[p.x, p.y] for p in points])


def rms(values) -> float:
    return float(np.sqrt(np.mean(np.square(values))))


def main() -> None:
    picks = {k: load_fiducials(p) for k, p in MEAS_FILES.items()}
    frames = {**picks, "mean": mean_frame(list(picks.values()))}
    rois = load_rois(ROI_FILE)
    roi_fids = load_fiducials(ROI_FILE)

    # Sanity: the ROI file's own fiducials are meas3.
    assert np.allclose(xy(roi_fids), xy(picks["meas3"])), "ROI-file fiducials != meas3"
    source = picks["meas3"]

    # Register: meas3 fiducials -> each target frame, applied to ROIs and fiducials
    reg_roi: dict[str, np.ndarray] = {}
    reg_fid: dict[str, np.ndarray] = {}
    for f in FRAMES:
        tf = fit_affine_transform(source, frames[f])
        reg_roi[f] = xy(apply_transform(tf, rois))
        reg_fid[f] = xy(apply_transform(tf, source))

    roi_xy = xy(rois)
    fid_xy = xy(source)
    centroid = fid_xy.mean(axis=0)
    d_cent = np.linalg.norm(roi_xy - centroid, axis=1) / 1000.0  # mm
    d_near = (
        np.array([np.min(np.linalg.norm(fid_xy - p, axis=1)) for p in roi_xy]) / 1000.0
    )

    # movement of each ROI relative to its meas3-frame position (= original)
    move = {f: reg_roi[f] - reg_roi["meas3"] for f in FRAMES}
    move_mag = {f: np.linalg.norm(move[f], axis=1) for f in FRAMES}
    stack = np.stack([reg_roi[f] for f in FRAMES])  # (4, n, 2)
    spread = np.sqrt(
        np.mean(np.sum((stack - stack.mean(axis=0)) ** 2, axis=2), axis=0)
    )  # RMS distance of the four positions from their mean, per ROI

    print("=" * 78)
    print(
        "ROI SENSITIVITY TO THE CHOICE OF FIDUCIAL PICK (affine from meas3 fiducials)"
    )
    print("=" * 78)
    print(
        "ROI movement = registered position under the target frame minus the "
        "ROI's position\nunder meas3 (identity). um. Distances in mm.\n"
    )
    print(
        f"{'ROI':<8}{'d_cent':>7}{'d_near':>7}"
        f"{'meas1 dx,dy':>16}{'|m1|':>6}"
        f"{'meas2 dx,dy':>16}{'|m2|':>6}"
        f"{'mean dx,dy':>16}{'|mn|':>6}{'spread':>8}"
    )
    for i, r in enumerate(rois):
        print(
            f"{r.name:<8}{d_cent[i]:7.2f}{d_near[i]:7.2f}"
            f"{move['meas1'][i, 0]:+8.2f},{move['meas1'][i, 1]:+6.2f}{move_mag['meas1'][i]:6.2f}"
            f"{move['meas2'][i, 0]:+8.2f},{move['meas2'][i, 1]:+6.2f}{move_mag['meas2'][i]:6.2f}"
            f"{move['mean'][i, 0]:+8.2f},{move['mean'][i, 1]:+6.2f}{move_mag['mean'][i]:6.2f}"
            f"{spread[i]:8.2f}"
        )

    print("\nSummary over the 10 ROIs (um):")
    print(
        f"  {'target frame':<14}{'mean |move|':>12}{'RMS |move|':>12}{'max |move|':>12}"
    )
    for f in ("meas1", "meas2", "mean"):
        mm = move_mag[f]
        print(f"  {f:<14}{mm.mean():12.2f}{rms(mm):12.2f}{mm.max():12.2f}")
    print(
        f"  spread over the four frames (RMS distance from their mean): "
        f"mean {spread.mean():.2f}, max {spread.max():.2f}"
    )

    print("\nCommon (direction-consistent) part of the movement, mean over ROIs:")
    for f in ("meas1", "meas2", "mean"):
        mv = move[f].mean(axis=0)
        scatter = rms(np.linalg.norm(move[f] - mv, axis=1))
        print(
            f"  {f:<8} mean move ({mv[0]:+.2f}, {mv[1]:+.2f})  "
            f"scatter of ROI moves about that mean = {scatter:.2f}"
        )

    # Distance dependence: Pearson r and slope, n = 10
    print("\nDependence of ROI movement on distance from the fiducial centroid (n=10):")
    for f in ("meas1", "meas2", "mean"):
        r = float(np.corrcoef(d_cent, move_mag[f])[0, 1])
        slope, intercept = np.polyfit(d_cent, move_mag[f], 1)
        print(
            f"  {f:<8} Pearson r = {r:+.2f}   fit: |move| = {intercept:.2f} + "
            f"{slope:+.3f} * d_centroid(mm)"
        )
    r = float(np.corrcoef(d_cent, spread)[0, 1])
    slope, intercept = np.polyfit(d_cent, spread, 1)
    print(
        f"  spread   Pearson r = {r:+.2f}   fit: spread = {intercept:.2f} + "
        f"{slope:+.3f} * d_centroid(mm)"
    )

    # Fiducials moved by the same fits, for comparison with ROIs
    fid_move = {
        f: np.linalg.norm(reg_fid[f] - reg_fid["meas3"], axis=1) for f in FRAMES
    }
    print("\nFor comparison, the five FIDUCIALS moved by the same fits (um):")
    print(f"  {'target frame':<14}{'RMS |move| fiducials':>22}{'RMS |move| ROIs':>18}")
    for f in ("meas1", "meas2", "mean"):
        print(f"  {f:<14}{rms(fid_move[f]):22.2f}{rms(move_mag[f]):18.2f}")
    print(
        f"  baselines between picks, fiducials: full-fit RMS ~{BASELINE_FULL:.2f} um, "
        f"leave-one-out RMS ~{BASELINE_LOO:.2f} um"
    )

    # Plot
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.5, 5))
    styles = {
        "meas1": ("o", "tab:blue"),
        "meas2": ("s", "tab:orange"),
        "mean": ("^", "tab:green"),
    }
    for f, (marker, color) in styles.items():
        ax.scatter(
            d_cent, move_mag[f], marker=marker, color=color, label=f"frame {f}", s=45
        )
    ax.scatter(
        d_cent, spread, marker="x", color="black", label="spread over 4 frames", s=45
    )
    for i, r in enumerate(rois):
        ax.annotate(
            r.name.replace("ROI_", ""),
            (d_cent[i], move_mag["meas1"][i]),
            textcoords="offset points",
            xytext=(4, 4),
            fontsize=7,
            color="tab:blue",
        )
    ax.axhline(
        BASELINE_LOO,
        color="gray",
        ls="--",
        lw=1,
        label="fiducial LOO baseline (1.2 um)",
    )
    ax.set_xlabel("ROI distance from fiducial centroid (mm)")
    ax.set_ylabel("ROI movement when the fiducial pick changes (um)")
    ax.set_title("ROI sensitivity to the choice of fiducial pick (affine from meas3)")
    ax.set_ylim(bottom=0)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=150)
    plt.close(fig)
    print(f"\nWrote plot: {OUT_PNG}")


if __name__ == "__main__":
    main()
