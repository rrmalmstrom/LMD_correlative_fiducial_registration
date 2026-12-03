"""Tests whether the CLEAN ROI registration residual (see
`scripts/analyze_roi_registration_accuracy.py`) has a consistent
DIRECTION (like the 10x-vs-63x ROI measuring-objective offset found in
`scripts/analyze_roi_measuring_objective.py`, which showed a consistent
Southwest-pointing (dx, dy) vector across every target), rather than
random/scattered directions.

Motivation, per direct user question: fiducials in this dataset are
ALWAYS measured at 40x (per the generated README's "Correction 1"), but
the ROI targets used in the registration-accuracy ground-truth/test
comparisons are measured at 63x on BOTH sides (ground truth uses the
roi63x variant; slidepos2/slidepos3's own ROI data is always 63x -- see
`scripts/analyze_roi_registration_accuracy.py`'s own docstring). So the
measuring objective is actually held CONSTANT (63x) on both sides of
every comparison in this specific script -- there is no 10x/63x switch
happening here. But a DIFFERENT, uncorrected 40x-fiducial-vs-63x-ROI
"parfocality"-style offset could still exist and show up as a
CONSISTENT DIRECTIONAL bias in the residual vector, even though the
MAGNITUDE-only analysis already done doesn't reveal that.

This script recomputes the SAME clean ROI registration-accuracy
comparisons as analyze_roi_registration_accuracy.py, but keeps the full
(dx, dy) = (transformed_test_position) - (ground_truth_position) vector
(not just its magnitude), and checks for a consistent direction via the
mean vector's magnitude relative to the per-point stdev (the same
"is this a consistent shift" check used for the 10x/63x ROI
measuring-objective finding).

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_roi_registration_residual_direction.py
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
    / "roi_registration_residual_direction.csv"
)

# Same pairs as scripts/analyze_roi_registration_accuracy.py.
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

        ground_truth_by_name = {
            _normalize_roi_name(p.name): (p.x, p.y) for p in ground_truth_targets
        }
        transformed_by_name = {
            _normalize_roi_name(p.name): (p.x, p.y) for p in transformed_test_targets
        }

        shared_names = sorted(set(ground_truth_by_name) & set(transformed_by_name))
        for name in shared_names:
            # Exclude the known square_LL/slidepos3 labeling-mismatch
            # rows -- separate, already-diagnosed issue, not informative
            # for this question.
            if "square_LL" in name and labels["slidepos"] == "slidepos3":
                continue
            gx, gy = ground_truth_by_name[name]
            tx, ty = transformed_by_name[name]
            dx = tx - gx
            dy = ty - gy
            rows.append(
                {
                    "ground_truth_file": ground_truth_name,
                    "test_file": test_name,
                    "slide_position": labels["slidepos"],
                    "pattern": labels["pattern"],
                    "objective": labels["objective"],
                    "mislabel_variant": labels["mislabel_variant"] or "",
                    "roi_target": name,
                    "dx_test_minus_ground_truth_um": dx,
                    "dy_test_minus_ground_truth_um": dy,
                    "distance_um": math.hypot(dx, dy),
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
                "dx_test_minus_ground_truth_um",
                "dy_test_minus_ground_truth_um",
                "distance_um",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}\n")

    dxs = [r["dx_test_minus_ground_truth_um"] for r in rows]
    dys = [r["dy_test_minus_ground_truth_um"] for r in rows]
    mean_dx, mean_dy = statistics.mean(dxs), statistics.mean(dys)
    std_dx, std_dy = statistics.pstdev(dxs), statistics.pstdev(dys)
    mean_magnitude = math.hypot(mean_dx, mean_dy)
    mean_distance = statistics.mean(r["distance_um"] for r in rows)

    print(f"ALL clean comparisons (n={len(rows)}):")
    print(
        f"  Mean (dx, dy) = ({mean_dx:.3f}, {mean_dy:.3f}) um  |mean vector| = {mean_magnitude:.3f} um"
    )
    print(f"  Stdev (dx, dy) = ({std_dx:.3f}, {std_dy:.3f}) um")
    print(f"  Mean |residual| (per-point distance) = {mean_distance:.3f} um")
    print(
        "  (if |mean vector| is a LARGE fraction of mean |residual|, the "
        "residual has a consistent direction, like the 10x/63x finding; "
        "if |mean vector| is small relative to mean |residual| and to the "
        "stdevs, the residual direction is essentially RANDOM/scattered, "
        "not a consistent directional bias)"
    )

    print(
        "\nBroken down by slide position (slidepos2 has no mirroring; slidepos3 does):"
    )
    by_slidepos: dict[str, list[dict]] = {}
    for r in rows:
        by_slidepos.setdefault(r["slide_position"], []).append(r)
    for slidepos, group in sorted(by_slidepos.items()):
        g_dxs = [r["dx_test_minus_ground_truth_um"] for r in group]
        g_dys = [r["dy_test_minus_ground_truth_um"] for r in group]
        g_mean_dx, g_mean_dy = statistics.mean(g_dxs), statistics.mean(g_dys)
        g_mean_mag = math.hypot(g_mean_dx, g_mean_dy)
        g_mean_dist = statistics.mean(r["distance_um"] for r in group)
        print(
            f"  {slidepos}: n={len(group):>3}  mean (dx,dy)=({g_mean_dx:.3f}, "
            f"{g_mean_dy:.3f}) um  |mean vector|={g_mean_mag:.3f} um  "
            f"mean |residual|={g_mean_dist:.3f} um"
        )


if __name__ == "__main__":
    main()
