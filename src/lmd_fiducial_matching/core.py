"""Format-independent core: point representation, fiducial matching,
affine fitting, residuals, leave-one-out cross-validation, correspondence
resolution, and transform persistence.

This module never depends on any specific instrument file format. See
plans/LMD_fiducial_matching_development_plan.md Section 4.2 (Phase 1) for
the full design.

Coding style: data containers are `typing.NamedTuple`s with no methods;
all behavior lives in free (module-level) functions. No mutation of
inputs. See the plan's Section 2.4 for the rationale.
"""

from __future__ import annotations

import itertools
from typing import NamedTuple

import numpy as np
from skimage.transform import AffineTransform


# ---------------------------------------------------------------------------
# 1.1 Core data types
# ---------------------------------------------------------------------------


class Point(NamedTuple):
    """A single named 2D point: a fiducial or a target/object of interest."""

    name: str
    x: float
    y: float
    is_fiducial: bool


def make_point_set(points: list[Point]) -> list[Point]:
    """Validate a list of Points and return it unchanged if valid.

    Enforces two invariants, both hard failures (fail-loudly philosophy):
      - every point's name is unique across the list
      - no point's name is empty or whitespace-only

    Both checks run over the *entire* list (not split by fiducial/target),
    since this is the shared validation entry point used by the CLI
    orchestration immediately after parsing an instrument file (Section
    2.7/2.9 of the plan) -- catching duplicate or missing labels across
    fiducials and targets alike, as early as possible.
    """
    empty_name_points = [p for p in points if p.name.strip() == ""]
    if empty_name_points:
        raise ValueError(
            "Point set contains empty or whitespace-only name(s) at "
            f"{len(empty_name_points)} position(s): "
            f"{[points.index(p) for p in empty_name_points]}"
        )

    seen: dict[str, int] = {}
    duplicates: set[str] = set()
    for p in points:
        if p.name in seen:
            duplicates.add(p.name)
        else:
            seen[p.name] = 1

    if duplicates:
        raise ValueError(
            "Point set contains duplicate name(s): "
            f"{sorted(duplicates)}. Every point (fiducial or target) must "
            "have a unique name."
        )

    return points


# ---------------------------------------------------------------------------
# 1.2 Fiducial count & extraction
# ---------------------------------------------------------------------------

MIN_FIDUCIALS = 4


def determine_fiducial_count(lmd_points: list[Point]) -> int:
    """Return the number of fiducials N, read from the LMD reference file's
    own row count.

    Raises ValueError if N < 4, since a meaningful affine fit (6 degrees
    of freedom) plus leave-one-out cross-validation both require at least
    4 points -- this is an early, descriptive guard, not a deep
    numpy/LOO-CV crash downstream.
    """
    n = len(lmd_points)
    if n < MIN_FIDUCIALS:
        raise ValueError(
            f"LMD fiducial reference file has only {n} fiducial(s); at "
            f"least {MIN_FIDUCIALS} are required for a meaningful affine "
            "fit and leave-one-out cross-validation."
        )
    return n


def split_fiducials_and_targets(
    points: list[Point], n: int
) -> tuple[list[Point], list[Point]]:
    """Split an instrument file's points into (fiducial_candidates, targets)
    by position: the first n rows are fiducial candidates, the rest are
    targets/objects of interest.

    Raises ValueError if the instrument file has fewer than n total rows
    (impossible to even have n fiducial candidates).
    """
    if len(points) < n:
        raise ValueError(
            f"Instrument file has fewer rows ({len(points)}) than the "
            f"expected fiducial count ({n}); cannot extract {n} fiducial "
            "candidates."
        )
    return points[:n], points[n:]


# ---------------------------------------------------------------------------
# 1.3 Geometric shape check (soft warning)
# ---------------------------------------------------------------------------


class ShapeCheckResult(NamedTuple):
    """Result of the soft-warning geometric shape check (Section 1.2 step 1
    / plan item 1.3): never a hard failure on its own, just an informational
    signal for the caller (e.g. resolve_fiducial_correspondence, 1.5) to
    decide what to do with.
    """

    passed: bool
    message: str


def _pairwise_distances(points: list[Point]) -> np.ndarray:
    """Return the flattened upper-triangle pairwise Euclidean distances
    between all points, in a fixed (i, j) with i < j order.
    """
    xy = _points_to_xy(points)
    n = len(xy)
    distances = []
    for i in range(n):
        for j in range(i + 1, n):
            distances.append(float(np.hypot(*(xy[i] - xy[j]))))
    return np.array(distances)


def check_constellation_shape(
    candidate_points: list[Point],
    reference_points: list[Point],
    tolerance: float = 0.1,
) -> ShapeCheckResult:
    """Soft-warning geometric shape check (plan Section 1.2 step 1 / item
    1.3): compare candidate_points' relative geometry (pairwise-distance
    ratios, in naive positional order) against reference_points' geometry.

    This is flip- and similarity-invariant by construction: pairwise
    distances (and therefore their ratios) are unchanged by rotation,
    translation, uniform scaling, or reflection -- so a candidate set that
    is the SAME constellation (same positional order) under any similarity
    transform, including a legitimate mirrored instrument view (Section
    1.2.1), passes this check regardless of scale/rotation/flip. A
    candidate set with POINTS IN THE WRONG ORDER relative to the reference
    (e.g. two fiducials mislabeled or measured out of sequence) generally
    produces different pairwise-distance ratios and fails.

    This NEVER raises -- it is purely informational (plan Section 1.2:
    "Mismatch -> emit a warning, do not block"). The caller
    (resolve_fiducial_correspondence, 1.5) decides whether/how to surface
    `passed=False` as a warning.

    `tolerance` is a fractional tolerance (default 0.1 = 10%) on the
    relative deviation of each distance ratio from the reference's
    corresponding ratio. All pairwise distances are normalized by the
    FIRST pairwise distance (index 0 in the flattened pair list) before
    comparison, making the check scale-invariant.

    Requires len(candidate_points) == len(reference_points) >= 2 (need at
    least one pairwise distance to form a ratio); raises ValueError (a
    genuine usage error, distinct from a shape mismatch) if this
    precondition isn't met.
    """
    if len(candidate_points) != len(reference_points):
        raise ValueError(
            "check_constellation_shape requires candidate_points and "
            f"reference_points to have the same length; got "
            f"{len(candidate_points)} and {len(reference_points)}."
        )
    if len(candidate_points) < 2:
        raise ValueError(
            "check_constellation_shape requires at least 2 points to form "
            f"a pairwise distance; got {len(candidate_points)}."
        )

    candidate_distances = _pairwise_distances(candidate_points)
    reference_distances = _pairwise_distances(reference_points)

    # Normalize by the first pairwise distance to make the comparison
    # scale-invariant (ratios, not raw distances).
    if reference_distances[0] == 0.0 or candidate_distances[0] == 0.0:
        raise ValueError(
            "check_constellation_shape cannot normalize distance ratios: "
            "the first pairwise distance is zero (two coincident points)."
        )

    candidate_ratios = candidate_distances / candidate_distances[0]
    reference_ratios = reference_distances / reference_distances[0]

    relative_deviation = np.abs(candidate_ratios - reference_ratios) / np.abs(
        reference_ratios
    )
    max_deviation = float(np.max(relative_deviation))

    if max_deviation > tolerance:
        return ShapeCheckResult(
            passed=False,
            message=(
                "Candidate fiducial constellation's geometry (pairwise-"
                "distance ratios, naive positional order) does not match "
                f"the reference geometry within tolerance {tolerance:.1%}: "
                f"largest relative deviation is {max_deviation:.1%}. This "
                "may indicate fiducials are mislabeled/out of order, or a "
                "genuinely different/damaged constellation."
            ),
        )

    return ShapeCheckResult(
        passed=True,
        message=(
            "Candidate fiducial constellation's geometry matches the "
            f"reference within tolerance {tolerance:.1%} (largest relative "
            f"deviation: {max_deviation:.1%})."
        ),
    )


# ---------------------------------------------------------------------------
# 1.4 Correspondence search (hard gate) + compute_r_worst_case()
# ---------------------------------------------------------------------------


class CorrespondenceResult(NamedTuple):
    """Result of the brute-force correspondence search (plan Section 1.2
    step 2 / item 1.4).

    `best_assignment` is a tuple of indices into `candidate_points` such
    that `candidate_points[best_assignment[i]]` is the candidate point
    believed to correspond to `reference_points[i]`, for every i. In other
    words, `[candidate_points[j] for j in best_assignment]` is the
    reordering of candidate_points that best aligns (by affine fit
    residual) with reference_points in their given order.

    `best_residual` / `second_best_residual` are the RMS residuals (from
    compute_residuals) of the best and second-best scoring assignments
    among all N! permutations. `margin` is their difference
    (second_best_residual - best_residual) -- the decisiveness margin
    described in Section 1.2.3, consumed by resolve_fiducial_correspondence
    (1.5) to decide pass/hard-fail.
    """

    best_assignment: tuple[int, ...]
    best_residual: float
    second_best_residual: float
    margin: float


def find_best_correspondence(
    candidate_points: list[Point], reference_points: list[Point]
) -> CorrespondenceResult:
    """Brute-force search over all N! orderings of candidate_points against
    reference_points, fitting an affine transform for each candidate
    assignment and recording its residual (plan Section 1.2 step 2 / item
    1.4).

    This is the hard gate in the fiducial-matching pipeline: rather than
    trusting that an instrument file's fiducials are in the expected
    positional order, every possible one-to-one assignment of candidates to
    references is tried, and the one minimizing affine-fit residual is
    returned as `best_assignment`, alongside the margin by which it beats
    the next-best (second_best_residual) -- see compute_r_worst_case below
    and resolve_fiducial_correspondence (1.5) for how that margin is
    judged "decisive enough to trust."

    Because fit_affine_transform fits a FULL affine transform (which can
    represent a reflection via a negative-determinant linear part), this
    search is correct even when candidate_points come from an instrument
    that images the slide mirrored relative to reference_points -- no
    special-casing needed (plan Section 1.2.1).

    Uses itertools.permutations, trivial at realistic fiducial counts
    (e.g. 120 permutations at N=5; O(N!) in general).

    Raises ValueError if len(candidate_points) != len(reference_points).
    """
    if len(candidate_points) != len(reference_points):
        raise ValueError(
            "find_best_correspondence requires candidate_points and "
            f"reference_points to have the same length; got "
            f"{len(candidate_points)} and {len(reference_points)}."
        )

    n = len(candidate_points)
    scored: list[tuple[float, tuple[int, ...]]] = []
    for perm in itertools.permutations(range(n)):
        reordered = [candidate_points[i] for i in perm]
        transform = fit_affine_transform(reordered, reference_points)
        _, rms = compute_residuals(transform, reordered, reference_points)
        scored.append((rms, perm))

    scored.sort(key=lambda item: item[0])
    best_residual, best_assignment = scored[0]
    second_best_residual, _ = scored[1]

    return CorrespondenceResult(
        best_assignment=best_assignment,
        best_residual=best_residual,
        second_best_residual=second_best_residual,
        margin=second_best_residual - best_residual,
    )


def compute_r_worst_case(reference_points: list[Point]) -> float:
    """Compute R_worst_case: the smallest affine-fit residual among all
    NON-IDENTITY permutations of reference_points fit against themselves
    (plan Section 1.2.3).

    This is a PURE function of reference_points' own geometry alone -- no
    instrument/candidate data is involved anywhere in this computation.
    It quantifies "the hardest wrong-permutation case to distinguish from
    correct," for this specific physical fiducial layout: a small
    R_worst_case means the constellation is dangerously close to having a
    geometric symmetry (some wrong permutation is nearly as good a fit as
    the identity), which correspondence search (find_best_correspondence)
    would then struggle to rule out decisively regardless of instrument
    precision. This is why the chirality/asymmetry requirement on the
    physical fiducial design (plan Section 1.1) matters.

    The identity permutation trivially gives residual 0 and is excluded by
    definition -- it is not itself a "wrong" case.

    Raises ValueError if len(reference_points) < 2 (no non-trivial
    permutation exists to compare against).
    """
    n = len(reference_points)
    if n < 2:
        raise ValueError(
            "compute_r_worst_case requires at least 2 reference points to "
            f"form a non-identity permutation; got {n}."
        )

    identity = tuple(range(n))
    best_non_identity_residual: float | None = None
    for perm in itertools.permutations(range(n)):
        if perm == identity:
            continue
        reordered = [reference_points[i] for i in perm]
        transform = fit_affine_transform(reordered, reference_points)
        _, rms = compute_residuals(transform, reordered, reference_points)
        if best_non_identity_residual is None or rms < best_non_identity_residual:
            best_non_identity_residual = rms

    assert best_non_identity_residual is not None  # n >= 2 guarantees >=1 perm
    return best_non_identity_residual


# ---------------------------------------------------------------------------
# 1.6 Affine fit & residuals
# ---------------------------------------------------------------------------


class TransformResult(NamedTuple):
    """A fitted 2D affine transform plus its recovered parameters.

    `matrix` is the 3x3 homogeneous transform matrix (as produced by
    skimage's AffineTransform.params) mapping source points to destination
    points: dst_homogeneous = matrix @ src_homogeneous.

    `scale` is a (sx, sy) tuple. `rotation` is in radians. `shear` is in
    radians. `flip_detected` is True iff the linear part's determinant is
    negative (a reflection is present).
    """

    matrix: np.ndarray
    scale: tuple[float, float]
    rotation: float
    shear: float
    flip_detected: bool


def _points_to_xy(points: list[Point]) -> np.ndarray:
    return np.array([[p.x, p.y] for p in points], dtype=float)


def fit_affine_transform(
    src_points: list[Point], dst_points: list[Point]
) -> TransformResult:
    """Fit a 2D affine transform mapping src_points -> dst_points by least
    squares, using skimage.transform.AffineTransform.from_estimate.

    Requires scikit-image >= 0.26 (pinned in environment.yml), where
    `from_estimate` is the new, non-deprecated classmethod API confirmed
    via Context7 -- see plans/.../development_plan.md Section 4.2, item 1.6.
    """
    src_xy = _points_to_xy(src_points)
    dst_xy = _points_to_xy(dst_points)

    tform = AffineTransform.from_estimate(src_xy, dst_xy)

    matrix = tform.params
    scale = (float(tform.scale[0]), float(tform.scale[1]))
    rotation = float(tform.rotation)
    shear = float(tform.shear)
    determinant = np.linalg.det(matrix[:2, :2])
    flip_detected = bool(determinant < 0)

    return TransformResult(
        matrix=matrix,
        scale=scale,
        rotation=rotation,
        shear=shear,
        flip_detected=flip_detected,
    )


def compute_residuals(
    transform: TransformResult, src_points: list[Point], dst_points: list[Point]
) -> tuple[list[float], float]:
    """Apply `transform` to src_points and compare against dst_points.

    Returns (per_point_residuals, rms) where per_point_residuals[i] is the
    Euclidean distance between the transformed src_points[i] and the
    actual dst_points[i], and rms is the root-mean-square of those
    residuals.
    """
    src_xy = _points_to_xy(src_points)
    dst_xy = _points_to_xy(dst_points)

    homo = np.column_stack([src_xy, np.ones(len(src_xy))])
    predicted = (transform.matrix @ homo.T).T[:, :2]

    diffs = predicted - dst_xy
    per_point_residuals = np.linalg.norm(diffs, axis=1)
    rms = float(np.sqrt(np.mean(per_point_residuals**2)))

    return [float(r) for r in per_point_residuals], rms


# ---------------------------------------------------------------------------
# 1.7 Transform application
# ---------------------------------------------------------------------------


def apply_transform(
    transform: TransformResult, target_points: list[Point]
) -> list[Point]:
    """Apply `transform` to target_points, returning NEW Points (names
    preserved, is_fiducial forced to False) without mutating the input.

    Pure function: target_points is never modified in place.
    """
    if not target_points:
        return []

    xy = _points_to_xy(target_points)
    homo = np.column_stack([xy, np.ones(len(xy))])
    transformed_xy = (transform.matrix @ homo.T).T[:, :2]

    return [
        Point(name=p.name, x=float(x), y=float(y), is_fiducial=False)
        for p, (x, y) in zip(target_points, transformed_xy)
    ]


# ---------------------------------------------------------------------------
# 1.8 Leave-one-out cross-validation
# ---------------------------------------------------------------------------


class LooCvResult(NamedTuple):
    """Leave-one-out cross-validation results.

    `per_point_errors` maps each fiducial's name to its LOO prediction
    error (Euclidean distance between the held-out point's actual
    position and the position predicted by refitting on the remaining
    N-1 fiducials).

    `center_point_name` / `center_point_error` single out the fiducial
    closest to the centroid of the full set -- a heuristic for "the
    interior point," since the corner fiducials are at the extremes of
    the working area and the center point is most sensitive to any
    nonlinearity an affine model can't capture (see the module docstring
    note below and plan Section 4.2, item 1.8).
    """

    per_point_errors: dict[str, float]
    center_point_name: str
    center_point_error: float


def leave_one_out_cv(
    src_fiducials: list[Point], dst_fiducials: list[Point]
) -> LooCvResult:
    """Leave-one-out cross-validation of the src -> dst affine
    registration's generalization accuracy.

    For each index i, hold out the pair (src_fiducials[i], dst_fiducials[i]),
    refit the affine transform on the remaining N-1 pairs, apply that
    refit transform to src_fiducials[i] to get a PREDICTED destination
    position, and compare it to dst_fiducials[i]'s ACTUAL (ground-truth)
    position. The Euclidean distance between predicted and actual is that
    point's LOO error.

    This requires TWO coordinate frames because that is the actual
    registration problem being validated: src_fiducials are (e.g.) in the
    non-LMD instrument's frame, dst_fiducials are in the LMD's frame, and
    LOO-CV answers "if this fiducial were actually an unknown target
    instead of a known reference point, how far off would the transform's
    prediction land?" A single-point-set formulation cannot measure this,
    since fitting a point set to itself is always a perfect/identity-like
    fit regardless of input.

    Requires N >= 4 (enforced by the caller via determine_fiducial_count;
    this function itself just needs len(...) - 1 >= 3, the minimum for an
    affine fit) and len(src_fiducials) == len(dst_fiducials).

    The "center"/interior point is identified via a centroid-distance
    heuristic applied to dst_fiducials (the LMD frame, where the physical
    4-corners+1-center constellation layout is defined): the fiducial
    closest to the centroid of the full dst set is assumed to be the
    interior point. This is a heuristic, not metadata-driven --
    documented explicitly since it assumes the specific
    4-corners+1-center physical layout.
    """
    if len(src_fiducials) != len(dst_fiducials):
        raise ValueError(
            "leave_one_out_cv requires src_fiducials and dst_fiducials to "
            f"have the same length; got {len(src_fiducials)} and "
            f"{len(dst_fiducials)}."
        )

    n = len(src_fiducials)

    per_point_errors: dict[str, float] = {}
    for i in range(n):
        held_out_src = src_fiducials[i]
        held_out_dst = dst_fiducials[i]
        remaining_src = src_fiducials[:i] + src_fiducials[i + 1 :]
        remaining_dst = dst_fiducials[:i] + dst_fiducials[i + 1 :]

        transform = fit_affine_transform(remaining_src, remaining_dst)
        predicted = apply_transform(transform, [held_out_src])[0]

        error = float(
            np.hypot(predicted.x - held_out_dst.x, predicted.y - held_out_dst.y)
        )
        per_point_errors[held_out_dst.name] = error

    dst_xy = _points_to_xy(dst_fiducials)
    centroid = dst_xy.mean(axis=0)
    distances_to_centroid = np.linalg.norm(dst_xy - centroid, axis=1)
    center_index = int(np.argmin(distances_to_centroid))
    center_point_name = dst_fiducials[center_index].name
    center_point_error = per_point_errors[center_point_name]

    return LooCvResult(
        per_point_errors=per_point_errors,
        center_point_name=center_point_name,
        center_point_error=center_point_error,
    )
