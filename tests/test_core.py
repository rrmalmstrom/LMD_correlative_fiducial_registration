"""Tests for the format-independent core (src/lmd_fiducial_matching/core.py).

See plans/LMD_fiducial_matching_development_plan.md Section 4.2 (Phase 1)
for the full design this test suite verifies.
"""

import math

import numpy as np
import pytest

from lmd_fiducial_matching.core import (
    Point,
    make_point_set,
    determine_fiducial_count,
    split_fiducials_and_targets,
    fit_affine_transform,
    compute_residuals,
)


# ---------------------------------------------------------------------------
# 1.1 Core data types
# ---------------------------------------------------------------------------


def test_point_is_a_namedtuple_with_expected_fields():
    p = Point(name="FID_0", x=1.0, y=2.0, is_fiducial=True)
    assert p.name == "FID_0"
    assert p.x == 1.0
    assert p.y == 2.0
    assert p.is_fiducial is True


def test_make_point_set_with_unique_names_passes():
    points = [
        Point(name="FID_0", x=0.0, y=0.0, is_fiducial=True),
        Point(name="FID_1", x=1.0, y=0.0, is_fiducial=True),
        Point(name="ROI_1", x=0.5, y=0.5, is_fiducial=False),
    ]
    result = make_point_set(points)
    assert result == points


def test_make_point_set_with_duplicate_names_raises_value_error():
    points = [
        Point(name="FID_0", x=0.0, y=0.0, is_fiducial=True),
        Point(name="FID_0", x=1.0, y=0.0, is_fiducial=True),
    ]
    with pytest.raises(ValueError, match="FID_0"):
        make_point_set(points)


def test_make_point_set_duplicate_error_lists_all_duplicate_names():
    points = [
        Point(name="A", x=0.0, y=0.0, is_fiducial=True),
        Point(name="A", x=1.0, y=0.0, is_fiducial=True),
        Point(name="B", x=2.0, y=0.0, is_fiducial=True),
        Point(name="B", x=3.0, y=0.0, is_fiducial=True),
    ]
    with pytest.raises(ValueError) as excinfo:
        make_point_set(points)
    assert "A" in str(excinfo.value)
    assert "B" in str(excinfo.value)


def test_make_point_set_with_empty_name_raises_value_error():
    points = [
        Point(name="FID_0", x=0.0, y=0.0, is_fiducial=True),
        Point(name="", x=1.0, y=0.0, is_fiducial=True),
    ]
    with pytest.raises(ValueError, match="empty"):
        make_point_set(points)


def test_make_point_set_with_whitespace_only_name_raises_value_error():
    points = [
        Point(name="FID_0", x=0.0, y=0.0, is_fiducial=True),
        Point(name="   ", x=1.0, y=0.0, is_fiducial=True),
    ]
    with pytest.raises(ValueError, match="empty"):
        make_point_set(points)


def test_make_point_set_with_empty_list_returns_empty_list():
    assert make_point_set([]) == []


# ---------------------------------------------------------------------------
# 1.2 Fiducial count & extraction
# ---------------------------------------------------------------------------


def _mk_points(n: int) -> list[Point]:
    return [Point(name=f"FID_{i}", x=float(i), y=0.0, is_fiducial=True) for i in range(n)]


def test_determine_fiducial_count_returns_len_of_lmd_points():
    assert determine_fiducial_count(_mk_points(5)) == 5
    assert determine_fiducial_count(_mk_points(4)) == 4


def test_determine_fiducial_count_raises_on_fewer_than_four():
    with pytest.raises(ValueError, match="at least 4"):
        determine_fiducial_count(_mk_points(3))


def test_determine_fiducial_count_raises_on_zero():
    with pytest.raises(ValueError, match="at least 4"):
        determine_fiducial_count([])


def test_split_fiducials_and_targets_splits_by_position():
    points = _mk_points(5) + [
        Point(name="ROI_1", x=10.0, y=0.0, is_fiducial=False),
        Point(name="ROI_2", x=11.0, y=0.0, is_fiducial=False),
    ]
    fiducials, targets = split_fiducials_and_targets(points, 5)
    assert fiducials == points[:5]
    assert targets == points[5:]
    assert [t.name for t in targets] == ["ROI_1", "ROI_2"]


def test_split_fiducials_and_targets_with_no_targets_returns_empty_target_list():
    points = _mk_points(5)
    fiducials, targets = split_fiducials_and_targets(points, 5)
    assert fiducials == points
    assert targets == []


def test_split_fiducials_and_targets_raises_if_fewer_points_than_n():
    points = _mk_points(3)
    with pytest.raises(ValueError, match="fewer"):
        split_fiducials_and_targets(points, 5)


def test_split_fiducials_and_targets_exact_boundary_n_equals_len():
    points = _mk_points(5)
    fiducials, targets = split_fiducials_and_targets(points, 5)
    assert len(fiducials) == 5
    assert len(targets) == 0


# ---------------------------------------------------------------------------
# 1.6 Affine fit & residuals
# ---------------------------------------------------------------------------


def _apply_matrix(matrix, xy):
    """Apply a 3x3 homogeneous affine matrix to an (N,2) array of points."""
    homo = np.column_stack([xy, np.ones(len(xy))])
    out = (matrix @ homo.T).T
    return out[:, :2]


def _points_from_xy(xy, prefix="P", is_fiducial=True):
    return [
        Point(name=f"{prefix}{i}", x=float(x), y=float(y), is_fiducial=is_fiducial)
        for i, (x, y) in enumerate(xy)
    ]


def test_fit_affine_transform_recovers_known_noise_free_transform():
    theta = math.radians(30)
    true_matrix = np.array(
        [
            [2 * math.cos(theta), -2 * math.sin(theta), 10.0],
            [2 * math.sin(theta), 2 * math.cos(theta), 5.0],
            [0.0, 0.0, 1.0],
        ]
    )
    src_xy = np.array([[0, 0], [1, 0], [0, 1], [1, 1], [0.5, 0.5]])
    dst_xy = _apply_matrix(true_matrix, src_xy)

    src_points = _points_from_xy(src_xy)
    dst_points = _points_from_xy(dst_xy)

    result = fit_affine_transform(src_points, dst_points)

    assert result.matrix.shape == (3, 3)
    np.testing.assert_allclose(result.matrix, true_matrix, atol=1e-8)
    np.testing.assert_allclose(result.scale, (2.0, 2.0), atol=1e-8)
    assert math.isclose(result.rotation, theta, abs_tol=1e-8)
    assert math.isclose(result.shear, 0.0, abs_tol=1e-8)
    assert result.flip_detected is False


def test_fit_affine_transform_detects_flip_via_negative_determinant():
    flip_matrix = np.array([[-1.5, 0.0, 10.0], [0.0, 1.5, 5.0], [0.0, 0.0, 1.0]])
    src_xy = np.array([[0, 0], [1, 0], [0, 1], [1, 1]])
    dst_xy = _apply_matrix(flip_matrix, src_xy)

    result = fit_affine_transform(_points_from_xy(src_xy), _points_from_xy(dst_xy))

    assert result.flip_detected is True


def test_fit_affine_transform_recovers_noisy_transform_within_tolerance():
    rng = np.random.default_rng(42)
    theta = math.radians(15)
    true_matrix = np.array(
        [
            [1.2 * math.cos(theta), -1.2 * math.sin(theta), 3.0],
            [1.2 * math.sin(theta), 1.2 * math.cos(theta), -4.0],
            [0.0, 0.0, 1.0],
        ]
    )
    src_xy = np.array([[0, 0], [100, 0], [0, 100], [100, 100], [50, 50]])
    dst_xy = _apply_matrix(true_matrix, src_xy)
    noisy_dst_xy = dst_xy + rng.normal(scale=0.01, size=dst_xy.shape)

    result = fit_affine_transform(
        _points_from_xy(src_xy), _points_from_xy(noisy_dst_xy)
    )

    assert math.isclose(result.scale[0], 1.2, abs_tol=0.01)
    assert math.isclose(result.rotation, theta, abs_tol=0.01)


def test_compute_residuals_near_zero_for_noise_free_fit():
    theta = math.radians(10)
    true_matrix = np.array(
        [
            [math.cos(theta), -math.sin(theta), 1.0],
            [math.sin(theta), math.cos(theta), 2.0],
            [0.0, 0.0, 1.0],
        ]
    )
    src_xy = np.array([[0, 0], [1, 0], [0, 1], [1, 1], [0.3, 0.7]])
    dst_xy = _apply_matrix(true_matrix, src_xy)
    src_points = _points_from_xy(src_xy)
    dst_points = _points_from_xy(dst_xy)

    transform = fit_affine_transform(src_points, dst_points)
    residuals, rms = compute_residuals(transform, src_points, dst_points)

    assert len(residuals) == len(src_points)
    for r in residuals:
        assert r == pytest.approx(0.0, abs=1e-8)
    assert rms == pytest.approx(0.0, abs=1e-8)


def test_compute_residuals_reflects_known_deviation():
    # Near-identity transform fit from 4 points, but dst has one point offset
    # -- the fit will absorb some of the deviation, but a nonzero residual
    # should remain since the other three points constrain the fit.
    src_xy = np.array([[0, 0], [1, 0], [0, 1], [1, 1]])
    dst_xy = src_xy.astype(float).copy()
    dst_xy[0] = [1.0, 0.0]  # introduce a known 1-unit deviation on point 0

    src_points = _points_from_xy(src_xy)
    dst_points = _points_from_xy(dst_xy)

    transform = fit_affine_transform(src_points, dst_points)
    residuals, rms = compute_residuals(transform, src_points, dst_points)

    assert len(residuals) == 4
    assert rms > 0.0
    assert max(residuals) > 0.0
