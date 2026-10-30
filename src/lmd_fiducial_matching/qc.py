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

from typing import NamedTuple

from lmd_fiducial_matching.core import Point, compute_residuals, fit_affine_transform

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
