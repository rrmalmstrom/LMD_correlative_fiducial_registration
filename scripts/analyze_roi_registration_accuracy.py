"""The real, operationally-relevant ROI registration accuracy check,
directly specified by the user after walking through the exact mechanism
together: "we use the fiducials to generate coordinates for the ROI...
we need to know when we translate an ROI coordinate into the LMD
coordinate how close we will be to that actual target ROI."

**Confirmed design (verbatim from the user's own explanation):** slide
position 1 is treated as the ground truth throughout this whole generated
dataset (it's literally what `lmd_fiducials_slidepos1_*.txt` stands in
for -- the freshly re-measured LMD session). A slidepos1 "other-
instrument" file (e.g. `other_instrument_slidepos1_cross_center_40X_roi63x.txt`)
contains BOTH real fiducial measurements AND real ROI measurements of
slide position 1 -- so it serves double duty as both (a) the fiducial
reference a slidepos2/3 file's fiducials get registered against, and (b)
the "actual, truly measured" ROI position to compare a transformed
slidepos2/3 ROI against.

For each (slidepos2 or slidepos3) "test" file, matched to a slidepos1
"ground truth" file of the SAME pattern and SAME fiducial-etching-
objective (to avoid the already-documented etching-objective confound):
  1. Fit the affine transform from the test file's OWN fiducials onto
     the ground-truth file's fiducials.
  2. Apply that transform to the test file's OWN ROI coordinates.
  3. Compare each transformed ROI position against the ground-truth
     file's OWN real ROI measurement (matched by ROI name).
  4. The distance between those two IS the real, operationally relevant
     "how far off would the LMD actually land on this ROI" residual.

Since slide position 1 only has ROI data via its roi10x/roi63x variants
(not every pattern/objective combination has its own dedicated ROI
measurement), and slide position 2/3's own ROI data is always 63x (per
the generated README), the roi63x variant of each matching slidepos1
file is used as ground truth throughout -- this keeps the ROI-measuring
objective CONSTANT (63x) across every comparison in this script, so any
differences observed reflect the FIDUCIAL pattern/objective axis, not a
second, uncontrolled ROI-measuring-objective difference.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_roi_registration_accuracy.py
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
    / "roi_registration_accuracy.csv"
)

# (ground_truth_slidepos1_file, test_file) pairs -- matched by pattern
# AND fiducial-etching-objective, per the user-confirmed design above.
# Ground truth always uses the roi63x variant (ROI-measuring objective
# held constant at 63x throughout, matching slidepos2/3's own ROI data).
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
    print(f"    [auto-confirm] {message!r} -> yes")
    return True


def main() -> None:
    rows: list[dict] = []

    for ground_truth_name, test_name in COMPARISON_PAIRS:
        ground_truth_path = GENERATED_DIR / ground_truth_name
        test_path = GENERATED_DIR / test_name

        m = _TEST_FILENAME_RE.match(test_name)
        assert m, f"Unexpected test filename format: {test_name}"
        labels = m.groupdict()

        ground_truth_points = parse_palmrobo(ground_truth_path)
        test_points = parse_palmrobo(test_path)

        n = determine_fiducial_count(
            [p for p in ground_truth_points if not _ROI_NAME_RE.match(p.name)]
            or ground_truth_points[:5]
        )
        # Ground truth file structure: first N rows are fiducials, rest
        # are ROI rows (same convention as every other-instrument file).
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
            gx, gy = ground_truth_by_name[name]
            tx, ty = transformed_by_name[name]
            dist = math.hypot(tx - gx, ty - gy)
            rows.append(
                {
                    "ground_truth_file": ground_truth_name,
                    "test_file": test_name,
                    "slide_position": labels["slidepos"],
                    "pattern": labels["pattern"],
                    "objective": labels["objective"],
                    "mislabel_variant": labels["mislabel_variant"] or "",
                    "roi_target": name,
                    "roi_registration_residual_um": dist,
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
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}\n")
    print(f"{'test_file':<60} {'roi_target':<22} {'residual (um)':>14}")
    for row in rows:
        print(
            f"{row['test_file']:<60} {row['roi_target']:<22} "
            f"{row['roi_registration_residual_um']:>14.3f}"
        )

    print("\nSummary (mean +/- stdev of ROI registration residual, per test file):")
    by_test_file: dict[str, list[float]] = {}
    for row in rows:
        by_test_file.setdefault(row["test_file"], []).append(
            row["roi_registration_residual_um"]
        )
    for test_file, vals in by_test_file.items():
        mean = statistics.mean(vals)
        stdev = statistics.pstdev(vals)
        print(
            f"  {test_file:<60} n={len(vals):>2}  mean={mean:7.2f} um  stdev={stdev:6.2f} um"
        )

    print("\nSummary (mean ROI registration residual, per pattern x objective):")
    by_pattern_objective: dict[tuple[str, str], list[float]] = {}
    for row in rows:
        by_pattern_objective.setdefault((row["pattern"], row["objective"]), []).append(
            row["roi_registration_residual_um"]
        )
    for (pattern, objective), vals in sorted(by_pattern_objective.items()):
        mean = statistics.mean(vals)
        print(f"  {pattern:<14} {objective:<6} n={len(vals):>3}  mean={mean:7.2f} um")


if __name__ == "__main__":
    main()
