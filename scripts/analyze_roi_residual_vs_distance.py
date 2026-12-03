"""Tests whether the ROI registration residual (see
`scripts/analyze_roi_registration_accuracy.py`) correlates with each
ROI target's distance from the fiducial constellation's centroid.

Motivation: the clean ROI registration residual is consistently higher
than the SAME file's fiducial full-fit RMS (e.g. ~2 um vs ~0.5-1 um at
the "good" 10X/40X conditions -- see generated README's "Why are ROI
residuals higher than fiducial residuals?" section). One natural
hypothesis is that the affine transform fits the training (fiducial)
points well but extrapolates poorly to points farther from them -- if
true, ROI residual should INCREASE with distance from the fiducial
centroid.

This is tested DIRECTLY here (not assumed): for every CLEAN ROI
registration-accuracy comparison (excluding the already-diagnosed
square_LL/slidepos3 labeling-mismatch rows), each ROI target's
registration residual is paired with its distance from the ground-truth
fiducial constellation's centroid, and the Pearson correlation is
computed.

RESULT (see generated README for full writeup): correlation is
essentially zero/flat (Pearson r approx -0.17 on the full clean
dataset) -- residual does NOT grow with distance from the fiducial
centroid. This REJECTS the "poor extrapolation with distance" hypothesis.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_roi_residual_vs_distance.py
"""

from __future__ import annotations

import csv
import math
import re
import statistics
from pathlib import Path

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
OUTPUT_CSV = (
    REPO_ROOT
    / "test_input_files"
    / "generated_qc_runs"
    / "roi_residual_vs_distance.csv"
)

# Same pairs as scripts/analyze_roi_registration_accuracy.py (kept in
# sync manually; these scripts answer related but distinct questions).
COMPARISON_PAIRS = [
    (
        "other_instrument_slidepos1_cross_center_40X_roi63x.txt",
        "other_instrument_slidepos2_cross_center_40X.txt",
    ),
    (
        "other_instrument_slidepos1_cross_center_40X_roi63x.txt",
        "other_instrument_slidepos3_cross_center_40X.txt",
    ),
    (
        "other_instrument_slidepos1_circle_center_40X_roi63x.txt",
        "other_instrument_slidepos2_circle_center_40X.txt",
    ),
    (
        "other_instrument_slidepos1_circle_center_40X_roi63x.txt",
        "other_instrument_slidepos3_circle_center_40X.txt",
    ),
    (
        "other_instrument_slidepos1_cross_center_10X_roi63x.txt",
        "other_instrument_slidepos3_cross_center_10X.txt",
    ),
    (
        "other_instrument_slidepos1_circle_center_10X_roi63x.txt",
        "other_instrument_slidepos3_circle_center_10X.txt",
    ),
    (
        "other_instrument_slidepos1_cross_center_63X_roi63x.txt",
        "other_instrument_slidepos3_cross_center_63X.txt",
    ),
    (
        "other_instrument_slidepos1_circle_center_63X_roi63x.txt",
        "other_instrument_slidepos3_circle_center_63X_variantA.txt",
    ),
    (
        "other_instrument_slidepos1_circle_center_63X_roi63x.txt",
        "other_instrument_slidepos3_circle_center_63X_variantB.txt",
    ),
]

_ROI_NAME_RE = re.compile(r"^(?:R|ROI_)(\d+)_(square_LL|circle_center)$")
_TEST_FILENAME_RE = re.compile(
    r"^other_instrument_(?P<slidepos>slidepos\d)_"
    r"(?P<pattern>cross_center|circle_center)_"
    r"(?P<objective>10X|40X|63X)"
    r"(?:_(?P<mislabel_variant>variantA|variantB))?"
    r"\.txt$"
)


def _normalize_roi_name(name: str) -> str:
    m = _ROI_NAME_RE.match(name)
    if not m:
        raise ValueError(f"Target name does not match expected ROI pattern: {name!r}")
    number, submark = m.groups()
    return f"ROI_{number}_{submark}"


def _auto_yes(message: str) -> bool:
    return True


def main() -> None:
    rows: list[dict] = []

    for ground_truth_name, test_name in COMPARISON_PAIRS:
        m = _TEST_FILENAME_RE.match(test_name)
        assert m, f"Unexpected test filename format: {test_name}"
        labels = m.groupdict()

        ground_truth_points = parse_palmrobo(GENERATED_DIR / ground_truth_name)
        test_points = parse_palmrobo(GENERATED_DIR / test_name)

        n = determine_fiducial_count(
            [p for p in ground_truth_points if not _ROI_NAME_RE.match(p.name)]
            or ground_truth_points[:5]
        )
        ground_truth_fiducials, ground_truth_targets = split_fiducials_and_targets(
            ground_truth_points, n
        )
        test_fiducials, test_targets = split_fiducials_and_targets(test_points, n)

        resolved = resolve_fiducial_correspondence(
            test_fiducials,
            ground_truth_fiducials,
            margin_fraction=0.5,
            prompt_fn=_auto_yes,
        )
        transform = fit_affine_transform(
            resolved.resolved_candidates, ground_truth_fiducials
        )
        transformed_test_targets = apply_transform(transform, test_targets)

        cx = statistics.mean(p.x for p in ground_truth_fiducials)
        cy = statistics.mean(p.y for p in ground_truth_fiducials)

        ground_truth_by_name = {
            _normalize_roi_name(p.name): (p.x, p.y) for p in ground_truth_targets
        }
        transformed_by_name = {
            _normalize_roi_name(p.name): (p.x, p.y) for p in transformed_test_targets
        }

        shared_names = sorted(set(ground_truth_by_name) & set(transformed_by_name))
        for name in shared_names:
            # Exclude the already-diagnosed square_LL/slidepos3
            # labeling-mismatch rows -- a separate, known data-quality
            # issue, not informative for this question (see
            # generated README's "ROI registration accuracy" section).
            if "square_LL" in name and labels["slidepos"] == "slidepos3":
                continue
            gx, gy = ground_truth_by_name[name]
            tx, ty = transformed_by_name[name]
            residual = math.hypot(tx - gx, ty - gy)
            dist_from_centroid = math.hypot(gx - cx, gy - cy)
            rows.append(
                {
                    "ground_truth_file": ground_truth_name,
                    "test_file": test_name,
                    "slide_position": labels["slidepos"],
                    "pattern": labels["pattern"],
                    "objective": labels["objective"],
                    "mislabel_variant": labels["mislabel_variant"] or "",
                    "roi_target": name,
                    "roi_registration_residual_um": residual,
                    "distance_from_fiducial_centroid_um": dist_from_centroid,
                }
            )

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "ground_truth_file",
                "test_file",
                "slide_position",
                "pattern",
                "objective",
                "mislabel_variant",
                "roi_target",
                "roi_registration_residual_um",
                "distance_from_fiducial_centroid_um",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    residuals = [r["roi_registration_residual_um"] for r in rows]
    dists = [r["distance_from_fiducial_centroid_um"] for r in rows]
    mean_r, mean_d = statistics.mean(residuals), statistics.mean(dists)
    std_r = statistics.pstdev(residuals)
    std_d = statistics.pstdev(dists)
    cov = sum((r - mean_r) * (d - mean_d) for r, d in zip(residuals, dists)) / len(
        residuals
    )
    corr = cov / (std_r * std_d) if std_r > 0 and std_d > 0 else float("nan")

    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}")
    print(
        f"\nn={len(rows)}  Pearson correlation(residual, dist_from_centroid) = {corr:.3f}"
    )
    print(
        "(approximately 0 means residual does NOT grow with distance from "
        "the fiducial centroid -- rejects the 'poor extrapolation with "
        "distance' hypothesis for the ROI-vs-fiducial residual gap)"
    )


if __name__ == "__main__":
    main()
