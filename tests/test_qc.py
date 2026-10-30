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

from lmd_fiducial_matching.core import Point, resolve_fiducial_correspondence
from lmd_fiducial_matching.parsers import parse_palmrobo
from lmd_fiducial_matching.qc import (
    CheckResult,
    check_residuals,
    check_zero_targets,
    find_residual_outlier,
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
