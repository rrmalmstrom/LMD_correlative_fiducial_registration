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
