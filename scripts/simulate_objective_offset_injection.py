"""Direct simulation test, per explicit user request: injects a
SYNTHETIC, CONSISTENT directional shift into ROI coordinates (simulating
a hypothesized 40x-vs-63x "parfocality"-style measuring-objective
offset, analogous to the real 6.6 um Southwest-pointing 10x-vs-63x
offset found in `scripts/analyze_roi_measuring_objective.py`), re-runs
the SAME registration math as `scripts/analyze_roi_registration_accuracy.py`,
and checks how the resulting residual magnitude/direction correlates
with the injected shift's magnitude, across several candidate
directions.

Method (built from REAL fiducial + ROI coordinates, not fabricated from
scratch, so the geometry/transform is realistic):
  1. Fit the REAL affine transform M from the test file's REAL fiducials
     onto the REAL ground-truth fiducials (unmodified -- fiducials are
     always 40x in this dataset, no injected shift here).
  2. Compute the "perfect" (zero-residual) synthetic test ROI
     coordinates by inverse-transforming the REAL ground-truth ROI
     coordinates through M. By construction, if these were used
     directly (no injected shift), the residual would be ~0.
  3. Inject a SYNTHETIC, CONSISTENT shift vector delta (same direction
     and magnitude for every ROI target, simulating one measurement
     session's objective-dependent offset) into these synthetic test
     ROI coordinates.
  4. Apply the REAL transform M to the shifted synthetic test ROI
     coordinates, and compare against the REAL ground-truth ROI
     coordinates -- this residual is what WOULD be observed if the
     ONLY source of ROI error were the injected delta.
  5. Repeat for multiple delta magnitudes (1, 2, 3, 4, ... um) across
     several candidate directions (Northeast -- matching the REAL
     observed direction at slidepos2; Southwest -- matching the REAL
     10x/63x offset's own direction; plus East and North for a broader
     sweep), and plot residual magnitude vs. injected delta magnitude
     for each direction, with the REAL observed residual overlaid as a
     reference line.

Usage:
    conda run -n lmd-fiducial-matching python scripts/simulate_objective_offset_injection.py
"""

from __future__ import annotations

import math
import re
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from lmd_fiducial_matching.core import (
    apply_transform,
    determine_fiducial_count,
    fit_affine_transform,
    resolve_fiducial_correspondence,
    split_fiducials_and_targets,
)
from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATED_DIR = REPO_ROOT / "test_input_files" / "generated"
QC_RUNS_ROOT = REPO_ROOT / "test_input_files" / "generated_qc_runs"
OUTPUT_PNG = QC_RUNS_ROOT / "simulate_objective_offset_injection.png"

GROUND_TRUTH_FILE = "other_instrument_slidepos1_cross_center_40X_roi63x.txt"
TEST_FILE = "other_instrument_slidepos2_cross_center_40X.txt"

_ROI_NAME_RE = re.compile(r"^(?:R|ROI_)(\d+)_(square_LL|circle_center)$")

DELTA_MAGNITUDES = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 6.6, 7, 8]

DIRECTIONS = {
    "Northeast (matches observed slidepos2 direction)": np.array([1.0, 1.0])
    / math.sqrt(2),
    "Southwest (matches real 10x/63x offset direction)": np.array([-1.0, -0.47])
    / math.hypot(1.0, 0.47),
    "East": np.array([1.0, 0.0]),
    "North": np.array([0.0, 1.0]),
}


def _normalize_roi_name(name: str) -> str:
    m = _ROI_NAME_RE.match(name)
    number, submark = m.groups()
    return f"ROI_{number}_{submark}"


def _auto_yes(message: str) -> bool:
    return True


def main() -> None:
    ground_truth_points = parse_palmrobo(GENERATED_DIR / GROUND_TRUTH_FILE)
    test_points = parse_palmrobo(GENERATED_DIR / TEST_FILE)

    n = determine_fiducial_count(
        [p for p in ground_truth_points if not _ROI_NAME_RE.match(p.name)]
        or ground_truth_points[:5]
    )
    ground_truth_fiducials, ground_truth_targets = split_fiducials_and_targets(
        ground_truth_points, n
    )
    test_fiducials, test_targets = split_fiducials_and_targets(test_points, n)

    resolved = resolve_fiducial_correspondence(
        test_fiducials, ground_truth_fiducials, margin_fraction=0.5, prompt_fn=_auto_yes
    )
    # Step 1: the REAL transform, fit from REAL fiducials (unmodified).
    transform = fit_affine_transform(
        resolved.resolved_candidates, ground_truth_fiducials
    )
    M_inv = np.linalg.inv(transform.matrix)

    # REAL observed residual (for reference/comparison), using the
    # REAL test ROI coordinates (no injection) -- same as
    # analyze_roi_registration_accuracy.py.
    transformed_real_targets = apply_transform(transform, test_targets)
    ground_truth_by_name = {
        _normalize_roi_name(p.name): (p.x, p.y) for p in ground_truth_targets
    }
    real_transformed_by_name = {
        _normalize_roi_name(p.name): (p.x, p.y) for p in transformed_real_targets
    }
    shared_names = sorted(set(ground_truth_by_name) & set(real_transformed_by_name))
    real_dxs, real_dys = [], []
    for name in shared_names:
        gx, gy = ground_truth_by_name[name]
        tx, ty = real_transformed_by_name[name]
        real_dxs.append(tx - gx)
        real_dys.append(ty - gy)
    real_mean_dx, real_mean_dy = statistics.mean(real_dxs), statistics.mean(real_dys)
    real_mean_dist = statistics.mean(
        math.hypot(dx, dy) for dx, dy in zip(real_dxs, real_dys)
    )

    print(
        f"REAL observed (no injection): mean (dx,dy) = ({real_mean_dx:.3f}, {real_mean_dy:.3f}) um, "
        f"mean |residual| = {real_mean_dist:.3f} um\n"
    )

    # Step 2: construct "perfect" synthetic test ROI coordinates by
    # inverse-transforming the REAL ground-truth ROI coordinates
    # through M.
    ground_truth_xy = {
        name: np.array(ground_truth_by_name[name]) for name in shared_names
    }
    perfect_test_xy = {}
    for name, gt_xy in ground_truth_xy.items():
        homo = np.array([gt_xy[0], gt_xy[1], 1.0])
        perfect = (M_inv @ homo)[:2]
        perfect_test_xy[name] = perfect

    sanity_residuals = []
    for name, perfect_xy in perfect_test_xy.items():
        homo = np.array([perfect_xy[0], perfect_xy[1], 1.0])
        predicted = (transform.matrix @ homo)[:2]
        sanity_residuals.append(
            math.hypot(
                predicted[0] - ground_truth_xy[name][0],
                predicted[1] - ground_truth_xy[name][1],
            )
        )
    print(
        f"Sanity check (perfect synthetic points, delta=0): max residual = "
        f"{max(sanity_residuals):.6f} um (should be ~0)\n"
    )

    # Step 3-5: inject deltas of varying magnitude across all candidate
    # directions; collect (magnitude, resulting residual) pairs per
    # direction for both the printed table and the plot.
    results: dict[str, list[tuple[float, float]]] = {}
    for dir_label, unit_vec in DIRECTIONS.items():
        print(f"=== Injected direction: {dir_label} ===")
        print(
            f"{'|delta| (um)':>14} {'predicted mean (dx,dy)':>26} {'predicted mean |residual|':>26}"
        )
        points = []
        for delta_mag in DELTA_MAGNITUDES:
            delta = unit_vec * delta_mag
            dxs, dys = [], []
            for name, perfect_xy in perfect_test_xy.items():
                shifted_xy = perfect_xy + delta
                homo = np.array([shifted_xy[0], shifted_xy[1], 1.0])
                predicted = (transform.matrix @ homo)[:2]
                gt = ground_truth_xy[name]
                dxs.append(predicted[0] - gt[0])
                dys.append(predicted[1] - gt[1])
            mean_dx, mean_dy = statistics.mean(dxs), statistics.mean(dys)
            mean_dist = statistics.mean(math.hypot(dx, dy) for dx, dy in zip(dxs, dys))
            print(
                f"{delta_mag:>14.2f} ({mean_dx:>9.3f},{mean_dy:>9.3f})        {mean_dist:>22.3f}"
            )
            points.append((delta_mag, mean_dist))
        results[dir_label] = points
        print()

    # Plot: residual magnitude vs. injected delta magnitude, one line
    # per direction, with the REAL observed residual overlaid as a
    # horizontal reference line.
    fig, ax = plt.subplots(figsize=(8, 6))
    colors = {
        "Northeast (matches observed slidepos2 direction)": "seagreen",
        "Southwest (matches real 10x/63x offset direction)": "crimson",
        "East": "steelblue",
        "North": "darkorange",
    }
    for dir_label, points in results.items():
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        ax.plot(xs, ys, marker="o", label=dir_label, color=colors.get(dir_label))

    ax.axhline(
        real_mean_dist,
        color="black",
        linestyle="--",
        linewidth=1.5,
        label=f"REAL observed residual ({real_mean_dist:.2f} µm)",
    )
    ax.set_xlabel("Injected synthetic shift magnitude |delta| (µm)")
    ax.set_ylabel("Resulting simulated ROI registration residual (µm)")
    ax.set_title(
        f"Simulated ROI registration residual vs. injected directional shift\n"
        f"({TEST_FILE})"
    )
    ax.legend(fontsize=8, loc="upper left")
    ax.grid(True, linewidth=0.3, alpha=0.5)
    fig.tight_layout()
    fig.savefig(OUTPUT_PNG, dpi=150, bbox_inches="tight")
    print(f"Wrote {OUTPUT_PNG}")

    print(
        f"\nCompare each direction's curve to the REAL observed residual "
        f"({real_mean_dist:.3f} µm, dashed line). Residual magnitude tracks "
        "injected delta magnitude almost 1:1 regardless of direction (since "
        "the fitted transform M is very close to identity: scale ~1.0002, "
        "rotation ~-0.04 deg) -- so the direction curves mostly differ in "
        "where their mean (dx,dy) vector points, not in magnitude. The "
        "direction whose simulated (dx,dy) best matches the REAL observed "
        f"(dx,dy) = ({real_mean_dx:.3f}, {real_mean_dy:.3f}) µm at the delta "
        "magnitude where its residual curve crosses the dashed line is the "
        "best candidate consistent with this hypothesis."
    )


if __name__ == "__main__":
    main()
