"""Tests whether the FIDUCIAL full-fit residual vectors (not just their
magnitudes) show the same consistent directional bias found in the ROI
registration residuals (see
`scripts/analyze_roi_registration_residual_direction.py`), per direct
user question: since ALL fiducials in this dataset are measured at 40x
(no objective switch at all for fiducials -- confirmed in the generated
README's "Correction 1"), if the SAME consistent direction shows up in
the fiducial-only residuals (which involve no 63x measurement at all),
that would point to a general registration/mounting effect rather than
something specific to the ROI's 63x measurement. If fiducial residuals
are directionally RANDOM while ROI residuals are directionally
CONSISTENT, that is real evidence FOR an ROI/63x-specific effect
(supporting the user's hypothesis), not against it.

Method: for each non-trivial preview-QC comparison (slidepos2/slidepos3
vs. matching slidepos1 reference), the full affine transform's
PER-FIDUCIAL residual VECTOR (predicted - actual, not just its
magnitude) is recomputed directly from the raw points (the existing
preview_summary CSV only stores residual MAGNITUDES, not the signed
vector, so this is computed fresh here rather than reusing that CSV).

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_fiducial_residual_direction.py
"""

from __future__ import annotations

import csv
import re
import statistics
from pathlib import Path

import numpy as np

from lmd_fiducial_matching.core import (
    _points_to_xy,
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
    / "fiducial_residual_direction.csv"
)

# Non-trivial (test file, reference file) pairs -- matched-pattern-
# objective, same convention as scripts/run_preview_qc_batch.py.
COMPARISON_PAIRS = [
    (
        "other_instrument_slidepos2_cross_center_40X.txt",
        "lmd_fiducials_slidepos1_cross_center_40X.txt",
    ),
    (
        "other_instrument_slidepos2_circle_center_40X.txt",
        "lmd_fiducials_slidepos1_circle_center_40X.txt",
    ),
    (
        "other_instrument_slidepos3_cross_center_10X.txt",
        "lmd_fiducials_slidepos1_cross_center_10X.txt",
    ),
    (
        "other_instrument_slidepos3_cross_center_40X.txt",
        "lmd_fiducials_slidepos1_cross_center_40X.txt",
    ),
    (
        "other_instrument_slidepos3_cross_center_63X.txt",
        "lmd_fiducials_slidepos1_cross_center_63X.txt",
    ),
    (
        "other_instrument_slidepos3_circle_center_10X.txt",
        "lmd_fiducials_slidepos1_circle_center_10X.txt",
    ),
    (
        "other_instrument_slidepos3_circle_center_40X.txt",
        "lmd_fiducials_slidepos1_circle_center_40X.txt",
    ),
    (
        "other_instrument_slidepos3_circle_center_63X_variantA.txt",
        "lmd_fiducials_slidepos1_circle_center_63X.txt",
    ),
    (
        "other_instrument_slidepos3_circle_center_63X_variantB.txt",
        "lmd_fiducials_slidepos1_circle_center_63X.txt",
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


def _auto_yes(message: str) -> bool:
    return True


def main() -> None:
    rows: list[dict] = []

    for test_name, reference_name in COMPARISON_PAIRS:
        m = _TEST_FILENAME_RE.match(test_name)
        assert m, f"Unexpected test filename format: {test_name}"
        labels = m.groupdict()

        reference_points = parse_palmrobo(GENERATED_DIR / reference_name)
        test_points = parse_palmrobo(GENERATED_DIR / test_name)

        n = determine_fiducial_count(reference_points)
        test_fiducials, _ = split_fiducials_and_targets(test_points, n)
        # Reference file has ONLY fiducials (lmd_fiducials_*.txt), so no
        # split needed -- but guard with determine_fiducial_count anyway
        # for consistency.
        reference_fiducials = reference_points[:n]

        resolved = resolve_fiducial_correspondence(
            test_fiducials,
            reference_fiducials,
            margin_fraction=0.5,
            prompt_fn=_auto_yes,
        )
        transform = fit_affine_transform(
            resolved.resolved_candidates, reference_fiducials
        )

        src_xy = _points_to_xy(resolved.resolved_candidates)
        dst_xy = _points_to_xy(reference_fiducials)
        homo = np.column_stack([src_xy, np.ones(len(src_xy))])
        predicted = (transform.matrix @ homo.T).T[:, :2]

        for i, fiducial_point in enumerate(reference_fiducials):
            dx = float(predicted[i, 0] - dst_xy[i, 0])
            dy = float(predicted[i, 1] - dst_xy[i, 1])
            rows.append(
                {
                    "test_file": test_name,
                    "reference_file": reference_name,
                    "slide_position": labels["slidepos"],
                    "pattern": labels["pattern"],
                    "objective": labels["objective"],
                    "mislabel_variant": labels["mislabel_variant"] or "",
                    "fiducial_name": fiducial_point.name,
                    "dx_predicted_minus_actual_um": dx,
                    "dy_predicted_minus_actual_um": dy,
                    "distance_um": (dx**2 + dy**2) ** 0.5,
                }
            )

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "test_file",
                "reference_file",
                "slide_position",
                "pattern",
                "objective",
                "mislabel_variant",
                "fiducial_name",
                "dx_predicted_minus_actual_um",
                "dy_predicted_minus_actual_um",
                "distance_um",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}\n")

    print(
        f"{'test_file':<60} {'n':>3} {'mean(dx,dy)':>20} {'|mean vec|':>11} {'mean|resid|':>12}"
    )
    by_file: dict[str, list[dict]] = {}
    for r in rows:
        by_file.setdefault(r["test_file"], []).append(r)
    for test_file, group in by_file.items():
        dxs = [r["dx_predicted_minus_actual_um"] for r in group]
        dys = [r["dy_predicted_minus_actual_um"] for r in group]
        mean_dx, mean_dy = statistics.mean(dxs), statistics.mean(dys)
        mag = (mean_dx**2 + mean_dy**2) ** 0.5
        mean_dist = statistics.mean(r["distance_um"] for r in group)
        print(
            f"{test_file:<60} {len(group):>3} "
            f"({mean_dx:7.3f},{mean_dy:7.3f})   {mag:9.3f}   {mean_dist:10.3f}"
        )

    # slidepos2-only (non-mirrored, directly comparable to the ROI
    # registration residual direction finding at slidepos2).
    slidepos2_rows = [r for r in rows if r["slide_position"] == "slidepos2"]
    if slidepos2_rows:
        dxs = [r["dx_predicted_minus_actual_um"] for r in slidepos2_rows]
        dys = [r["dy_predicted_minus_actual_um"] for r in slidepos2_rows]
        mean_dx, mean_dy = statistics.mean(dxs), statistics.mean(dys)
        mag = (mean_dx**2 + mean_dy**2) ** 0.5
        mean_dist = statistics.mean(r["distance_um"] for r in slidepos2_rows)
        print(
            f"\nSLIDEPOS2 FIDUCIALS ONLY (n={len(slidepos2_rows)}): "
            f"mean (dx,dy) = ({mean_dx:.3f}, {mean_dy:.3f}) um  "
            f"|mean vector| = {mag:.3f} um  mean |residual| = {mean_dist:.3f} um"
        )
        print(
            "(compare directly to the ROI registration residual finding "
            "at slidepos2: mean (dx,dy) approx (+1.2, +1.8) um, "
            "|mean vector| approx 2.1-2.2 um, ~100% of mean |residual| -- "
            "if fiducials show a SIMILAR consistent Northeast direction, "
            "this is a general registration/mounting effect, NOT specific "
            "to the ROI's 63x measurement; if fiducials show near-zero/"
            "random direction while ROIs are consistently Northeast, that "
            "IS evidence for an ROI/63x-specific effect)"
        )


if __name__ == "__main__":
    main()
