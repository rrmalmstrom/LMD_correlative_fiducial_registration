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
