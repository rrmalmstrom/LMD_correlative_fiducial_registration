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
    apply_transform,
    leave_one_out_cv,
    check_constellation_shape,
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


# ---------------------------------------------------------------------------
# 1.7 Transform application
# ---------------------------------------------------------------------------


def test_apply_transform_applies_known_transform_to_known_points():
    theta = math.radians(90)
    matrix = np.array(
        [
            [math.cos(theta), -math.sin(theta), 5.0],
            [math.sin(theta), math.cos(theta), -2.0],
            [0.0, 0.0, 1.0],
        ]
    )
    transform = fit_affine_transform(
        _points_from_xy(np.array([[0, 0], [1, 0], [0, 1], [1, 1]])),
        _points_from_xy(
            _apply_matrix(matrix, np.array([[0, 0], [1, 0], [0, 1], [1, 1]]))
        ),
    )

    targets = [
        Point(name="ROI_1", x=2.0, y=0.0, is_fiducial=False),
        Point(name="ROI_2", x=0.0, y=3.0, is_fiducial=False),
    ]
    result = apply_transform(transform, targets)

    expected_xy = _apply_matrix(matrix, np.array([[2.0, 0.0], [0.0, 3.0]]))
    assert len(result) == 2
    for pt, (ex, ey) in zip(result, expected_xy):
        assert pt.x == pytest.approx(ex, abs=1e-8)
        assert pt.y == pytest.approx(ey, abs=1e-8)


def test_apply_transform_preserves_names_and_marks_not_fiducial():
    identity_transform = fit_affine_transform(
        _points_from_xy(np.array([[0, 0], [1, 0], [0, 1], [1, 1]])),
        _points_from_xy(np.array([[0, 0], [1, 0], [0, 1], [1, 1]])),
    )
    targets = [
        Point(name="ROI_A", x=1.0, y=1.0, is_fiducial=True),  # even if flagged True in
        Point(name="ROI_B", x=2.0, y=2.0, is_fiducial=False),
    ]
    result = apply_transform(identity_transform, targets)

    assert [p.name for p in result] == ["ROI_A", "ROI_B"]
    assert all(p.is_fiducial is False for p in result)


def test_apply_transform_does_not_mutate_input_list():
    identity_transform = fit_affine_transform(
        _points_from_xy(np.array([[0, 0], [1, 0], [0, 1], [1, 1]])),
        _points_from_xy(np.array([[0, 0], [1, 0], [0, 1], [1, 1]])),
    )
    targets = [Point(name="ROI_1", x=1.0, y=1.0, is_fiducial=False)]
    targets_copy = list(targets)

    apply_transform(identity_transform, targets)

    assert targets == targets_copy


def test_apply_transform_empty_list_returns_empty_list():
    identity_transform = fit_affine_transform(
        _points_from_xy(np.array([[0, 0], [1, 0], [0, 1], [1, 1]])),
        _points_from_xy(np.array([[0, 0], [1, 0], [0, 1], [1, 1]])),
    )
    assert apply_transform(identity_transform, []) == []


# ---------------------------------------------------------------------------
# 1.8 Leave-one-out cross-validation
# ---------------------------------------------------------------------------


# Real fiducial constellation geometry, taken directly from the 5 named
# fiducial points in simplifed_PALM_import:export_format.txt (the
# authoritative PALMRobo sample, Section 1.5 of the plan): m0_40X_cross_center
# through m4_40X_cross_center (the ROI_* rows in that file are targets, not
# fiducials). Coordinates are copied verbatim (units are µm in the real
# file, but no units tracking happens anywhere in this codebase -- only the
# RELATIVE distances/shape matter, and those are preserved exactly by using
# the real values unmodified). Index 0 here corresponds to m0, 1->m1, etc.
# By centroid-distance, m0 (index 0) is the point closest to the
# constellation's centroid in this real geometry -- so it is the point the
# leave_one_out_cv heuristic (1.8) identifies as the "center" fiducial, not
# index 4 as an arbitrary synthetic layout might suggest.
_CONSTELLATION_5PT = np.array(
    [
        [132289.3, 45294.7],  # m0_40X_cross_center -- closest to centroid
        [137171.9, 43767.2],  # m1_40x_cross_center
        [136843.3, 50678.8],  # m2_40X_cross_center
        [129236.6, 51614.1],  # m3_40X_cross_center
        [130190.1, 42700.1],  # m4_40X_cross_center
    ]
)


def _mk_affine_consistent_src_dst(src_xy, matrix):
    """Build (src_fiducials, dst_fiducials) where dst = matrix @ src
    exactly -- i.e. perfectly affine-consistent, for near-zero-LOO tests.
    """
    dst_xy = _apply_matrix(matrix, src_xy)
    src = _points_from_xy(src_xy, prefix="FID")
    dst = _points_from_xy(dst_xy, prefix="FID")
    return src, dst


def test_leave_one_out_cv_identifies_center_point_by_centroid_distance():
    theta = math.radians(20)
    matrix = np.array(
        [
            [1.5 * math.cos(theta), -1.5 * math.sin(theta), 7.0],
            [1.5 * math.sin(theta), 1.5 * math.cos(theta), -3.0],
            [0.0, 0.0, 1.0],
        ]
    )
    src, dst = _mk_affine_consistent_src_dst(_CONSTELLATION_5PT, matrix)
    result = leave_one_out_cv(src, dst)

    # In the real m0-m4 constellation geometry, m0 (index 0) is the point
    # closest to the centroid; confirm it's identified as such.
    assert result.center_point_name == "FID0"


def test_leave_one_out_cv_near_zero_error_for_noise_free_affine_consistent_data():
    # If dst is EXACTLY src run through a single affine transform, every
    # LOO fold refits that same (noise-free) transform from 4 points and
    # predicts the 5th perfectly -- LOO error should be ~0 for every point.
    theta = math.radians(-10)
    matrix = np.array(
        [
            [2.0 * math.cos(theta), -2.0 * math.sin(theta), -5.0],
            [2.0 * math.sin(theta), 2.0 * math.cos(theta), 12.0],
            [0.0, 0.0, 1.0],
        ]
    )
    src, dst = _mk_affine_consistent_src_dst(_CONSTELLATION_5PT, matrix)
    result = leave_one_out_cv(src, dst)

    assert set(result.per_point_errors.keys()) == {p.name for p in dst}
    for name, err in result.per_point_errors.items():
        assert err == pytest.approx(0.0, abs=1e-6)
    assert result.center_point_error == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("bad_index", [0, 1, 2, 3, 4])
def test_leave_one_out_cv_detects_nonlinear_deviation_at_held_out_point(bad_index):
    # src -> dst is affine-consistent for all 5 points EXCEPT the dst of
    # ONE fiducial (bad_index), which gets a deliberate perturbation (a
    # position no affine map of the other 4 would predict) -- simulating a
    # single bad/distorted measurement at that one fiducial.
    #
    # Run this with bad_index cycling across all 5 positions (not just the
    # center), confirming the same detection property holds no matter
    # which specific fiducial is the bad one.
    #
    # The ONLY fold mathematically guaranteed to train on fully clean data
    # is the fold that holds out the bad point itself: its training set is
    # the OTHER 4 points, none of which were perturbed. That fold
    # therefore recovers the exact true transform and predicts the bad
    # point's TRUE (unperturbed) position -- so its LOO error against the
    # perturbed ACTUAL position we supply is exactly the injected
    # perturbation magnitude: sqrt(5^2 + 3^2) = sqrt(34) ~= 5.831.
    #
    # Every OTHER fold's training set, by contrast, DOES include the bad
    # point (since only the bad point's own fold excludes it). With only 4
    # points available per fold (6 affine parameters from 8 equations --
    # just 2 degrees of over-determination), there isn't enough redundancy
    # for least squares to fully "vote down" one inconsistent point, so
    # those folds' errors are also somewhat elevated and vary with
    # constellation geometry -- they are NOT reliably small, and are not
    # reliably smaller than the bad point's own error either. The one
    # property that holds exactly regardless of which point is bad is
    # the bad point's own LOO error matching the known injected
    # magnitude, which is what this test checks.
    theta = math.radians(5)
    matrix = np.array(
        [
            [math.cos(theta), -math.sin(theta), 1.0],
            [math.sin(theta), math.cos(theta), 2.0],
            [0.0, 0.0, 1.0],
        ]
    )
    src_xy = _CONSTELLATION_5PT
    dst_xy = _apply_matrix(matrix, src_xy)
    dst_xy_perturbed = dst_xy.copy()
    dst_xy_perturbed[bad_index] += [5.0, -3.0]

    src = _points_from_xy(src_xy, prefix="FID")
    dst = _points_from_xy(dst_xy_perturbed, prefix="FID")

    result = leave_one_out_cv(src, dst)

    expected_error = math.hypot(5.0, -3.0)
    bad_name = f"FID{bad_index}"
    assert result.per_point_errors[bad_name] == pytest.approx(
        expected_error, abs=1e-6
    )


def test_leave_one_out_cv_works_for_n_equals_4():
    src_xy = np.array([[0.0, 0.0], [10.0, 0.0], [0.0, 7.0], [10.0, 7.0]])
    matrix = np.array([[1.0, 0.0, 3.0], [0.0, 1.0, -2.0], [0.0, 0.0, 1.0]])
    src, dst = _mk_affine_consistent_src_dst(src_xy, matrix)
    result = leave_one_out_cv(src, dst)

    assert len(result.per_point_errors) == 4
    assert result.center_point_name in {p.name for p in dst}


def test_leave_one_out_cv_raises_on_mismatched_lengths():
    src = _points_from_xy(np.array([[0, 0], [1, 0], [0, 1], [1, 1]]), prefix="FID")
    dst = _points_from_xy(np.array([[0, 0], [1, 0], [0, 1]]), prefix="FID")
    with pytest.raises(ValueError, match="same length"):
        leave_one_out_cv(src, dst)


# ---------------------------------------------------------------------------
# 1.3 Geometric shape check (soft warning)
# ---------------------------------------------------------------------------
#
# Uses the real fiducial constellation geometry (_CONSTELLATION_5PT, Section
# 1.8 above) -- the actual m0-m4 points from
# simplifed_PALM_import:export_format.txt -- as the LMD reference geometry
# for these tests, per the plan's design: the LMD reference file itself IS
# the ground-truth constellation shape (Section 1.2), no separate template.


def test_check_constellation_shape_passes_for_matching_geometry():
    # A candidate set that is the reference geometry run through an
    # arbitrary similarity transform (scale + rotation + translation, SAME
    # positional order) has IDENTICAL pairwise-distance ratios to the
    # reference -- the shape check should pass.
    theta = math.radians(35)
    matrix = np.array(
        [
            [2.5 * math.cos(theta), -2.5 * math.sin(theta), 10.0],
            [2.5 * math.sin(theta), 2.5 * math.cos(theta), -6.0],
            [0.0, 0.0, 1.0],
        ]
    )
    candidate_xy = _apply_matrix(matrix, _CONSTELLATION_5PT)
    candidate_points = _points_from_xy(candidate_xy, prefix="FID")
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    result = check_constellation_shape(candidate_points, reference_points)

    assert result.passed is True


def test_check_constellation_shape_fails_for_reordered_candidate_set():
    # Swapping two points' positions (simulating a mislabeled/misordered
    # instrument file) changes the pairwise-distance ratios substantially
    # in naive positional order -- the shape check should fail (but this
    # is a soft warning, not a raised exception).
    reordered_xy = _CONSTELLATION_5PT.copy()
    reordered_xy[[0, 1]] = reordered_xy[[1, 0]]

    candidate_points = _points_from_xy(reordered_xy, prefix="FID")
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    result = check_constellation_shape(candidate_points, reference_points)

    assert result.passed is False
    assert isinstance(result.message, str) and len(result.message) > 0


def test_check_constellation_shape_never_raises_on_mismatch():
    # Explicitly confirm this is purely informational -- a badly mismatched
    # candidate set must still return a result, not raise.
    distorted_xy = _CONSTELLATION_5PT.copy()
    distorted_xy[2] += [50000.0, -50000.0]  # grossly distort one point

    candidate_points = _points_from_xy(distorted_xy, prefix="FID")
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    result = check_constellation_shape(candidate_points, reference_points)

    assert result.passed is False
