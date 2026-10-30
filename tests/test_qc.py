"""Tests for qc.py.

Only `find_residual_outlier` is covered so far -- a small, self-contained
piece pulled forward from Phase 3's item 3.1 (`check_residuals`) because
item 2.9 (`lmd-preview-qc`) explicitly needs outlier identification logic
before the rest of Phase 3 exists. The full `check_residuals` QC-report
machinery (severity, etc.) is still Phase 3 scope and is NOT built here.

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
from lmd_fiducial_matching.qc import find_residual_outlier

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
