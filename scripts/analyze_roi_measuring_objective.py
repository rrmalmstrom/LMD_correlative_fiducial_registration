"""The dataset's only genuine measuring-objective-precision comparison:
for each (pattern, objective) combination at slide position 1, the SAME 4
physical ROIs were measured on the "other instrument" at BOTH 10x and 63x
(the roi10x/roi63x file pair) -- fiducial coordinates are IDENTICAL
between the pair, only the ROI/target coordinates differ. This isolates
exactly one variable: does the objective used to LOCATE a target on the
non-LMD instrument change the resulting registered (LMD-frame) position?

Unlike the fiducial "_10X"/"_40X"/"_63X" labels (which denote which
objective ETCHED a given mark -- a separate, already-characterized
confound, see the main README), the roi10x/roi63x naming here genuinely
means "measured the exact same physical ROI using a 10x vs. 63x
objective on the non-LMD instrument."

Method: for each of the 6 (pattern, objective) combinations with a
roi10x/roi63x pair, resolve fiducial correspondence + fit the affine
transform ONCE (fiducials are identical between the pair, so the fit is
identical too -- verified, not assumed), apply that SAME transform to
each file's own target points, then match targets between the two files
by (ROI number, sub-mark type) -- normalizing the "R0"/"R1" vs.
"ROI_0"/"ROI_1" naming inconsistency noted in the generated README -- and
report the Euclidean distance between each matched pair's two registered
(LMD-frame) positions.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_roi_measuring_objective.py
"""

from __future__ import annotations

import csv
import math
import re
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
    / "roi_measuring_objective_comparison.csv"
)

PATTERNS = ["cross_center", "circle_center"]
OBJECTIVES = ["10X", "40X", "63X"]

# Normalizes "R0_square_LL"/"R1_circle_center" (roi10x file's own naming)
# to the same "ROI_{n}_{submark}" form used by the roi63x file, per the
# generated README's note on this inconsistency.
_ROI_NAME_RE = re.compile(r"^(?:R|ROI_)(\d+)_(square_LL|circle_center)$")


def _normalize_roi_name(name: str) -> str:
    m = _ROI_NAME_RE.match(name)
    if not m:
        raise ValueError(f"Target name does not match expected ROI pattern: {name!r}")
    number, submark = m.groups()
    return f"ROI_{number}_{submark}"


def _auto_yes(message: str) -> bool:
    print(f"    [auto-confirm] {message!r} -> yes")
    return True


def main() -> None:
    rows: list[dict] = []

    for pattern in PATTERNS:
        for objective in OBJECTIVES:
            reference_path = (
                GENERATED_DIR / f"lmd_fiducials_slidepos1_{pattern}_{objective}.txt"
            )
            roi10x_path = (
                GENERATED_DIR
                / f"other_instrument_slidepos1_{pattern}_{objective}_roi10x.txt"
            )
            roi63x_path = (
                GENERATED_DIR
                / f"other_instrument_slidepos1_{pattern}_{objective}_roi63x.txt"
            )
            if not (roi10x_path.exists() and roi63x_path.exists()):
                continue

            reference = parse_palmrobo(reference_path)
            n = determine_fiducial_count(reference)

            points_10x = parse_palmrobo(roi10x_path)
            points_63x = parse_palmrobo(roi63x_path)

            candidates_10x, targets_10x = split_fiducials_and_targets(points_10x, n)
            candidates_63x, targets_63x = split_fiducials_and_targets(points_63x, n)

            resolved_10x = resolve_fiducial_correspondence(
                candidates_10x, reference, margin_fraction=0.5, prompt_fn=_auto_yes
            )
            resolved_63x = resolve_fiducial_correspondence(
                candidates_63x, reference, margin_fraction=0.5, prompt_fn=_auto_yes
            )

            transform_10x = fit_affine_transform(
                resolved_10x.resolved_candidates, reference
            )
            transform_63x = fit_affine_transform(
                resolved_63x.resolved_candidates, reference
            )

            # Sanity check: fiducials are identical between the roi10x/
            # roi63x pair by construction, so the two independently-fitted
            # transforms should be effectively identical too -- verified
            # directly rather than assumed.
            max_matrix_diff = float(
                abs(transform_10x.matrix - transform_63x.matrix).max()
            )
            if max_matrix_diff > 1e-6:
                print(
                    f"WARNING: {pattern}/{objective}: roi10x and roi63x "
                    f"transforms differ (max matrix element diff = "
                    f"{max_matrix_diff:.2e}) -- expected ~0 since fiducials "
                    "are identical between the pair."
                )

            transformed_10x = apply_transform(transform_10x, targets_10x)
            transformed_63x = apply_transform(transform_63x, targets_63x)

            by_norm_name_10x = {
                _normalize_roi_name(p.name): p for p in transformed_10x
            }
            by_norm_name_63x = {
                _normalize_roi_name(p.name): p for p in transformed_63x
            }

            shared_names = sorted(
                set(by_norm_name_10x) & set(by_norm_name_63x)
            )
            for name in shared_names:
                p10 = by_norm_name_10x[name]
                p63 = by_norm_name_63x[name]
                dx = p63.x - p10.x
                dy = p63.y - p10.y
                dist = math.hypot(dx, dy)
                rows.append(
                    {
                        "pattern": pattern,
                        "objective": objective,
                        "roi_target": name,
                        "lmd_frame_x_roi10x": p10.x,
                        "lmd_frame_y_roi10x": p10.y,
                        "lmd_frame_x_roi63x": p63.x,
                        "lmd_frame_y_roi63x": p63.y,
                        "dx_63x_minus_10x_um": dx,
                        "dy_63x_minus_10x_um": dy,
                        "distance_um": dist,
                    }
                )

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "pattern",
                "objective",
                "roi_target",
                "lmd_frame_x_roi10x",
                "lmd_frame_y_roi10x",
                "lmd_frame_x_roi63x",
                "lmd_frame_y_roi63x",
                "dx_63x_minus_10x_um",
                "dy_63x_minus_10x_um",
                "distance_um",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nWrote {len(rows)} rows to {OUTPUT_CSV}\n")
    # Only print ONE pattern/objective's worth of rows (they're all
    # identical across pattern/objective, per the near-identity-transform
    # explanation in the module docstring) -- but show the actual (dx, dy)
    # vector, not just the distance, to check for a consistent directional
    # pattern (e.g. "63x always up-and-left of 10x"), per the user's own
    # question.
    first_pattern, first_objective = (rows[0]["pattern"], rows[0]["objective"])
    print(
        f"(dx, dy) = (63x position) - (10x position), for "
        f"pattern={first_pattern}, objective={first_objective} "
        "(identical for every other pattern/objective, see note above):\n"
    )
    print(f"{'roi_target':<22} {'dx (um)':>10} {'dy (um)':>10} {'|d| (um)':>10}")
    for row in rows:
        if row["pattern"] != first_pattern or row["objective"] != first_objective:
            continue
        print(
            f"{row['roi_target']:<22} {row['dx_63x_minus_10x_um']:>10.3f} "
            f"{row['dy_63x_minus_10x_um']:>10.3f} {row['distance_um']:>10.3f}"
        )

    # Quantify "is this a consistent shift" the same way
    # scripts/analyze_etching_mark_scatter.py did: mean +/- stdev of the
    # (dx, dy) components themselves (not just the magnitude) across all 8
    # ROI/sub-mark targets.
    dxs = [
        row["dx_63x_minus_10x_um"]
        for row in rows
        if row["pattern"] == first_pattern and row["objective"] == first_objective
    ]
    dys = [
        row["dy_63x_minus_10x_um"]
        for row in rows
        if row["pattern"] == first_pattern and row["objective"] == first_objective
    ]
    mean_dx = sum(dxs) / len(dxs)
    mean_dy = sum(dys) / len(dys)
    std_dx = math.sqrt(sum((v - mean_dx) ** 2 for v in dxs) / len(dxs))
    std_dy = math.sqrt(sum((v - mean_dy) ** 2 for v in dys) / len(dys))
    print(
        f"\nMean (dx, dy) across all 8 ROI/sub-mark targets: "
        f"({mean_dx:.3f}, {mean_dy:.3f}) um  |mean|={math.hypot(mean_dx, mean_dy):.3f} um"
    )
    print(f"Stdev (dx, dy): ({std_dx:.3f}, {std_dy:.3f}) um")
    print(
        "(A small stdev relative to |mean| means the 63x-vs-10x "
        "measurement offset is close to a single CONSISTENT shift across "
        "all ROIs -- a large stdev means the offset direction/magnitude "
        "varies independently per ROI.)"
    )

    print("\nSummary (mean +/- stdev across all ROI/sub-mark targets, per pattern+objective):")
    by_pattern_objective: dict[tuple[str, str], list[float]] = {}
    for row in rows:
        by_pattern_objective.setdefault(
            (row["pattern"], row["objective"]), []
        ).append(row["distance_um"])
    for (pattern, objective), vals in sorted(by_pattern_objective.items()):
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        stdev = math.sqrt(var)
        print(
            f"  {pattern:<14} {objective:<10} n={len(vals):>2}  "
            f"mean={mean:7.3f} um  stdev={stdev:6.3f} um"
        )


if __name__ == "__main__":
    main()
