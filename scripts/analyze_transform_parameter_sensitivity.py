"""Investigates whether the gap between fiducial full-fit RMS and ROI
registration residual (see `scripts/analyze_roi_registration_accuracy.py`
and the generated README's "ROI registration accuracy" section) can be
reduced by using a transform model with FEWER free parameters.

Background / motivation (per direct back-and-forth with the user during
review): the clean (non-contaminated) ROI registration residual is
consistently somewhat higher than the fiducial full-fit RMS for the
SAME file (e.g. ~2 um vs ~0.5-1 um at the "good" 10X/40X conditions).
Two hypotheses were tested directly, not assumed:

1. "The affine transform extrapolates poorly outside the region it was
   fit to" -- TESTED AND REJECTED: ROI registration residual does not
   correlate with the ROI's distance from the fiducial centroid
   (Pearson r = -0.167 over n=16 clean comparisons, essentially flat).
   See commit history / README for this check.

2. "The 6-parameter affine fit, with only 5 fiducial point-pairs (4
   residual degrees of freedom), overfits noise in those 5 points,
   making its full-fit RMS artificially low -- a SIMPLER model (fewer
   parameters) should generalize better to the ROI (out-of-sample)
   points." -- TESTED HERE DIRECTLY, by comparing 3 transform models of
   increasing flexibility:
     - rigid (3 params: rotation + translation only)
     - similarity (4 params: + uniform scale)
     - full affine (6 params: + independent x/y scale + shear) --
       the CURRENT pipeline's fit_affine_transform()
   on the SAME clean ROI registration-accuracy comparisons used
   elsewhere in this study.

RESULT (see generated README for full writeup): the full affine (most
flexible, current pipeline choice) performs BEST, not worst --
restricting to fewer parameters makes the ROI residual slightly WORSE.
This REJECTS hypothesis 2 as well: the fitted affine's tiny-but-nonzero
scale/shear values are small, genuine structure, not noise being
overfit, and removing them does not improve out-of-sample accuracy. The
remaining, better-supported explanation is simply that full-fit RMS is
measured ON the training points (in-sample, structurally optimistic by
construction) while ROI residual is measured on points never used in
the fit (genuinely out-of-sample) -- a basic property of least-squares
fitting, not a flaw in this specific transform choice or evidence of
overfitting that a different model would fix.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_transform_parameter_sensitivity.py
"""

from __future__ import annotations

import csv
import math
import re
from pathlib import Path

import numpy as np
from skimage.transform import SimilarityTransform

from lmd_fiducial_matching.core import (
    Point,
    apply_transform,
    determine_fiducial_count,
    fit_affine_transform,
    fit_rigid_transform,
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
    / "transform_parameter_sensitivity.csv"
)

# Same comparison pairs as scripts/analyze_roi_registration_accuracy.py
# (kept in sync manually -- both scripts answer related but distinct
# questions, so are kept as separate, independently-runnable scripts
# rather than merged).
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


def _points_to_xy(points: list[Point]) -> np.ndarray:
    return np.array([[p.x, p.y] for p in points], dtype=float)


def _fit_similarity_transform(src_points: list[Point], dst_points: list[Point]):
    """Ad hoc similarity-transform fit (uniform scale + rotation +
    translation, 4 free parameters) -- NOT part of the real registration
    pipeline (which always uses the full affine, per
    fit_affine_transform's docstring); built here only to test the
    parameter-count/overfitting hypothesis above.
    """
    src_xy = _points_to_xy(src_points)
    dst_xy = _points_to_xy(dst_points)
    tform = SimilarityTransform.from_estimate(src_xy, dst_xy)
    if not tform:
        raise RuntimeError(f"SimilarityTransform estimation failed: {tform}")
    return tform


def _apply_skimage_transform(tform, points: list[Point]) -> list[Point]:
    xy = _points_to_xy(points)
    transformed_xy = tform(xy)
    return [
        Point(name=p.name, x=float(tx), y=float(ty), is_fiducial=p.is_fiducial)
        for p, (tx, ty) in zip(points, transformed_xy)
    ]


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
        resolved_fiducials = resolved.resolved_candidates

        ground_truth_by_name = {
            _normalize_roi_name(p.name): (p.x, p.y) for p in ground_truth_targets
        }

        model_fits = {
            "rigid": (fit_rigid_transform, apply_transform, 3),
            "affine": (fit_affine_transform, apply_transform, 6),
        }

        for model_name, (fit_fn, apply_fn, n_params) in model_fits.items():
            transform = fit_fn(resolved_fiducials, ground_truth_fiducials)
            transformed = apply_fn(transform, test_targets)
            transformed_by_name = {
                _normalize_roi_name(p.name): (p.x, p.y) for p in transformed
            }
            for name in sorted(set(ground_truth_by_name) & set(transformed_by_name)):
                gx, gy = ground_truth_by_name[name]
                tx, ty = transformed_by_name[name]
                rows.append(
                    {
                        "model": model_name,
                        "n_params": n_params,
                        "ground_truth_file": ground_truth_name,
                        "test_file": test_name,
                        "slide_position": labels["slidepos"],
                        "pattern": labels["pattern"],
                        "objective": labels["objective"],
                        "mislabel_variant": labels["mislabel_variant"] or "",
                        "roi_target": name,
                        "residual_um": math.hypot(tx - gx, ty - gy),
                    }
                )

        # Similarity transform (ad hoc, 4 params) -- separate code path
        # since it's not one of core.py's existing fit functions.
        sim_transform = _fit_similarity_transform(
            resolved_fiducials, ground_truth_fiducials
        )
        sim_transformed = _apply_skimage_transform(sim_transform, test_targets)
        sim_by_name = {_normalize_roi_name(p.name): (p.x, p.y) for p in sim_transformed}
        for name in sorted(set(ground_truth_by_name) & set(sim_by_name)):
            gx, gy = ground_truth_by_name[name]
            tx, ty = sim_by_name[name]
            rows.append(
                {
                    "model": "similarity",
                    "n_params": 4,
                    "ground_truth_file": ground_truth_name,
                    "test_file": test_name,
                    "slide_position": labels["slidepos"],
                    "pattern": labels["pattern"],
                    "objective": labels["objective"],
                    "mislabel_variant": labels["mislabel_variant"] or "",
                    "roi_target": name,
                    "residual_um": math.hypot(tx - gx, ty - gy),
                }
            )

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "model",
                "n_params",
                "ground_truth_file",
                "test_file",
                "slide_position",
                "pattern",
                "objective",
                "mislabel_variant",
                "roi_target",
                "residual_um",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
