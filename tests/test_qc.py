"""Tests for qc.py.

Phase 3 item 3.1 (`check_residuals`) and its `CheckResult` NamedTuple are
covered here, alongside `find_residual_outlier` (pulled forward from this
same item during Phase 2's item 2.9 -- see below).

**Design note on `check_residuals`'s signature** (resolved via explicit
discussion with the user before writing any code -- see PROGRESS.md's
2026-10-30 Phase 3 kickoff entry for the full discussion): the plan's
literal 3-argument signature (`per_point_residuals, rms, config`) cannot
by itself support the plan's own instruction to "refit the transform
excluding that fiducial" to find a single-fiducial outlier, since a bare
residuals dict doesn't carry the raw point coordinates refitting needs.
Resolved by following the EXACT SAME split the plan already uses for
3.2's `check_loo_cv`/`leave_one_out_cv` pair: the heavy-lifting work
(refitting, finding which point is the outlier) stays entirely inside
`find_residual_outlier` (already built, unchanged); `check_residuals`
itself takes the ALREADY-COMPUTED `outlier_name` (or `None`) as a plain
argument and does only simple "judge these numbers against a threshold"
work -- no raw points, no refitting, no new matching/fitting logic.

**Design note on `severity`**: per Section 3.1.1's zero-target check
(always `severity="warn"`, regardless of whether it currently passes),
`severity` is a static property of WHICH CHECK this is -- i.e. "if this
check ever fails, does that constitute a hard block or just an
informational warning?" -- not a restatement of the current `passed`
value. `check_residuals` is a hard-fail-category check (an excessive
residual is a serious, blocking problem per Section 3.6), so it always
reports `severity="fail"`, whether or not `passed` is currently True.

DESIGN NOTE: `find_residual_outlier`'s approach (refit excluding each
point, compare remaining RMS) was chosen ONLY after a prior simpler
approach (comparing each point's own residual under the full fit via a
median/MAD statistical rule) was found, via direct numeric exploration
against the real m0-m4 constellation, to have a structural blind spot --
it only worked for the fiducial closest to the constellation's centroid,
never for the other 4. See qc.py's module docstring and PROGRESS.md for
the full exploration log. The real m0-m4 constellation (via the existing
palmrobo_fiducials_only.txt fixture) is used here specifically BECAUSE a
synthetic/arbitrary layout could accidentally hide this exact class of
bug, as the simpler superseded approach's test originally did.

See plans/LMD_fiducial_matching_development_plan.md Section 4.4, item 3.1,
and Section 4.3, item 2.9, for the full design context.
"""

from pathlib import Path

import pytest

from lmd_fiducial_matching.core import (
    ComparisonResult,
    LooCvResult,
    Point,
    RigidCorrespondenceResult,
    TransformResult,
    fit_affine_transform,
    leave_one_out_cv,
    resolve_fiducial_correspondence,
)
from lmd_fiducial_matching.parsers import parse_palmrobo
from lmd_fiducial_matching.qc import (
    CheckResult,
    QCResult,
    check_bounds,
    check_flip_expectation,
    check_geometry_degeneracy,
    check_loo_cv,
    check_residuals,
    check_rotation_expectation,
    check_target_radius_fit,
    check_transform_sanity,
    check_zero_targets,
    find_residual_outlier,
    run_qc_checks,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
_INTENDED = parse_palmrobo(FIXTURES_DIR / "palmrobo_fiducials_only.txt")
_NAMES = [p.name for p in _INTENDED]


def _perturbed_candidates(bad_index: int, dx: float, dy: float) -> list[Point]:
    """Build a candidate point set identical to _INTENDED except fiducial
    `bad_index`, which is shifted by (dx, dy) -- simulating one bad
    measurement.
    """
    return [
        Point(
            name=p.name,
            x=p.x + (dx if i == bad_index else 0.0),
            y=p.y + (dy if i == bad_index else 0.0),
            is_fiducial=True,
        )
        for i, p in enumerate(_INTENDED)
    ]


@pytest.mark.parametrize("bad_index", [0, 1, 2, 3, 4])
def test_find_residual_outlier_detects_bad_fiducial_at_every_position(bad_index):
    """Confirms the outlier detector works for EVERY fiducial position,
    not just the centroid-closest one -- this is the exact property the
    superseded median/MAD approach was found to violate. Uses a modest
    perturbation (20 micrometers) to confirm sensitivity at realistic
    magnitudes, not just large/obvious errors.
    """
    candidates = _perturbed_candidates(bad_index, dx=20.0, dy=-20.0)
    resolved = resolve_fiducial_correspondence(
        candidates, _INTENDED, margin_fraction=0.5, prompt_fn=lambda m: True
    )
    result = find_residual_outlier(resolved.resolved_candidates, _INTENDED)
    assert result == _NAMES[bad_index]


def test_find_residual_outlier_returns_none_for_clean_noise_free_fit():
    candidates = _perturbed_candidates(bad_index=0, dx=0.0, dy=0.0)
    resolved = resolve_fiducial_correspondence(
        candidates, _INTENDED, margin_fraction=0.5, prompt_fn=lambda m: True
    )
    result = find_residual_outlier(resolved.resolved_candidates, _INTENDED)
    assert result is None


def test_find_residual_outlier_returns_none_for_generally_noisy_fit():
    """Small, roughly-uniform noise spread across ALL points (no single
    culprit) must NOT be reported as an outlier -- this distinguishes
    "one bad fiducial" from "generally noisy fit" per plan Section 3.1.
    """
    candidates = [
        Point(name=p.name, x=p.x + dx, y=p.y + dy, is_fiducial=True)
        for p, (dx, dy) in zip(_INTENDED, [(3, 2), (-2, 4), (4, -3), (-3, -2), (2, 3)])
    ]
    resolved = resolve_fiducial_correspondence(
        candidates, _INTENDED, margin_fraction=0.5, prompt_fn=lambda m: True
    )
    result = find_residual_outlier(resolved.resolved_candidates, _INTENDED)
    assert result is None


def test_find_residual_outlier_raises_on_too_few_points():
    small_intended = _INTENDED[:2]
    with pytest.raises(ValueError, match="at least"):
        find_residual_outlier(small_intended, small_intended)


def test_find_residual_outlier_raises_on_mismatched_lengths():
    with pytest.raises(ValueError, match="same length"):
        find_residual_outlier(_INTENDED, _INTENDED[:-1])


# ---------------------------------------------------------------------------
# 3.1 -- CheckResult + check_residuals
# ---------------------------------------------------------------------------
# NOTE: check_residuals is a PURE judgment function over already-computed
# numbers (per_point_residuals, rms, outlier_name) -- it does NOT take raw
# Point lists and does NOT do any refitting itself (that work lives entirely
# in find_residual_outlier, called separately by whoever orchestrates this,
# e.g. the future run_qc_checks, item 3.6). See this file's module docstring
# for the full design-note explaining why, resolved via explicit discussion
# with the user before any code was written.

_SAMPLE_CONFIG = {"residual_rms_threshold": 1.0}


def test_check_result_is_a_plain_namedtuple_with_expected_fields():
    """CheckResult (plan Section 3.1) must be a typing.NamedTuple with
    fields: passed, severity, message, details -- no methods, consistent
    with the project's functional-style data-container convention
    (plan Section 2.4).
    """
    result = CheckResult(
        passed=True, severity="fail", message="ok", details={"rms": 0.1}
    )
    assert result.passed is True
    assert result.severity == "fail"
    assert result.message == "ok"
    assert result.details == {"rms": 0.1}


def test_check_residuals_passes_when_rms_within_threshold_and_no_outlier():
    per_point_residuals = {"A": 0.1, "B": 0.2, "C": 0.15}
    rms = 0.16
    result = check_residuals(
        per_point_residuals, rms, _SAMPLE_CONFIG, outlier_name=None
    )
    assert result.passed is True
    assert result.severity == "fail"  # severity = check CATEGORY, not current pass/fail
    assert "within" in result.message.lower()


def test_check_residuals_fails_and_names_outlier_when_one_is_detected():
    """A decisively-identified single-fiducial outlier (per
    find_residual_outlier) is always reported as a failure, by name --
    even though the plan's prose frames this as 'detected and reported'
    rather than explicitly 'fails', a localized bad measurement is a real,
    actionable problem that must block output (Section 3.6's hard-fail-by-
    default enforcement model applies to every Section 3.1-3.5 check).
    """
    per_point_residuals = {"A": 0.1, "B": 5.0, "C": 0.15}
    rms = 2.0
    result = check_residuals(per_point_residuals, rms, _SAMPLE_CONFIG, outlier_name="B")
    assert result.passed is False
    assert "B" in result.message


def test_check_residuals_fails_on_outlier_even_if_overall_rms_is_within_threshold():
    """The outlier finding is a SEPARATE gate from the overall-RMS gate --
    a decisively bad single fiducial must fail this check even if the
    AVERAGE residual still happens to look acceptable.
    """
    per_point_residuals = {"A": 0.01, "B": 0.5, "C": 0.01}
    rms = 0.3  # within _SAMPLE_CONFIG's threshold of 1.0
    result = check_residuals(per_point_residuals, rms, _SAMPLE_CONFIG, outlier_name="B")
    assert result.passed is False


def test_check_residuals_fails_on_generally_bad_fit_with_no_single_outlier():
    """High RMS across the board, with NO single decisive outlier
    identified, is the 'generally bad fit' case (plan Section 3.1) --
    distinct from the single-outlier case, and must be worded
    differently (no fiducial to blame by name).
    """
    per_point_residuals = {"A": 2.0, "B": 2.1, "C": 1.9}
    rms = 2.0
    result = check_residuals(
        per_point_residuals, rms, _SAMPLE_CONFIG, outlier_name=None
    )
    assert result.passed is False
    assert "outlier" in result.message.lower()


def test_check_residuals_severity_is_always_fail_category_regardless_of_pass():
    """severity reflects which CHECK this is (a hard-fail-category check,
    per Section 3.6), not a restatement of the current `passed` value --
    mirrors how 3.1.1's zero-target check is always severity='warn'
    regardless of outcome.
    """
    passing = check_residuals({"A": 0.1}, 0.1, _SAMPLE_CONFIG, outlier_name=None)
    failing = check_residuals({"A": 2.0}, 2.0, _SAMPLE_CONFIG, outlier_name=None)
    assert passing.severity == "fail"
    assert failing.severity == "fail"


# ---------------------------------------------------------------------------
# 3.1.1 -- check_zero_targets
# ---------------------------------------------------------------------------
# Per plan Section 3.1.1: a calibration-only run (no target/ROI rows) is a
# legitimate, intentional use case, so this is ALWAYS severity="warn" --
# never a hard fail -- regardless of whether it triggers. This mirrors (by
# contrast) check_residuals' always-severity="fail" from 3.1 above: severity
# is a property of the CHECK category, not the outcome.

_SAMPLE_FIDUCIAL = Point(name="FID0", x=0.0, y=0.0, is_fiducial=True)
_SAMPLE_TARGET = Point(name="ROI0", x=1.0, y=1.0, is_fiducial=False)


def test_check_zero_targets_warns_when_target_list_is_empty():
    result = check_zero_targets([])
    assert result.passed is False
    assert result.severity == "warn"
    assert (
        "intentional" in result.message.lower() or "confirm" in result.message.lower()
    )


def test_check_zero_targets_passes_when_targets_present():
    result = check_zero_targets([_SAMPLE_TARGET])
    assert result.passed is True
    assert result.severity == "warn"


def test_check_zero_targets_severity_is_always_warn_category():
    """severity is a static property of this check (never blocks output on
    its own, per Section 3.1.1 and Section 3.6) -- confirmed for both the
    triggering and non-triggering cases, mirroring check_residuals'
    equivalent always-"fail" test above.
    """
    triggering = check_zero_targets([])
    non_triggering = check_zero_targets([_SAMPLE_TARGET, _SAMPLE_TARGET])
    assert triggering.severity == "warn"
    assert non_triggering.severity == "warn"


# ---------------------------------------------------------------------------
# 3.2 -- check_loo_cv
# ---------------------------------------------------------------------------
# Per the same design precedent established for check_residuals (3.1):
# check_loo_cv is a PURE judgment function over an ALREADY-COMPUTED
# LooCvResult -- it does NOT take raw Point lists and does NOT call
# leave_one_out_cv itself (that heavy refitting work is the caller's
# responsibility, e.g. the future run_qc_checks, item 3.6). This is in fact
# the EXACT precedent the plan's own item 3.2 already describes ("wire
# leave_one_out_cv results into check_loo_cv"), so there was no new design
# question to resolve here -- check_residuals was adapted TO match this
# existing split, not the other way around.
#
# Per plan Section 3.2's own acceptance criteria, the check's message must
# explicitly include the "deliberately conservative (pessimistic) estimate"
# caveat -- tested directly below, not just implied.


def test_check_loo_cv_passes_when_center_error_within_tolerance():
    loo_result = LooCvResult(
        per_point_errors={"FID0": 1.0, "FID1": 2.0},
        center_point_name="FID0",
        center_point_error=1.0,
    )
    result = check_loo_cv(loo_result, target_radius=15, tolerance_fraction=1.0)
    assert result.passed is True


def test_check_loo_cv_fails_when_center_error_exceeds_tolerance():
    loo_result = LooCvResult(
        per_point_errors={"FID0": 20.0, "FID1": 2.0},
        center_point_name="FID0",
        center_point_error=20.0,
    )
    result = check_loo_cv(loo_result, target_radius=15, tolerance_fraction=1.0)
    assert result.passed is False


def test_check_loo_cv_boundary_exactly_at_threshold_passes():
    """Exactly at the threshold (tolerance_fraction * target_radius) should
    PASS, not fail -- the plan's own wording is 'exceeds', implying a
    strict '>' comparison, not '>='.
    """
    loo_result = LooCvResult(
        per_point_errors={"FID0": 15.0},
        center_point_name="FID0",
        center_point_error=15.0,
    )
    result = check_loo_cv(loo_result, target_radius=15, tolerance_fraction=1.0)
    assert result.passed is True


def test_check_loo_cv_respects_tolerance_fraction_scaling():
    """tolerance_fraction scales the effective threshold --
    a tolerance_fraction of 0.5 against target_radius=20 means the
    effective threshold is 10, so an error of 12 should fail even though
    it's well under target_radius itself.
    """
    loo_result = LooCvResult(
        per_point_errors={"FID0": 12.0},
        center_point_name="FID0",
        center_point_error=12.0,
    )
    result = check_loo_cv(loo_result, target_radius=20, tolerance_fraction=0.5)
    assert result.passed is False


def test_check_loo_cv_message_includes_conservative_bias_caveat():
    """Plan Section 3.2's acceptance criteria explicitly require the
    'deliberately conservative/pessimistic estimate' caveat to be present
    in the check's reported message, in BOTH the pass and fail cases --
    the caveat is about the nature of the estimate itself, not about
    whether it happened to pass this run.
    """
    passing = LooCvResult(
        per_point_errors={"FID0": 1.0},
        center_point_name="FID0",
        center_point_error=1.0,
    )
    failing = LooCvResult(
        per_point_errors={"FID0": 20.0},
        center_point_name="FID0",
        center_point_error=20.0,
    )
    for loo_result in (passing, failing):
        result = check_loo_cv(loo_result, target_radius=15, tolerance_fraction=1.0)
        assert "conservative" in result.message.lower()


def test_check_loo_cv_severity_is_always_fail_category():
    """An excessive LOO-CV accuracy estimate is a serious, blocking
    problem (plan Section 3.6) -- severity is always 'fail', mirroring
    check_residuals (3.1), regardless of the current passed value.
    """
    passing = check_loo_cv(
        LooCvResult(
            per_point_errors={}, center_point_name="FID0", center_point_error=1.0
        ),
        target_radius=15,
        tolerance_fraction=1.0,
    )
    failing = check_loo_cv(
        LooCvResult(
            per_point_errors={}, center_point_name="FID0", center_point_error=20.0
        ),
        target_radius=15,
        tolerance_fraction=1.0,
    )
    assert passing.severity == "fail"
    assert failing.severity == "fail"


def test_check_loo_cv_uses_real_leave_one_out_cv_output_end_to_end():
    """Confirms check_loo_cv correctly consumes the REAL output of
    leave_one_out_cv (Phase 1, 1.8) -- not just a hand-built LooCvResult --
    using the real m0-m4 constellation fixture, exercising the full
    intended wiring (even though this is Phase 3's job to wire into the
    CLI later, item 3.6/run_registration -- this test confirms the two
    functions' real data shapes are actually compatible NOW).
    """
    loo_result = leave_one_out_cv(_INTENDED, _INTENDED)
    result = check_loo_cv(loo_result, target_radius=1000, tolerance_fraction=1.0)
    assert result.passed is True  # noise-free self-comparison -> ~0 error


# ---------------------------------------------------------------------------
# 3.3 -- check_transform_sanity + check_flip_expectation (SPLIT, see
# plan Section 4.4 item 3.3's design-correction note and PROGRESS.md for
# the full discussion resolved before this code was written)
# ---------------------------------------------------------------------------
# The plan's original single-function design conflated two checks with two
# different, FIXED severities: scale/rotation/shear range violations are a
# serious "fail"-category problem (consistent with 3.1/3.2), while a flip-
# vs-expected_flip mismatch is explicitly described as escalating only to a
# "warn". Since a single CheckResult can only carry one severity, and
# making severity depend on WHICH sub-condition triggered would break the
# "severity is a static per-check property" pattern already established,
# this was split into two independent functions, each with a fixed
# severity, exactly like check_residuals (fail) and check_zero_targets
# (warn) above.
#
# UNITS NOTE: TransformResult.rotation/.shear are in RADIANS (per core.py's
# own docstring), but the config's expected_rotations/rotation_tolerance/
# max_shear are documented (plan Section 2.1,
# config/qc_thresholds.example.yaml) in DEGREES -- the checks must convert
# radians->degrees before comparing. Tested explicitly below.
#
# SHEAR is a single per-imager limit, `max_shear` (degrees), on the SIZE of the
# slant (direction ignored). It replaced the old [min, max] `shear_range`
# pair: the 45-degree placeholder was thousands of times looser than the real
# 0.005-0.012 degree data, and a signed pair is ambiguous on mirrored imagers
# (a real slant's sign inverts on a flipped fit). _SANITY_CONFIG uses a
# generous 45.0 so that tests which are NOT about shear are unaffected;
# shear-specific tests below pass their own tighter values.

_SANITY_CONFIG = {
    "scale_range": [0.001, 1000.0],
    "expected_rotations": [0.0, 180.0],
    "rotation_tolerance": 5.0,
    "max_shear": 45.0,
    "expected_flip": False,
}


def _transform(scale=(1.0, 1.0), rotation=0.0, shear=0.0, flip_detected=False):
    """Build a minimal TransformResult for check_transform_sanity /
    check_flip_expectation tests -- `matrix` is irrelevant to these checks
    (they only read scale/rotation/shear/flip_detected), so a dummy
    identity-like matrix is used throughout.
    """
    import numpy as np

    return TransformResult(
        matrix=np.eye(3),
        scale=scale,
        rotation=rotation,
        shear=shear,
        flip_detected=flip_detected,
    )


def test_check_transform_sanity_passes_for_normal_values():
    transform = _transform(scale=(1.2, 1.1), rotation=0.1, shear=0.02)
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.passed is True


def test_check_transform_sanity_fails_on_units_mismatch_scale():
    """A ~1000x scale (e.g. instrument reporting nanometers where
    micrometers expected, per plan Section 1.3's units-detection
    strategy) must be flagged as a likely units mismatch.
    """
    transform = _transform(scale=(1200.0, 1150.0), rotation=0.1, shear=0.02)
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.passed is False
    assert "units" in result.message.lower()


def test_check_transform_sanity_fails_on_excessive_shear():
    import math

    transform = _transform(
        scale=(1.0, 1.0), rotation=0.0, shear=math.radians(60.0)
    )  # 60 deg > 45 deg config limit
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.passed is False
    assert "shear" in result.message.lower() or "orthogonal" in result.message.lower()


# ---------------------------------------------------------------------------
# Shear normalization (modulo 180 degrees) -- see
# plans/rotation_shear_flip_check_plan.md. Values below are taken from a
# real probe of skimage 0.26.0's AffineTransform.from_estimate (not guessed):
#   - ANY reflection is reported with shear ~ +/-180 deg (the reflection
#     itself, not a real slant); a real shear s shows up as 180 -/+ s.
#   - an UNFLIPPED pure rotation of exactly 180.000 deg is reported with
#     shear -360 deg (wrap-around artifact; nothing is slanted).
# The check must compare the shear modulo 180 deg for ALL fits, so these
# artifacts never block a run, while a GENUINE slant still fails.
# ---------------------------------------------------------------------------


def test_check_transform_sanity_flipped_fit_with_180_degree_shear_artifact_passes():
    """The real slidepos3 situation: a good mirrored fit reported with shear
    +179.99 deg. Nothing is slanted, so this must NOT fail the shear range."""
    import math

    transform = _transform(
        rotation=math.radians(-0.07), shear=math.radians(179.99), flip_detected=True
    )
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.passed is True, result.message


def test_check_transform_sanity_flipped_fit_negative_180_degree_shear_artifact_passes():
    import math

    transform = _transform(
        rotation=math.radians(0.05), shear=math.radians(-180.0), flip_detected=True
    )
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.passed is True, result.message


def test_check_transform_sanity_unflipped_exact_180_rotation_artifact_passes():
    """An unflipped fit at exactly 180.000 deg rotation is reported with
    shear -360 deg and flip_detected=False. Nothing is slanted."""
    import math

    transform = _transform(
        rotation=math.radians(180.0), shear=math.radians(-360.0), flip_detected=False
    )
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.passed is True, result.message


def test_check_transform_sanity_flipped_fit_with_genuine_large_shear_still_fails():
    """A real 60 deg slant on a mirrored fit is reported as 180 - 60 = 120 deg
    (y-flip convention). Normalizing modulo 180 must recover 60 deg, which is
    outside the +/-45 deg range, so the check must still FAIL."""
    import math

    transform = _transform(shear=math.radians(120.0), flip_detected=True)
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.passed is False
    assert "shear" in result.message.lower()


def test_check_transform_sanity_flipped_fit_genuine_shear_other_flip_convention_fails():
    """Same genuine 60 deg slant, but reported the other way round (x-flip
    convention: shear -240 deg). Must also recover 60 deg and FAIL."""
    import math

    transform = _transform(
        rotation=math.radians(180.0), shear=math.radians(-240.0), flip_detected=True
    )
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.passed is False


def test_check_transform_sanity_flipped_fit_with_small_genuine_shear_respects_tight_limit():
    """A real 10 deg slant on a mirrored fit (reported 170 deg) must be judged
    as 10 deg: it passes the generous 45 deg limit but fails a tight 5 deg limit
    -- proving real shear on a mirrored imager is still caught."""
    import math

    transform = _transform(shear=math.radians(170.0), flip_detected=True)
    assert check_transform_sanity(transform, _SANITY_CONFIG).passed is True
    tight = {**_SANITY_CONFIG, "max_shear": 5.0}
    assert check_transform_sanity(transform, tight).passed is False


def test_check_transform_sanity_max_shear_is_direction_independent():
    """`max_shear` limits the SIZE of the slant, not its direction: +x and -x
    degrees must get the same verdict. This is what removes the old
    signed-range problem (a real slant's sign inverts on a mirrored fit)."""
    import math

    limit = {**_SANITY_CONFIG, "max_shear": 1.0}
    for flip in (False, True):
        for shear_deg in (0.5, -0.5):  # inside the limit, both directions
            t = _transform(shear=math.radians(shear_deg), flip_detected=flip)
            assert check_transform_sanity(t, limit).passed is True, (flip, shear_deg)
        for shear_deg in (1.5, -1.5):  # outside the limit, both directions
            t = _transform(shear=math.radians(shear_deg), flip_detected=flip)
            assert check_transform_sanity(t, limit).passed is False, (flip, shear_deg)


def test_check_transform_sanity_max_shear_boundary_is_inclusive():
    """Exactly at the limit passes; just beyond it fails (same convention as
    the rotation tolerance)."""
    import math

    limit = {**_SANITY_CONFIG, "max_shear": 0.1}
    at = _transform(shear=math.radians(0.1))
    beyond = _transform(shear=math.radians(0.11))
    assert check_transform_sanity(at, limit).passed is True
    assert check_transform_sanity(beyond, limit).passed is False


def test_check_transform_sanity_real_slidepos_shear_values_pass_the_placeholder_limit():
    """The real fitted shear values from the calibration dataset (largest
    |shear| after wrapping: 0.0942 deg, slidepos3 circle 63X variant A; the
    mirrored ones are reported near +/-180) must pass the shipped 0.1 deg
    placeholder -- a regression guard that the placeholder is not tighter than
    the real data it was chosen against. (The margin on variant A is thin.)"""
    import math

    placeholder = {**_SANITY_CONFIG, "max_shear": 0.1}
    cases = [
        (-0.0120, False),  # slidepos2 circle 40X
        (-0.0053, False),  # slidepos2 cross 40X
        (179.9925, True),  # slidepos3 circle 10X
        (179.9891, True),  # slidepos3 circle 40X
        (179.9058, True),  # slidepos3 circle 63X variant A (largest: 0.0942)
        (179.9359, True),  # slidepos3 circle 63X variant B
        (179.9908, True),  # slidepos3 cross 10X
        (179.9874, True),  # slidepos3 cross 40X
        (179.9828, True),  # slidepos3 cross 63X
    ]
    for reported_deg, flipped in cases:
        t = _transform(shear=math.radians(reported_deg), flip_detected=flipped)
        result = check_transform_sanity(t, placeholder)
        assert result.passed is True, (reported_deg, result.message)


def test_check_transform_sanity_reports_both_raw_and_normalized_shear_in_details():
    import math

    transform = _transform(shear=math.radians(179.99), flip_detected=True)
    result = check_transform_sanity(transform, _SANITY_CONFIG)
    assert result.details["shear_deg_reported"] == pytest.approx(179.99)
    assert result.details["shear_deg"] == pytest.approx(-0.01, abs=1e-6)


def test_check_transform_sanity_ignores_rotation_entirely():
    """Rotation is NOT judged here any more (plans/rotation_shear_flip_check_plan.md):
    the affine fit absorbs any rotation, so an unusual rotation is only an
    advisory heads-up, handled by check_rotation_expectation (severity "warn").
    A transform rotated 45 degrees with sane scale/shear must pass THIS check,
    and this check must not even require rotation-related config keys."""
    import math

    config_without_rotation_keys = {
        "scale_range": [0.001, 1000.0],
        "max_shear": 45.0,
    }
    transform = _transform(rotation=math.radians(45.0))
    result = check_transform_sanity(transform, config_without_rotation_keys)
    assert result.passed is True, result.message


# ---------------------------------------------------------------------------
# check_rotation_expectation -- NEW, severity always "warn".
#
# Per the user's design (plans/rotation_shear_flip_check_plan.md): rotation
# never hurts the affine fit, so an unexpected rotation is only a heads-up
# ("this isn't the usual setup for this imager -- stop and investigate"), never
# a hard block. "Expected" is a per-imager SET of angles (default [0, 180];
# an imager that mounts slides sideways adds 90/270), with a tolerance in
# degrees. A rotation is unexpected iff it is farther than `rotation_tolerance`
# from EVERY expected angle, using CIRCULAR distance (-180 and +180 are the
# same orientation). TransformResult.rotation is in RADIANS; config is DEGREES.
# ---------------------------------------------------------------------------


def test_check_rotation_expectation_passes_for_small_rotation_near_zero():
    import math

    result = check_rotation_expectation(
        _transform(rotation=math.radians(0.05)), _SANITY_CONFIG
    )
    assert result.passed is True, result.message


def test_check_rotation_expectation_passes_at_180_with_default_expected_set():
    """180 degrees is in the default expected set (a slide turned around has a
    clear explanation); it must pass with no warning."""
    import math

    result = check_rotation_expectation(
        _transform(rotation=math.radians(180.0)), _SANITY_CONFIG
    )
    assert result.passed is True, result.message


def test_check_rotation_expectation_treats_minus_179_95_as_near_180_circularly():
    """-179.95 deg and +180 deg are the same orientation (0.05 deg apart on the
    circle), even though they are 359.95 apart as plain numbers."""
    import math

    result = check_rotation_expectation(
        _transform(rotation=math.radians(-179.95)), _SANITY_CONFIG
    )
    assert result.passed is True, result.message


def test_check_rotation_expectation_fails_at_45_degrees_with_default_expected_set():
    import math

    result = check_rotation_expectation(
        _transform(rotation=math.radians(45.0)), _SANITY_CONFIG
    )
    assert result.passed is False
    assert "45" in result.message


def test_check_rotation_expectation_90_passes_when_90_is_in_expected_set():
    """An imager that mounts slides sideways lists 90 and 270 as expected."""
    import math

    sideways_config = {
        **_SANITY_CONFIG,
        "expected_rotations": [0.0, 90.0, 180.0, 270.0],
    }
    result = check_rotation_expectation(
        _transform(rotation=math.radians(90.0)), sideways_config
    )
    assert result.passed is True, result.message
    # ...but the same rotation is unexpected under the default set.
    assert (
        check_rotation_expectation(
            _transform(rotation=math.radians(90.0)), _SANITY_CONFIG
        ).passed
        is False
    )


def test_check_rotation_expectation_270_matches_minus_90_circularly():
    """270 and -90 are the same orientation."""
    import math

    config = {**_SANITY_CONFIG, "expected_rotations": [0.0, 270.0]}
    result = check_rotation_expectation(
        _transform(rotation=math.radians(-90.0)), config
    )
    assert result.passed is True, result.message


def test_check_rotation_expectation_tolerance_boundary():
    """Exactly at the tolerance passes; just beyond it fails."""
    import math

    config = {**_SANITY_CONFIG, "rotation_tolerance": 5.0}
    assert (
        check_rotation_expectation(
            _transform(rotation=math.radians(5.0)), config
        ).passed
        is True
    )
    assert (
        check_rotation_expectation(
            _transform(rotation=math.radians(5.5)), config
        ).passed
        is False
    )
    # Same boundary measured from the OTHER expected angle (180).
    assert (
        check_rotation_expectation(
            _transform(rotation=math.radians(175.0)), config
        ).passed
        is True
    )
    assert (
        check_rotation_expectation(
            _transform(rotation=math.radians(174.5)), config
        ).passed
        is False
    )


def test_check_rotation_expectation_converts_radians_to_degrees():
    """0.1 radians is ~5.73 degrees. Compared as if it were 0.1 degrees it
    would (wrongly) pass a 5-degree tolerance; correctly converted it must
    FAIL, proving real radian->degree conversion."""
    result = check_rotation_expectation(_transform(rotation=0.1), _SANITY_CONFIG)
    assert result.passed is False


def test_check_rotation_expectation_severity_is_always_warn_category():
    import math

    passing = check_rotation_expectation(_transform(), _SANITY_CONFIG)
    failing = check_rotation_expectation(
        _transform(rotation=math.radians(45.0)), _SANITY_CONFIG
    )
    assert passing.severity == "warn"
    assert failing.severity == "warn"


def test_check_rotation_expectation_details_report_nearest_expected_and_deviation():
    import math

    result = check_rotation_expectation(
        _transform(rotation=math.radians(172.0)), _SANITY_CONFIG
    )
    assert result.details["rotation_deg"] == pytest.approx(172.0)
    assert result.details["nearest_expected"] == pytest.approx(180.0)
    assert result.details["deviation_deg"] == pytest.approx(8.0)
    assert result.details["tolerance_deg"] == pytest.approx(5.0)
    assert result.details["expected_rotations"] == [0.0, 180.0]
    assert "180" in result.message  # names the nearest expected angle


def test_check_rotation_expectation_flipped_slidepos3_style_passes_with_default_set():
    """The slidepos3 situation (flip + ~180 deg turn) as skimage reports it
    under EITHER flip convention must land on an expected angle with the
    default set -- so the warning does not depend on skimage's convention for
    splitting a reflection between rotation and shear (probed against 0.26.0:
    y-flip + small rotation reads ~0 deg; x-flip + small rotation reads ~180)."""
    import math

    y_convention = _transform(rotation=math.radians(-0.07), flip_detected=True)
    x_convention = _transform(rotation=math.radians(179.93), flip_detected=True)
    assert check_rotation_expectation(y_convention, _SANITY_CONFIG).passed is True
    assert check_rotation_expectation(x_convention, _SANITY_CONFIG).passed is True


def test_check_transform_sanity_severity_is_always_fail_category():
    passing = check_transform_sanity(_transform(), _SANITY_CONFIG)
    failing = check_transform_sanity(_transform(scale=(5000.0, 5000.0)), _SANITY_CONFIG)
    assert passing.severity == "fail"
    assert failing.severity == "fail"


def test_check_flip_expectation_passes_when_flip_matches_expectation():
    transform = _transform(flip_detected=False)
    result = check_flip_expectation(transform, _SANITY_CONFIG)
    assert result.passed is True

    flip_expected_config = {**_SANITY_CONFIG, "expected_flip": True}
    transform_flipped = _transform(flip_detected=True)
    result2 = check_flip_expectation(transform_flipped, flip_expected_config)
    assert result2.passed is True


def test_check_flip_expectation_fails_when_flip_disagrees_with_expectation():
    transform = _transform(flip_detected=True)
    result = check_flip_expectation(transform, _SANITY_CONFIG)  # expected_flip=False
    assert result.passed is False


def test_check_flip_expectation_severity_is_always_fail_category():
    """REVISED (user direction, see plans/rotation_shear_flip_check_plan.md):
    an unexpected flip is ALWAYS a problem, so a flip mismatch hard-fails the
    run. Severity is a static property of this check, same as every other
    check, regardless of the current pass/fail outcome."""
    passing = check_flip_expectation(_transform(flip_detected=False), _SANITY_CONFIG)
    failing = check_flip_expectation(_transform(flip_detected=True), _SANITY_CONFIG)
    assert passing.severity == "fail"
    assert failing.severity == "fail"


def test_check_flip_expectation_fails_when_flip_seen_but_none_expected():
    result = check_flip_expectation(
        _transform(flip_detected=True), {**_SANITY_CONFIG, "expected_flip": False}
    )
    assert result.passed is False
    assert result.severity == "fail"


def test_check_flip_expectation_fails_when_flip_expected_but_not_seen():
    """The mismatch is a problem in BOTH directions, not only an unexpected
    flip: an imager that should always be mirrored but isn't is just as wrong."""
    result = check_flip_expectation(
        _transform(flip_detected=False), {**_SANITY_CONFIG, "expected_flip": True}
    )
    assert result.passed is False
    assert result.severity == "fail"


# ---------------------------------------------------------------------------
# 3.4 -- check_geometry_degeneracy
# ---------------------------------------------------------------------------
# Per plan Section 3.4: computes the condition number of the fit's design
# matrix BEFORE fitting, flagging fragile/near-collinear or clustered
# configurations. This is a PURE judgment-plus-direct-computation function
# over raw fiducial Point coordinates -- unlike find_residual_outlier/
# leave_one_out_cv, the condition-number computation is a single direct
# linear-algebra operation on the coordinates themselves (no repeated
# refitting), so there is no "heavy computation vs. judgment" split needed
# here -- the whole thing is naturally one function. Always severity="fail"
# (a fragile/near-degenerate fiducial geometry undermines the whole
# registration, consistent with 3.1/3.2's "fail" category).
#
# The design matrix used is the REAL affine-least-squares design matrix:
# for each point (x, y), two rows [x, y, 1, 0, 0, 0] and [0, 0, 0, x, y, 1]
# (one per output coordinate equation) -- this directly reflects what
# fit_affine_transform (1.6) actually solves, not an approximation of it.

_DEGENERACY_CONFIG = {"max_condition_number": 1.0e6}


def test_check_geometry_degeneracy_passes_for_well_spread_real_constellation():
    """The real m0-m4 constellation (chiral, well-spread per Section 1.1's
    design requirement) should have a well-conditioned design matrix.
    """
    result = check_geometry_degeneracy(_INTENDED, _DEGENERACY_CONFIG)
    assert result.passed is True


def test_check_geometry_degeneracy_fails_for_collinear_points():
    """A deliberately collinear fiducial set (all points on a line) must
    be flagged -- the affine fit's design matrix becomes singular/
    near-singular in this case (plan Section 3.4's core motivating case).
    """
    collinear = [
        Point(name=f"P{i}", x=float(i), y=float(i), is_fiducial=True) for i in range(5)
    ]
    result = check_geometry_degeneracy(collinear, _DEGENERACY_CONFIG)
    assert result.passed is False
    assert (
        "collinear" in result.message.lower()
        or "degenerate" in result.message.lower()
        or "condition" in result.message.lower()
    )


def test_check_geometry_degeneracy_fails_for_tightly_clustered_points():
    """Points clustered extremely close together (relative to their own
    spread) are also a fragile configuration, even if not perfectly
    collinear -- the plan's text explicitly covers 'near-collinear or
    clustered configurations.'
    """
    clustered = [
        Point(name="A", x=0.0, y=0.0, is_fiducial=True),
        Point(name="B", x=1e-9, y=0.0, is_fiducial=True),
        Point(name="C", x=0.0, y=1e-9, is_fiducial=True),
        Point(name="D", x=1e-9, y=1e-9, is_fiducial=True),
    ]
    result = check_geometry_degeneracy(clustered, _DEGENERACY_CONFIG)
    assert result.passed is False


def test_check_geometry_degeneracy_severity_is_always_fail_category():
    passing = check_geometry_degeneracy(_INTENDED, _DEGENERACY_CONFIG)
    collinear = [
        Point(name=f"P{i}", x=float(i), y=float(i), is_fiducial=True) for i in range(5)
    ]
    failing = check_geometry_degeneracy(collinear, _DEGENERACY_CONFIG)
    assert passing.severity == "fail"
    assert failing.severity == "fail"


def test_check_geometry_degeneracy_is_invariant_to_absolute_stage_position():
    """Real LMD stage coordinates are large, arbitrary offsets from the
    stage's own origin (e.g. ~130,000 micrometers) that have nothing to do
    with the constellation's actual SHAPE -- a bug found during this
    item's own implementation (see PROGRESS.md) computed the condition
    number on RAW (uncentered) coordinates, which inflated the real m0-m4
    constellation's condition number to ~6.07 million (falsely failing
    against the shipped 1.0e6 default). This test confirms the FIX:
    translating the whole constellation by a large, arbitrary offset must
    not change the computed condition number at all.
    """
    shifted = [
        Point(name=p.name, x=p.x + 1_000_000.0, y=p.y - 500_000.0, is_fiducial=True)
        for p in _INTENDED
    ]
    result_original = check_geometry_degeneracy(_INTENDED, _DEGENERACY_CONFIG)
    result_shifted = check_geometry_degeneracy(shifted, _DEGENERACY_CONFIG)
    assert result_original.details["condition_number"] == pytest.approx(
        result_shifted.details["condition_number"]
    )
    assert result_original.passed is True
    assert result_shifted.passed is True


def test_check_geometry_degeneracy_missing_any_single_fiducial_still_passes():
    """Per the Section 2.6 missing-fiducial rescue flow, the active point
    set used for fitting can shrink to 4 points at runtime. Verified
    numerically (see PROGRESS.md) that excluding ANY single one of the
    real m0-m4 fiducials keeps the condition number in the ~3,770-4,050
    range -- nowhere near the configured threshold -- confirming this
    check would not spuriously block a legitimate single-fiducial rescue
    for the current production constellation design.
    """
    for i in range(len(_INTENDED)):
        reduced = _INTENDED[:i] + _INTENDED[i + 1 :]
        result = check_geometry_degeneracy(reduced, _DEGENERACY_CONFIG)
        assert result.passed is True, f"excluding index {i} unexpectedly failed"


# ---------------------------------------------------------------------------
# 3.5 -- check_bounds (REDESIGNED, relative to fitted fiducials -- see plan
# Section 4.4 item 3.5 and the 2026-10-20 Notes entry in PROGRESS.md)
# ---------------------------------------------------------------------------
# Uses a simple, hand-computable 4-corner square constellation (NOT the real
# m0-m4 layout) specifically so the expanded-hull boundary can be verified
# by hand: square corners (0,0),(10,0),(10,10),(0,10), centroid (5,5).
# expansion_factor=1.25 moves each corner from the centroid by 1.25x its
# original offset -- e.g. corner (0,0) (offset (-5,-5) from centroid) moves
# to (5,5) + 1.25*(-5,-5) = (-1.25,-1.25). This gives an exact, predictable
# expanded boundary to test points just inside/outside of.

_SQUARE_FIDUCIALS = [
    Point(name="F0", x=0.0, y=0.0, is_fiducial=True),
    Point(name="F1", x=10.0, y=0.0, is_fiducial=True),
    Point(name="F2", x=10.0, y=10.0, is_fiducial=True),
    Point(name="F3", x=0.0, y=10.0, is_fiducial=True),
]


def test_check_bounds_passes_for_targets_within_expanded_hull():
    targets = [
        Point(name="T0", x=5.0, y=5.0, is_fiducial=False),  # centroid
        Point(name="T1", x=1.0, y=1.0, is_fiducial=False),  # inside original hull
        Point(name="T2", x=-1.0, y=-1.0, is_fiducial=False),  # inside EXPANDED only
    ]
    result = check_bounds(targets, _SQUARE_FIDUCIALS, expansion_factor=1.25)
    assert result.passed is True


def test_check_bounds_fails_for_target_outside_expanded_hull_named_correctly():
    targets = [
        Point(name="T_good", x=5.0, y=5.0, is_fiducial=False),
        Point(name="T_bad", x=-2.0, y=-2.0, is_fiducial=False),  # outside expanded hull
    ]
    result = check_bounds(targets, _SQUARE_FIDUCIALS, expansion_factor=1.25)
    assert result.passed is False
    assert "T_bad" in result.message
    assert "T_good" not in result.message


def test_check_bounds_uses_actual_fitted_fiducial_positions_not_a_fixed_box():
    """Confirms the check is relative to the ACTUAL fitted fiducials for a
    given run, not a fixed config box: the SAME target coordinates must
    pass for one constellation and fail for a different (smaller) one.
    """
    small_fiducials = [
        Point(name="S0", x=0.0, y=0.0, is_fiducial=True),
        Point(name="S1", x=1.0, y=0.0, is_fiducial=True),
        Point(name="S2", x=1.0, y=1.0, is_fiducial=True),
        Point(name="S3", x=0.0, y=1.0, is_fiducial=True),
    ]
    shared_target = [Point(name="T", x=5.0, y=5.0, is_fiducial=False)]

    result_large = check_bounds(shared_target, _SQUARE_FIDUCIALS, expansion_factor=1.25)
    result_small = check_bounds(shared_target, small_fiducials, expansion_factor=1.25)

    assert result_large.passed is True
    assert result_small.passed is False


def test_check_bounds_severity_is_always_warn_category():
    """REVISED (item 3.9 / Section 3.5's second design correction, see
    PROGRESS.md): check_bounds is now ALWAYS severity="warn" -- a single
    out-of-bounds target must no longer unconditionally fail the whole
    run on its own; the actual proceed/exclude decision is now handled
    interactively by resolve_out_of_bounds_targets (core.py), upstream of
    this check in the real CLI orchestration.
    """
    passing = check_bounds(
        [Point(name="T", x=5.0, y=5.0, is_fiducial=False)],
        _SQUARE_FIDUCIALS,
        expansion_factor=1.25,
    )
    failing = check_bounds(
        [Point(name="T", x=500.0, y=500.0, is_fiducial=False)],
        _SQUARE_FIDUCIALS,
        expansion_factor=1.25,
    )
    assert passing.severity == "warn"
    assert failing.severity == "warn"


def test_check_bounds_details_include_distance_outside_and_percentage():
    """REVISED (item 3.9): for every out-of-bounds target, `details` must
    carry its distance outside the expanded boundary (LMD units) and the
    overall percentage of all targets affected -- not just a bare name
    list, so the warning is actionable (plan Section 3.5's second design
    correction).
    """
    targets = [
        Point(name="T_good", x=5.0, y=5.0, is_fiducial=False),
        Point(name="T_bad", x=-2.0, y=-2.0, is_fiducial=False),
        Point(name="T_also_bad", x=-3.0, y=-3.0, is_fiducial=False),
    ]
    result = check_bounds(targets, _SQUARE_FIDUCIALS, expansion_factor=1.25)

    assert result.passed is False
    distances = result.details["out_of_bounds_distances"]
    assert set(distances.keys()) == {"T_bad", "T_also_bad"}
    assert all(d > 0 for d in distances.values())
    # T_also_bad is further outside than T_bad -- confirms real per-target
    # distances, not a placeholder/shared value.
    assert distances["T_also_bad"] > distances["T_bad"]
    assert result.details["out_of_bounds_percentage"] == pytest.approx(
        2 / 3 * 100, abs=0.01
    )


# ---------------------------------------------------------------------------
# 3.1.2 -- check_target_radius_fit (ADDED -- see plan Section 4.4 item
# 3.1.2 and PROGRESS.md for the full discussion that surfaced this gap)
# ---------------------------------------------------------------------------
# Raised directly by the user during item 3.6's design discussion:
# check_loo_cv (3.2) is explicitly a deliberately CONSERVATIVE/pessimistic
# estimate (built from N-1 fiducials); nothing compared the more direct,
# realistic FULL-FIT residual at the fiducials themselves (already computed
# by compute_residuals/check_residuals, 3.1) against --target-radius.
# Verified numerically against the real m0-m4 constellation that these are
# genuinely different quantities (LOO-CV ~1.7x the full-fit RMS in one
# illustrative noise trial) -- both are kept, neither replaces the other.
# Mirrors check_loo_cv's own pure-judgment-function signature exactly (same
# strict '>' comparison, same tolerance_fraction*target_radius threshold).


def test_check_target_radius_fit_passes_when_rms_within_tolerance():
    result = check_target_radius_fit(rms=10.0, target_radius=15, tolerance_fraction=1.0)
    assert result.passed is True


def test_check_target_radius_fit_fails_when_rms_exceeds_tolerance():
    result = check_target_radius_fit(rms=20.0, target_radius=15, tolerance_fraction=1.0)
    assert result.passed is False


def test_check_target_radius_fit_boundary_exactly_at_threshold_passes():
    result = check_target_radius_fit(rms=15.0, target_radius=15, tolerance_fraction=1.0)
    assert result.passed is True


def test_check_target_radius_fit_respects_tolerance_fraction_scaling():
    result = check_target_radius_fit(rms=12.0, target_radius=20, tolerance_fraction=0.5)
    assert result.passed is False  # effective threshold = 10, rms=12 exceeds it


def test_check_target_radius_fit_severity_is_always_fail_category():
    passing = check_target_radius_fit(rms=1.0, target_radius=15, tolerance_fraction=1.0)
    failing = check_target_radius_fit(
        rms=50.0, target_radius=15, tolerance_fraction=1.0
    )
    assert passing.severity == "fail"
    assert failing.severity == "fail"


def test_check_target_radius_fit_is_a_separate_gate_from_check_residuals():
    """This check compares the full-fit RMS against the OPERATOR-SUPPLIED
    target radius; check_residuals (3.1) compares the SAME rms number
    against a completely different, fixed config threshold
    (residual_rms_threshold). The two checks can disagree (one passes,
    the other fails) for the same rms value -- proving they are genuinely
    independent gates, not duplicates of each other.
    """
    rms = 5.0
    residuals_result = check_residuals(
        {"A": rms}, rms, {"residual_rms_threshold": 1.0}, outlier_name=None
    )
    target_radius_result = check_target_radius_fit(
        rms=rms, target_radius=15, tolerance_fraction=1.0
    )
    assert residuals_result.passed is False  # 5.0 > residual_rms_threshold=1.0
    assert target_radius_result.passed is True  # 5.0 <= target_radius=15


# ---------------------------------------------------------------------------
# 3.6 -- QCResult + run_qc_checks (REVISED signature/accuracy_estimate --
# see plan Section 4.4 item 3.6 and PROGRESS.md for the full discussion)
# ---------------------------------------------------------------------------
# run_qc_checks is a PURE WIRING function: it introduces NO new matching/
# fitting logic -- it calls already-built functions (compute_residuals,
# find_residual_outlier, leave_one_out_cv) and feeds their outputs into the
# 7 already-built check functions (3.1, 3.1.1, 3.1.2, 3.2, 3.3's two
# functions, 3.4, 3.5), plus wraps correspondence_warnings and
# measured_vs_intended_result into their own CheckResults for the report.
#
# accuracy_estimate is a labeled dict {"full_fit_rms": ..., "loo_cv_center_error": ...}
# -- NOT a single float -- per the user's explicit direction that both
# numbers are independently important (item 3.1.2's discussion).

_FULL_CONFIG = {
    "residual_rms_threshold": 50.0,
    "tolerance_fraction": 1.0,
    "scale_range": [0.001, 1000.0],
    "expected_rotations": [0.0, 180.0],
    "rotation_tolerance": 5.0,
    "max_shear": 45.0,
    "margin_fraction": 0.5,
    "bounds_expansion_factor": 1.25,
    "expected_flip": False,
    "max_condition_number": 1.0e6,
    "rigid_residual_threshold": 1.0,
}


def _clean_comparison_result() -> ComparisonResult:
    """A minimal, hand-built ComparisonResult representing a clean,
    already-successful measured-vs-intended check (Section 2.6) -- since
    compare_measured_vs_intended only ever returns on success (it raises
    on any real failure), run_qc_checks always receives a result shaped
    like this one in practice.
    """
    rigid_corr = RigidCorrespondenceResult(
        best_assignment=(0, 1, 2, 3, 4),
        best_residual=0.0,
        second_best_residual=1000.0,
        margin=1000.0,
    )
    import numpy as np

    identity_transform = TransformResult(
        matrix=np.eye(3), scale=(1.0, 1.0), rotation=0.0, shear=0.0, flip_detected=False
    )
    return ComparisonResult(
        resolved_correspondence=rigid_corr,
        transform=identity_transform,
        residual=0.0,
        missing_fiducial_excluded=None,
    )


def _clean_targets() -> list[Point]:
    centroid_x = sum(p.x for p in _INTENDED) / len(_INTENDED)
    centroid_y = sum(p.y for p in _INTENDED) / len(_INTENDED)
    return [Point(name="ROI0", x=centroid_x, y=centroid_y, is_fiducial=False)]


def test_run_qc_checks_all_pass_scenario():
    transform = fit_affine_transform(_INTENDED, _INTENDED)
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=transform,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config=_FULL_CONFIG,
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    assert isinstance(result, QCResult)
    assert result.overall_passed is True


def test_run_qc_checks_includes_rotation_expectation_check():
    transform = fit_affine_transform(_INTENDED, _INTENDED)
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=transform,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config=_FULL_CONFIG,
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    rotation_checks = [
        c for c in result.checks if "expected angle" in c.message.lower()
    ]
    assert len(rotation_checks) == 1
    assert rotation_checks[0].severity == "warn"
    assert rotation_checks[0].passed is True


def test_run_qc_checks_unexpected_rotation_warns_but_does_not_block_overall():
    """The user's design: rotation never hurts the fit, so an unexpected
    rotation is a heads-up only. A 45-degree rotation (not near 0 or 180)
    must produce a failing WARN check but leave overall_passed True."""
    import math

    transform = fit_affine_transform(_INTENDED, _INTENDED)
    rotated = transform._replace(rotation=math.radians(45.0))
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=rotated,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config=_FULL_CONFIG,
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    rotation_checks = [
        c for c in result.checks if "expected angle" in c.message.lower()
    ]
    assert len(rotation_checks) == 1
    assert rotation_checks[0].passed is False
    assert rotation_checks[0].severity == "warn"
    assert result.overall_passed is True


def test_run_qc_checks_expected_flip_with_180_rotation_is_clean():
    """The slidepos3 situation WITH expected_flip=True: a mirrored fit with
    skimage's ~+/-180 deg shear artifact and ~180 deg rotation must pass every
    check -- no shear failure, no flip failure, no rotation warning."""
    import math

    transform = fit_affine_transform(_INTENDED, _INTENDED)
    slidepos3_style = transform._replace(
        rotation=math.radians(179.93),
        shear=math.radians(179.99),
        flip_detected=True,
    )
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=slidepos3_style,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config={**_FULL_CONFIG, "expected_flip": True},
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    assert result.overall_passed is True
    assert all(c.passed for c in result.checks if c.severity == "fail")
    rotation_checks = [
        c for c in result.checks if "expected angle" in c.message.lower()
    ]
    assert len(rotation_checks) == 1
    assert rotation_checks[0].passed is True


def test_run_qc_checks_accuracy_estimate_has_both_keys():
    transform = fit_affine_transform(_INTENDED, _INTENDED)
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=transform,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config=_FULL_CONFIG,
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    assert "full_fit_rms" in result.accuracy_estimate
    assert "loo_cv_center_error" in result.accuracy_estimate
    assert isinstance(result.accuracy_estimate["full_fit_rms"], float)
    assert isinstance(result.accuracy_estimate["loo_cv_center_error"], float)


def test_run_qc_checks_blocks_overall_on_any_failing_check():
    """A residual_rms_threshold far below the fit's real residual must cause
    check_residuals to fail, which must set overall_passed=False.

    The fit is made GENUINELY imperfect (one fiducial shifted by 30 units) and
    the threshold is a small positive number well below the resulting RMS.
    An earlier version used threshold 0.0 against a perfect self-fit, whose RMS
    is zero up to floating-point noise: whether `rms > 0.0` was true depended on
    the last digit and differed between macOS and Linux (CI caught this). Here
    the RMS is of order 10 against a threshold of 1e-6, so the outcome does not
    depend on rounding on any platform.
    """
    strict_config = {**_FULL_CONFIG, "residual_rms_threshold": 1e-6}
    shifted = [
        p._replace(x=p.x + 30.0) if i == 2 else p for i, p in enumerate(_INTENDED)
    ]
    transform = fit_affine_transform(shifted, _INTENDED)
    result = run_qc_checks(
        resolved_candidates=shifted,
        lmd_fiducials=_INTENDED,
        transform=transform,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config=strict_config,
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    assert result.overall_passed is False
    residual_check = result.checks[0]
    assert residual_check.severity == "fail"
    assert residual_check.passed is False
    assert residual_check.details["rms"] > 1.0  # real residual, not rounding noise


def test_run_qc_checks_unexpected_flip_blocks_overall():
    """REVISED (user direction, plans/rotation_shear_flip_check_plan.md): an
    unexpected flip is ALWAYS a problem, so a flip mismatch alone must set
    overall_passed=False (previously check_flip_expectation was severity
    "warn" and could never block output)."""
    transform = fit_affine_transform(_INTENDED, _INTENDED)
    flipped_transform = transform._replace(flip_detected=True)
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=flipped_transform,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config={**_FULL_CONFIG, "expected_flip": False},
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    flip_checks = [c for c in result.checks if "flip detection" in c.message.lower()]
    assert len(flip_checks) == 1
    assert flip_checks[0].passed is False
    assert flip_checks[0].severity == "fail"
    assert result.overall_passed is False


def test_run_qc_checks_expected_flip_seen_does_not_block_overall():
    """The other side of the same rule: a flip that MATCHES expected_flip is
    never a problem."""
    transform = fit_affine_transform(_INTENDED, _INTENDED)
    flipped_transform = transform._replace(flip_detected=True)
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=flipped_transform,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config={**_FULL_CONFIG, "expected_flip": True},
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    flip_checks = [c for c in result.checks if "flip detection" in c.message.lower()]
    assert len(flip_checks) == 1
    assert flip_checks[0].passed is True
    assert result.overall_passed is True


def test_run_qc_checks_out_of_bounds_target_alone_does_not_block_overall():
    """REVISED (item 3.9 / Section 3.5's second design correction):
    check_bounds is now severity="warn" -- a target far outside the
    fiducial constellation's expanded hull must NOT, by itself, set
    overall_passed=False (the actual proceed/exclude decision for
    out-of-bounds targets is handled upstream, interactively, by
    resolve_out_of_bounds_targets -- by the time run_qc_checks runs here,
    an out-of-bounds problem has either already been hard-failed or
    already been resolved/filtered).
    """
    transform = fit_affine_transform(_INTENDED, _INTENDED)
    wildly_out_of_bounds_target = [
        Point(name="ROI_far_away", x=1_000_000.0, y=1_000_000.0, is_fiducial=False)
    ]
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=transform,
        transformed_targets=wildly_out_of_bounds_target,
        target_radius=50,
        resolved_config=_FULL_CONFIG,
        correspondence_warnings=[],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    bounds_checks = [c for c in result.checks if "hull" in c.message.lower()]
    assert len(bounds_checks) == 1
    assert bounds_checks[0].passed is False
    assert bounds_checks[0].severity == "warn"
    assert result.overall_passed is True


def test_run_qc_checks_includes_all_expected_check_categories():
    """Confirms the aggregator actually wires in every check category
    (not just some) -- checked by message/detail keys rather than exact
    count, since exact count is an implementation detail.
    """
    transform = fit_affine_transform(_INTENDED, _INTENDED)
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=transform,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config=_FULL_CONFIG,
        correspondence_warnings=["a correspondence warning"],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    all_messages = " ".join(c.message for c in result.checks).lower()
    # Spot-check that distinguishing vocabulary from several different
    # checks is present, confirming each one actually ran and contributed.
    assert "residual" in all_messages
    assert "target radius" in all_messages or "target_radius" in all_messages
    assert "loo-cv" in all_messages or "center-point" in all_messages
    assert "flip" in all_messages
    assert "condition number" in all_messages
    assert "hull" in all_messages or "convex" in all_messages
    assert len(result.checks) >= 8  # 7 per-run checks + at least 1 pass-through


def test_run_qc_checks_surfaces_correspondence_warnings_in_report():
    transform = fit_affine_transform(_INTENDED, _INTENDED)
    result = run_qc_checks(
        resolved_candidates=_INTENDED,
        lmd_fiducials=_INTENDED,
        transform=transform,
        transformed_targets=_clean_targets(),
        target_radius=50,
        resolved_config=_FULL_CONFIG,
        correspondence_warnings=["naive positional order was overridden"],
        measured_vs_intended_result=_clean_comparison_result(),
    )
    all_messages = " ".join(c.message for c in result.checks)
    assert "naive positional order was overridden" in all_messages
