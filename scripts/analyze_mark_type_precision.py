"""Does mark type (cross / circle centre / square lower-left corner) change
how precisely a point can be located?  Two analyses that do NOT involve the
mis-picked slidepos3 square_LL corner.

Analysis 1 (new data set, slide position 1 only):
    The same physical marks were measured twice, once at 40x and once at
    63x (test_input_files/generated_2/). For every point the 63x-minus-40x
    shift is computed for three mark types: fiducial (cross), ROI
    circle_center, ROI square_LL. Each shift is a combination of
      (a) a real objective-to-objective offset that is common to nearby
          points, and
      (b) the point-to-point measurement scatter we want to compare.
    The COMMON part is estimated by the mean shift over all 17 points and
    removed (reported both raw and with the common shift removed), so the
    scatter around that common shift is the comparison of interest.
    Per-point (dx, dy) tables, per-group mean and scatter are printed.

Analysis 2 (old data set, slide position 2 vs slide position 1):
    From test_input_files/generated_qc_runs/roi_registration_accuracy.csv
    (written by scripts/analyze_roi_registration_accuracy.py): the ROI
    registration residual (transformed slidepos2 ROI vs slidepos1 ROI) for
    circle_center versus square_LL. slidepos2 has no mirror/rotation
    problem for square_LL (the old README documents that only slidepos3
    is affected). Values are split by the FIDUCIAL pattern used to build
    the transform (cross vs circle), since that is what the old study
    varied.

Outputs (test_input_files/generated_qc_runs/):
    mark_type_objective_shift.csv
    mark_type_objective_shift_swarm.png
    mark_type_slidepos2_roi_swarm.png

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_mark_type_precision.py
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
GEN2 = REPO_ROOT / "test_input_files" / "generated_2"
QC_DIR = REPO_ROOT / "test_input_files" / "generated_qc_runs"
OLD_ROI_CSV = QC_DIR / "roi_registration_accuracy.csv"
OUT_CSV = QC_DIR / "mark_type_objective_shift.csv"
OUT_PNG_1 = QC_DIR / "mark_type_objective_shift_swarm.png"
OUT_PNG_2 = QC_DIR / "mark_type_slidepos2_roi_swarm.png"

N_FID = 5
GROUPS = [
    ("fiducial", "Fiducial\n(cross)", "steelblue"),
    ("circle_center", "ROI\ncircle_center", "seagreen"),
    ("square_LL", "ROI\nsquare_LL", "darkorange"),
]


def _group(name: str) -> str:
    if "circle_center" in name:
        return "circle_center"
    if "square_LL" in name:
        return "square_LL"
    return "fiducial"


def _mean_vec(vs):
    return np.mean(vs, axis=0)


def _scatter(vs):
    """RMS distance of each shift from the group's own mean shift."""
    m = _mean_vec(vs)
    return float(np.sqrt(np.mean([np.sum((v - m) ** 2) for v in vs])))


def analysis_1() -> list[dict]:
    p40 = parse_palmrobo(GEN2 / "slidepos1_obj40_ground_truth.txt")
    p63 = parse_palmrobo(GEN2 / "slidepos1_obj63_ground_truth.txt")
    d40 = {p.name: np.array([p.x, p.y]) for p in p40}
    d63 = {p.name: np.array([p.x, p.y]) for p in p63}
    assert d40.keys() == d63.keys()

    rows = []
    for name in d40:
        s = d63[name] - d40[name]
        rows.append(
            {
                "name": name,
                "group": _group(name),
                "dx": float(s[0]),
                "dy": float(s[1]),
            }
        )

    all_shifts = np.array([[r["dx"], r["dy"]] for r in rows])
    common = all_shifts.mean(axis=0)
    for r in rows:
        r["dx_rel"] = r["dx"] - common[0]
        r["dy_rel"] = r["dy"] - common[1]
        r["raw_mag"] = float(np.hypot(r["dx"], r["dy"]))
        r["rel_mag"] = float(np.hypot(r["dx_rel"], r["dy_rel"]))

    print("=" * 78)
    print("ANALYSIS 1: slide one, 63x minus 40x shift of the SAME physical points (um)")
    print("=" * 78)
    print(
        f"Common shift (mean over all {len(rows)} points): ({common[0]:+.2f}, {common[1]:+.2f})\n"
    )
    print(
        f"{'point':<26}{'group':<15}{'dx':>7}{'dy':>7}{'|raw|':>7}   {'dx-common':>10}{'dy-common':>10}{'|rel|':>7}"
    )
    for r in rows:
        print(
            f"{r['name']:<26}{r['group']:<15}{r['dx']:>7.2f}{r['dy']:>7.2f}{r['raw_mag']:>7.2f}"
            f"   {r['dx_rel']:>10.2f}{r['dy_rel']:>10.2f}{r['rel_mag']:>7.2f}"
        )

    print("\nPer-group summary")
    print(
        f"{'group':<15}{'n':>3}{'mean dx':>9}{'mean dy':>9}{'mean |raw|':>12}{'scatter about group mean':>26}{'mean |rel|':>12}"
    )
    for key, _label, _c in GROUPS:
        g = [r for r in rows if r["group"] == key]
        vs = [np.array([r["dx"], r["dy"]]) for r in g]
        m = _mean_vec(vs)
        print(
            f"{key:<15}{len(g):>3}{m[0]:>9.2f}{m[1]:>9.2f}"
            f"{statistics.mean(r['raw_mag'] for r in g):>12.2f}"
            f"{_scatter(vs):>26.2f}"
            f"{statistics.mean(r['rel_mag'] for r in g):>12.2f}"
        )
    print(
        "\n('scatter about group mean' = RMS distance of each shift from its own group's mean;\n"
        " it removes any offset shared by the whole group and is the cleanest precision estimate.\n"
        " With n=4-5 per group it is itself uncertain by roughly +/-35%.)"
    )

    with OUT_CSV.open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "name",
                "group",
                "dx",
                "dy",
                "raw_mag",
                "dx_rel",
                "dy_rel",
                "rel_mag",
            ],
        )
        w.writeheader()
        w.writerows(rows)

    # ---- plot
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.2))
    rng = np.random.default_rng(seed=0)
    panels = [
        ("raw_mag", "Raw 63x-minus-40x shift magnitude (um)", None),
        ("dx", "dx of shift (um)", 0.0),
        ("dy", "dy of shift (um)", 0.0),
    ]
    for ax, (field, ylabel, zero) in zip(axes, panels):
        for i, (key, label, color) in enumerate(GROUPS):
            vals = [r[field] for r in rows if r["group"] == key]
            jit = rng.uniform(-0.08, 0.08, size=len(vals))
            ax.scatter(
                np.full(len(vals), i) + jit,
                vals,
                s=55,
                alpha=0.85,
                color=color,
                edgecolors="black",
                linewidths=0.5,
                zorder=3,
            )
            ax.hlines(
                statistics.mean(vals),
                i - 0.25,
                i + 0.25,
                colors="black",
                linewidth=1.8,
                zorder=4,
            )
        if zero is not None:
            ax.axhline(zero, color="gray", linewidth=0.8, zorder=1)
        ax.set_xticks(range(len(GROUPS)))
        ax.set_xticklabels([g[1] for g in GROUPS], fontsize=9)
        ax.set_xlim(-0.6, len(GROUPS) - 0.4)
        ax.set_ylabel(ylabel)
        ax.grid(True, axis="y", linewidth=0.3, alpha=0.5)
    fig.suptitle(
        "Slide one: same physical points measured at 63x and 40x\n"
        "(each dot = one point; black tick = group mean)",
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(OUT_PNG_1, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return rows


def analysis_2() -> None:
    with OLD_ROI_CSV.open() as f:
        data = [r for r in csv.DictReader(f) if r["slide_position"] == "slidepos2"]
    assert data, "no slidepos2 rows found"

    panels = [
        ("cross_center", "Transform built from\ncross-mark fiducials"),
        ("circle_center", "Transform built from\ncircle-mark fiducials"),
    ]
    marks = [
        ("circle_center", "ROI\ncircle_center", "seagreen"),
        ("square_LL", "ROI\nsquare_LL", "darkorange"),
    ]

    print("\n" + "=" * 78)
    print(
        "ANALYSIS 2: old data set, slidepos2 vs slidepos1, ROI registration residual (um)"
    )
    print("=" * 78)
    print(
        f"{'fiducial pattern':<16}{'mark':<15}{'n':>3}{'mean':>8}{'min':>7}{'max':>7}"
    )
    fig, axes = plt.subplots(1, 2, figsize=(9, 5.2), sharey=True)
    rng = np.random.default_rng(seed=0)
    ymax = 0.0
    for ax, (pattern, title) in zip(axes, panels):
        for i, (mark, label, color) in enumerate(marks):
            vals = [
                float(r["roi_registration_residual_um"])
                for r in data
                if r["pattern"] == pattern and mark in r["roi_target"]
            ]
            ymax = max(ymax, max(vals))
            print(
                f"{pattern:<16}{mark:<15}{len(vals):>3}{statistics.mean(vals):>8.2f}{min(vals):>7.2f}{max(vals):>7.2f}"
            )
            jit = rng.uniform(-0.08, 0.08, size=len(vals))
            ax.scatter(
                np.full(len(vals), i) + jit,
                vals,
                s=60,
                alpha=0.85,
                color=color,
                edgecolors="black",
                linewidths=0.5,
                zorder=3,
            )
            ax.hlines(
                statistics.mean(vals),
                i - 0.25,
                i + 0.25,
                colors="black",
                linewidth=1.8,
                zorder=4,
            )
        ax.set_xticks(range(len(marks)))
        ax.set_xticklabels([m[1] for m in marks])
        ax.set_xlim(-0.6, len(marks) - 0.4)
        ax.set_title(title, fontsize=10)
        ax.grid(True, axis="y", linewidth=0.3, alpha=0.5)
    for ax in axes:
        ax.set_ylim(0, ymax * 1.2)
    axes[0].set_ylabel("ROI registration residual (um)")

    # Pairwise per-ROI comparison (same ROI, both mark types)
    print("\nPer-ROI paired values (circle_center vs square_LL), um:")
    print(
        f"{'fiducial pattern':<16}{'ROI':<6}{'circle':>8}{'square_LL':>11}{'square-circle':>15}"
    )
    diffs = []
    for pattern, _ in panels:
        for i in range(4):
            c = [
                float(r["roi_registration_residual_um"])
                for r in data
                if r["pattern"] == pattern
                and r["roi_target"] == f"ROI_{i}_circle_center"
            ]
            s = [
                float(r["roi_registration_residual_um"])
                for r in data
                if r["pattern"] == pattern and r["roi_target"] == f"ROI_{i}_square_LL"
            ]
            if c and s:
                diffs.append(s[0] - c[0])
                print(f"{pattern:<16}{i:<6}{c[0]:>8.2f}{s[0]:>11.2f}{s[0]-c[0]:>15.2f}")
    print(
        f"\nmean (square_LL - circle_center) = {statistics.mean(diffs):+.2f} um over {len(diffs)} pairs; "
        f"square_LL smaller in {sum(d < 0 for d in diffs)} of {len(diffs)}"
    )
    fig.suptitle(
        "Old data set: slidepos2 ROI registration residual by mark type\n"
        "(each dot = one ROI point; black tick = mean)",
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(OUT_PNG_2, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    QC_DIR.mkdir(parents=True, exist_ok=True)
    analysis_1()
    analysis_2()
    for p in (OUT_CSV, OUT_PNG_1, OUT_PNG_2):
        print(f"Wrote {p.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
