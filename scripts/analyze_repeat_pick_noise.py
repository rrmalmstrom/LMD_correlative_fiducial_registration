"""Repeat-pick noise of the fiducial marks, third data set
(test_input_files/refiducialcoordinates_3/, measured 2026-12-11).

Three independent measurements of the SAME five cross fiducials (M0-M4, 40x)
were taken without remounting the slide:

    measurement1  14:11   (rows in scrambled order)
    measurement2  14:16   (rows in a different scrambled order)
    measurement3  14:33   (own file; the same five rows also sit at the start
                           of 20261211_ROI_marks.txt, taken at 15:15)

so differences between measurements are pure repeat-pick noise within one
mounting (operator re-finding and re-clicking the marks), with no remount,
objective, or rotation effect mixed in.

RAW ANALYSIS ONLY: no affine fit, no transform. Everything uses the
coordinates exactly as exported, matched by mark name (row order differs
between the files).

Reported:
  0. Identity check: the five fiducial rows inside the ROI file have the
     same coordinates as measurement3.txt (so they are one measurement,
     counted once).
  1. Per-mark coordinates and the per-mark spread over the three picks.
  2. For each pair of measurements (1-2, 1-3, 2-3): per-mark (dx, dy), the
     mean difference (a constant offset between the two sessions), the
     scatter about that mean, RMS magnitude, and the implied single-pick
     sigma. If each pick has independent noise of per-coordinate sigma, a
     difference of two picks has per-coordinate std sigma*sqrt(2).
  3. Pooled estimate from all three picks at once: for each mark and
     coordinate, the sample variance over the 3 picks (n-1 = 2 degrees of
     freedom) is an unbiased estimate of sigma^2; pooled over 5 marks x 2
     coordinates (10 x 2 = 20 degrees of freedom). Also the same with the
     per-measurement mean offset removed first (separates a session-wide
     common shift from per-mark scatter).
  4. Pairwise vectors (no fit): for every pair of marks, the vector between
     them in one measurement vs another. A shift common to all points
     cancels, leaving only the relative noise. Same statistic as
     scripts/analyze_roi_gap_raw_vectors_and_noise.py (vector RMS, max, and
     distance RMS) so numbers compare directly with the earlier data.
     Leave-one-mark-out versions test whether a single mark drives them.
  5. Z (focus height) repeat spread, for reference.
  6. COMPARISON TABLE against previously measured quantities, computed here
     from the second data set (generated_2/) with the same statistics:
       - slide 1, 40x vs 63x (same mounting, two objectives)
       - slide 3 vs slide 1 40x (remount + ~180 deg rotation), Test A
       - slide 3 vs slide 1 63x, Test B
     The slide-3 comparisons flip the sign of slide 3's vectors to undo the
     ~180 degree rotation (the only adjustment), as before.

The ROI points themselves are not analysed here (ROI work is a later step).

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_repeat_pick_noise.py
"""

from __future__ import annotations

import itertools
import math
from pathlib import Path

import numpy as np

from lmd_fiducial_matching.parsers import extract_row_metadata, parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA3 = REPO_ROOT / "test_input_files" / "refiducialcoordinates_3"
GEN2 = REPO_ROOT / "test_input_files" / "generated_2"
N_FID_GEN2 = 5

MEAS_FILES = {
    "meas1": DATA3 / "20261211_fiducial_measurement1.txt",
    "meas2": DATA3 / "20261211_fiducial_measurement2.txt",
    "meas3": DATA3 / "20261211_fiducial_measurement3.txt",
}
ROI_FILE = DATA3 / "20261211_ROI_marks.txt"
TIMES = {"meas1": "14:11", "meas2": "14:16", "meas3": "14:33"}


def _mark_id(name: str) -> str:
    """'M2_cross_center_40X' -> 'M2'."""
    return name.split("_")[0]


def _is_fiducial(name: str) -> bool:
    return name.startswith("M") and "_cross_center_" in name


def _load_by_mark(path: Path) -> dict[str, np.ndarray]:
    """Fiducial rows only (an ROI file also holds ROI rows), by mark id."""
    pts = [p for p in parse_palmrobo(path) if _is_fiducial(p.name)]
    out = {_mark_id(p.name): np.array([p.x, p.y]) for p in pts}
    if len(out) != len(pts):
        raise ValueError(f"{path.name}: duplicate mark ids")
    return out


def _load_z_by_mark(path: Path) -> dict[str, float]:
    pts = parse_palmrobo(path)
    meta = extract_row_metadata(path)
    return {
        _mark_id(p.name): float(m.z) for p, m in zip(pts, meta) if _is_fiducial(p.name)
    }


def _rms(values) -> float:
    return float(np.sqrt(np.mean(np.square(values))))


# --------------------------------------------------------------------------
# 0. Identity check
# --------------------------------------------------------------------------


def check_roi_file_fiducials(meas3: dict) -> None:
    in_roi_file = _load_by_mark(ROI_FILE)
    print("Identity check: fiducial rows inside the ROI file vs measurement3.txt")
    assert sorted(in_roi_file) == sorted(meas3), "mark sets differ"
    worst = 0.0
    for n in sorted(meas3):
        worst = max(worst, float(np.hypot(*(in_roi_file[n] - meas3[n]))))
    z_roi = _load_z_by_mark(ROI_FILE)
    z_m3 = _load_z_by_mark(MEAS_FILES["meas3"])
    z_same = all(z_roi[n] == z_m3[n] for n in z_m3)
    print(
        f"  max coordinate difference = {worst:.6f} um; Z identical = {z_same}"
        f"  -> {'SAME measurement (counted once)' if worst == 0.0 and z_same else 'DIFFERENT'}"
    )


# --------------------------------------------------------------------------
# 1. Per-mark coordinates and spread over the picks
# --------------------------------------------------------------------------


def per_mark_spread(meas: dict[str, dict]) -> None:
    labels = list(meas)
    names = sorted(meas[labels[0]])
    print("\nPer-mark coordinates (um) and spread over the three picks:")
    for n in names:
        arr = np.array([meas[k][n] for k in labels])  # (3, 2)
        sd = arr.std(axis=0, ddof=1)
        rng = arr.max(axis=0) - arr.min(axis=0)
        print(f"  {n}:")
        for k, v in zip(labels, arr):
            print(f"      {k} ({TIMES[k]})  x={v[0]:11.1f}  y={v[1]:11.1f}")
        print(
            f"      std (n-1)  sx={sd[0]:.3f}  sy={sd[1]:.3f}"
            f"   range  dx={rng[0]:.2f}  dy={rng[1]:.2f}"
        )


# --------------------------------------------------------------------------
# 2. Pairwise differences
# --------------------------------------------------------------------------


def group_stats(diffs: np.ndarray, label: str, verbose: bool = True) -> dict:
    n = len(diffs)
    mean = diffs.mean(axis=0)
    centred = diffs - mean
    mag = np.hypot(diffs[:, 0], diffs[:, 1])
    # Scatter about the group mean: RMS distance of each difference from the
    # mean difference (same definition as generated_2/README.md, so it
    # compares with the 0.67 / 0.96 figures there). Uses n, not n-1.
    scatter = _rms(np.hypot(centred[:, 0], centred[:, 1]))
    std_xy = diffs.std(axis=0, ddof=1)
    sigma_pick = std_xy / math.sqrt(2.0)
    se = std_xy / math.sqrt(n)
    if verbose:
        print(f"\nGroup statistics ({label}), n={n}, um:")
        print(
            f"  mean (dx, dy)            = ({mean[0]:+.3f}, {mean[1]:+.3f})"
            f"   se = ({se[0]:.3f}, {se[1]:.3f})"
        )
        print(
            f"  RMS |d| (offset+scatter) = {_rms(mag):.3f}   mean |d| = {mag.mean():.3f}"
        )
        print(f"  scatter about mean       = {scatter:.3f}")
        print(
            f"  std of dx, dy (n-1)      = ({std_xy[0]:.3f}, {std_xy[1]:.3f})"
            f"   -> implied single-pick sigma = "
            f"({sigma_pick[0]:.3f}, {sigma_pick[1]:.3f})"
        )
    return {"mean": mean, "rms_mag": _rms(mag), "scatter": scatter, "std_xy": std_xy}


def pairwise_differences(meas: dict[str, dict]) -> dict[tuple[str, str], dict]:
    out = {}
    for a, b in itertools.combinations(meas, 2):
        names = sorted(meas[a])
        diffs = np.array([meas[b][n] - meas[a][n] for n in names])
        print(f"\nPer-mark difference ({b} - {a}), um:")
        print(f"  {'mark':<6}{'dx':>9}{'dy':>9}{'|d|':>9}")
        for n, d in zip(names, diffs):
            print(f"  {n:<6}{d[0]:+9.2f}{d[1]:+9.2f}{math.hypot(*d):9.2f}")
        out[(a, b)] = group_stats(diffs, f"{b} - {a}")
    return out


# --------------------------------------------------------------------------
# 3. Pooled estimate from all three picks
# --------------------------------------------------------------------------


def pooled_sigma(meas: dict[str, dict]) -> dict:
    labels = list(meas)
    names = sorted(meas[labels[0]])
    arr = np.array([[meas[k][n] for n in names] for k in labels])  # (3, 5, 2)
    k, m, _ = arr.shape

    # (a) raw: per mark and coordinate, variance over the k picks.
    var_raw = arr.var(axis=0, ddof=1)  # (5, 2)
    dof_raw = (k - 1) * m * 2
    sigma_raw = math.sqrt(float(var_raw.mean()))
    sigma_x = math.sqrt(float(var_raw[:, 0].mean()))
    sigma_y = math.sqrt(float(var_raw[:, 1].mean()))

    # (b) per-session common shift removed: subtract each measurement's mean
    # over the 5 marks (per coordinate) from that measurement, then the
    # residual about each mark's mean. Removing k session means and m mark
    # means from k*m values leaves (k-1)(m-1) degrees of freedom per
    # coordinate.
    sess_mean = arr.mean(axis=1, keepdims=True)  # (3,1,2)
    mark_mean = arr.mean(axis=0, keepdims=True)  # (1,5,2)
    grand = arr.mean(axis=(0, 1), keepdims=True)
    resid = arr - sess_mean - mark_mean + grand  # two-way residuals
    dof_b = (k - 1) * (m - 1)
    var_b = (resid**2).sum(axis=(0, 1)) / dof_b  # per coordinate
    sigma_b = math.sqrt(float(var_b.mean()))

    # Session offsets themselves (mean over marks, relative to the mean of sessions).
    offs = (sess_mean - grand)[:, 0, :]

    print("\nPooled single-pick sigma from all three picks (um per coordinate):")
    print(
        f"  (a) raw, per-mark variance over 3 picks ({dof_raw} dof)  sigma = {sigma_raw:.3f}"
        f"   (x {sigma_x:.3f}, y {sigma_y:.3f})"
    )
    print(
        f"  (b) with each session's common shift removed ({dof_b * 2} dof)  sigma = {sigma_b:.3f}"
        f"   (x {math.sqrt(float(var_b[0])):.3f}, y {math.sqrt(float(var_b[1])):.3f})"
    )
    print("  Session mean offsets relative to the average of the three sessions (um):")
    for lab, o in zip(labels, offs):
        print(f"      {lab}: ({o[0]:+.3f}, {o[1]:+.3f})")
    return {"sigma_raw": sigma_raw, "sigma_b": sigma_b}


# --------------------------------------------------------------------------
# 4. Pairwise vectors (fit-free; a common shift cancels)
# --------------------------------------------------------------------------


def vector_stats(a: dict, b: dict, names, sign: float = 1.0):
    """Same statistic as analyze_roi_gap_raw_vectors_and_noise._vector_stats.

    For every pair of marks compare the vector between them in a (times
    `sign`) with the vector in b. Returns (pairs, vector RMS, vector max,
    distance RMS).
    """
    vec_mag, dist = [], []
    for n1, n2 in itertools.combinations(names, 2):
        va = sign * (a[n2] - a[n1])
        vb = b[n2] - b[n1]
        vec_mag.append(float(np.hypot(*(va - vb))))
        dist.append(float(np.hypot(*va) - np.hypot(*vb)))
    return (
        len(vec_mag),
        _rms(vec_mag),
        float(np.max(vec_mag)),
        _rms(dist),
    )


def vector_tables(meas: dict[str, dict]) -> None:
    for a, b in itertools.combinations(meas, 2):
        names = sorted(meas[a])
        print(f"\nPairwise vectors, no fit ({a} vs {b}), um:")
        print(
            f"  {'left out':<10}{'pairs':>6}{'vector RMS':>12}{'max':>8}{'dist RMS':>10}"
        )
        n, rms, mx, drms = vector_stats(meas[a], meas[b], names)
        print(f"  {'(none)':<10}{n:6d}{rms:12.2f}{mx:8.2f}{drms:10.2f}")
        for out in names:
            keep = [x for x in names if x != out]
            n, rms, mx, drms = vector_stats(meas[a], meas[b], keep)
            print(f"  {out:<10}{n:6d}{rms:12.2f}{mx:8.2f}{drms:10.2f}")


# --------------------------------------------------------------------------
# 5. Z
# --------------------------------------------------------------------------


def z_spread() -> None:
    zs = {k: _load_z_by_mark(p) for k, p in MEAS_FILES.items()}
    names = sorted(zs["meas1"])
    print("\nZ (focus height) per mark and spread over the three picks:")
    sds = []
    for n in names:
        v = [zs[k][n] for k in MEAS_FILES]
        sds.append(np.std(v, ddof=1))
        print(
            f"  {n}: "
            + "  ".join(f"{k}={zs[k][n]:.0f}" for k in MEAS_FILES)
            + f"   std={sds[-1]:.1f}"
        )
    print(f"  pooled Z std = {_rms(sds):.1f}")


# --------------------------------------------------------------------------
# 6. Previous measures (second data set), same statistics
# --------------------------------------------------------------------------


def _load_gen2(file: str):
    pts = parse_palmrobo(GEN2 / file)
    return {_mark_id(p.name): np.array([p.x, p.y]) for p in pts[:N_FID_GEN2]}


def previous_measures() -> list[tuple[str, int, float, float, float]]:
    f40 = _load_gen2("slidepos1_obj40_ground_truth.txt")
    f63 = _load_gen2("slidepos1_obj63_ground_truth.txt")
    f3 = _load_gen2("slidepos3_obj40_instrument.txt")
    names = sorted(f40)
    rows = []
    for label, a, b, sign in (
        ("slide 1: 40x vs 63x (same mount, 2 objectives)", f40, f63, +1.0),
        ("slide 3 vs slide 1 40x (remount+rotate, Test A)", f3, f40, -1.0),
        ("slide 3 vs slide 1 63x (remount+rotate, Test B)", f3, f63, -1.0),
    ):
        n, rms, mx, drms = vector_stats(a, b, names, sign)
        rows.append((label, n, rms, mx, drms))
    return rows


def comparison(meas: dict[str, dict], pair_stats: dict) -> None:
    print("\n" + "=" * 78)
    print("COMPARISON with previous measures (5 cross fiducials, same statistics)")
    print("=" * 78)
    print(f"  {'comparison':<52}{'pairs':>6}{'vecRMS':>8}{'vecMax':>8}{'distRMS':>9}")
    for a, b in itertools.combinations(meas, 2):
        n, rms, mx, drms = vector_stats(meas[a], meas[b], sorted(meas[a]))
        label = f"NEW: same mount, repeat pick ({a} vs {b})"
        print(f"  {label:<52}{n:6d}{rms:8.2f}{mx:8.2f}{drms:9.2f}")
    for label, n, rms, mx, drms in previous_measures():
        print(f"  {label:<52}{n:6d}{rms:8.2f}{mx:8.2f}{drms:9.2f}")

    # Raw per-mark shift of the five fiducials between 40x and 63x at slide
    # 1 (previous data), as a constant-offset-vs-scatter comparison.
    f40 = _load_gen2("slidepos1_obj40_ground_truth.txt")
    f63 = _load_gen2("slidepos1_obj63_ground_truth.txt")
    names = sorted(f40)
    diffs = np.array([f63[n] - f40[n] for n in names])
    print("\nPrevious: slide 1, raw 63x minus 40x shift of the 5 fiducials:")
    group_stats(diffs, "previous: 63x - 40x, 5 cross fiducials")

    # What independent per-mark noise would predict for the pairwise-vector
    # RMS. A vector between two marks has per-coordinate noise sqrt(2)*sigma
    # in one session; the difference of that vector between two sessions has
    # per-coordinate std 2*sigma, so the 2-D RMS is 2*sigma*sqrt(2).
    # A session-wide common shift cancels in a vector, so the sigma that
    # applies is the one with the session shift REMOVED (estimate b), not
    # the raw one (estimate a), which includes the shift.
    s_raw, s_clean = pooled_sigma_quiet(meas)
    print("\nConsistency check (predicted pairwise-vector RMS = 2*sqrt(2)*sigma):")
    print(
        f"  sigma (a) raw, incl. session shift  = {s_raw:.3f} -> predicts"
        f" {2 * s_raw * math.sqrt(2):.2f} um  (shift cancels in vectors, so this"
        f" over-predicts)"
    )
    print(
        f"  sigma (b) session shift removed     = {s_clean:.3f} -> predicts"
        f" {2 * s_clean * math.sqrt(2):.2f} um  (compare with the observed"
        f" 1.2-1.5 um above)"
    )


def pooled_sigma_quiet(meas: dict[str, dict]) -> tuple[float, float]:
    """(raw sigma incl. session shift, sigma with session shift removed)."""
    labels = list(meas)
    names = sorted(meas[labels[0]])
    arr = np.array([[meas[k][n] for n in names] for k in labels])  # (k, m, 2)
    k, m, _ = arr.shape
    raw = math.sqrt(float(arr.var(axis=0, ddof=1).mean()))
    resid = (
        arr
        - arr.mean(axis=1, keepdims=True)
        - arr.mean(axis=0, keepdims=True)
        + arr.mean(axis=(0, 1), keepdims=True)
    )
    clean = math.sqrt(float((resid**2).sum() / ((k - 1) * (m - 1) * 2)))
    return raw, clean


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> None:
    meas = {k: _load_by_mark(p) for k, p in MEAS_FILES.items()}

    print("=" * 78)
    print("REPEAT-PICK NOISE: three measurements of the same 5 fiducials, one mounting")
    print("Raw coordinates, matched by mark name, no fit, no transform")
    print("=" * 78)
    check_roi_file_fiducials(meas["meas3"])
    per_mark_spread(meas)
    pair_stats = pairwise_differences(meas)
    pooled_sigma(meas)
    vector_tables(meas)
    z_spread()
    comparison(meas, pair_stats)


if __name__ == "__main__":
    main()
