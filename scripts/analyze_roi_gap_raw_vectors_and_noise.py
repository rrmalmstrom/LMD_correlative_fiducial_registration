"""Why are circle_center ROI residuals (1.3-2.7 um) larger than fiducial
residuals (~0.3 um)?  Second data set (test_input_files/generated_2/).

Three analyses, all slide-position-3 (40x, rotated ~180 deg) vs slide
position 1 (Test A: 40x truth, Test B: 63x truth) unless stated:

  1. NOISE SIMULATION (Monte Carlo). The fitted slidepos3 -> slidepos1
     transform is treated as exact. Fiducials get the noise that reproduces
     their observed full-fit RMS; each circle ROI then gets independent
     Gaussian noise sigma_roi on both slides. Sweeps sigma_roi and reports
       - expected mean ROI residual after the fiducial-derived transform
       - fraction of trials with all four ROI dx the same sign and
         |mean dx| >= observed
       - expected residual of a 4-circle affine self-fit
     to see what per-ROI picking noise would reproduce the observed numbers.
     sigma_roi = 0 gives the ROI error expected from fiducial noise alone.

  2. RAW PAIRWISE VECTORS (no fit, no transform). For every pair of marks,
     compare the (dx, dy) vector and the distance between them on the two
     slides (slide 3's vectors sign-flipped to undo the ~180 deg rotation --
     the only adjustment). Done for the 4 circle ROIs and the 5 cross
     fiducials, for slide 1 40x vs 63x (same mounting measured twice) and
     for slide 3 vs slide 1 (40x and 63x references).

  3. LEAVE-ONE-OUT on those vectors: RMS of the vector differences with each
     mark left out in turn, to see whether one point drives the number.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_roi_gap_raw_vectors_and_noise.py
"""

from __future__ import annotations

import itertools
import math
from pathlib import Path

import numpy as np

from lmd_fiducial_matching.core import Point, apply_transform, fit_affine_transform
from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
GEN2 = REPO_ROOT / "test_input_files" / "generated_2"
N_FID = 5
N_TRIALS = 2000
SIGMA_ROI_VALUES = [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]
# Observed circle-ROI numbers from the Tests A/B analysis (see
# test_input_files/generated_2/README.md): mean |r|, mean dx, 4-circle self-fit RMS.
OBSERVED = {"A": (2.71, -2.39, 0.369), "B": (1.32, -1.04, 0.276)}
TRUTH_FILES = {
    "A": "slidepos1_obj40_ground_truth.txt",
    "B": "slidepos1_obj63_ground_truth.txt",
}
SLIDE3_FILE = "slidepos3_obj40_instrument.txt"


def _split(points):
    return points[:N_FID], points[N_FID:]


def _circles(rois):
    return [p for p in rois if "circle_center" in p.name]


def _pts(arr, prefix):
    return [
        Point(f"{prefix}{i}", float(x), float(y), True) for i, (x, y) in enumerate(arr)
    ]


def _rms2d(pred, dst):
    return math.sqrt(
        np.mean(
            [
                (p.x - dst[i, 0]) ** 2 + (p.y - dst[i, 1]) ** 2
                for i, p in enumerate(pred)
            ]
        )
    )


def noise_simulation() -> None:
    rng = np.random.default_rng(1)
    s3f, s3r = _split(parse_palmrobo(GEN2 / SLIDE3_FILE))
    s3c = _circles(s3r)
    print("=" * 78)
    print("ANALYSIS 1: noise simulation (slide 3 vs slide 1)")
    print("=" * 78)
    for label, gt in TRUTH_FILES.items():
        gtf, gtr = _split(parse_palmrobo(GEN2 / gt))
        gtc = _circles(gtr)
        T = fit_affine_transform(s3f, gtf)
        fid_src = np.array([[p.x, p.y] for p in s3f])
        fid_dst = np.array([[p.x, p.y] for p in apply_transform(T, s3f)])
        roi_src = np.array([[p.x, p.y] for p in s3c])
        roi_dst = np.array([[p.x, p.y] for p in apply_transform(T, s3c)])

        pf = apply_transform(T, s3f)
        rms_full = math.sqrt(
            np.mean([(p.x - g.x) ** 2 + (p.y - g.y) ** 2 for p, g in zip(pf, gtf)])
        )
        # Closed form: affine fit (6 params) to 5 points with iid noise of
        # per-coordinate variance s2 leaves E[sum sq residuals] = s2*(2*5-6),
        # so RMS_2D^2 = 4*s2/5; noise is on BOTH sides (s2 = 2*sigma^2).
        sigma_fid = math.sqrt(rms_full**2 * 5 / 8)

        obs_abs, obs_dx, obs_selffit = OBSERVED[label]
        print(
            f"\nTest {label}: observed mean|r|={obs_abs} um, mean dx={obs_dx} um, "
            f"4-circle self-fit RMS={obs_selffit} um"
        )
        print(
            f"fiducial full-fit RMS {rms_full:.3f} um -> sigma per coord per side "
            f"{sigma_fid:.3f} um (held fixed)"
        )
        print(
            f"{'sigma_roi':>9} {'mean|r|':>8} {'5-95%':>13} "
            f"{'P(same-sign dx & >=obs)':>25} {'self-fit RMS':>13}"
        )
        for sigma_roi in SIGMA_ROI_VALUES:
            means, hits, selffit = [], 0, []
            for _ in range(N_TRIALS):
                nfs = fid_src + rng.normal(0, sigma_fid, fid_src.shape)
                nfd = fid_dst + rng.normal(0, sigma_fid, fid_dst.shape)
                nrs = roi_src + rng.normal(0, sigma_roi, roi_src.shape)
                nrd = roi_dst + rng.normal(0, sigma_roi, roi_dst.shape)
                Tn = fit_affine_transform(_pts(nfs, "f"), _pts(nfd, "f"))
                pr = apply_transform(Tn, _pts(nrs, "r"))
                res = np.array(
                    [[p.x - nrd[i, 0], p.y - nrd[i, 1]] for i, p in enumerate(pr)]
                )
                means.append(np.mean(np.hypot(res[:, 0], res[:, 1])))
                same_sign = np.all(res[:, 0] < 0) or np.all(res[:, 0] > 0)
                if same_sign and abs(res[:, 0].mean()) >= abs(obs_dx):
                    hits += 1
                Ts = fit_affine_transform(_pts(nrs, "r"), _pts(nrd, "r"))
                selffit.append(_rms2d(apply_transform(Ts, _pts(nrs, "r")), nrd))
            m = np.array(means)
            print(
                f"{sigma_roi:9.2f} {m.mean():8.2f} "
                f"{np.percentile(m, 5):5.2f}-{np.percentile(m, 95):5.2f} "
                f"{hits / N_TRIALS:25.3f} {np.mean(selffit):13.3f}"
            )


def _load_marks(file):
    pts = parse_palmrobo(GEN2 / file)
    fid = {p.name.split("_")[0]: np.array([p.x, p.y]) for p in pts[:N_FID]}
    roi = {
        p.name.split("_circle")[0]: np.array([p.x, p.y])
        for p in pts[N_FID:]
        if "circle_center" in p.name
    }
    return fid, roi


def _vector_stats(a, b, names, sign):
    vec_mag, dist = [], []
    for n1, n2 in itertools.combinations(names, 2):
        va = sign * (a[n2] - a[n1])
        vb = b[n2] - b[n1]
        vec_mag.append(np.hypot(*(va - vb)))
        dist.append(np.hypot(*va) - np.hypot(*vb))
    return (
        len(vec_mag),
        float(np.sqrt(np.mean(np.square(vec_mag)))),
        float(np.max(vec_mag)),
        float(np.sqrt(np.mean(np.square(dist)))),
    )


def raw_vectors_and_leave_one_out() -> None:
    f3, r3 = _load_marks(SLIDE3_FILE)
    f40, r40 = _load_marks(TRUTH_FILES["A"])
    f63, r63 = _load_marks(TRUTH_FILES["B"])
    comparisons = [
        ("slide 1 40x vs slide 1 63x", (f40, r40), (f63, r63), +1),
        ("slide 3 vs slide 1 40x (Test A)", (f3, r3), (f40, r40), -1),
        ("slide 3 vs slide 1 63x (Test B)", (f3, r3), (f63, r63), -1),
    ]
    print()
    print("=" * 78)
    print("ANALYSES 2 and 3: raw pairwise vectors (no fit) and leave-one-out")
    print("=" * 78)
    for title, (fa, ra), (fb, rb), sign in comparisons:
        for kind, a, b in (("circle ROIs", ra, rb), ("cross fiducials", fa, fb)):
            names = sorted(a)
            print(f"\n{kind}: {title}  (first slide's vectors x {sign:+d})")
            print(
                f"{'left out':<12}{'pairs':>6}{'vector RMS':>12}"
                f"{'vector max':>12}{'distance RMS':>14}"
            )
            n, rms, mx, drms = _vector_stats(a, b, names, sign)
            print(f"{'(none)':<12}{n:6d}{rms:12.2f}{mx:12.2f}{drms:14.2f}")
            for out in names:
                keep = [x for x in names if x != out]
                n, rms, mx, drms = _vector_stats(a, b, keep, sign)
                print(f"{out:<12}{n:6d}{rms:12.2f}{mx:12.2f}{drms:14.2f}")


def main() -> None:
    noise_simulation()
    raw_vectors_and_leave_one_out()


if __name__ == "__main__":
    main()
