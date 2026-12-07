"""Slide-position-1 self-registration test, 40x set and 63x set separately.

For each measuring objective (second data set, test_input_files/generated_2/),
using ONLY slide position 1 and a file in which fiducials and ROIs were all
measured with that same objective:

  1. Fit the affine transform from the file's fiducials (source) onto the
     same fiducials (destination).
  2. Apply that transform to the file's own ROI points.
  3. Report how far each ROI moved (transformed - original), per ROI and
     summarized for circle_center and square_LL.

Because source and destination fiducials are IDENTICAL, the least-squares
solution is the identity transform and every ROI should move by ~0 (floating
point only). This is a sanity check of the pipeline math under the most
idealized possible condition: any non-zero movement would be a bug or
numerical error, not a physical effect.

A second, informative variant is also reported ("cross-objective"): the
transform is fitted from one objective's fiducials onto the OTHER objective's
fiducials (the same physical marks, measured twice) and applied to the first
objective's ROIs. The movement of each ROI then equals the transform's
displacement there, which can be compared with the actual measured
difference of that ROI between the two objectives. This shows how well a
fiducial-derived transform predicts the ROI shift between sessions on the
same slide mounting.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_slidepos1_self_transform.py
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
)
from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
GEN2 = REPO_ROOT / "test_input_files" / "generated_2"
OUTPUT_CSV = (
    REPO_ROOT
    / "test_input_files"
    / "generated_qc_runs"
    / "slidepos1_self_transform.csv"
)

N_FID = 5
FILES = {
    "40x": "slidepos1_obj40_ground_truth.txt",
    "63x": "slidepos1_obj63_ground_truth.txt",
}


def _split(points):
    return points[:N_FID], points[N_FID:]


def _by_name(points):
    return {p.name: (p.x, p.y) for p in points}


def _kind(name: str) -> str:
    return "circle_center" if "circle_center" in name else "square_LL"


def _summarize(label: str, vecs: list[tuple[float, float]]) -> None:
    mdx = statistics.mean(v[0] for v in vecs)
    mdy = statistics.mean(v[1] for v in vecs)
    mdist = statistics.mean(math.hypot(*v) for v in vecs)
    mx = max(math.hypot(*v) for v in vecs)
    print(
        f"  {label:<14} n={len(vecs)}  mean(dx,dy)=({mdx:+.4f}, {mdy:+.4f})  "
        f"mean|move|={mdist:.4f}  max|move|={mx:.4f} um"
    )


def _describe_transform(transform) -> None:
    print(
        f"  Transform: scale=({transform.scale[0]:.9f}, {transform.scale[1]:.9f}) "
        f"rotation={math.degrees(transform.rotation):.6f} deg "
        f"shear={math.degrees(transform.shear):.6f} deg "
        f"flip={transform.flip_detected}"
    )
    print(
        f"  Translation=({transform.matrix[0, 2]:+.6f}, {transform.matrix[1, 2]:+.6f}) "
        f"max|M - I| (linear part)={np.max(np.abs(transform.matrix[:2, :2] - np.eye(2))):.3e}"
    )


def main() -> None:
    data = {}
    for obj, fname in FILES.items():
        pts = parse_palmrobo(GEN2 / fname)
        fids, rois = _split(pts)
        data[obj] = (fids, rois)

    rows = []

    # ---- Part 1: literal test, fiducials onto themselves, per objective ----
    print("=" * 78)
    print("PART 1: slide position 1, fiducials fitted onto THEMSELVES (per objective)")
    print("=" * 78)
    for obj in ("40x", "63x"):
        fids, rois = data[obj]
        transform = fit_affine_transform(fids, fids)
        moved = apply_transform(transform, rois)
        print(f"\n[{obj}]  ({FILES[obj]})")
        _describe_transform(transform)
        groups: dict[str, list[tuple[float, float]]] = {
            "circle_center": [],
            "square_LL": [],
        }
        for orig, new in zip(rois, moved):
            dx, dy = new.x - orig.x, new.y - orig.y
            groups[_kind(orig.name)].append((dx, dy))
            print(
                f"    {orig.name:<22} dx={dx:+.6f} dy={dy:+.6f} |move|={math.hypot(dx, dy):.6f}"
            )
            rows.append(
                {
                    "part": "self",
                    "objective": obj,
                    "name": orig.name,
                    "kind": _kind(orig.name),
                    "dx_um": dx,
                    "dy_um": dy,
                    "distance_um": math.hypot(dx, dy),
                }
            )
        print("  Summary (um):")
        for k, v in groups.items():
            _summarize(k, v)
        _summarize("ALL ROIs", groups["circle_center"] + groups["square_LL"])

    # ---- Part 2: cross-objective, informative variant ----
    print()
    print("=" * 78)
    print(
        "PART 2: slide position 1, fiducials of one objective fitted onto the OTHER\n"
        "        objective's fiducials, applied to the first objective's ROIs"
    )
    print("=" * 78)
    for src_obj, dst_obj in (("40x", "63x"), ("63x", "40x")):
        src_fids, src_rois = data[src_obj]
        dst_fids, dst_rois = data[dst_obj]
        assert [p.name for p in src_fids] == [p.name for p in dst_fids]
        transform = fit_affine_transform(src_fids, dst_fids)
        predicted = apply_transform(transform, src_rois)
        dst_by_name = _by_name(dst_rois)
        print(f"\n[{src_obj} -> {dst_obj}]")
        _describe_transform(transform)

        fid_pred = apply_transform(transform, src_fids)
        fid_res = [(p.x - g.x, p.y - g.y) for p, g in zip(fid_pred, dst_fids)]
        fid_rms = math.sqrt(statistics.mean(dx * dx + dy * dy for dx, dy in fid_res))
        print(f"  Fiducial full-fit RMS = {fid_rms:.3f} um")

        print(
            "  Per ROI: transform movement | raw measured difference | "
            "residual (predicted - actual), um"
        )
        move_groups: dict[str, list[tuple[float, float]]] = {
            "circle_center": [],
            "square_LL": [],
        }
        res_groups: dict[str, list[tuple[float, float]]] = {
            "circle_center": [],
            "square_LL": [],
        }
        for orig, pred in zip(src_rois, predicted):
            mvx, mvy = pred.x - orig.x, pred.y - orig.y
            gx, gy = dst_by_name[orig.name]
            rawx, rawy = gx - orig.x, gy - orig.y
            resx, resy = pred.x - gx, pred.y - gy
            move_groups[_kind(orig.name)].append((mvx, mvy))
            res_groups[_kind(orig.name)].append((resx, resy))
            print(
                f"    {orig.name:<22} move=({mvx:+.3f},{mvy:+.3f})  "
                f"raw=({rawx:+.3f},{rawy:+.3f})  "
                f"resid=({resx:+.3f},{resy:+.3f}) |resid|={math.hypot(resx, resy):.3f}"
            )
            rows.append(
                {
                    "part": f"cross_{src_obj}_to_{dst_obj}",
                    "objective": src_obj,
                    "name": orig.name,
                    "kind": _kind(orig.name),
                    "dx_um": mvx,
                    "dy_um": mvy,
                    "distance_um": math.hypot(mvx, mvy),
                }
            )
        print("  Transform movement summary (um):")
        for k, v in move_groups.items():
            _summarize(k, v)
        _summarize("ALL ROIs", move_groups["circle_center"] + move_groups["square_LL"])
        print("  Residual vs actual other-objective ROI (um):")
        for k, v in res_groups.items():
            _summarize(k, v)
        _summarize("ALL ROIs", res_groups["circle_center"] + res_groups["square_LL"])

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "part",
                "objective",
                "name",
                "kind",
                "dx_um",
                "dy_um",
                "distance_um",
            ],
        )
        w.writeheader()
        w.writerows(rows)
    print(f"\nWrote {len(rows)} rows to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
