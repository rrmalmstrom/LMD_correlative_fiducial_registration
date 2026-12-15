"""What does the affine transform add to repeat-pick variability?
Third data set (test_input_files/refiducialcoordinates_3/, 2026-12-11).

Three independent measurements of the SAME five cross fiducials (M0-M4,
40x) in one mounting, slide never removed from the stage:

    meas1 14:11, meas2 14:16, meas3 14:33
    (meas3's five rows are also the first five rows of 20261211_ROI_marks.txt)

Raw (no fit) repeat-pick variability is the best-case floor for the input
data: operator pick variability plus any stage/slide drift, not separated.
That raw analysis is scripts/analyze_repeat_pick_noise.py. THIS script asks
what happens to that variability once an affine transform is fitted between
two picks, which is what the registration tool does with fiducials from two
different sources.

For each ordered pair of picks (A -> B): fit the affine transform mapping
A's fiducials onto B's fiducials (lmd_fiducial_matching.core), then report,
per mark and as RMS over the five marks (all in um, 2-D distances):

  raw        |B - A|, no fit at all (offset + scatter together)
  translated |B - (A + mean shift)|: only a pure translation removed
             (what is left if the transform could do nothing but shift)
  full fit   residual of the fitted affine on the five marks it was fitted
             to (optimistic: 6 parameters absorb 6 of 10 coordinates)
  LOO        leave-one-out: fit on the other four, predict the held-out
             mark, compare with its actual pick in B (what a point NOT used
             in the fit would experience; the fair number for targets)

plus the fitted transform's parameters (translation, rotation, scale,
shear) to show how much "motion" the fit found between the picks.

Comparisons are made at matched marks, same five points everywhere, so the
differences between the columns are due to the fit alone.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_repeat_pick_affine.py
"""

from __future__ import annotations

import itertools
import math
from pathlib import Path

import numpy as np

from lmd_fiducial_matching.core import (
    Point,
    apply_transform,
    compute_residuals,
    fit_affine_transform,
    leave_one_out_cv,
)
from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA3 = REPO_ROOT / "test_input_files" / "refiducialcoordinates_3"
MEAS_FILES = {
    "meas1": DATA3 / "20261211_fiducial_measurement1.txt",
    "meas2": DATA3 / "20261211_fiducial_measurement2.txt",
    "meas3": DATA3 / "20261211_fiducial_measurement3.txt",
}
MARKS = ["M0", "M1", "M2", "M3", "M4"]


def _mark_id(name: str) -> str:
    return name.split("_")[0]


def load_ordered(path: Path) -> list[Point]:
    """Fiducials in M0..M4 order (files are in scrambled row order)."""
    by_mark = {_mark_id(p.name): p for p in parse_palmrobo(path)}
    return [by_mark[m]._replace(name=m) for m in MARKS]


def rms(values) -> float:
    return float(np.sqrt(np.mean(np.square(values))))


def dist(a: Point, b: Point) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def analyse_pair(label_a: str, label_b: str, a: list[Point], b: list[Point]) -> dict:
    # raw
    raw = [dist(p, q) for p, q in zip(a, b)]

    # pure translation removed
    mean_shift = np.array(
        [
            np.mean([q.x - p.x for p, q in zip(a, b)]),
            np.mean([q.y - p.y for p, q in zip(a, b)]),
        ]
    )
    translated = [
        math.hypot(p.x + mean_shift[0] - q.x, p.y + mean_shift[1] - q.y)
        for p, q in zip(a, b)
    ]

    # full affine fit
    tf = fit_affine_transform(a, b)
    full_each, full_rms = compute_residuals(tf, a, b)

    # leave-one-out
    loo = leave_one_out_cv(a, b)
    loo_each = [loo.per_point_errors[m] for m in MARKS]

    # transform parameters
    lin = tf.matrix[:2, :2]
    translation = tf.matrix[:2, 2]
    # What the transform does to the five marks' centroid vs. a pure shift:
    # report the linear part's departure from the identity as a displacement
    # at the field edge (um at 4 mm from the centroid), a physical scale.
    dev = lin - np.eye(2)
    edge_um = float(np.linalg.norm(dev, 2)) * 4000.0

    print(f"\n{label_a} -> {label_b}")
    print(f"  {'mark':<6}{'raw':>8}{'transl.':>9}{'full fit':>10}{'LOO':>8}")
    for m, r, t, f, l in zip(MARKS, raw, translated, full_each, loo_each):
        print(f"  {m:<6}{r:8.2f}{t:9.2f}{f:10.2f}{l:8.2f}")
    print(
        f"  {'RMS':<6}{rms(raw):8.2f}{rms(translated):9.2f}{rms(full_each):10.2f}"
        f"{rms(loo_each):8.2f}"
    )
    print(
        f"  fitted transform: scale=({tf.scale[0]:.6f}, {tf.scale[1]:.6f})"
        f" rotation={math.degrees(tf.rotation):+.5f} deg"
        f" shear={math.degrees(tf.shear):+.5f} deg flip={tf.flip_detected}"
    )
    print(
        f"  linear part departs from identity by up to {edge_um:.2f} um at"
        f" 4 mm from the centroid; mean shift removed in 'transl.' column ="
        f" ({mean_shift[0]:+.2f}, {mean_shift[1]:+.2f}) um"
    )
    return {
        "raw": rms(raw),
        "translated": rms(translated),
        "full": rms(full_each),
        "loo": rms(loo_each),
        "loo_each": loo_each,
        "full_each": full_each,
    }


def main() -> None:
    meas = {k: load_ordered(p) for k, p in MEAS_FILES.items()}

    print("=" * 78)
    print("AFFINE FIT BETWEEN REPEAT PICKS (same 5 marks, one mounting), um")
    print("raw = no fit; transl. = mean shift removed; full fit = affine residual;")
    print("LOO = leave-one-out prediction error")
    print("=" * 78)

    results = {}
    for a, b in itertools.combinations(meas, 2):
        results[(a, b)] = analyse_pair(a, b, meas[a], meas[b])

    print("\n" + "=" * 78)
    print("SIDE BY SIDE, RMS over the 5 marks (um)")
    print("=" * 78)
    print(
        f"  {'pair':<14}{'raw':>8}{'transl.':>9}{'full fit':>10}{'LOO':>8}{'LOO/raw':>9}"
    )
    for (a, b), r in results.items():
        print(
            f"  {a + '->' + b:<14}{r['raw']:8.2f}{r['translated']:9.2f}"
            f"{r['full']:10.2f}{r['loo']:8.2f}{r['loo'] / r['raw']:9.2f}"
        )
    for key in ("raw", "translated", "full", "loo"):
        vals = [r[key] for r in results.values()]
        print(f"  mean of {key:<10} over the three pairs = {np.mean(vals):.2f}")

    # Which marks carry the LOO error, summed over pairs
    print("\nLOO error per mark (um), all three pairs:")
    print(f"  {'pair':<14}" + "".join(f"{m:>8}" for m in MARKS))
    for (a, b), r in results.items():
        print(f"  {a + '->' + b:<14}" + "".join(f"{e:8.2f}" for e in r["loo_each"]))


if __name__ == "__main__":
    main()
