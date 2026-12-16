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
    find_best_correspondence,
    compute_r_worst_case,
    resolve_fiducial_correspondence,
    TransformResult,
    save_transform,
    load_transform,
    fit_rigid_transform,
    identify_missing_fiducial,
    MissingFiducialResult,
    find_best_rigid_correspondence,
    RigidCorrespondenceResult,
    compare_measured_vs_intended,
    ComparisonResult,
    resolve_out_of_bounds_targets,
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
    return [
        Point(name=f"FID_{i}", x=float(i), y=0.0, is_fiducial=True) for i in range(n)
    ]


def test_determine_fiducial_count_returns_len_of_lmd_points():
    assert determine_fiducial_count(_mk_points(5)) == 5
    assert determine_fiducial_count(_mk_points(4)) == 4


def test_determine_fiducial_count_raises_on_fewer_than_four():
    with pytest.raises(ValueError, match="at least 4"):
        determine_fiducial_count(_mk_points(3))


def test_determine_fiducial_count_raises_on_zero():
    with pytest.raises(ValueError, match="at least 4"):
        determine_fiducial_count([])


def test_determine_fiducial_count_accepts_exactly_the_maximum():
    """The physical design is 5 fiducials; exactly the maximum must pass."""
    from lmd_fiducial_matching.core import MAX_FIDUCIALS

    assert MAX_FIDUCIALS == 5
    assert determine_fiducial_count(_mk_points(MAX_FIDUCIALS)) == MAX_FIDUCIALS


def test_determine_fiducial_count_raises_above_the_maximum_with_a_clear_message():
    """More than 5 rows in a fiducial file is almost certainly the wrong file
    (for example an ROI/target list in the fiducial slot). The correspondence
    search is O(N!), so the run must stop BEFORE any search, naming the count,
    the limit and the likely cause.
    """
    with pytest.raises(ValueError, match="at most 5") as excinfo:
        determine_fiducial_count(_mk_points(6))

    message = str(excinfo.value)
    assert "6" in message
    assert "wrong file" in message.lower()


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


def test_fit_affine_transform_raises_clear_error_on_degenerate_collinear_input():
    # Perfectly collinear src points (all on the x-axis) make the affine
    # estimation singular -- skimage's AffineTransform.from_estimate
    # returns a falsy FailedEstimation object (not an exception) in this
    # case; left unchecked, accessing .params on it raises a confusing,
    # low-level internal AttributeError
    # (FailedEstimationAccessError: "FailedEstimation has no attribute
    # 'params'"). fit_affine_transform must detect this explicitly and
    # raise a clear, descriptive RuntimeError instead, consistent with the
    # project's fail-loudly philosophy (plan Section 2.4) -- this is a
    # basic numerical sanity check belonging in Phase 1 per item 1.10,
    # even though the dedicated collinearity QC check is a later Phase 3
    # feature (3.4).
    src_xy = np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0], [3.0, 0.0]])
    dst_xy = np.array([[0.0, 0.0], [2.0, 0.0], [4.0, 0.0], [6.0, 0.0]])
    src_points = _points_from_xy(src_xy)
    dst_points = _points_from_xy(dst_xy)

    with pytest.raises(RuntimeError, match="[Dd]egenerate|[Ff]ail|collinear"):
        fit_affine_transform(src_points, dst_points)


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
# fiducial points in simplified_PALM_import_export_format.txt (the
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
    assert result.per_point_errors[bad_name] == pytest.approx(expected_error, abs=1e-6)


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
# 1.4 Correspondence search (hard gate) + compute_r_worst_case()
#
# NOTE: an earlier "1.3 geometric shape check" (pairwise-distance-ratio
# comparison, soft warning) was implemented and then REMOVED after design
# review -- it was found to be strictly redundant with the correspondence
# search below (find_best_correspondence already evaluates the naive
# positional assignment, via a full affine fit, as part of its exhaustive
# search, and makes a rigorous geometry-grounded decisiveness judgment).
# See PROGRESS.md for the full discussion. Its tests have been removed
# along with the implementation.
# ---------------------------------------------------------------------------
#
# Uses the real m0-m4 fiducial constellation (_CONSTELLATION_5PT) for tests
# verifying the search correctly resolves a real, chiral/asymmetric
# geometry under scrambling and mirroring. A separate SYNTHETIC symmetric
# square is used only for the "ambiguous/bad design" test, since that test
# deliberately needs a non-chiral layout to confirm compute_r_worst_case
# correctly flags it -- it is not a stand-in for the real constellation.


def _scramble_and_transform(
    reference_xy, scramble_perm, matrix, noise_std=0.0, rng=None
):
    """Build a candidate point list: apply `matrix` to reference_xy, reorder
    by scramble_perm (candidate[k] = transformed(reference[scramble_perm[k]])),
    optionally add Gaussian noise. Returns (candidate_points, correct_perm)
    where correct_perm is the assignment such that
    candidate_points[correct_perm[i]] corresponds to reference point i --
    i.e. the expected `best_assignment` from find_best_correspondence.
    """
    transformed_xy = _apply_matrix(matrix, reference_xy)
    scrambled_xy = transformed_xy[scramble_perm]
    if noise_std:
        scrambled_xy = scrambled_xy + rng.normal(
            scale=noise_std, size=scrambled_xy.shape
        )
    candidate_points = _points_from_xy(scrambled_xy, prefix="CAND")
    n = len(reference_xy)
    correct_perm = tuple(scramble_perm.index(i) for i in range(n))
    return candidate_points, correct_perm


def test_find_best_correspondence_resolves_scrambled_real_constellation_noise_free():
    # Candidate is the real constellation run through a similarity
    # transform (scale+rotation+translation, no mirror) and scrambled into
    # a different positional order, with NO noise -- confirms exact,
    # deterministic correctness of the search itself.
    theta = math.radians(22)
    matrix = np.array(
        [
            [1.8 * math.cos(theta), -1.8 * math.sin(theta), 100.0],
            [1.8 * math.sin(theta), 1.8 * math.cos(theta), -50.0],
            [0.0, 0.0, 1.0],
        ]
    )
    scramble_perm = [3, 1, 4, 0, 2]
    candidate_points, correct_perm = _scramble_and_transform(
        _CONSTELLATION_5PT, scramble_perm, matrix
    )
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    result = find_best_correspondence(candidate_points, reference_points)

    assert result.best_assignment == correct_perm
    assert result.best_residual == pytest.approx(0.0, abs=1e-6)
    assert result.second_best_residual > result.best_residual
    assert result.margin == pytest.approx(
        result.second_best_residual - result.best_residual, abs=1e-9
    )


def test_find_best_correspondence_resolves_mirrored_and_scrambled_real_constellation_with_noise():
    # Mirrored-instrument-view test (plan Section 1.2.1 / item 1.4
    # acceptance criteria): candidate is the real constellation MIRRORED
    # (negate x), scaled, rotated, translated, scrambled into a different
    # order, AND perturbed with small, realistic Gaussian measurement
    # noise (std=0.5, tiny relative to this constellation's ~840-8000 unit
    # pairwise distances). Confirms the search still finds the correct
    # assignment with a large, decisive margin despite the reflection and
    # realistic noise -- validating flip-handling (affine fit absorbs
    # reflections via a negative-determinant linear part, no special
    # casing needed).
    rng = np.random.default_rng(123)
    theta = math.radians(17)
    mirrored_reference = _CONSTELLATION_5PT.copy()
    mirrored_reference[:, 0] *= -1  # mirror about the y-axis
    matrix = np.array(
        [
            [3.2 * math.cos(theta), -3.2 * math.sin(theta), 500.0],
            [3.2 * math.sin(theta), 3.2 * math.cos(theta), -200.0],
            [0.0, 0.0, 1.0],
        ]
    )
    scramble_perm = [4, 2, 0, 3, 1]
    candidate_points, correct_perm = _scramble_and_transform(
        mirrored_reference, scramble_perm, matrix, noise_std=0.5, rng=rng
    )
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    result = find_best_correspondence(candidate_points, reference_points)

    assert result.best_assignment == correct_perm
    # Realistic noise floor: best residual should be small (a few units at
    # most), while the margin to the next-best WRONG assignment should
    # remain on the order of the constellation's own R_worst_case (hundreds
    # of units) -- i.e. overwhelmingly decisive, per plan Section 1.2.3.
    assert result.best_residual < 5.0
    assert result.margin > 100.0


def test_compute_r_worst_case_is_pure_function_of_reference_geometry_only():
    # compute_r_worst_case must depend ONLY on reference_points -- no
    # instrument/candidate data involved (plan Section 1.2.3). Confirm
    # calling it twice (or with differently-named-but-same-geometry points)
    # gives the identical result.
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")
    reference_points_renamed = _points_from_xy(_CONSTELLATION_5PT, prefix="OTHER")

    r1 = compute_r_worst_case(reference_points)
    r2 = compute_r_worst_case(reference_points_renamed)

    assert r1 == pytest.approx(r2, abs=1e-9)
    # Known value for the real m0-m4 constellation (computed independently
    # via exhaustive permutation search): ~840.85 units.
    assert r1 == pytest.approx(840.8475902103065, rel=1e-6)


def test_compute_r_worst_case_is_small_for_a_symmetric_ambiguous_design():
    # A synthetic, deliberately BAD fiducial design: an exact square has
    # 4-fold rotational + mirror symmetry, so several non-identity
    # permutations are themselves exact symmetries of the shape --
    # R_worst_case should be ~0, correctly flagging this as an unusable,
    # dangerously ambiguous constellation design (plan item 1.4 acceptance
    # criteria). This is a synthetic design-quality sanity check, not a
    # stand-in for the real m0-m4 constellation.
    square_points = _points_from_xy(
        np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]]), prefix="FID"
    )

    r_worst_case = compute_r_worst_case(square_points)

    assert r_worst_case == pytest.approx(0.0, abs=1e-6)


def test_find_best_correspondence_raises_on_mismatched_lengths():
    candidate_points = _points_from_xy(
        np.array([[0, 0], [1, 0], [0, 1], [1, 1]]), prefix="CAND"
    )
    reference_points = _points_from_xy(np.array([[0, 0], [1, 0], [0, 1]]), prefix="FID")
    with pytest.raises(ValueError, match="same length"):
        find_best_correspondence(candidate_points, reference_points)


# ---------------------------------------------------------------------------
# 1.5 Correspondence enforcement flow
# ---------------------------------------------------------------------------
#
# resolve_fiducial_correspondence wires together: find_best_correspondence
# (1.4) -> margin-vs-R_worst_case decisiveness gate (hard fail if ambiguous)
# -> otherwise proceed silently. The ORDER of the fiducials in the input
# files is not important: when the best assignment differs from the naive
# positional order (0,1,...,n-1) it is resolved silently, with NO operator
# question (REVISED -- there used to be a y/n confirmation here).
# All real m0-m4 constellation geometry, per the project's established
# fixture convention.

_MARGIN_FRACTION = 0.5  # arbitrary test value, matches the config example's
# documented placeholder default; this is a dimensionless geometry
# fraction per plan Section 1.2.3, not an instrument-calibrated value.


def _similarity_matrix(scale, theta_deg, tx, ty):
    theta = math.radians(theta_deg)
    return np.array(
        [
            [scale * math.cos(theta), -scale * math.sin(theta), tx],
            [scale * math.sin(theta), scale * math.cos(theta), ty],
            [0.0, 0.0, 1.0],
        ]
    )


def test_resolve_fiducial_correspondence_fully_agreeing_silent_pass():
    # Candidate is the real constellation under a plain similarity
    # transform, SAME positional order, small realistic noise -- best
    # assignment should agree with naive order and resolve silently (no
    # warnings, no prompt needed).
    rng = np.random.default_rng(7)
    matrix = _similarity_matrix(2.0, 12.0, 50.0, -20.0)
    candidate_xy = _apply_matrix(matrix, _CONSTELLATION_5PT)
    candidate_xy = candidate_xy + rng.normal(scale=0.2, size=candidate_xy.shape)
    candidate_points = _points_from_xy(candidate_xy, prefix="CAND")
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    def _prompt_should_not_be_called(message):
        raise AssertionError("prompt_fn should not be called in the silent-pass case")

    result = resolve_fiducial_correspondence(
        candidate_points,
        reference_points,
        margin_fraction=_MARGIN_FRACTION,
        prompt_fn=_prompt_should_not_be_called,
    )

    assert [p.name for p in result.resolved_candidates] == [
        p.name for p in candidate_points
    ]
    assert result.correspondence.best_assignment == (0, 1, 2, 3, 4)
    assert result.warnings == []


def test_resolve_fiducial_correspondence_hard_fails_on_ambiguous_margin():
    # A deliberately symmetric (square) reference geometry has R_worst_case
    # ~0, so ANY margin_fraction * R_worst_case threshold is ~0 too --
    # meaning even a small, noise-driven margin gap can fail to clear it,
    # but to make this deterministic we use a reference where a wrong
    # permutation is an EXACT symmetry, so margin is exactly 0 for a
    # noise-free candidate in the correct order.
    square_ref_xy = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]])
    reference_points = _points_from_xy(square_ref_xy, prefix="FID")
    # Candidate: exact square geometry, correct order, noise-free --
    # multiple permutations (the square's own symmetries) tie for best.
    candidate_points = _points_from_xy(square_ref_xy, prefix="CAND")

    with pytest.raises(RuntimeError, match="[Aa]mbiguous|margin|decisive"):
        resolve_fiducial_correspondence(
            candidate_points,
            reference_points,
            margin_fraction=_MARGIN_FRACTION,
            prompt_fn=lambda message: True,
        )


def test_resolve_fiducial_correspondence_reordered_input_resolves_silently():
    # Candidate: real constellation with the fiducials listed in a DIFFERENT
    # order (positions 0,1 swapped) but still a decisive margin. The order of
    # fiducials in the input files is not important, so this must resolve
    # with NO question to the operator, reordering the candidates to line
    # up with the reference.
    matrix = _similarity_matrix(1.5, 10.0, 20.0, 30.0)
    transformed_xy = _apply_matrix(matrix, _CONSTELLATION_5PT)
    scrambled_xy = transformed_xy.copy()
    scrambled_xy[[0, 1]] = scrambled_xy[[1, 0]]
    candidate_points = _points_from_xy(scrambled_xy, prefix="CAND")
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    def _prompt_should_not_be_called(message):
        raise AssertionError("no question should be asked for a reordered input")

    result = resolve_fiducial_correspondence(
        candidate_points,
        reference_points,
        margin_fraction=_MARGIN_FRACTION,
        prompt_fn=_prompt_should_not_be_called,
    )

    assert result.correspondence.best_assignment != (0, 1, 2, 3, 4)
    # resolved_candidates[i] should correspond to reference_points[i] --
    # i.e. candidate_points reordered by best_assignment.
    expected_order = [
        candidate_points[j] for j in result.correspondence.best_assignment
    ]
    assert result.resolved_candidates == expected_order
    assert result.warnings == []


def test_resolve_fiducial_correspondence_reordered_input_needs_no_prompt_fn():
    # prompt_fn is no longer required for correspondence resolution: a
    # reordered input must resolve even when prompt_fn is None (previously
    # this raised ValueError because a confirmation question was needed).
    matrix = _similarity_matrix(1.5, 10.0, 20.0, 30.0)
    transformed_xy = _apply_matrix(matrix, _CONSTELLATION_5PT)
    scrambled_xy = transformed_xy.copy()
    scrambled_xy[[0, 1]] = scrambled_xy[[1, 0]]
    candidate_points = _points_from_xy(scrambled_xy, prefix="CAND")
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    result = resolve_fiducial_correspondence(
        candidate_points,
        reference_points,
        margin_fraction=_MARGIN_FRACTION,
        prompt_fn=None,
    )

    assert result.correspondence.best_assignment != (0, 1, 2, 3, 4)


# ---------------------------------------------------------------------------
# 1.9 Transform persistence
# ---------------------------------------------------------------------------


def _mk_sample_transform() -> TransformResult:
    theta = math.radians(17)
    matrix = np.array(
        [
            [1.8 * math.cos(theta), -1.8 * math.sin(theta), 123.456],
            [1.8 * math.sin(theta), 1.8 * math.cos(theta), -78.9],
            [0.0, 0.0, 1.0],
        ]
    )
    return TransformResult(
        matrix=matrix,
        scale=(1.8, 1.8),
        rotation=theta,
        shear=0.0,
        flip_detected=False,
    )


def test_save_and_load_transform_round_trips_exactly(tmp_path):
    transform = _mk_sample_transform()
    metadata = {
        "timestamp": "2026-10-20T12:00:00",
        "lmd_fiducials_path": "lmd_fiducials.txt",
        "instrument_path": "instrument.csv",
        "fiducial_names": ["m0", "m1", "m2", "m3", "m4"],
    }
    path = tmp_path / "transform.yaml"

    save_transform(transform, metadata, path)
    loaded_transform, loaded_metadata = load_transform(path)

    assert loaded_transform.scale == transform.scale
    assert loaded_transform.rotation == pytest.approx(transform.rotation, abs=1e-12)
    assert loaded_transform.shear == pytest.approx(transform.shear, abs=1e-12)
    assert loaded_transform.flip_detected == transform.flip_detected
    np.testing.assert_allclose(loaded_transform.matrix, transform.matrix, atol=1e-12)
    assert loaded_metadata == metadata


def test_save_and_load_transform_round_trips_flip_detected_true(tmp_path):
    flip_matrix = np.array([[-2.0, 0.0, 5.0], [0.0, 2.0, -5.0], [0.0, 0.0, 1.0]])
    transform = TransformResult(
        matrix=flip_matrix,
        scale=(2.0, 2.0),
        rotation=0.0,
        shear=0.0,
        flip_detected=True,
    )
    path = tmp_path / "flip_transform.yaml"

    save_transform(transform, {"note": "mirrored instrument"}, path)
    loaded_transform, loaded_metadata = load_transform(path)

    assert loaded_transform.flip_detected is True
    np.testing.assert_allclose(loaded_transform.matrix, flip_matrix, atol=1e-12)
    assert loaded_metadata == {"note": "mirrored instrument"}


def test_save_and_load_transform_round_trips_non_ascii_metadata_as_utf8(tmp_path):
    """Saved transforms are plain text read back on possibly different
    machines; non-ASCII metadata (e.g. a micro sign in a note) must be written
    and read as UTF-8 explicitly, never in the operating system's default code
    page. safe_dump escapes non-ASCII by default, which would hide the problem,
    so this checks the FILE BYTES are valid UTF-8 containing the real character
    and that it loads back identical.
    """
    transform = _mk_sample_transform()
    path = tmp_path / "unicode_transform.yaml"
    metadata = {"note": "residual 0.5 \u00b5m"}

    save_transform(transform, metadata, path)

    raw = path.read_bytes()
    assert "\u00b5".encode("utf-8") in raw
    _, loaded_metadata = load_transform(path)
    assert loaded_metadata == metadata


def test_save_transform_writes_a_yaml_file(tmp_path):
    transform = _mk_sample_transform()
    path = tmp_path / "out.yaml"

    save_transform(transform, {"k": "v"}, path)

    assert path.exists()
    content = path.read_text()
    assert len(content) > 0
    # Sanity check it's actually YAML, not some other serialization.
    import yaml

    parsed = yaml.safe_load(content)
    assert isinstance(parsed, dict)


# ---------------------------------------------------------------------------
# 1.10 Phase 1 synthetic test suite (shared fixture generator, N=4/5/6
# generality, noise-sanity, and a consolidated failure-path roundup)
# ---------------------------------------------------------------------------
#
# NOTE on "noise tolerance": the plan's item 1.6 acceptance criteria asks
# for a noisy-case test recovering parameters "within a documented
# tolerance band." An earlier draft of this suite tried to justify a
# specific noise magnitude by citing a real-instrument-noise figure from
# plan Section 1.2.3 ("tenths of micrometers") -- this was WRONG: that
# figure was never a measured real-world value, just an illustrative
# assumption in that section's own argument, and the plan's own Section 5
# explicitly lists real instrument noise/repeatability as NOT YET KNOWN.
# (The plan document itself has been corrected to no longer state that
# figure as if it were an established fact -- see Section 1.2.3.)
# Inventing a tolerance number from an unfounded "real-world" figure would
# repeat the same mistake already made and corrected once in this project
# for check_constellation_shape's tolerance (see Notes above / PROGRESS.md).
#
# So this suite does NOT claim to validate real-world accuracy at any
# specific noise level. Instead, for the "N=4,5,6 generality" requirement,
# it uses an explicitly-labeled ARBITRARY, SYNTHETIC noise magnitude
# (chosen only to be clearly nonzero relative to the constellation's own
# scale) and asserts a basic, defensible property of a working
# least-squares estimator: recovered parameters get MONOTONICALLY CLOSER
# to the true values as the injected noise shrinks towards zero. This is
# a property of the MATH being correct, not a claim about what real
# instruments actually achieve.


def _shared_fixture_known_transform():
    """The single known affine transform reused across all N=4/5/6
    generality trials below -- an arbitrary but fixed scale/rotation/
    translation, deliberately including a nontrivial rotation and
    non-unit scale so recovery isn't trivially the identity.
    """
    theta = math.radians(25.0)
    scale = 1.3
    return np.array(
        [
            [scale * math.cos(theta), -scale * math.sin(theta), 15.0],
            [scale * math.sin(theta), scale * math.cos(theta), -8.0],
            [0.0, 0.0, 1.0],
        ]
    )


def _synthetic_n_point_constellation(n: int, seed: int) -> np.ndarray:
    """Generate n random, non-collinear 2D points (a generic synthetic
    "constellation" for generality testing across N=4,5,6) -- NOT a
    stand-in for the real physical m0-m4 fiducial design, just abstract
    points for exercising fit_affine_transform/leave_one_out_cv generically
    at varying N.
    """
    rng = np.random.default_rng(seed)
    return rng.uniform(0.0, 100.0, size=(n, 2))


@pytest.mark.parametrize("n", [4, 5, 6])
def test_fit_affine_transform_recovers_known_transform_for_n_equals_4_5_6(n):
    # Generality check (plan item 1.10): the affine fit must work
    # correctly regardless of fiducial count N, not just the N=5 case
    # exercised by most other tests in this file.
    matrix = _shared_fixture_known_transform()
    src_xy = _synthetic_n_point_constellation(n, seed=2000 + n)
    dst_xy = _apply_matrix(matrix, src_xy)
    src_points = _points_from_xy(src_xy, prefix="FID")
    dst_points = _points_from_xy(dst_xy, prefix="FID")

    transform = fit_affine_transform(src_points, dst_points)

    np.testing.assert_allclose(transform.matrix, matrix, atol=1e-8)


@pytest.mark.parametrize("n", [4, 5, 6])
def test_leave_one_out_cv_runs_correctly_for_n_equals_4_5_6(n):
    # Generality check: LOO-CV must work for any N >= 4, not just N=5.
    matrix = _shared_fixture_known_transform()
    src_xy = _synthetic_n_point_constellation(n, seed=3000 + n)
    dst_xy = _apply_matrix(matrix, src_xy)
    src_points = _points_from_xy(src_xy, prefix="FID")
    dst_points = _points_from_xy(dst_xy, prefix="FID")

    result = leave_one_out_cv(src_points, dst_points)

    assert len(result.per_point_errors) == n
    for err in result.per_point_errors.values():
        assert err == pytest.approx(0.0, abs=1e-6)  # noise-free, affine-consistent


@pytest.mark.parametrize("n", [4, 5, 6])
def test_fit_affine_transform_parameter_recovery_improves_as_synthetic_noise_shrinks(
    n,
):
    # Sanity check that the least-squares estimator behaves correctly
    # (NOT a real-world accuracy claim -- see module note above): recovered
    # scale/rotation error should get smaller as an arbitrary SYNTHETIC
    # noise magnitude shrinks towards zero, averaged over repeated trials
    # per noise level to avoid single-draw flakiness.
    matrix = _shared_fixture_known_transform()
    true_scale = 1.3
    true_rotation = math.radians(25.0)
    src_xy = _synthetic_n_point_constellation(n, seed=4000 + n)
    dst_xy_clean = _apply_matrix(matrix, src_xy)

    noise_levels = [1.0, 0.1, 0.01]  # arbitrary synthetic units, decreasing
    n_trials = 10
    mean_scale_errors = []

    for noise_std in noise_levels:
        trial_errors = []
        for trial in range(n_trials):
            rng = np.random.default_rng(5000 + n * 100 + trial)
            noisy_dst_xy = dst_xy_clean + rng.normal(
                scale=noise_std, size=dst_xy_clean.shape
            )
            src_points = _points_from_xy(src_xy, prefix="FID")
            dst_points = _points_from_xy(noisy_dst_xy, prefix="FID")
            transform = fit_affine_transform(src_points, dst_points)
            trial_errors.append(abs(transform.scale[0] - true_scale))
        mean_scale_errors.append(float(np.mean(trial_errors)))

    # As synthetic noise shrinks (1.0 -> 0.1 -> 0.01), mean recovered-scale
    # error should shrink too -- a basic correctness property of a working
    # least-squares fit, independent of any real-world noise assumption.
    assert mean_scale_errors[0] > mean_scale_errors[1] > mean_scale_errors[2]
    # And at the smallest synthetic noise level, error should be small
    # relative to the noise level itself (not blown up/unstable).
    assert mean_scale_errors[2] < noise_levels[2] * 10


# --- Consolidated failure-path roundup (plan item 1.10) ---
#
# Each of these failure modes already has a dedicated unit test earlier in
# this file (non-unique names: 1.1; fewer-than-4 fiducials: 1.2; collinear
# fiducials: 1.6; ambiguous correspondence: 1.5). This section exists only
# to confirm, in one place, that ALL of them are present and exercised,
# per the plan's explicit item 1.10 checklist -- not to duplicate their
# logic.


def test_1_10_failure_path_checklist_fewer_than_4_shared_fiducials():
    with pytest.raises(ValueError, match="at least 4"):
        determine_fiducial_count(_mk_points(3))


def test_1_10_failure_path_checklist_non_unique_names():
    points = [
        Point(name="A", x=0.0, y=0.0, is_fiducial=True),
        Point(name="A", x=1.0, y=0.0, is_fiducial=True),
    ]
    with pytest.raises(ValueError, match="duplicate"):
        make_point_set(points)


def test_1_10_failure_path_checklist_collinear_fiducials():
    src_xy = np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0], [3.0, 0.0]])
    dst_xy = np.array([[0.0, 0.0], [2.0, 0.0], [4.0, 0.0], [6.0, 0.0]])
    with pytest.raises(RuntimeError):
        fit_affine_transform(_points_from_xy(src_xy), _points_from_xy(dst_xy))


def test_1_10_failure_path_checklist_ambiguous_correspondence():
    square_ref_xy = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]])
    reference_points = _points_from_xy(square_ref_xy, prefix="FID")
    candidate_points = _points_from_xy(square_ref_xy, prefix="CAND")
    with pytest.raises(RuntimeError):
        resolve_fiducial_correspondence(
            candidate_points,
            reference_points,
            margin_fraction=0.5,
            prompt_fn=lambda message: True,
        )


# ---------------------------------------------------------------------------
# 2.6 fit_rigid_transform -- rotation+translation-ONLY fit (no scale, no
# shear, NO reflection), for the measured-vs-intended check (plan Section
# 2.6). Unlike fit_affine_transform (1.6), this explicitly rejects a
# mirror-image fit: both point sets here are LMD-frame measurements of
# the SAME physical slide, so a flip would itself indicate something
# seriously wrong (upside-down slide, software bug), not a benign
# geometric fact to accommodate (plan Section 2.6's design note).
# ---------------------------------------------------------------------------


def _rotation_translation_matrix(theta_degrees: float, tx: float, ty: float):
    theta = math.radians(theta_degrees)
    return np.array(
        [
            [math.cos(theta), -math.sin(theta), tx],
            [math.sin(theta), math.cos(theta), ty],
            [0.0, 0.0, 1.0],
        ]
    )


def test_fit_rigid_transform_recovers_known_rotation_and_translation_noise_free():
    matrix = _rotation_translation_matrix(theta_degrees=25.0, tx=1000.0, ty=-500.0)
    src_xy = _CONSTELLATION_5PT
    dst_xy = _apply_matrix(matrix, src_xy)
    src_points = _points_from_xy(src_xy, prefix="FID")
    dst_points = _points_from_xy(dst_xy, prefix="FID")

    transform = fit_rigid_transform(src_points, dst_points)

    np.testing.assert_allclose(transform.matrix, matrix, atol=1e-6)
    assert transform.flip_detected is False
    _, rms = compute_residuals(transform, src_points, dst_points)
    assert rms == pytest.approx(0.0, abs=1e-6)


def test_fit_rigid_transform_recovers_large_legitimate_rotation_translation():
    """Simulates a slide re-measured in a DIFFERENT physical mount slot
    (plan Section 2.6's design note): a large rigid shift is perfectly
    legitimate and must still be recovered with near-zero residual, NOT
    flagged just because the offset/rotation is large.
    """
    matrix = _rotation_translation_matrix(theta_degrees=179.0, tx=50000.0, ty=-30000.0)
    src_xy = _CONSTELLATION_5PT
    dst_xy = _apply_matrix(matrix, src_xy)
    src_points = _points_from_xy(src_xy, prefix="FID")
    dst_points = _points_from_xy(dst_xy, prefix="FID")

    transform = fit_rigid_transform(src_points, dst_points)

    _, rms = compute_residuals(transform, src_points, dst_points)
    assert rms == pytest.approx(0.0, abs=1e-6)


def test_fit_rigid_transform_does_not_fit_scale_even_if_data_is_scaled():
    """If the two point sets differ by a SCALE factor (not just rotation+
    translation), a pure rigid fit cannot perfectly explain the data --
    confirm the residual is correspondingly large (not silently absorbed
    via an implicit scale fit), demonstrating this function genuinely
    only fits rotation+translation, unlike fit_affine_transform.
    """
    src_xy = _CONSTELLATION_5PT
    dst_xy = src_xy * 2.0  # pure uniform scale, no rotation/translation

    src_points = _points_from_xy(src_xy, prefix="FID")
    dst_points = _points_from_xy(dst_xy, prefix="FID")

    transform = fit_rigid_transform(src_points, dst_points)

    _, rms = compute_residuals(transform, src_points, dst_points)
    # A 2x scale over a constellation this size cannot be explained by
    # rotation+translation alone -- residual must be substantial.
    assert rms > 1000.0


def test_fit_rigid_transform_rejects_reflection_even_when_it_would_fit_better():
    """The defining behavior distinguishing this from fit_affine_transform:
    given a MIRRORED point set, a reflection-allowing fit could achieve
    near-zero residual, but fit_rigid_transform must NOT use a reflection
    -- so a mirrored input should produce a conspicuously large residual,
    not a deceptively small one (plan Section 2.6: "Reflection is
    explicitly excluded... here a flip would itself indicate something
    seriously wrong").
    """
    src_xy = _CONSTELLATION_5PT
    mirrored_xy = src_xy.copy()
    mirrored_xy[:, 0] *= -1  # reflect across the Y axis

    src_points = _points_from_xy(src_xy, prefix="FID")
    dst_points = _points_from_xy(mirrored_xy, prefix="FID")

    transform = fit_rigid_transform(src_points, dst_points)

    assert transform.flip_detected is False  # never reports a flip -- none fitted
    _, rms = compute_residuals(transform, src_points, dst_points)
    # A true mirror image cannot be well-approximated by any rotation+
    # translation -- residual must be substantial, not near-zero (which
    # would indicate reflection was silently permitted).
    assert rms > 1000.0


def test_fit_rigid_transform_raises_clear_error_on_mismatched_lengths():
    src_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")
    dst_points = _points_from_xy(_CONSTELLATION_5PT[:-1], prefix="FID")
    with pytest.raises(ValueError, match="same length"):
        fit_rigid_transform(src_points, dst_points)


def test_fit_rigid_transform_raises_clear_error_on_fewer_than_2_points():
    """A rigid (rotation+translation) fit is underdetermined with fewer
    than 2 point pairs -- raise a clear error rather than a confusing
    linear-algebra failure.
    """
    src_points = _points_from_xy(_CONSTELLATION_5PT[:1], prefix="FID")
    dst_points = _points_from_xy(_CONSTELLATION_5PT[:1], prefix="FID")
    with pytest.raises(ValueError, match="at least 2"):
        fit_rigid_transform(src_points, dst_points)


# ---------------------------------------------------------------------------
# 2.6 identify_missing_fiducial -- fewer-measured-than-intended rescue flow
# ---------------------------------------------------------------------------
#
# Plan Section 2.6 (REVISED design, see PROGRESS.md for the full discussion):
# both `measured` and `intended` are always real LMD-frame coordinates (the
# freshly re-measured LMD session file and the LMD's own originally-etched
# file) -- NOT two different instruments needing an affine transform. So
# unlike the main cross-instrument correspondence search (1.4, which uses
# fit_affine_transform to legitimately absorb scale/shear differences
# between instruments), this uses fit_rigid_transform (rotation+translation
# only, 2.6's own rigid-fit machinery) for each candidate exclusion's
# correspondence search -- consistent with the rest of Section 2.6, which
# is built entirely around rigid-fit residuals between two LMD-frame
# measurements of the same physical slide.
#
# Decisiveness threshold: for each pair of DIFFERENT candidate exclusions
# (excluding fiducial i vs. excluding fiducial j), compute how well the two
# resulting 4-point "leave-one-out" shapes can be rigidly fit to each other
# (best permutation). This is a PURE function of the 5-point intended
# geometry alone -- no measured data involved, exactly analogous to
# R_worst_case (1.2.3). The smallest such pairwise similarity across all
# i != j pairs is the worst-case baseline; margin_fraction * that baseline
# is the threshold the real best-vs-second-best margin must clear.


def test_identify_missing_fiducial_clean_single_missing_fiducial_case():
    intended_xy = _CONSTELLATION_5PT
    intended_points = _points_from_xy(intended_xy, prefix="FID")

    true_missing_index = 3  # m3_40X_cross_center
    reduced_intended_xy = np.delete(intended_xy, true_missing_index, axis=0)

    # Apply a known RIGID (rotation+translation-only) transform to the
    # CORRECTLY reduced intended set to build "measured" -- so the correct
    # exclusion yields a near-zero rigid-fit residual, and every other
    # (wrong) exclusion must rigidly fit a mismatched 4-point geometry,
    # which is decisively worse for this real, chiral/asymmetric
    # constellation (verified numerically: true exclusion gives residual
    # ~0, best wrong exclusion gives residual ~1090.8, for this specific
    # transform/constellation).
    matrix = _rotation_translation_matrix(theta_degrees=12.0, tx=200.0, ty=-80.0)
    measured_xy = _apply_matrix(matrix, reduced_intended_xy)
    measured_points = _points_from_xy(measured_xy, prefix="MEAS")

    result = identify_missing_fiducial(
        measured_points, intended_points, margin_fraction=0.5
    )

    assert isinstance(result, MissingFiducialResult)
    assert result.identified is True
    assert result.excluded_intended_index == true_missing_index
    assert result.margin == pytest.approx(1090.8071, abs=0.01)


def test_identify_missing_fiducial_ambiguous_case_not_identified():
    """A deliberately near-ambiguous (but NOT perfectly/exactly symmetric,
    per Section 1.1's chirality requirement on real constellations) 5-point
    intended layout, where two of the leave-one-out 4-point sub-shapes are
    genuinely hard to distinguish from each other under a rigid fit.

    Numerically verified (see PROGRESS.md): for this specific layout, the
    real best-vs-second-best margin when fiducial 0 is truly missing comes
    out at ~0.1205, essentially equal to the worst-case pairwise
    leave-one-out similarity (~0.1205) computed from the intended geometry
    alone. The margin is therefore only as large as that pure-geometry
    baseline, never meaningfully larger.

    margin_fraction=2.0 is used (not 1.0). At exactly 1.0 the margin and the
    threshold agree to ~16 digits (they differ by ~6.5e-16), so whether
    margin <= threshold held was decided by floating-point rounding, and it
    came out differently on macOS and on Linux (CI caught this). With 2.0 the
    threshold is ~0.241, about TWICE the margin, so "not decisive" holds by a
    wide margin on every platform and the assertion is about the geometry,
    not about the last digit.
    """
    near_ambiguous_xy = np.array(
        [
            [0.0, 0.0],
            [10.0, 0.0],
            [10.0, 10.0],
            [0.3, 10.0],
            [5.0, 5.1],
        ]
    )
    intended_points = _points_from_xy(near_ambiguous_xy, prefix="FID")
    true_missing_index = 0
    reduced_intended_xy = np.delete(near_ambiguous_xy, true_missing_index, axis=0)
    measured_points = _points_from_xy(reduced_intended_xy, prefix="MEAS")

    result = identify_missing_fiducial(
        measured_points, intended_points, margin_fraction=2.0
    )

    assert result.identified is False


def test_identify_missing_fiducial_near_ambiguous_case_is_identified_at_a_lenient_fraction():
    """Companion to the test above: the SAME near-ambiguous layout IS
    identified when the decisiveness bar is lenient (margin_fraction=0.5, the
    project default). Together the two tests pin down that the outcome really
    is governed by margin_fraction, with a wide gap on each side (threshold
    ~0.06 vs margin ~0.12 here; ~0.24 vs ~0.12 above), so neither depends on
    floating-point rounding.
    """
    near_ambiguous_xy = np.array(
        [
            [0.0, 0.0],
            [10.0, 0.0],
            [10.0, 10.0],
            [0.3, 10.0],
            [5.0, 5.1],
        ]
    )
    intended_points = _points_from_xy(near_ambiguous_xy, prefix="FID")
    reduced_intended_xy = np.delete(near_ambiguous_xy, 0, axis=0)
    measured_points = _points_from_xy(reduced_intended_xy, prefix="MEAS")

    result = identify_missing_fiducial(
        measured_points, intended_points, margin_fraction=0.5
    )

    assert result.identified is True
    assert result.excluded_intended_index == 0


def test_identify_missing_fiducial_raises_on_wrong_length_relationship():
    """identify_missing_fiducial requires len(measured) == len(intended) - 1
    exactly -- anything else is a caller error (this rescue flow is only
    for the "exactly one fiducial short" scenario).
    """
    intended_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")
    wrong_length_measured = _points_from_xy(
        _CONSTELLATION_5PT, prefix="MEAS"
    )  # same length, not one fewer

    with pytest.raises(ValueError, match="exactly one fewer"):
        identify_missing_fiducial(
            wrong_length_measured, intended_points, margin_fraction=0.5
        )


# ---------------------------------------------------------------------------
# 2.6 find_best_rigid_correspondence -- the LMD-measured-vs-LMD-intended
# correspondence check (equal-count case, no missing fiducial)
# ---------------------------------------------------------------------------
#
# Mirrors find_best_correspondence (1.4) exactly in structure (brute-force
# permutation search, best_assignment/best_residual/second_best_residual/
# margin), but scores each candidate permutation with fit_rigid_transform
# instead of fit_affine_transform -- per the same reasoning already applied
# to identify_missing_fiducial above: `measured` and `intended` are always
# LMD-frame measurements of the SAME physical slide (never two different
# instruments), so an affine-permissive search could mask a genuinely
# wrong correspondence (e.g. mislabeled fiducials from the LMD's own
# re-measurement step) by quietly absorbing it via scale/shear -- exactly
# the failure mode discovered and corrected in identify_missing_fiducial's
# design earlier in this file.


def test_find_best_rigid_correspondence_resolves_scrambled_real_constellation():
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    matrix = _rotation_translation_matrix(theta_degrees=20.0, tx=300.0, ty=-150.0)
    transformed_xy = _apply_matrix(matrix, _CONSTELLATION_5PT)
    # Scramble the order relative to reference_points.
    scrambled_order = [2, 0, 4, 1, 3]
    scrambled_xy = transformed_xy[scrambled_order]
    candidate_points = _points_from_xy(scrambled_xy, prefix="MEAS")

    result = find_best_rigid_correspondence(candidate_points, reference_points)

    assert isinstance(result, RigidCorrespondenceResult)
    # candidate_points[best_assignment[i]] should correspond to reference_points[i]
    # for every i -- i.e. best_assignment should recover the inverse of
    # scrambled_order.
    recovered = [candidate_points[j] for j in result.best_assignment]
    expected = _points_from_xy(transformed_xy, prefix="MEAS")
    # Names will differ (recovered points keep their scrambled-source names),
    # but positions must match the correct (unscrambled) order exactly.
    for r, e in zip(recovered, expected):
        assert r.x == pytest.approx(e.x, abs=1e-6)
        assert r.y == pytest.approx(e.y, abs=1e-6)
    assert result.best_residual == pytest.approx(0.0, abs=1e-6)
    assert result.margin > 0.0


def test_find_best_rigid_correspondence_rejects_mislabeled_fiducials_decisively():
    """A genuinely MISLABELED correspondence (two fiducials swapped at the
    LMD's own re-measurement step) must NOT be silently absorbed by the
    rigid fit -- confirm the correctly-resolved assignment (not the
    mislabeled naive order) wins decisively, by rigid-fit residual.
    """
    reference_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")

    matrix = _rotation_translation_matrix(theta_degrees=5.0, tx=50.0, ty=20.0)
    transformed_xy = _apply_matrix(matrix, _CONSTELLATION_5PT)
    # Swap two entries (simulating a mislabeling) relative to reference order.
    swapped_order = [0, 1, 2, 4, 3]
    swapped_xy = transformed_xy[swapped_order]
    candidate_points = _points_from_xy(swapped_xy, prefix="MEAS")

    result = find_best_rigid_correspondence(candidate_points, reference_points)

    # The correctly-resolved assignment should recover near-zero residual
    # (the swap is just a relabeling, not a geometric change) -- confirming
    # the search found the TRUE correspondence despite the swapped input
    # order, decisively better than the naive (still-swapped) order would
    # score.
    assert result.best_residual == pytest.approx(0.0, abs=1e-6)
    assert result.best_assignment != tuple(range(5))  # not naive positional order
    assert result.margin > 0.0


def test_find_best_rigid_correspondence_raises_on_mismatched_lengths():
    candidate_points = _points_from_xy(_CONSTELLATION_5PT, prefix="MEAS")
    reference_points = _points_from_xy(_CONSTELLATION_5PT[:-1], prefix="FID")
    with pytest.raises(ValueError, match="same length"):
        find_best_rigid_correspondence(candidate_points, reference_points)


# ---------------------------------------------------------------------------
# 2.6 compare_measured_vs_intended -- the main orchestrating check.
# Thin orchestrator only: reuses find_best_rigid_correspondence,
# identify_missing_fiducial, fit_rigid_transform, compute_residuals,
# compute_r_worst_case -- no new matching/fitting math here.
# Per PROGRESS.md's documented design decision: returns a ComparisonResult
# ONLY on success; every failure path raises (no passed=False sentinel).
# ---------------------------------------------------------------------------


def test_compare_measured_vs_intended_clean_pass_equal_counts():
    """Equal fiducial counts, correct order, small rigid shift (simulating
    a normal remount) -- should pass cleanly and return a ComparisonResult.
    """
    intended_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")
    matrix = _rotation_translation_matrix(theta_degrees=3.0, tx=50.0, ty=-20.0)
    measured_xy = _apply_matrix(matrix, _CONSTELLATION_5PT)
    measured_points = _points_from_xy(measured_xy, prefix="MEAS")

    result = compare_measured_vs_intended(
        measured_points,
        intended_points,
        margin_fraction=0.5,
        rigid_residual_threshold=1.0,
        prompt_fn=None,
    )

    assert isinstance(result, ComparisonResult)
    assert result.residual == pytest.approx(0.0, abs=1e-6)
    assert result.missing_fiducial_excluded is None


def test_compare_measured_vs_intended_more_measured_than_intended_hard_fails():
    """More measured fiducials than intended has no plausible benign
    explanation -- must hard-fail immediately, with no rescue attempted
    (plan Section 2.6).
    """
    intended_points = _points_from_xy(_CONSTELLATION_5PT[:-1], prefix="FID")  # 4
    measured_points = _points_from_xy(_CONSTELLATION_5PT, prefix="MEAS")  # 5

    with pytest.raises(RuntimeError, match="exceeds"):
        compare_measured_vs_intended(
            measured_points,
            intended_points,
            margin_fraction=0.5,
            rigid_residual_threshold=1.0,
            prompt_fn=None,
        )


def test_compare_measured_vs_intended_ambiguous_correspondence_hard_fails():
    """A symmetric (square) intended layout is ambiguous under a rigid fit
    too (rotational symmetry) -- the margin must not decisively clear the
    threshold, so this must hard-fail rather than silently pick a
    correspondence.
    """
    square_xy = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]])
    intended_points = _points_from_xy(square_xy, prefix="FID")
    measured_points = _points_from_xy(square_xy, prefix="MEAS")

    with pytest.raises(RuntimeError, match="[Aa]mbiguous|margin|decisive"):
        compare_measured_vs_intended(
            measured_points,
            intended_points,
            margin_fraction=0.5,
            rigid_residual_threshold=1.0,
            prompt_fn=None,
        )


def test_compare_measured_vs_intended_excessive_residual_hard_fails():
    """Correspondence is decisive (correct order, clearly chiral real
    constellation), but one measured point has a small non-rigid
    perturbation injected (simulating a damaged/shifted fiducial) --
    the resulting residual should exceed a deliberately strict threshold
    and hard-fail, even though correspondence itself was never in doubt.
    """
    intended_points = _points_from_xy(_CONSTELLATION_5PT, prefix="FID")
    matrix = _rotation_translation_matrix(theta_degrees=3.0, tx=50.0, ty=-20.0)
    measured_xy = _apply_matrix(matrix, _CONSTELLATION_5PT)
    # Perturb one point non-rigidly (small shift, breaks a perfect rigid fit).
    measured_xy[2] += np.array([20.0, -15.0])
    measured_points = _points_from_xy(measured_xy, prefix="MEAS")

    with pytest.raises(RuntimeError, match="residual"):
        compare_measured_vs_intended(
            measured_points,
            intended_points,
            margin_fraction=0.5,
            rigid_residual_threshold=1.0,
            prompt_fn=None,
        )


def _missing_fiducial_scenario():
    """Shared scenario (same as identify_missing_fiducial's own clean test):
    fiducial index 3 truly missing, known rigid transform applied -- gives
    a near-zero residual after the correct exclusion.
    """
    intended_xy = _CONSTELLATION_5PT
    intended_points = _points_from_xy(intended_xy, prefix="FID")
    true_missing_index = 3
    reduced_intended_xy = np.delete(intended_xy, true_missing_index, axis=0)
    matrix = _rotation_translation_matrix(theta_degrees=12.0, tx=200.0, ty=-80.0)
    measured_xy = _apply_matrix(matrix, reduced_intended_xy)
    measured_points = _points_from_xy(measured_xy, prefix="MEAS")
    return measured_points, intended_points, true_missing_index


def test_compare_measured_vs_intended_missing_fiducial_rescue_confirmed():
    measured_points, intended_points, true_missing_index = _missing_fiducial_scenario()

    prompt_calls = []

    def _prompt_confirm_yes(message):
        prompt_calls.append(message)
        return True

    result = compare_measured_vs_intended(
        measured_points,
        intended_points,
        margin_fraction=0.5,
        rigid_residual_threshold=1.0,
        prompt_fn=_prompt_confirm_yes,
    )

    assert len(prompt_calls) == 1
    assert result.missing_fiducial_excluded == true_missing_index
    assert result.residual == pytest.approx(0.0, abs=1e-6)


def test_compare_measured_vs_intended_missing_fiducial_rescue_declined_raises():
    measured_points, intended_points, _ = _missing_fiducial_scenario()

    def _prompt_confirm_no(message):
        return False

    with pytest.raises(RuntimeError, match="[Dd]eclined|confirm|abort"):
        compare_measured_vs_intended(
            measured_points,
            intended_points,
            margin_fraction=0.5,
            rigid_residual_threshold=1.0,
            prompt_fn=_prompt_confirm_no,
        )


# ---------------------------------------------------------------------------
# resolve_out_of_bounds_targets (NEW, item 3.9 / Section 3.5's second
# design correction -- see plan Section 4.4 item 3.5 and PROGRESS.md for
# the full design discussion). Mirrors resolve_fiducial_correspondence's
# (1.5) existing interactive-prompt pattern. Takes `bounds_check_details`
# as a plain dict (check_bounds's own CheckResult.details, NOT the full
# CheckResult object) to avoid a circular import: core.py is this
# project's lower dependency layer and must never import from qc.py.
# ---------------------------------------------------------------------------

_TARGET_A = Point(name="ROI_A", x=1.0, y=1.0, is_fiducial=False)
_TARGET_B = Point(name="ROI_B", x=2.0, y=2.0, is_fiducial=False)
_TARGET_BAD = Point(name="ROI_BAD", x=1000.0, y=1000.0, is_fiducial=False)


def _no_out_of_bounds_details() -> dict:
    return {
        "out_of_bounds_names": [],
        "out_of_bounds_distances": {},
        "out_of_bounds_percentage": 0.0,
    }


def _one_out_of_bounds_details() -> dict:
    return {
        "out_of_bounds_names": ["ROI_BAD"],
        "out_of_bounds_distances": {"ROI_BAD": 1234.5},
        "out_of_bounds_percentage": 33.333,
    }


def test_resolve_out_of_bounds_targets_skips_prompt_when_none_out_of_bounds():
    prompt_calls = []

    def _prompt_fn(message):
        prompt_calls.append(message)
        return True

    targets = [_TARGET_A, _TARGET_B]
    result = resolve_out_of_bounds_targets(
        targets, _no_out_of_bounds_details(), prompt_fn=_prompt_fn
    )

    assert result == targets
    assert prompt_calls == []  # no prompt invoked at all


def test_resolve_out_of_bounds_targets_decline_first_prompt_raises():
    def _decline_everything(message):
        return False

    targets = [_TARGET_A, _TARGET_B, _TARGET_BAD]
    with pytest.raises(RuntimeError, match="[Oo]ut.of.bounds|proceed"):
        resolve_out_of_bounds_targets(
            targets, _one_out_of_bounds_details(), prompt_fn=_decline_everything
        )


def test_resolve_out_of_bounds_targets_confirm_and_include_keeps_all():
    prompt_answers = iter([True, True])  # proceed=yes, include=yes

    def _prompt_fn(message):
        return next(prompt_answers)

    targets = [_TARGET_A, _TARGET_B, _TARGET_BAD]
    result = resolve_out_of_bounds_targets(
        targets, _one_out_of_bounds_details(), prompt_fn=_prompt_fn
    )

    assert result == targets  # all 3 targets kept, including ROI_BAD


def test_resolve_out_of_bounds_targets_confirm_and_exclude_removes_only_flagged():
    prompt_answers = iter([True, False])  # proceed=yes, include=no (exclude)

    def _prompt_fn(message):
        return next(prompt_answers)

    targets = [_TARGET_A, _TARGET_B, _TARGET_BAD]
    result = resolve_out_of_bounds_targets(
        targets, _one_out_of_bounds_details(), prompt_fn=_prompt_fn
    )

    assert result == [_TARGET_A, _TARGET_B]  # ROI_BAD removed, by name
    assert all(p.name != "ROI_BAD" for p in result)


def test_resolve_out_of_bounds_targets_second_prompt_default_is_exclude():
    """Per explicit user direction: the default for the SECOND prompt
    (include vs. exclude) is EXCLUDE -- confirmed here via a prompt_fn
    that simulates a bare-Enter/empty-string non-answer, which must be
    interpreted as "no" (exclude), not "yes" (include).
    """
    call_count = [0]

    def _prompt_fn(message):
        call_count[0] += 1
        if call_count[0] == 1:
            return True  # proceed = yes
        return False  # simulates the default (non-"y") answer for prompt 2

    targets = [_TARGET_A, _TARGET_B, _TARGET_BAD]
    result = resolve_out_of_bounds_targets(
        targets, _one_out_of_bounds_details(), prompt_fn=_prompt_fn
    )

    assert result == [_TARGET_A, _TARGET_B]


def test_resolve_out_of_bounds_targets_requires_prompt_fn_when_needed():
    targets = [_TARGET_A, _TARGET_BAD]
    with pytest.raises(ValueError, match="prompt_fn"):
        resolve_out_of_bounds_targets(
            targets, _one_out_of_bounds_details(), prompt_fn=None
        )
