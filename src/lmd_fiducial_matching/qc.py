"""Automated quality-control checks.

Individual check functions (residuals, LOO-CV, transform sanity,
degeneracy, bounds, zero-target warning) plus run_qc_checks() which
aggregates them into an overall pass/fail QCResult.

See plans/LMD_fiducial_matching_development_plan.md Section 4.4 (Phase 3).

NOTE: `find_residual_outlier` below is a small, self-contained piece
pulled forward from item 3.1 (`check_residuals`) ahead of the rest of
Phase 3, because item 2.9 (`lmd-preview-qc`) explicitly needs outlier
identification logic to exist first (plan Section 4.3: "Per-fiducial
residual outlier check first (reuses 3.1's outlier-identification
logic)"). The full `check_residuals` QC-report machinery (CheckResult
severity, etc.) is still Phase 3 scope and is intentionally NOT built here.

DESIGN HISTORY (important -- read before modifying `find_residual_outlier`):
an EARLIER implementation compared each fiducial's OWN residual under the
FULL fit (via a simple median/MAD statistical rule) to find a standout.
That approach was found, through direct numeric exploration against the
real m0-m4 constellation, to have a serious structural blind spot: it
only ever correctly identified a bad fiducial when the bad point happened
to be the one closest to the constellation's centroid -- for the other 4
(corner) fiducials, injecting a bad measurement distorts the FITTED
TRANSFORM ITSELF (since the bad point still participates in the
least-squares fit), smearing elevated residual across multiple points
rather than isolating it on the bad one. This blind spot was NOT fixed by
substituting LOO-CV per-point errors for the same statistical rule --
the problem is structural, not a matter of which per-point number to feed
the median/MAD rule.

**The fix**: for EACH candidate point, refit the transform EXCLUDING that
point, then measure the RMS residual of the REMAINING points under that
refit transform (`fit_affine_transform` + `compute_residuals`, both
already-built Phase 1 functions -- reused here, not reimplemented).
Excluding the ACTUAL bad point removes the only source of error, driving
the remaining RMS to ~0; excluding any GOOD point still leaves the bad
point's own error in the fit, so that RMS stays high. This is exactly the
plan's own Section 3.1 description ("refit the transform excluding that
fiducial and report the RMS improvement") -- the current implementation
is a direct, literal realization of that text, not a novel invention.
Verified numerically (not just asserted) against all 5 real m0-m4
fiducials, at perturbations down to 10 micrometers, each producing a
large (>>3x) decisive margin between the best and second-best exclusion;
and against two negative-case categories (a clean noise-free fit, and
generally-noisy-with-no-single-culprit fits) correctly returning None.
See PROGRESS.md for the full numeric exploration log.
"""

from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np
from scipy.spatial import ConvexHull, Delaunay

from lmd_fiducial_matching.core import (
    ComparisonResult,
    LooCvResult,
    Point,
    TransformResult,
    compute_residuals,
    fit_affine_transform,
    leave_one_out_cv,
)

_MIN_POINTS_FOR_OUTLIER_CHECK = 3
_DECISIVE_RATIO = 3.0


def find_residual_outlier(
    candidate_points: list[Point],
    reference_points: list[Point],
    decisive_ratio: float = _DECISIVE_RATIO,
) -> str | None:
    """Identify a single fiducial whose exclusion decisively improves the
    affine fit, or None if no single point's exclusion stands out (either
    because the fit is already clean, OR because error is spread broadly
    across multiple points with no single culprit -- plan Section 3.1
    distinguishes "one bad fiducial" from "generally bad fit").

    For each point i, refits the transform EXCLUDING point i
    (fit_affine_transform on the remaining N-1 pairs) and computes the RMS
    residual of those remaining N-1 points under that refit transform
    (compute_residuals). The point whose exclusion yields the LOWEST
    remaining RMS is the prime suspect; it is reported as a decisive
    outlier only if that best RMS is at least `decisive_ratio` times
    smaller than the SECOND-best (next-lowest) remaining RMS -- directly
    analogous in spirit to the correspondence-search decisiveness margin
    (plan Section 1.2.3), applied here to a different combinatorial
    structure.

    `candidate_points` and `reference_points` must be the SAME LENGTH and
    already in CORRESPONDING order (i.e. candidate_points[i] <->
    reference_points[i] for every i) -- typically the output of
    `resolve_fiducial_correspondence`'s `resolved_candidates` field
    alongside its `reference_points` argument.

    Raises ValueError if fewer than 3 points are given, or if the two
    lists have different lengths.
    """
    if len(candidate_points) != len(reference_points):
        raise ValueError(
            "find_residual_outlier requires candidate_points and "
            f"reference_points to have the same length; got "
            f"{len(candidate_points)} and {len(reference_points)}."
        )
    n = len(candidate_points)
    if n < _MIN_POINTS_FOR_OUTLIER_CHECK:
        raise ValueError(
            "find_residual_outlier requires at least "
            f"{_MIN_POINTS_FOR_OUTLIER_CHECK} points to meaningfully "
            f"distinguish a standout from 'the rest'; got {n}."
        )

    rms_without: dict[str, float] = {}
    for i in range(n):
        reduced_candidates = candidate_points[:i] + candidate_points[i + 1 :]
        reduced_reference = reference_points[:i] + reference_points[i + 1 :]
        transform = fit_affine_transform(reduced_candidates, reduced_reference)
        _, rms = compute_residuals(transform, reduced_candidates, reduced_reference)
        rms_without[reference_points[i].name] = rms

    sorted_by_rms = sorted(rms_without.items(), key=lambda kv: kv[1])
    best_name, best_rms = sorted_by_rms[0]
    _, second_best_rms = sorted_by_rms[1]

    is_decisive = second_best_rms > decisive_ratio * max(best_rms, 1e-9)
    return best_name if is_decisive else None


class CheckResult(NamedTuple):
    """Result of a single automated QC check (plan Section 3.1).

    Fields:
      passed: whether THIS check's own pass/fail condition was met for
        this specific run's data.
      severity: "warn" or "fail" -- a STATIC property of which check this
        is (does a failure here constitute a hard block, or just an
        informational warning?), NOT a restatement of `passed`. E.g.
        check_zero_targets (3.1.1) is always severity="warn" even when it
        triggers; check_residuals (3.1) is always severity="fail" even
        when it currently passes. Section 3.6's aggregator sets
        overall_passed=False only when a severity="fail" check has
        passed=False.
      message: a human-readable summary, suitable for direct inclusion in
        the terminal/Markdown QC report (Section 3.8) -- e.g. naming a
        specific outlier fiducial by name when relevant.
      details: a free-form dict of supporting numeric/structured data
        (e.g. the actual rms value, threshold used, outlier name) for a
        report generator to render in more detail than `message` alone.
    """

    passed: bool
    severity: str
    message: str
    details: dict


def check_residuals(
    per_point_residuals: dict,
    rms: float,
    config: dict,
    outlier_name: str | None,
) -> CheckResult:
    """Judge overall fit quality from already-computed residual numbers
    (plan Section 3.1).

    This is a PURE judgment function: it takes numbers in, returns a
    CheckResult out -- it does NOT take raw Point lists and does NOT do
    any refitting itself. Identifying a single-fiducial outlier (if any)
    is heavier work (it requires refitting the transform several times
    against the raw point coordinates) that already lives entirely in
    `find_residual_outlier` -- the caller (e.g. the future run_qc_checks,
    item 3.6) is responsible for calling that function FIRST and passing
    its result in as `outlier_name`. This mirrors the exact same split the
    plan already uses for item 3.2 (`check_loo_cv` takes an
    already-computed `LooCvResult`, it does not call `leave_one_out_cv`
    itself) -- see this module's test file (tests/test_qc.py) for the
    full design-note explaining why this split was chosen, resolved via
    explicit discussion with the user before this function was written.

    `config` must contain `residual_rms_threshold` (plan Section 2.1).

    Three distinct outcomes are distinguished (plan Section 3.1's own
    text: "this distinguishes 'one bad fiducial' from 'generally bad
    fit'"):
      1. RMS within threshold AND no outlier identified -> passed=True.
      2. A single fiducial was decisively identified as an outlier (by
         `find_residual_outlier`, regardless of whether the overall RMS
         itself still looks acceptable) -> passed=False, message names
         the specific fiducial as the likely cause.
      3. RMS exceeds threshold but NO single decisive outlier was found
         -> passed=False, "generally bad fit" wording with no fiducial to
         blame by name.

    `severity` is always "fail" for this check -- an excessive residual
    (overall or localized to one fiducial) is a serious, blocking problem
    per Section 3.6's hard-fail-by-default enforcement model, regardless
    of the CURRENT `passed` value (mirrors check_zero_targets, 3.1.1,
    always reporting severity="warn" regardless of outcome).
    """
    threshold = config["residual_rms_threshold"]

    if outlier_name is not None:
        return CheckResult(
            passed=False,
            severity="fail",
            message=(
                f"Residual outlier detected at fiducial '{outlier_name}' -- "
                "excluding it decisively improves the fit. Likely a single "
                "bad measurement at this fiducial."
            ),
            details={
                "rms": rms,
                "threshold": threshold,
                "outlier_name": outlier_name,
                "per_point_residuals": dict(per_point_residuals),
            },
        )

    if rms > threshold:
        return CheckResult(
            passed=False,
            severity="fail",
            message=(
                f"Overall residual RMS ({rms:.4g}) exceeds the configured "
                f"threshold ({threshold:.4g}), with no single fiducial "
                "identified as a decisive outlier -- this looks like a "
                "generally bad fit rather than one bad measurement."
            ),
            details={
                "rms": rms,
                "threshold": threshold,
                "outlier_name": None,
                "per_point_residuals": dict(per_point_residuals),
            },
        )

    return CheckResult(
        passed=True,
        severity="fail",
        message=(
            f"Overall residual RMS ({rms:.4g}) is within the configured "
            f"threshold ({threshold:.4g}); no residual outlier detected."
        ),
        details={
            "rms": rms,
            "threshold": threshold,
            "outlier_name": None,
            "per_point_residuals": dict(per_point_residuals),
        },
    )


def check_target_radius_fit(
    rms: float,
    target_radius: float,
    tolerance_fraction: float,
) -> CheckResult:
    """Judge the FULL-FIT residual at the fiducials themselves against the
    operator-supplied target radius (plan Section 3.1.2 -- ADDED after
    explicit user discussion, see PROGRESS.md for the full story).

    **Why this check exists alongside `check_loo_cv` (3.2), not instead of
    it**: `check_loo_cv` is explicitly a deliberately CONSERVATIVE
    (pessimistic) estimate -- each leave-one-out fit uses only N-1
    fiducials, which inflates its estimated error relative to what the
    real, full N-fiducial fit actually achieves. The user directly asked
    "when I fit all 5 fiducials and go to hit a REAL target, how close am
    I actually going to land?" -- a genuinely different, more direct
    question than what LOO-CV answers. Verified numerically against the
    real m0-m4 constellation (illustrative synthetic noise) that these are
    NOT redundant: LOO-CV's center-point error averaged ~1.7x the full-fit
    RMS in one trial. BOTH numbers are kept and surfaced independently --
    neither replaces the other.

    This is a PURE judgment function, mirroring `check_loo_cv`'s exact
    signature style: takes the already-computed full-fit `rms` (from
    `compute_residuals`, already used by `check_residuals`, 3.1) rather
    than raw points -- no new fitting/matching logic here. Compares `rms`
    against `tolerance_fraction * target_radius` with a STRICT `>`
    comparison (exactly-at-threshold passes), identical in structure to
    `check_loo_cv`.

    This is a genuinely SEPARATE gate from `check_residuals` (3.1), even
    though both inspect the same `rms` value: `check_residuals` compares
    `rms` against a fixed `config["residual_rms_threshold"]`;
    `check_target_radius_fit` compares the SAME `rms` against the
    operator-supplied `target_radius` -- a completely different
    comparison basis that can disagree with `check_residuals`' verdict
    for the same input.

    `severity` is always "fail" -- an excessive full-fit residual
    relative to the target radius is a serious, blocking accuracy problem
    (plan Section 3.6), regardless of the current `passed` value.
    """
    threshold = tolerance_fraction * target_radius
    passed = rms <= threshold

    if passed:
        message = (
            f"Full-fit residual RMS at the fiducials ({rms:.4g}) is within "
            f"the tolerance threshold ({threshold:.4g} = "
            f"{tolerance_fraction:.4g} x target radius {target_radius:.4g})."
        )
    else:
        message = (
            f"Full-fit residual RMS at the fiducials ({rms:.4g}) EXCEEDS "
            f"the tolerance threshold ({threshold:.4g} = "
            f"{tolerance_fraction:.4g} x target radius {target_radius:.4g})."
        )

    return CheckResult(
        passed=passed,
        severity="fail",
        message=message,
        details={
            "rms": rms,
            "target_radius": target_radius,
            "tolerance_fraction": tolerance_fraction,
            "threshold": threshold,
        },
    )


def check_zero_targets(targets: list[Point]) -> CheckResult:
    """Warn (never hard-fail) if the instrument file contained zero
    target/ROI rows (plan Section 3.1.1).

    A calibration-only run (fiducials only, no targets -- e.g. an
    operator forgetting to click any ROIs, or a deliberate calibration-
    only session) is a legitimate, intentional use case -- so this check
    is ALWAYS severity="warn", regardless of whether it triggers, and
    never blocks output on its own (plan Section 3.6's aggregator only
    sets overall_passed=False for a FAILING severity="fail" check).
    """
    if len(targets) == 0:
        return CheckResult(
            passed=False,
            severity="warn",
            message=(
                "No target/ROI points were found in the instrument file "
                "-- only fiducials. If this was a deliberate calibration-"
                "only run, this is expected and fine; otherwise, confirm "
                "this was intentional (e.g. check that ROIs were actually "
                "selected on the instrument before exporting)."
            ),
            details={"target_count": 0},
        )

    return CheckResult(
        passed=True,
        severity="warn",
        message=f"{len(targets)} target/ROI point(s) found.",
        details={"target_count": len(targets)},
    )


def check_loo_cv(
    loo_result: LooCvResult,
    target_radius: float,
    tolerance_fraction: float,
) -> CheckResult:
    """Judge the headline 'quantified accuracy estimate' from an
    already-computed leave-one-out cross-validation result (plan Section
    3.2).

    This is a PURE judgment function: it takes an already-computed
    `LooCvResult` (from the already-built `leave_one_out_cv`, Phase 1,
    item 1.8) and compares its center-point error against
    `tolerance_fraction * target_radius` -- it does NOT take raw Point
    lists and does NOT call `leave_one_out_cv` itself (that heavy
    refitting work is the caller's responsibility, e.g. the future
    run_qc_checks, item 3.6). This is the exact precedent the plan's own
    item 3.2 text already describes, and is the same split later adopted
    for check_residuals (3.1) by analogy to this one.

    `target_radius` is the operator-supplied `--target-radius` (plan
    Section 2.7) -- the characteristic physical radius of the dissection
    targets -- NOT a fixed config threshold. `tolerance_fraction` is a
    small configurable multiplier (plan Section 2.1, e.g. default 1.0 =
    "warn if estimated error exceeds the full target radius").

    The comparison is strict (`>`, not `>=`) -- exactly at the threshold
    passes.

    Per plan Section 3.2: this result is a deliberately CONSERVATIVE
    (pessimistic) estimate, not a precise prediction of real-world
    accuracy, because each leave-one-out fit uses one fewer fiducial than
    the production fit, which inflates the estimated error relative to
    what the actual full-fit transform achieves in practice. This caveat
    is always included in the message (pass or fail) -- it describes the
    nature of the estimate, not the outcome. `severity` is always "fail"
    -- an excessive accuracy estimate is a serious, blocking problem per
    Section 3.6, mirroring `check_residuals` (3.1), regardless of the
    current `passed` value.
    """
    threshold = tolerance_fraction * target_radius
    center_error = loo_result.center_point_error
    passed = center_error <= threshold

    caveat = (
        "Note: this LOO-CV estimate is a deliberately CONSERVATIVE "
        "(pessimistic) estimate, not a precise prediction of real-world "
        "accuracy -- each leave-one-out fit uses one fewer fiducial than "
        "the production fit, which inflates the estimated error relative "
        "to what the actual full-fit transform achieves in practice."
    )

    if passed:
        message = (
            f"LOO-CV estimated interior (center-point, "
            f"'{loo_result.center_point_name}') error "
            f"({center_error:.4g}) is within the tolerance threshold "
            f"({threshold:.4g} = {tolerance_fraction:.4g} x target radius "
            f"{target_radius:.4g}). {caveat}"
        )
    else:
        message = (
            f"LOO-CV estimated interior (center-point, "
            f"'{loo_result.center_point_name}') error "
            f"({center_error:.4g}) EXCEEDS the tolerance threshold "
            f"({threshold:.4g} = {tolerance_fraction:.4g} x target radius "
            f"{target_radius:.4g}). {caveat}"
        )

    return CheckResult(
        passed=passed,
        severity="fail",
        message=message,
        details={
            "center_point_name": loo_result.center_point_name,
            "center_point_error": center_error,
            "target_radius": target_radius,
            "tolerance_fraction": tolerance_fraction,
            "threshold": threshold,
            "per_point_errors": dict(loo_result.per_point_errors),
        },
    )


def _wrap_shear_degrees(shear_deg: float) -> float:
    """Wrap a shear angle (degrees) into (-90, 90]: `shear - 180 * round(shear / 180)`.

    Pure function. skimage's decomposition reports any reflection as shear
    near +/-180 deg and an unflipped exactly-180-deg rotation as shear
    -360 deg; neither is a real slant. Modulo 180 deg maps all of those to
    ~0 while leaving a genuine slant unchanged (e.g. 60 deg stays 60 deg; a
    real 60 deg slant on a mirrored fit, reported as 120 or -240 deg, wraps
    back to 60 deg).
    """
    return shear_deg - 180.0 * round(shear_deg / 180.0)


def _circular_distance_degrees(a_deg: float, b_deg: float) -> float:
    """Smallest angle (degrees, always >= 0) between two orientations on the
    circle, so -180 and +180 (and 270 and -90) are 0 apart. Pure function."""
    return abs((a_deg - b_deg + 180.0) % 360.0 - 180.0)


def check_transform_sanity(transform: TransformResult, config: dict) -> CheckResult:
    """Judge whether the fitted transform's scale and shear look physically
    plausible (plan Section 3.3).

    **Design notes (split from the plan's original single-function
    design, twice):** the plan originally described one function covering
    scale/rotation/shear sanity AND a flip-vs-expected_flip check. Because a
    single CheckResult carries only one severity, and making severity
    depend on which sub-condition fired would break the "severity is a
    static per-check property" pattern used by every other check, it was
    split into independent functions. This one is always severity="fail".
    `check_flip_expectation` (always "fail": an unexpected flip is always a
    problem) and `check_rotation_expectation` (always "warn") are separate.

    **Rotation is NOT judged here any more** (REVISED, see
    plans/rotation_shear_flip_check_plan.md): the affine fit absorbs any
    rotation, so an unusual rotation never hurts accuracy. It is an
    advisory heads-up about an unexpected setup, handled by
    `check_rotation_expectation` against a per-imager set of expected
    angles. This function therefore reads only `scale_range` and
    `max_shear` from `config`.

    **Shear is a single per-imager limit, `max_shear` (REVISED, user
    direction):** it replaced the old signed `[min, max]` `shear_range`
    pair. The 45-degree placeholder was thousands of times looser than the
    real data (0.005-0.012 degrees) and could never catch a realistic
    problem, and a signed pair is ambiguous on mirrored imagers (the sign of
    a real slant inverts on a flipped fit). `max_shear` limits the SIZE of
    the slant, direction ignored, so the sign question disappears.

    `config` must contain `scale_range` ([min, max]) and `max_shear` (a
    non-negative number). `max_shear` is in DEGREES (plan Section 2.1,
    config/qc_thresholds.example.yaml) -- but `transform.shear` is in
    RADIANS (per TransformResult's own docstring), so this function
    converts radians->degrees before comparing. Exactly at the limit
    passes; beyond it fails.

    An out-of-range scale is flagged as "likely units mismatch or parsing
    bug" (plan Section 1.3's units-detection strategy -- e.g. an
    instrument accidentally reporting nanometers where micrometers are
    expected produces a ~1000x scale). Shear beyond `max_shear` is flagged
    as "non-orthogonal axes."

    `severity` is always "fail" -- an implausible scale/shear is a
    serious, blocking problem (plan Section 3.6), regardless of the
    current `passed` value.
    """
    scale_min, scale_max = config["scale_range"]
    max_shear_deg = config["max_shear"]

    sx, sy = transform.scale
    rotation_deg = math.degrees(transform.rotation)
    shear_deg_reported = math.degrees(transform.shear)
    # skimage reports ANY reflection with shear ~ +/-180 deg (the reflection
    # itself, not a real slant), and an unflipped rotation of exactly 180 deg
    # as shear -360 deg (a wrap-around artifact). Judging the raw number would
    # block good fits for a reason that is not real. Wrapping into
    # (-90, 90] removes those artifacts for ALL fits while leaving a genuine
    # slant intact (verified against skimage 0.26.0 -- see
    # plans/rotation_shear_flip_check_plan.md).
    shear_deg = _wrap_shear_degrees(shear_deg_reported)

    problems = []

    if not (scale_min <= sx <= scale_max) or not (scale_min <= sy <= scale_max):
        problems.append(
            f"scale ({sx:.4g}, {sy:.4g}) is outside the configured range "
            f"[{scale_min:.4g}, {scale_max:.4g}] -- likely a units "
            "mismatch or parsing bug."
        )

    if abs(shear_deg) > max_shear_deg:
        problems.append(
            f"shear ({abs(shear_deg):.4g} deg, direction ignored) exceeds the "
            f"configured maximum of {max_shear_deg:.4g} deg -- likely "
            "non-orthogonal axes."
        )

    details = {
        "scale": (sx, sy),
        "rotation_deg": rotation_deg,
        "shear_deg": shear_deg,
        "shear_deg_reported": shear_deg_reported,
        "scale_range": [scale_min, scale_max],
        "max_shear_deg": max_shear_deg,
    }

    if problems:
        return CheckResult(
            passed=False,
            severity="fail",
            message="Transform sanity check failed: " + " ".join(problems),
            details=details,
        )

    return CheckResult(
        passed=True,
        severity="fail",
        message=(
            f"Transform parameters look plausible: scale=({sx:.4g}, "
            f"{sy:.4g}), shear={shear_deg:.4g} deg."
        ),
        details=details,
    )


def check_rotation_expectation(transform: TransformResult, config: dict) -> CheckResult:
    """Warn if the fitted rotation is not one this imager is expected to show
    (plans/rotation_shear_flip_check_plan.md).

    Rotation never hurts the affine fit (the fit absorbs any rotation), so an
    unexpected rotation is NOT a hard failure -- it is a heads-up that this
    does not look like the usual setup for this imager, worth stopping to
    investigate (a mounting mistake, the wrong slide or file, or a wrong
    fiducial match that the other checks should also be catching).

    "Expected" is a per-imager SET of angles, `config["expected_rotations"]`
    (degrees; default [0, 180]; an imager that mounts slides sideways adds 90
    and 270). The fitted rotation passes iff it is within
    `config["rotation_tolerance"]` degrees of at least one of them, measured
    as CIRCULAR distance (-180 and +180 are the same orientation).

    `transform.rotation` is in RADIANS; the config is in DEGREES, so this
    function converts before comparing.

    For a mirrored fit the rotation skimage reports depends on how it splits
    the reflection between rotation and shear (probed against skimage
    0.26.0: a y-flip plus a small rotation reads ~0 deg, an x-flip plus the
    same rotation reads ~180 deg). With the default set [0, 180] both land on
    an expected angle, so the result does not depend on that convention.
    An imager with a non-default expected set AND an expected flip must keep
    in mind that the rotation is judged under skimage's convention.

    `severity` is always "warn" (static, regardless of `passed`): this check
    can never block a run on its own.
    """
    expected_rotations = list(config["expected_rotations"])
    tolerance_deg = config["rotation_tolerance"]

    rotation_deg = math.degrees(transform.rotation)
    nearest_expected = min(
        expected_rotations, key=lambda e: _circular_distance_degrees(rotation_deg, e)
    )
    deviation_deg = _circular_distance_degrees(rotation_deg, nearest_expected)
    passed = deviation_deg <= tolerance_deg

    details = {
        "rotation_deg": rotation_deg,
        "expected_rotations": expected_rotations,
        "nearest_expected": nearest_expected,
        "deviation_deg": deviation_deg,
        "tolerance_deg": tolerance_deg,
    }

    if passed:
        message = (
            f"Rotation ({rotation_deg:.4g} deg) is within {tolerance_deg:.4g} "
            f"deg of the expected angle {nearest_expected:.4g} deg "
            f"(expected angles for this instrument: {expected_rotations})."
        )
    else:
        message = (
            f"Rotation ({rotation_deg:.4g} deg) is {deviation_deg:.4g} deg "
            f"from the nearest expected angle ({nearest_expected:.4g} deg), "
            f"beyond the {tolerance_deg:.4g} deg tolerance (expected angles "
            f"for this instrument: {expected_rotations}). The fit absorbs "
            "this rotation, so accuracy is not affected, but this is not "
            "the usual setup for this instrument -- confirm the slide "
            "orientation and that the right files were used."
        )

    return CheckResult(passed=passed, severity="warn", message=message, details=details)


def check_flip_expectation(transform: TransformResult, config: dict) -> CheckResult:
    """Judge whether the fitted transform's detected reflection
    (`flip_detected`) matches the operator-configured expectation for
    this instrument (plan Sections 1.2.1, 2.1, 3.3).

    Split out from `check_transform_sanity` (see that function's
    docstring for the full design-correction discussion) so each check
    keeps one fixed severity.

    **Severity is always "fail" (REVISED per user direction, see
    plans/rotation_shear_flip_check_plan.md).** An unexpected flip is
    ALWAYS a problem; an expected flip never is. The mismatch is
    checked in BOTH directions: a flip seen when none was expected, and no
    flip seen when one was expected, both block the run. The expectation is
    set per imager in the YAML (`expected_flip`): an instrument that
    legitimately images from the opposite side of the slide sets
    `expected_flip: true`, so its routine mirrored constellation passes
    cleanly. Whatever rotation accompanies the flip is judged separately,
    against that imager's expected rotations (check_rotation_expectation).

    `config` must contain `expected_flip` (bool).
    """
    expected = config["expected_flip"]
    actual = transform.flip_detected
    passed = actual == expected

    if passed:
        message = (
            f"Flip detection ({actual}) matches the configured expectation "
            f"for this instrument (expected_flip={expected})."
        )
    else:
        message = (
            f"Flip detection ({actual}) does NOT match the configured "
            f"expectation for this instrument (expected_flip={expected}). "
            "If this instrument legitimately images from the opposite "
            "side of the slide, update its config's expected_flip; "
            "otherwise this may indicate a real problem (e.g. wrong "
            "slide orientation)."
        )

    return CheckResult(
        passed=passed,
        severity="fail",
        message=message,
        details={"flip_detected": actual, "expected_flip": expected},
    )


def check_geometry_degeneracy(fiducials: list[Point], config: dict) -> CheckResult:
    """Flag a fragile/near-degenerate fiducial geometry BEFORE fitting,
    via the condition number of the affine-fit design matrix (plan
    Section 3.4).

    Unlike `check_residuals`/`check_loo_cv` (3.1/3.2), this is naturally
    ONE function with no "heavy computation vs. pure judgment" split: the
    condition number is a single direct linear-algebra computation on the
    raw fiducial coordinates (via `numpy.linalg.cond`), not something
    requiring repeated refitting the way outlier-finding or LOO-CV do.

    **Bug found and fixed before shipping (see PROGRESS.md for the full
    story)**: the design matrix is built from fiducial coordinates
    CENTERED on their own centroid first, NOT raw stage coordinates.
    Raw LMD stage coordinates are large, arbitrary offsets from the
    stage's own origin (e.g. ~130,000 micrometers) that have nothing to
    do with the actual SHAPE of the constellation -- including them
    uncentered artificially inflates the condition number by orders of
    magnitude (verified: the real m0-m4 constellation's raw-coordinate
    condition number is ~6.07 million, which would have falsely FAILED
    this check against the shipped default threshold of 1.0e6, even
    though the real constellation has no actual collinearity/shape
    problem at all -- centering drops this to ~3,670, confirmed well
    within a sane threshold). Centering removes this position-dependent
    artifact and leaves only the quantity this check actually cares
    about: how fragile the POINTS' RELATIVE ARRANGEMENT is, independent
    of where the slide happens to sit on the stage.

    The design matrix otherwise mirrors what `fit_affine_transform` (1.6)
    actually solves: for each (centered) fiducial (x, y), two rows
    `[x, y, 1, 0, 0, 0]` and `[0, 0, 0, x, y, 1]` (one per output
    coordinate equation of the 6-parameter affine system). A collinear or
    tightly-clustered fiducial set makes this matrix ill-conditioned
    (condition number blows up), signaling the affine fit would be
    fragile/unreliable even if it nominally succeeds.

    **Verified against the real m0-m4 constellation (see PROGRESS.md) that
    this check is NOT expected to ever meaningfully fire for the current
    production design**: the full 5-point layout's condition number is
    ~3,670, and excluding ANY single fiducial (the Section 2.6 missing-
    fiducial rescue scenario, down to 4 points) stays in the ~3,770-4,050
    range regardless of which point is dropped -- nowhere near a
    problematic value. This check is kept as a cheap, always-on safety
    net against a future constellation redesign or a corrupted/wrong
    input, not because the current design is expected to ever trip it.

    `config` must contain `max_condition_number`. `severity` is always
    "fail" -- a fragile/near-degenerate geometry undermines the entire
    registration (plan Section 3.6), regardless of the current `passed`
    value.
    """
    max_condition_number = config["max_condition_number"]

    xy = np.array([[p.x, p.y] for p in fiducials], dtype=float)
    centroid = xy.mean(axis=0)
    centered = xy - centroid

    rows = []
    for x, y in centered:
        rows.append([x, y, 1.0, 0.0, 0.0, 0.0])
        rows.append([0.0, 0.0, 0.0, x, y, 1.0])
    design_matrix = np.array(rows, dtype=float)

    condition_number = float(np.linalg.cond(design_matrix))
    passed = condition_number <= max_condition_number

    details = {
        "condition_number": condition_number,
        "max_condition_number": max_condition_number,
    }

    if passed:
        return CheckResult(
            passed=True,
            severity="fail",
            message=(
                f"Fiducial geometry is well-conditioned (condition number "
                f"{condition_number:.4g} <= {max_condition_number:.4g})."
            ),
            details=details,
        )

    return CheckResult(
        passed=False,
        severity="fail",
        message=(
            f"Fiducial geometry is fragile/near-degenerate: condition "
            f"number ({condition_number:.4g}) exceeds the configured "
            f"maximum ({max_condition_number:.4g}). This usually means "
            "the fiducials are collinear or too tightly clustered for a "
            "reliable affine fit."
        ),
        details=details,
    )


def _expand_hull_vertices(
    hull_points: np.ndarray, expansion_factor: float
) -> np.ndarray:
    """Push each convex-hull vertex outward from the hull's own centroid by
    `expansion_factor` (plan Section 3.5) -- e.g. 1.25 = each vertex moves
    to 1.25x its original offset from the centroid, so the expanded shape
    is a uniformly-scaled-up version of the original hull, not a fixed
    absolute margin added everywhere.
    """
    centroid = hull_points.mean(axis=0)
    return centroid + expansion_factor * (hull_points - centroid)


def check_bounds(
    transformed_targets: list[Point],
    lmd_fiducials: list[Point],
    expansion_factor: float,
) -> CheckResult:
    """Flag any transformed target falling outside the fitted LMD
    fiducial positions' own convex hull, expanded by `expansion_factor`
    (plan Section 3.5, REDESIGNED twice -- relative to the fitted
    fiducials themselves, not a fixed absolute LMD-stage box; THEN
    revised again during item 3.9's integration-test discussion to a
    warn-and-ask interactive flow instead of an automatic hard fail --
    see the plan's own design-correction notes and PROGRESS.md for the
    full history of both revisions).

    **Design note on signature**: takes `expansion_factor` as a plain
    value, not a full `config` dict -- this mirrors `check_loo_cv`'s
    (3.2) `target_radius`/`tolerance_fraction` pattern (direct values,
    not a config dict), since `expansion_factor` is the only setting this
    check needs; the caller (e.g. `run_qc_checks`, 3.6) is responsible
    for extracting it from the resolved config.

    Computes the convex hull of `lmd_fiducials`' positions (the fiducials
    do not form a perfect rectangle, so a bounding box is not assumed),
    expands every hull vertex outward from the hull's own centroid by
    `expansion_factor`, and flags any `transformed_targets` point falling
    outside that expanded region, by name. This makes the check self-
    calibrating per run/per slide (automatically scales with whatever
    constellation size is actually in use) rather than relying on a
    separately-maintained absolute coordinate box.

    Uses `scipy.spatial.ConvexHull` to compute the hull vertices and
    `scipy.spatial.Delaunay` to perform the point-in-polygon test against
    the expanded hull (a standard, robust technique: a point is inside a
    convex region iff `Delaunay(hull_points).find_simplex(point) >= 0`).

    **SECOND design correction (item 3.9, raised directly by the user):**
    `severity` is now ALWAYS "warn" -- a single out-of-bounds target must
    no longer unconditionally fail the ENTIRE run on its own (the
    original "fail" severity was found, via direct user pushback, to be
    "way too strict": one stray target shouldn't force abandoning an
    otherwise-good fit covering potentially many other good targets). The
    actual proceed/exclude decision is now made interactively by
    `resolve_out_of_bounds_targets` (core.py), called BEFORE this
    function in the real CLI orchestration -- by the time `run_qc_checks`
    calls this function, any real problem has already been resolved
    (hard-failed or filtered), so this check's result here is a
    transparency/FYI entry, same pattern as the correspondence-warnings
    and measured-vs-intended entries (Section 3.6).

    `details` now additionally carries, for every out-of-bounds target,
    its Euclidean distance outside the expanded hull boundary (LMD
    units, via the nearest point on the expanded hull) under
    `out_of_bounds_distances` (a `dict[name, float]`), and the overall
    percentage of all targets affected under `out_of_bounds_percentage`
    -- so the warning is actionable (how far off, how many), not just a
    bare name list.
    """
    fiducial_xy = np.array([[p.x, p.y] for p in lmd_fiducials], dtype=float)
    hull = ConvexHull(fiducial_xy)
    hull_points = fiducial_xy[hull.vertices]
    expanded_hull_points = _expand_hull_vertices(hull_points, expansion_factor)
    hull_test = Delaunay(expanded_hull_points)
    expanded_hull = ConvexHull(expanded_hull_points)

    out_of_bounds_names = []
    out_of_bounds_distances: dict[str, float] = {}
    for target in transformed_targets:
        point = np.array([target.x, target.y])
        if hull_test.find_simplex(point) < 0:
            out_of_bounds_names.append(target.name)
            out_of_bounds_distances[target.name] = _distance_to_hull(
                point, expanded_hull_points, expanded_hull
            )

    out_of_bounds_percentage = (
        100.0 * len(out_of_bounds_names) / len(transformed_targets)
        if transformed_targets
        else 0.0
    )

    details = {
        "expansion_factor": expansion_factor,
        "out_of_bounds_names": out_of_bounds_names,
        "out_of_bounds_distances": out_of_bounds_distances,
        "out_of_bounds_percentage": out_of_bounds_percentage,
        "hull_vertex_count": len(hull_points),
    }

    if not out_of_bounds_names:
        return CheckResult(
            passed=True,
            severity="warn",
            message=(
                f"All {len(transformed_targets)} target(s) fall within the "
                f"fiducial constellation's convex hull, expanded by "
                f"{expansion_factor:.4g}x."
            ),
            details=details,
        )

    distance_summary = ", ".join(
        f"{name} ({out_of_bounds_distances[name]:.4g} units outside)"
        for name in out_of_bounds_names
    )
    return CheckResult(
        passed=False,
        severity="warn",
        message=(
            f"{len(out_of_bounds_names)} target(s) "
            f"({out_of_bounds_percentage:.4g}% of all targets) fall OUTSIDE "
            f"the fiducial constellation's convex hull (expanded by "
            f"{expansion_factor:.4g}x): {distance_summary}. "
            "This may indicate a bad fit, a mislabeled/misplaced target, "
            "or a correspondence problem not caught by other checks."
        ),
        details=details,
    )


def _distance_to_hull(
    point: np.ndarray, hull_points: np.ndarray, hull: ConvexHull
) -> float:
    """Euclidean distance from `point` (already confirmed OUTSIDE the
    convex region defined by `hull_points`/`hull`) to the nearest edge of
    that convex hull -- used by `check_bounds` to report how far outside
    the expanded boundary each out-of-bounds target actually is.

    For each hull edge (a pair of consecutive hull vertices), computes the
    shortest distance from `point` to the line SEGMENT between them (not
    the infinite line), and returns the minimum across all edges -- the
    standard point-to-polygon distance calculation.
    """
    n = len(hull_points)
    min_distance = float("inf")
    for simplex in hull.simplices:
        a, b = hull_points[simplex[0]], hull_points[simplex[1]]
        segment = b - a
        segment_length_sq = np.dot(segment, segment)
        if segment_length_sq == 0:
            distance = float(np.linalg.norm(point - a))
        else:
            t = np.clip(np.dot(point - a, segment) / segment_length_sq, 0.0, 1.0)
            closest = a + t * segment
            distance = float(np.linalg.norm(point - closest))
        min_distance = min(min_distance, distance)
    return min_distance


class QCResult(NamedTuple):
    """Aggregated result of run_qc_checks (plan Section 3.6).

    `overall_passed` is False iff ANY check in `checks` has
    `severity == "fail"` AND `passed == False`. A failing `severity="warn"`
    check (e.g. check_zero_targets, check_bounds) never blocks output on
    its own. (check_flip_expectation is severity="fail": an unexpected flip
    blocks output.)

    `accuracy_estimate` is a labeled dict with BOTH
    `{"full_fit_rms": float, "loo_cv_center_error": float}` -- NOT a
    single collapsed number. Per explicit user direction (plan Section
    3.1.2's design discussion): the full-fit RMS answers "how well does
    the REAL, production fit land on the fiducials themselves" (the more
    direct, realistic accuracy question an operator actually cares
    about), while the LOO-CV center-point error is a deliberately
    CONSERVATIVE/pessimistic estimate (built from one fewer fiducial).
    These are genuinely different quantities (verified numerically to
    differ by ~1.7x on the real m0-m4 constellation under one illustrative
    noise trial) -- neither replaces the other, so both are always
    reported.
    """

    overall_passed: bool
    checks: list[CheckResult]
    accuracy_estimate: dict


def run_qc_checks(
    resolved_candidates: list[Point],
    lmd_fiducials: list[Point],
    transform: TransformResult,
    transformed_targets: list[Point],
    target_radius: float,
    resolved_config: dict,
    correspondence_warnings: list[str],
    measured_vs_intended_result: ComparisonResult,
) -> QCResult:
    """Aggregate all Section 3.1-3.5 checks into one QCResult (plan
    Section 3.6).

    This is a PURE WIRING function -- it introduces NO new matching/
    fitting logic. It calls already-built Phase 1 functions
    (`compute_residuals`, `leave_one_out_cv`) and the already-built
    `find_residual_outlier` (2.9) to produce the raw numbers each of the
    7 already-built check functions needs, then calls each of those check
    functions exactly as they are already built and tested:
      - `check_residuals` (3.1) + `check_target_radius_fit` (3.1.2) from
        `compute_residuals`'s output and `find_residual_outlier`'s
        outlier name.
      - `check_zero_targets` (3.1.1) from `transformed_targets`.
      - `check_loo_cv` (3.2) from `leave_one_out_cv`'s output.
      - `check_transform_sanity` (scale + shear) + `check_flip_expectation`
        (3.3; both severity="fail") and `check_rotation_expectation`
        (severity="warn") from `transform` + `resolved_config`.
      - `check_geometry_degeneracy` (3.4) from `lmd_fiducials` +
        `resolved_config`.
      - `check_bounds` (3.5) from `transformed_targets` + `lmd_fiducials`
        + `resolved_config`.

    `correspondence_warnings` (Phase 1, 1.5) and `measured_vs_intended_result`
    (Section 2.6) are each wrapped into their own `CheckResult` for
    transparency in the final report. **Important caveat, resolved via
    explicit discussion (see PROGRESS.md)**: as currently wired, BOTH of
    their producing functions (`resolve_fiducial_correspondence`,
    `compare_measured_vs_intended`) already `raise` immediately on any
    real failure -- execution never reaches this function after a real
    failure in either step. So these two report entries will always
    appear as passing today; this is NOT a new silent-failure path, it is
    a transparency/FYI entry for an outcome already guaranteed by the
    time this function runs.

    `resolved_config` must contain every key the 3.1-3.5 checks need:
    `residual_rms_threshold`, `tolerance_fraction`, `scale_range`,
    `expected_rotations`, `rotation_tolerance`, `max_shear`,
    `expected_flip`, `max_condition_number`, `bounds_expansion_factor`
    (plan Section 2.1).

    `overall_passed` is False iff any `severity="fail"` check has
    `passed=False` -- the CLI orchestration (2.7) must unconditionally
    refuse to write output when this is False, with no override of any
    kind (plan Section 3.6, the project's "fail hard, fail fast"
    principle).
    """
    per_point_residuals_list, rms = compute_residuals(
        transform, resolved_candidates, lmd_fiducials
    )
    per_point_residuals = {
        lmd_fiducials[i].name: per_point_residuals_list[i]
        for i in range(len(lmd_fiducials))
    }
    outlier_name = find_residual_outlier(resolved_candidates, lmd_fiducials)
    loo_result = leave_one_out_cv(resolved_candidates, lmd_fiducials)

    checks = [
        check_residuals(
            per_point_residuals, rms, resolved_config, outlier_name=outlier_name
        ),
        check_target_radius_fit(
            rms,
            target_radius,
            resolved_config["tolerance_fraction"],
        ),
        check_zero_targets(transformed_targets),
        check_loo_cv(loo_result, target_radius, resolved_config["tolerance_fraction"]),
        check_transform_sanity(transform, resolved_config),
        check_rotation_expectation(transform, resolved_config),
        check_flip_expectation(transform, resolved_config),
        check_geometry_degeneracy(lmd_fiducials, resolved_config),
        check_bounds(
            transformed_targets,
            lmd_fiducials,
            resolved_config["bounds_expansion_factor"],
        ),
    ]

    # Pass-through transparency entries (see docstring caveat above: these
    # always appear as passing today, since a real failure in either
    # producing function already raises before this function is reached).
    if correspondence_warnings:
        checks.append(
            CheckResult(
                passed=True,
                severity="warn",
                message=(
                    "Fiducial correspondence required interactive "
                    "confirmation (non-positional-order match): "
                    + "; ".join(correspondence_warnings)
                ),
                details={"correspondence_warnings": list(correspondence_warnings)},
            )
        )
    else:
        checks.append(
            CheckResult(
                passed=True,
                severity="warn",
                message="Fiducial correspondence matched naive positional order (no warnings).",
                details={"correspondence_warnings": []},
            )
        )

    checks.append(
        CheckResult(
            passed=True,
            severity="fail",
            message=(
                "Measured-vs-intended fiducial check passed (residual "
                f"{measured_vs_intended_result.residual:.4g})."
                + (
                    f" Missing fiducial index "
                    f"{measured_vs_intended_result.missing_fiducial_excluded} "
                    "was excluded via the rescue flow and operator-confirmed."
                    if measured_vs_intended_result.missing_fiducial_excluded is not None
                    else ""
                )
            ),
            details={
                "residual": measured_vs_intended_result.residual,
                "missing_fiducial_excluded": (
                    measured_vs_intended_result.missing_fiducial_excluded
                ),
            },
        )
    )

    overall_passed = all(not (c.severity == "fail" and not c.passed) for c in checks)

    return QCResult(
        overall_passed=overall_passed,
        checks=checks,
        accuracy_estimate={
            "full_fit_rms": rms,
            "loo_cv_center_error": loo_result.center_point_error,
        },
    )
