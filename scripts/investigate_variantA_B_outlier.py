"""Investigate whether M3 is a decisive residual outlier in the slidepos3
circle_center_63X variantA/variantB files, using the project's own
find_residual_outlier (refit-excluding-each-point) and leave_one_out_cv
functions -- NOT a naive "does this one point's own residual look big"
read, which the project's own history (PROGRESS.md) already documented as
unreliable: a single bad point smears elevated residual across every
point via the shared affine fit, so a uniform-looking elevation across
all 5 points does NOT rule out one point being the true cause.

This directly follows up on the user's own correction: "if we have one
bad residual... that's gonna affect the residuals for all the other
points... leave-one-out residual analysis might shed some light on this."

Usage:
    conda run -n lmd-fiducial-matching python scripts/investigate_variantA_B_outlier.py
"""

from __future__ import annotations

from pathlib import Path

from lmd_fiducial_matching.core import (
    determine_fiducial_count,
    leave_one_out_cv,
    resolve_fiducial_correspondence,
    split_fiducials_and_targets,
)
from lmd_fiducial_matching.parsers import parse_palmrobo
from lmd_fiducial_matching.qc import find_residual_outlier

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATED_DIR = REPO_ROOT / "test_input_files" / "generated"
REFERENCE_PATH = GENERATED_DIR / "lmd_fiducials_slidepos1_circle_center_63X.txt"

FILES = {
    "variantA": GENERATED_DIR
    / "other_instrument_slidepos3_circle_center_63X_variantA.txt",
    "variantB": GENERATED_DIR
    / "other_instrument_slidepos3_circle_center_63X_variantB.txt",
}


def _auto_yes(message: str) -> bool:
    print(f"    [auto-confirm] {message!r} -> yes")
    return True


def main() -> None:
    reference = parse_palmrobo(REFERENCE_PATH)
    n = determine_fiducial_count(reference)

    for label, path in FILES.items():
        print(f"=== {label}: {path.name} ===")
        instrument_points = parse_palmrobo(path)
        candidates, targets = split_fiducials_and_targets(instrument_points, n)
        resolved = resolve_fiducial_correspondence(
            candidates, reference, margin_fraction=0.5, prompt_fn=_auto_yes
        )

        outlier = find_residual_outlier(resolved.resolved_candidates, reference)
        print(f"  find_residual_outlier: {outlier!r}")

        loo = leave_one_out_cv(resolved.resolved_candidates, reference)
        print(f"  LOO-CV per-point errors:")
        for name, err in sorted(loo.per_point_errors.items(), key=lambda kv: -kv[1]):
            marker = (
                "  <-- largest"
                if name == max(loo.per_point_errors, key=loo.per_point_errors.get)
                else ""
            )
            print(f"    {name}: {err:.3f} um{marker}")
        print(
            f"  LOO-CV center-point: {loo.center_point_name} ({loo.center_point_error:.3f} um)"
        )
        print()


if __name__ == "__main__":
    main()
