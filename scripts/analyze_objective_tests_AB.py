"""Tests A and B of the 40X-vs-63X measuring-objective study (second data
set, test_input_files/generated_2/, built by
scripts/generate_test_subsets_2.py).

Slide position 1 is the ground truth; slide position 3 (rotated, 40x only)
is the test. In both tests the slidepos3 fiducials are fitted (affine) onto
a slidepos1 fiducial set, that transform is applied to slidepos3's own ROI
points, and each transformed ROI is compared with the slidepos1 ROI of the
same name.

  Test A: ground truth = slidepos1 measured entirely at 40x
          (fiducials AND ROIs at 40x on both slides).
  Test B: ground truth = slidepos1 measured entirely at 63x
          (slidepos3 stays 40x; each slide is internally one objective,
          the two slides differ in objective).

(Test C -- the 40x-fiducial / 63x-ROI mismatch hypothesis -- is parked.)

For each test the script prints:
  - fitted transform parameters (scale, rotation, shear, flip)
  - fiducial full-fit residuals (per fiducial, signed dx/dy, and RMS)
  - leave-one-out CV errors
  - per-ROI signed (dx, dy) = transformed slidepos3 ROI - slidepos1 ROI,
    distance, mean vector, and mean |residual| for circle_center and
    square_LL separately
Also a sanity check of the square_LL - circle_center offset vector on each
slide (the old data had a mirror-induced ~30 um y shift at slidepos3).

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_objective_tests_AB.py
"""

from __future__ import annotations

import csv
import math
import statistics
from pathlib import Path

import numpy as np

from lmd_fiducial_matching.core import (
    apply_transform,
    fit_affine_transform,
    leave_one_out_cv,
)
from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
GEN2 = REPO_ROOT / "test_input_files" / "generated_2"
OUTPUT_CSV = (
    REPO_ROOT
    / "test_input_files"
    / "generated_qc_runs"
    / (
        "objective_tests_AB_squareLL_corrected.csv"
        if "--correct-square-ll" in __import__("sys").argv
        else "objective_tests_AB.csv"
    )
)

N_FID = 5

# When True, each slidepos3 square_LL is REPLACED by
#   circle_center_s3 + inv(L) @ (square_LL_s1 - circle_center_s1)
# where L is the linear part of the fiducial-derived slidepos3 -> slidepos1
# transform. This is a DIAGNOSTIC for the "operator picked a different
# corner of the square at slidepos3" hypothesis: it uses slidepos1's own
# square_LL offset as the true corner, so it can only be applied where a
# slidepos1 ground truth exists (not in a real run).
CORRECT_SQUARE_LL = "--correct-square-ll" in __import__("sys").argv

TESTS = [
    ("A", "slidepos1_obj40_ground_truth.txt", "40x vs 40x"),
    ("B", "slidepos1_obj63_ground_truth.txt", "63x (truth) vs 40x (test)"),
]
TEST_FILE = "slidepos3_obj40_instrument.txt"


def _split(points):
    return points[:N_FID], points[N_FID:]


def _by_name(points):
    return {p.name: (p.x, p.y) for p in points}


def _offsets_square_minus_circle(rois):
    d = _by_name(rois)
    out = {}
    for i in range(4):
        c = d[f"ROI_{i}_circle_center"]
        s = d[f"ROI_{i}_square_LL"]
        out[i] = (s[0] - c[0], s[1] - c[1])
    return out


def main() -> None:
    test_pts = parse_palmrobo(GEN2 / TEST_FILE)
    test_fids, test_rois = _split(test_pts)

    rows = []

    # Orientation sanity check: square_LL - circle_center per slide.
    print("square_LL minus circle_center offset (dx, dy) in um, raw coordinates")
    print(f"{'ROI':<6}{'slidepos3 40x':>22}{'slidepos1 40x':>22}{'slidepos1 63x':>22}")
    s1_40 = parse_palmrobo(GEN2 / "slidepos1_obj40_ground_truth.txt")
    s1_63 = parse_palmrobo(GEN2 / "slidepos1_obj63_ground_truth.txt")
    o3 = _offsets_square_minus_circle(test_rois)
    o40 = _offsets_square_minus_circle(_split(s1_40)[1])
    o63 = _offsets_square_minus_circle(_split(s1_63)[1])
    for i in range(4):
        print(
            f"ROI_{i:<2}"
            f"{o3[i][0]:>11.1f},{o3[i][1]:>10.1f}"
            f"{o40[i][0]:>11.1f},{o40[i][1]:>10.1f}"
            f"{o63[i][0]:>11.1f},{o63[i][1]:>10.1f}"
        )
    print()

    for label, gt_name, description in TESTS:
        gt_pts = parse_palmrobo(GEN2 / gt_name)
        gt_fids, gt_rois = _split(gt_pts)

        # Same names in the same M0..M4 order on both sides.
        assert [p.name for p in gt_fids] == [p.name for p in test_fids]

        transform = fit_affine_transform(test_fids, gt_fids)
        predicted_fids = apply_transform(transform, test_fids)
        loo = leave_one_out_cv(test_fids, gt_fids)

        test_rois_used = test_rois
        if CORRECT_SQUARE_LL:
            L_inv = np.linalg.inv(transform.matrix[:2, :2])
            s3 = _by_name(test_rois)
            s1 = _by_name(gt_rois)
            corrected = []
            for p in test_rois:
                if "square_LL" in p.name:
                    roi = p.name.rsplit("_square_LL", 1)[0]
                    c3 = s3[f"{roi}_circle_center"]
                    c1 = s1[f"{roi}_circle_center"]
                    sq1 = s1[p.name]
                    v1 = np.array([sq1[0] - c1[0], sq1[1] - c1[1]])
                    v3 = L_inv @ v1
                    corrected.append(
                        p._replace(x=float(c3[0] + v3[0]), y=float(c3[1] + v3[1]))
                    )
                else:
                    corrected.append(p)
            test_rois_used = corrected

        print("=" * 78)
        print(f"TEST {label}: {description}   (ground truth: {gt_name})")
        print("=" * 78)
        print(
            f"Transform: scale=({transform.scale[0]:.6f}, {transform.scale[1]:.6f}) "
            f"rotation={math.degrees(transform.rotation):.4f} deg "
            f"shear={math.degrees(transform.shear):.4f} deg "
            f"flip={transform.flip_detected}"
        )

        print("\nFiducial full-fit residuals (predicted - ground truth), um:")
        fid_res = []
        for g, p in zip(gt_fids, predicted_fids):
            dx, dy = p.x - g.x, p.y - g.y
            fid_res.append(math.hypot(dx, dy))
            print(
                f"  {g.name:<22} dx={dx:+7.3f} dy={dy:+7.3f} |r|={math.hypot(dx, dy):6.3f}"
            )
            rows.append(
                {
                    "test": label,
                    "kind": "fiducial",
                    "name": g.name,
                    "dx_um": dx,
                    "dy_um": dy,
                    "distance_um": math.hypot(dx, dy),
                }
            )
        rms = float(np.sqrt(np.mean(np.square(fid_res))))
        print(f"  Fiducial full-fit RMS = {rms:.3f} um")
        for fid_name, err in loo.per_point_errors.items():
            rows.append(
                {
                    "test": label,
                    "kind": "fiducial_loo",
                    "name": fid_name,
                    "dx_um": "",
                    "dy_um": "",
                    "distance_um": err,
                }
            )
        print(
            "  LOO-CV errors: "
            + ", ".join(
                f"{k.split('_')[0]}={v:.2f}" for k, v in loo.per_point_errors.items()
            )
            + f"   center ({loo.center_point_name.split('_')[0]}) = {loo.center_point_error:.2f} um"
        )

        predicted_rois = apply_transform(transform, test_rois_used)
        gt_roi = _by_name(gt_rois)

        print("\nROI residuals (transformed slidepos3 ROI - slidepos1 ROI), um:")
        groups: dict[str, list[tuple[float, float]]] = {
            "circle_center": [],
            "square_LL": [],
        }
        for p in predicted_rois:
            gx, gy = gt_roi[p.name]
            dx, dy = p.x - gx, p.y - gy
            kind = "circle_center" if "circle_center" in p.name else "square_LL"
            groups[kind].append((dx, dy))
            print(
                f"  {p.name:<22} dx={dx:+7.3f} dy={dy:+7.3f} |r|={math.hypot(dx, dy):6.3f}"
            )
            rows.append(
                {
                    "test": label,
                    "kind": f"roi_{kind}",
                    "name": p.name,
                    "dx_um": dx,
                    "dy_um": dy,
                    "distance_um": math.hypot(dx, dy),
                }
            )

        print("\nROI summary:")
        all_vecs = groups["circle_center"] + groups["square_LL"]
        for name, vecs in list(groups.items()) + [("ALL ROIs", all_vecs)]:
            mdx = statistics.mean(v[0] for v in vecs)
            mdy = statistics.mean(v[1] for v in vecs)
            mdist = statistics.mean(math.hypot(*v) for v in vecs)
            sdx = statistics.pstdev(v[0] for v in vecs)
            sdy = statistics.pstdev(v[1] for v in vecs)
            print(
                f"  {name:<14} n={len(vecs)}  mean(dx,dy)=({mdx:+.3f}, {mdy:+.3f})  "
                f"|mean vec|={math.hypot(mdx, mdy):.3f}  mean|r|={mdist:.3f}  "
                f"stdev(dx,dy)=({sdx:.3f}, {sdy:.3f})"
            )
        print()

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=["test", "kind", "name", "dx_um", "dy_um", "distance_um"]
        )
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
