"""Build the final calibration-study summary report:
test_input_files/generated_qc_runs/calibration_study_summary.md
plus a combined appendix PDF (best/worst-case plots).

Scope, per explicit user direction after reviewing the full set of
findings in test_input_files/generated/README.md: this summary is
TIGHTLY FOCUSED on the two real calibration-study questions --

  1. Pattern comparison (cross_center vs. circle_center) -- at matching
     objective, is one pattern more precise than the other?
  2. Etching-objective comparison (10X vs. 40X vs. 63X) -- once the
     pattern/objective confound is removed, which objective gives the
     best real slide-repositioning precision?

-- using ONLY the genuinely informative, deconfounded
`matched-pattern-objective` rows (slidepos2/slidepos3 vs. the matching
slidepos1 reference; the 12 trivial slidepos1-vs-slidepos1
self-comparisons are excluded per the user's own correction). The
etching-mark-scatter / "why the test design needed fixing" material
already documented in the generated README is explicitly OUT OF SCOPE
for this summary -- it was design verification, not a calibration-study
conclusion, per direct user feedback.

The ROI-measuring-objective directional-bias finding (10x vs. 63x, ~6.6um
Southwest-consistent offset) is INCLUDED, flagged by the user as
interesting/actionable since the objective used is always known and so
this bias could in principle be systematically corrected.

Also includes a combined, 2-case (best + worst full-fit RMS, 3 pages
each = 6 pages total) appendix PDF built from the already-generated
per-file `preview_plots.pdf` outputs, so the reader can see the actual
constellation/residuals/targets plots for the best- and worst-performing
real conditions without having to open all 21 individual PDFs.

Usage (run AFTER scripts/run_preview_qc_batch.py --reference-mode
matched-pattern-objective and scripts/analyze_roi_measuring_objective.py
have both been run at least once):
    conda run -n lmd-fiducial-matching python scripts/build_calibration_summary.py
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from pypdf import PdfReader, PdfWriter

REPO_ROOT = Path(__file__).resolve().parent.parent
QC_RUNS_ROOT = REPO_ROOT / "test_input_files" / "generated_qc_runs"
PREVIEW_SUMMARY_CSV = QC_RUNS_ROOT / "preview_summary_matched-pattern-objective.csv"
ROI_COMPARISON_CSV = QC_RUNS_ROOT / "roi_measuring_objective_comparison.csv"
ROI_REGISTRATION_ACCURACY_CSV = QC_RUNS_ROOT / "roi_registration_accuracy.csv"
PREVIEW_RUNS_DIR = QC_RUNS_ROOT / "preview" / "matched-pattern-objective"
OUTPUT_MD = QC_RUNS_ROOT / "calibration_study_summary.md"
OUTPUT_APPENDIX_PDF = QC_RUNS_ROOT / "calibration_study_best_worst_appendix.pdf"

CAVEAT = (
    "**IDEALIZED-DATA CAVEAT**: all numbers below come from the SAME "
    "physical slide, re-measured by the SAME technician who originally "
    "created the fiducials, using LMD-class measurement equipment -- not "
    "a genuine different non-LMD instrument. These numbers reflect "
    "minimal, best-case same-technician/same-equipment variability, NOT "
    "the real-world cross-instrument/cross-operator variability this "
    "tool is ultimately designed to handle (which has not yet been "
    "characterized -- see the main project plan's Section 5 and "
    "PROGRESS.md's placeholder-thresholds notes)."
)


def _load_preview_rows() -> list[dict]:
    with PREVIEW_SUMMARY_CSV.open() as f:
        rows = list(csv.DictReader(f))
    # Exclude the trivial slidepos1-vs-slidepos1 self-comparisons --
    # these are not independent measurements (see README correction 2)
    # and carry no real precision information.
    return [r for r in rows if r["is_trivial_self_comparison"] == "False"]


def _load_roi_rows() -> list[dict]:
    with ROI_COMPARISON_CSV.open() as f:
        return list(csv.DictReader(f))


def _load_roi_registration_accuracy_rows() -> list[dict]:
    with ROI_REGISTRATION_ACCURACY_CSV.open() as f:
        return list(csv.DictReader(f))


def _format_pattern(p: str) -> str:
    return {"cross_center": "cross", "circle_center": "circle"}[p]


def _build_pattern_vs_objective_table(rows: list[dict]) -> str:
    """Aggregate full-fit RMS table: one row per (slide position,
    pattern, objective[, variant]), the primary comparison this summary
    exists to answer.
    """
    lines = [
        "| Slide position | Pattern | Objective | Full-fit RMS (µm) |",
        "|---|---|---|---|",
    ]
    # Sort for a stable, readable order: slide position, then pattern,
    # then objective.
    def _sort_key(r: dict) -> tuple:
        return (r["slide_position"], r["pattern"], r["objective"], r["mislabel_variant"])

    for r in sorted(rows, key=_sort_key):
        pattern = _format_pattern(r["pattern"])
        objective = r["objective"]
        if r["mislabel_variant"]:
            objective = f"{objective} ({r['mislabel_variant']})"
        lines.append(
            f"| {r['slide_position']} | {pattern} | {objective} | "
            f"{float(r['full_fit_rms']):.2f} |"
        )
    return "\n".join(lines)


def _pattern_objective_stats(rows: list[dict]) -> list[tuple]:
    """Shared computation behind the pattern/objective summary table AND
    its PNG render: one tuple per (pattern, objective) combination,
    carrying BOTH the sample count (n) and the number of DISTINCT slide
    positions backing it -- the latter is critical context the original
    table was missing (per direct user challenge during review): the 63X
    rows all come from slidepos3 ONLY (slidepos2 has no 63X fiducial data
    at all), so "63X is worse" is CONFOUNDED with "slidepos3 happens to
    be a harder case to register" -- these cannot currently be
    disentangled from this dataset. The 40X rows, by contrast, genuinely
    span 2 independent slide positions (slidepos2 AND slidepos3), making
    40X the only objective with a even partially-controlled comparison.
    """
    by_pattern_objective: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        by_pattern_objective.setdefault((r["pattern"], r["objective"]), []).append(r)

    out = []
    for (pattern, objective), group in sorted(by_pattern_objective.items()):
        vals = [float(r["full_fit_rms"]) for r in group]
        slide_positions = sorted({r["slide_position"] for r in group})
        out.append(
            (
                _format_pattern(pattern),
                objective,
                len(vals),
                len(slide_positions),
                ",".join(slide_positions),
                statistics.mean(vals),
            )
        )
    return out


def _build_pattern_summary_table(rows: list[dict]) -> str:
    """Per-pattern, per-objective MEAN full-fit RMS across whichever
    slide positions have data -- the direct "cross vs. circle" and
    "10X vs 40X vs 63X" answer tables. Now ALSO shows how many DISTINCT
    slide positions back each row (see _pattern_objective_stats'
    docstring for why this matters -- the 63X rows are confounded with
    slide position 3 specifically).
    """
    lines = [
        "| Pattern | Objective | n | Slide position(s) | Mean full-fit RMS (µm) |",
        "|---|---|---|---|---|",
    ]
    for pattern, objective, n, n_slidepos, slidepos_str, mean in _pattern_objective_stats(
        rows
    ):
        lines.append(
            f"| {pattern} | {objective} | {n} | {slidepos_str} | {mean:.2f} |"
        )
    return "\n".join(lines)


def _build_per_fiducial_appendix_table(rows: list[dict]) -> str:
    """Secondary/appendix table: per-fiducial residuals for every
    non-trivial row, per user direction ("aggregate RMS in the main
    table, per-fiducial breakdowns available as a secondary table").
    """
    lines = [
        "| Filename | M0 | M1 | M2 | M3 | M4 |",
        "|---|---|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda r: r["filename"]):
        residual_cols = [k for k in r if k.startswith("residual_")]
        # Map residual_M0_..._XXX -> M0, etc. (column names carry the
        # fiducial's full name, e.g. residual_M0_circle_center_63X).
        by_marker: dict[str, float] = {}
        for col in residual_cols:
            if r[col] in ("", None):
                continue
            marker = col.split("_")[1]  # residual_M0_... -> "M0"
            by_marker[marker] = float(r[col])
        values = [
            f"{by_marker[m]:.2f}" if m in by_marker else "–"
            for m in ("M0", "M1", "M2", "M3", "M4")
        ]
        lines.append(f"| {r['filename']} | " + " | ".join(values) + " |")
    return "\n".join(lines)


def _build_roi_table(roi_rows: list[dict]) -> str:
    """The ROI-measuring-objective directional-bias table (10x vs 63x),
    shown once (identical across all 6 pattern/objective combinations,
    per the README's explanation) -- includes the (dx, dy) vector, which
    the user specifically flagged as interesting/potentially correctable.
    """
    first_pattern = roi_rows[0]["pattern"]
    first_objective = roi_rows[0]["objective"]
    filtered = [
        r
        for r in roi_rows
        if r["pattern"] == first_pattern and r["objective"] == first_objective
    ]
    lines = [
        "| ROI target | dx (63x − 10x), µm | dy (63x − 10x), µm | Distance, µm |",
        "|---|---|---|---|",
    ]
    for r in filtered:
        lines.append(
            f"| {r['roi_target']} | {float(r['dx_63x_minus_10x_um']):.2f} | "
            f"{float(r['dy_63x_minus_10x_um']):.2f} | {float(r['distance_um']):.2f} |"
        )
    dxs = [float(r["dx_63x_minus_10x_um"]) for r in filtered]
    dys = [float(r["dy_63x_minus_10x_um"]) for r in filtered]
    mean_dx, mean_dy = statistics.mean(dxs), statistics.mean(dys)
    std_dx = statistics.pstdev(dxs)
    std_dy = statistics.pstdev(dys)
    summary = (
        f"\n**Mean offset**: ({mean_dx:.2f}, {mean_dy:.2f}) µm "
        f"(stdev: {std_dx:.2f}, {std_dy:.2f} µm) — a consistent, "
        "Southwest-pointing directional bias across every ROI target, "
        "not random noise. Because the objective used is always known "
        "at measurement time, this bias is, in principle, a candidate "
        "for a fixed systematic correction.\n\n"
        "**LIMITATION — single measurement session, not yet replicated**: "
        "this comes from exactly ONE pair of measurement sessions (slide "
        "position 1's roi10x/roi63x files) -- the only place in this "
        "dataset with the same physical ROI targets measured at two "
        "objectives (slidepos2/slidepos3's ROI data is 63x-only). It is "
        "not yet confirmed whether this is a STABLE instrument property "
        "(would recur identically on repeat) or specific to that one "
        "session. See the generated README for the full discussion."
    )
    return "\n".join(lines) + summary


OUTPUT_ROI_BIAS_VECTOR_PLOT_PNG = QC_RUNS_ROOT / "calibration_study_roi_bias_vectors.png"
OUTPUT_ROI_REGISTRATION_ACCURACY_PLOT_PNG = (
    QC_RUNS_ROOT / "calibration_study_roi_registration_accuracy.png"
)


def _build_roi_bias_vector_plot(roi_rows: list[dict]) -> None:
    """2D scatter of the 8 (dx, dy) offset vectors (63x position minus
    10x position) for the ROI measuring-objective comparison. A plot
    makes the "consistent Southwest direction" claim visually obvious at
    a glance -- every arrow points the same way -- which a table of 8
    numbers does not convey nearly as directly.

    All 8 vectors cluster tightly together (within ~2-3 µm of each
    other), so per-point text labels overlap illegibly if placed at each
    arrow tip. Instead, sub-mark type (circle vs. square_LL) is encoded
    by marker shape/color with a legend, which stays fully readable
    regardless of how tightly the points cluster.
    """
    first_pattern = roi_rows[0]["pattern"]
    first_objective = roi_rows[0]["objective"]
    filtered = [
        r
        for r in roi_rows
        if r["pattern"] == first_pattern and r["objective"] == first_objective
    ]

    dxs = [float(r["dx_63x_minus_10x_um"]) for r in filtered]
    dys = [float(r["dy_63x_minus_10x_um"]) for r in filtered]
    is_circle = ["circle_center" in r["roi_target"] for r in filtered]
    mean_dx, mean_dy = statistics.mean(dxs), statistics.mean(dys)

    fig, ax = plt.subplots(figsize=(7, 7))
    ax.axhline(0, color="grey", linewidth=0.8, zorder=1)
    ax.axvline(0, color="grey", linewidth=0.8, zorder=1)

    for dx, dy in zip(dxs, dys):
        ax.annotate(
            "",
            xy=(dx, dy),
            xytext=(0, 0),
            arrowprops=dict(arrowstyle="->", color="lightsteelblue", lw=1, alpha=0.8),
            zorder=2,
        )

    circle_dx = [dx for dx, c in zip(dxs, is_circle) if c]
    circle_dy = [dy for dy, c in zip(dys, is_circle) if c]
    square_dx = [dx for dx, c in zip(dxs, is_circle) if not c]
    square_dy = [dy for dy, c in zip(dys, is_circle) if not c]
    ax.scatter(
        circle_dx, circle_dy, marker="o", s=70, color="steelblue",
        edgecolors="black", linewidths=0.6, zorder=3, label="circle_center ROI targets",
    )
    ax.scatter(
        square_dx, square_dy, marker="s", s=70, color="darkorange",
        edgecolors="black", linewidths=0.6, zorder=3, label="square_LL ROI targets",
    )

    ax.annotate(
        "",
        xy=(mean_dx, mean_dy),
        xytext=(0, 0),
        arrowprops=dict(arrowstyle="->", color="red", lw=3),
        zorder=4,
    )
    ax.scatter(
        [mean_dx], [mean_dy], marker="*", s=250, color="red",
        edgecolors="black", linewidths=0.8, zorder=5,
        label=f"mean ({mean_dx:.1f}, {mean_dy:.1f}) µm",
    )

    pad = max(abs(v) for v in dxs + dys) * 0.5
    ax.set_xlim(min(dxs) - pad, max(0, max(dxs)) + pad)
    ax.set_ylim(min(dys) - pad, max(0, max(dys)) + pad)
    ax.set_aspect("equal")
    ax.legend(loc="lower left", fontsize=9)
    ax.set_xlabel("dx = 63x position − 10x position (µm)")
    ax.set_ylabel("dy = 63x position − 10x position (µm)")
    ax.set_title(
        "ROI measuring-objective offset vectors (63x relative to 10x)\n"
        "Every arrow points the same direction (Southwest) — a\n"
        "consistent directional bias, not random scatter"
    )
    ax.grid(True, linewidth=0.3, alpha=0.5)
    fig.tight_layout()

    OUTPUT_ROI_BIAS_VECTOR_PLOT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_ROI_BIAS_VECTOR_PLOT_PNG, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _build_roi_registration_accuracy_plot(roi_accuracy_rows: list[dict]) -> None:
    """Strip/scatter plot of the Question 4 ROI registration residuals,
    grouped by (sub-mark type, slide position), on a LOG-scale y-axis.
    The square_LL/slidepos3 values (34-244 µm) are ~100x larger than
    every other group (sub-5 µm); a linear axis would crush all the
    "good" groups into an unreadable line at the bottom, so a log scale
    is used to make both the clean groups AND the slidepos3 issue
    visible on the same plot.
    """
    def _group_key(r: dict) -> str:
        submark = "circle" if "circle_center" in r["roi_target"] else "square_LL"
        return f"{submark}\n{r['slide_position']}"

    by_group: dict[str, list[float]] = {}
    for r in roi_accuracy_rows:
        by_group.setdefault(_group_key(r), []).append(
            float(r["roi_registration_residual_um"])
        )

    # Stable, readable ordering: circle groups first (by slide position),
    # then square_LL groups (by slide position) -- puts the contaminated
    # square_LL/slidepos3 group last, visually separated from the clean
    # groups.
    labels = sorted(by_group.keys(), key=lambda k: (not k.startswith("circle"), k))

    fig, ax = plt.subplots(figsize=(max(8, 1.4 * len(labels)), 5.5))
    rng = np.random.default_rng(seed=0)
    for i, label in enumerate(labels):
        values = by_group[label]
        jitter = rng.uniform(-0.12, 0.12, size=len(values))
        color = "crimson" if label.startswith("square_LL\nslidepos3") else "steelblue"
        ax.scatter(
            np.full(len(values), i) + jitter,
            values,
            s=40,
            alpha=0.75,
            color=color,
            edgecolors="black",
            linewidths=0.5,
            zorder=3,
        )
        mean_val = statistics.mean(values)
        ax.hlines(mean_val, i - 0.2, i + 0.2, colors="black", linewidth=2, zorder=4)

    ax.set_yscale("log")
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels)
    ax.set_ylabel("ROI registration residual (µm, log scale)")
    ax.set_xlabel("ROI sub-mark type, slide position")
    ax.set_title(
        "ROI registration accuracy: transformed ROI vs. ground-truth ROI\n"
        "(each dot = one ROI target; black tick = group mean; log y-axis\n"
        "since square_LL/slidepos3 is ~100x larger than every other group)"
    )
    ax.grid(True, axis="y", which="both", linewidth=0.3, alpha=0.5)
    fig.tight_layout()

    OUTPUT_ROI_REGISTRATION_ACCURACY_PLOT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_ROI_REGISTRATION_ACCURACY_PLOT_PNG, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _build_roi_registration_accuracy_table(rows: list[dict]) -> str:
    """The operationally-critical "how close will the LMD actually land
    on this ROI" metric, per direct user insistence during review -- see
    the generated README's "ROI registration accuracy" section for the
    full methodology and the real square_LL-at-slidepos3 finding this
    surfaced. Groups by (pattern, objective, roi_target's sub-mark type),
    EXCLUDING slidepos3's own known-contaminated square_LL rows from the
    headline mean (shown separately, clearly labeled, not silently
    dropped).
    """
    lines = [
        "| Test file | ROI target | Residual (µm) |",
        "|---|---|---|",
    ]
    for r in sorted(rows, key=lambda r: (r["test_file"], r["roi_target"])):
        lines.append(
            f"| {r['test_file']} | {r['roi_target']} | "
            f"{float(r['roi_registration_residual_um']):.2f} |"
        )
    return "\n".join(lines)


def _build_roi_registration_accuracy_summary(rows: list[dict]) -> str:
    circle_rows = [r for r in rows if "circle_center" in r["roi_target"]]
    square_clean = [
        r
        for r in rows
        if "square_LL" in r["roi_target"] and r["slide_position"] != "slidepos3"
    ]
    square_slidepos3 = [
        r
        for r in rows
        if "square_LL" in r["roi_target"] and r["slide_position"] == "slidepos3"
    ]

    circle_vals = [float(r["roi_registration_residual_um"]) for r in circle_rows]
    square_clean_vals = [
        float(r["roi_registration_residual_um"]) for r in square_clean
    ]
    square_sp3_vals = [
        float(r["roi_registration_residual_um"]) for r in square_slidepos3
    ]

    lines = [
        f"- **`circle_center` ROI targets** (n={len(circle_vals)}, all slide "
        f"positions): mean = **{statistics.mean(circle_vals):.2f} µm**, "
        f"range {min(circle_vals):.2f}–{max(circle_vals):.2f} µm -- "
        "accurate, as expected.",
        f"- **`square_LL` ROI targets, slide positions 1/2 only** "
        f"(n={len(square_clean_vals)}): mean = "
        f"**{statistics.mean(square_clean_vals):.2f} µm** -- ALSO accurate.",
        f"- **`square_LL` ROI targets, slide position 3 ONLY** "
        f"(n={len(square_sp3_vals)}): mean = "
        f"**{statistics.mean(square_sp3_vals):.2f} µm**, range "
        f"{min(square_sp3_vals):.2f}–{max(square_sp3_vals):.2f} µm -- a "
        "REAL, large, known data-quality issue (see explanation below), "
        "NOT a general square_LL precision problem.",
    ]
    return "\n".join(lines)


OUTPUT_STRIP_PLOT_PNG = QC_RUNS_ROOT / "calibration_study_residual_strip_plot.png"


def _condition_label(r: dict) -> str:
    """Build the x-axis condition label for a given (non-trivial) row,
    e.g. "cross\n10X" or "circle\n63X(A)" -- pattern + objective is the
    primary grouping the user asked for ("10X vs 10X, 40X vs 40X, cross
    vs circle, and so on"); the mislabeled-row variant suffix is appended
    only when present, so variantA/variantB show as distinct conditions.
    """
    label = f"{_format_pattern(r['pattern'])}\n{r['objective']}"
    if r["mislabel_variant"]:
        suffix = "A" if r["mislabel_variant"] == "variantA" else "B"
        label += f"({suffix})"
    return label


def _build_residual_strip_plot(rows: list[dict]) -> None:
    """Strip/swarm-style plot: one x-axis "condition" (pattern x
    objective[, mislabeled-row variant]) per the non-trivial comparisons,
    with every individual per-FIDUCIAL residual (not just the aggregate
    RMS) plotted as its own jittered dot along that condition's x
    position -- per explicit user request for "a violin-plot-like view...
    multiple dots for each condition."

    A true violin plot needs more samples per group to be meaningful than
    this dataset has (5-10 points per condition); a jittered strip/swarm
    plot shows every individual data point directly instead, which is
    more honest at this sample size while still conveying the same
    "distribution per condition, side by side" comparison the user asked
    for. The aggregate mean (red horizontal tick) is overlaid per
    condition for a quick visual summary.
    """
    # Group ALL per-fiducial residual values (not just the aggregate RMS)
    # by condition label, preserving insertion/sort order for a stable,
    # readable x-axis ordering (circle objectives first, then cross,
    # ordered 10X/40X/63X within each, matching the summary tables above).
    by_condition: dict[str, list[float]] = {}
    for r in sorted(
        rows,
        key=lambda r: (r["pattern"], r["objective"], r["mislabel_variant"]),
    ):
        label = _condition_label(r)
        values = [
            float(r[k])
            for k in r
            if k.startswith("residual_") and r[k] not in ("", None)
        ]
        by_condition.setdefault(label, []).extend(values)

    labels = list(by_condition.keys())
    fig, ax = plt.subplots(figsize=(max(8, 1.2 * len(labels)), 5))

    rng = np.random.default_rng(seed=0)  # deterministic jitter, reproducible plot
    for i, label in enumerate(labels):
        values = by_condition[label]
        jitter = rng.uniform(-0.12, 0.12, size=len(values))
        ax.scatter(
            np.full(len(values), i) + jitter,
            values,
            s=40,
            alpha=0.75,
            edgecolors="black",
            linewidths=0.5,
            zorder=3,
        )
        mean_val = statistics.mean(values)
        ax.hlines(
            mean_val, i - 0.2, i + 0.2, colors="red", linewidth=2, zorder=4
        )

    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels)
    ax.set_ylabel("Per-fiducial full-fit residual (µm)")
    ax.set_xlabel("Condition (pattern, etching objective)")
    ax.set_title(
        "Per-fiducial residuals by condition\n"
        "(each dot = one fiducial's residual; red tick = condition mean)"
    )
    ax.grid(True, axis="y", linewidth=0.3, alpha=0.5)
    fig.tight_layout()

    OUTPUT_STRIP_PLOT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_STRIP_PLOT_PNG, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _build_appendix_pdf(best_filename: str, worst_filename: str) -> None:
    """Merge the already-generated 3-page preview_plots.pdf for the
    best- and worst-performing real conditions into one 6-page combined
    PDF, per user direction (don't show all 21, just best/worst).
    """
    writer = PdfWriter()
    for label, filename in [("BEST", best_filename), ("WORST", worst_filename)]:
        stem = Path(filename).stem
        pdf_path = PREVIEW_RUNS_DIR / stem / "preview_plots.pdf"
        if not pdf_path.exists():
            raise RuntimeError(f"Expected plots PDF not found: {pdf_path}")
        reader = PdfReader(pdf_path)
        for page in reader.pages:
            writer.add_page(page)
    OUTPUT_APPENDIX_PDF.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_APPENDIX_PDF.open("wb") as f:
        writer.write(f)


def main() -> None:
    rows = _load_preview_rows()
    roi_rows = _load_roi_rows()
    roi_accuracy_rows = _load_roi_registration_accuracy_rows()

    best = min(rows, key=lambda r: float(r["full_fit_rms"]))
    worst = max(rows, key=lambda r: float(r["full_fit_rms"]))

    _build_appendix_pdf(best["filename"], worst["filename"])
    _build_residual_strip_plot(rows)
    _build_roi_bias_vector_plot(roi_rows)
    _build_roi_registration_accuracy_plot(roi_accuracy_rows)

    cross_mean = statistics.mean(
        float(r["full_fit_rms"]) for r in rows if r["pattern"] == "cross_center"
    )
    circle_mean = statistics.mean(
        float(r["full_fit_rms"]) for r in rows if r["pattern"] == "circle_center"
    )
    ratio = circle_mean / cross_mean

    sections = []
    sections.append("# Fiducial-Marking Calibration Study — Summary\n")
    sections.append(CAVEAT + "\n")
    sections.append(
        "This summary answers the study's two core questions using ONLY "
        "genuinely independent remeasurement data (slidepos2/slidepos3 "
        "vs. the matching slidepos1 reference, same pattern AND same "
        "etching objective) — the 12 trivial slidepos1-vs-slidepos1 "
        "self-comparisons are excluded (see "
        "`test_input_files/generated/README.md` for the full "
        "methodology and design-correction history behind this "
        "exclusion)."
    )

    sections.append("\n## Key Conclusions\n")
    sections.append(
        f"- **Cross marks are more precise than circle marks.** Averaged "
        f"across all matching conditions, `cross_center` fiducials "
        f"produced a lower registration residual than `circle_center` "
        f"fiducials ({cross_mean:.2f} µm vs. {circle_mean:.2f} µm — "
        f"circle's error is about {ratio:.1f}x larger). This held true "
        f"at every objective we could compare directly (see table below).\n"
    )
    sections.append(
        "- **63X-etched fiducials showed the highest residuals of the "
        "three objectives tested — but this is CONFOUNDED with slide "
        "position and should NOT yet be read as \"63X is a worse "
        "objective.\"** All of this dataset's 63X (and 10X) fiducial data "
        "comes from slide position 3 ONLY — slide position 2 has no 10X or "
        "63X fiducial data at all (only 40X). This means we cannot "
        "currently tell whether the higher 63X residual reflects the "
        "etching objective itself, or simply that slide position 3 "
        "(the mirrored/rotated mounting) happens to be a harder case to "
        "register than slide position 2. Only 40X has a genuinely "
        "controlled comparison, spanning BOTH slide positions 2 and 3 "
        "independently (0.56–0.71 µm for cross, 0.71–0.96 µm for circle) "
        "— and within just that controlled comparison, 40X looks "
        "consistently good for both patterns. Resolving the 63X/10X "
        "question would require slide-position-2 data at those "
        "objectives, which this dataset does not have.\n"
    )
    sections.append(
        "- **Switching the measuring objective (10x vs. 63x) on the "
        "non-LMD instrument introduces a small, but CONSISTENT, "
        "directional error of about 6.6 µm — based on one measurement "
        "session, not yet replicated.** Every single ROI target checked "
        "(8 of 8) shifted in the SAME direction — down and to the left "
        "(Southwest) — when switching from a 10x to a 63x objective, not "
        "in random/scattered directions. This came from the ONLY place "
        "in the dataset with the same physical targets measured at both "
        "objectives (slide position 1); slide positions 2/3 only have 63x "
        "ROI data, so this specific bias has not yet been independently "
        "confirmed to recur on a second measurement session. If it does "
        "hold up on repeat, it would be a predictable, systematic bias "
        "correctable with a fixed offset, rather than unavoidable noise.\n"
    )
    sections.append("\n## Question 1 & 2: Pattern (cross vs. circle) and etching-objective (10X/40X/63X) comparison\n")
    sections.append(
        "Mean full-fit RMS residual, per pattern and etching objective "
        "(averaged across whichever slide positions have data for that "
        "combination). The \"Slide position(s)\" column shows exactly "
        "which slide position(s) back each row -- note 10X and 63X are "
        "each backed by slidepos3 ONLY, while 40X is the only row backed "
        "by two independent slide positions (see the confound note below "
        "the table):\n"
    )
    sections.append(_build_pattern_summary_table(rows))
    sections.append(
        "\n**Conclusion**: `cross_center` achieves a lower residual than "
        "`circle_center` at every matching objective -- this comparison "
        "IS controlled for slide position (both patterns are tested at "
        "the same slide positions for a given objective) and is a solid "
        "finding. The 10X-vs-40X-vs-63X comparison is LESS solid: 10X and "
        "63X are each backed by slide position 3 only, so the higher 63X "
        "residual is CONFOUNDED with slide position 3 potentially being a "
        "harder case to register in general (it is the "
        "mirrored/rotated mounting) -- we cannot currently separate "
        "\"63X is a worse objective\" from \"slide position 3 is harder\" "
        "with this dataset. Only 40X spans two independent slide "
        "positions (slidepos2 AND slidepos3) and performs consistently "
        "well across both.\n"
    )

    sections.append(
        f"\n### Residual distribution by condition\n\n"
        f"Every individual fiducial's residual (not just the aggregate "
        f"RMS), plotted per condition "
        f"(pattern × etching objective[, mislabeled-row variant]):\n\n"
        f"![Residual strip plot by condition]({OUTPUT_STRIP_PLOT_PNG.name})\n"
    )

    sections.append("\n## All individual data points (aggregate RMS per file)\n")
    sections.append(_build_pattern_vs_objective_table(rows))

    sections.append(
        "\n## Appendix A — Per-fiducial residual breakdown (FIDUCIAL comparisons only, NOT ROI/target data)\n"
    )
    sections.append(
        "Individual fiducial residuals (µm) underlying each aggregate "
        "RMS value above:\n"
    )
    sections.append(_build_per_fiducial_appendix_table(rows))

    sections.append(
        "\n## Question 3: ROI measuring-objective bias (10x vs. 63x on the non-LMD instrument) — ROI/TARGET DATA ONLY, NOT FIDUCIALS\n"
    )
    sections.append(
        "This section is COMPLETELY SEPARATE from the fiducial tables "
        "above — it uses ROI/target rows exclusively, never fiducial "
        "rows. The dataset's one genuine measuring-objective-precision "
        "comparison (slide position 1 only; see the generated README for "
        "why the fiducial `_10X`/`_40X`/`_63X` labels do NOT answer this "
        "question — they encode ETCHING objective, and every fiducial's "
        "real measuring objective is always 40x). All 4 ROIs' 2 sub-marks "
        "(8 targets) show the SAME directional bias:\n"
    )
    sections.append(_build_roi_table(roi_rows))
    sections.append(
        "\n### Offset vectors (visual)\n\n"
        "Each arrow below shows one ROI target's (dx, dy) shift when "
        "switching from a 10x to a 63x objective; the thick red arrow "
        "is the mean of all 8. Every individual arrow points the same "
        "direction (Southwest), which is the clearest way to see that "
        "this is a consistent directional bias rather than random "
        "scatter:\n\n"
        f"![ROI measuring-objective offset vectors]({OUTPUT_ROI_BIAS_VECTOR_PLOT_PNG.name})\n"
    )
    sections.append(
        "\n**Methodology note, verified directly (not assumed):** the "
        "roi10x/roi63x pair being compared here shares byte-identical "
        "fiducials, so the two files' independently-fitted affine "
        "transforms are effectively the same transform. Directly "
        "comparing the RAW, untransformed roi10x/roi63x coordinates (no "
        "affine fit applied at all) gives the IDENTICAL per-target (dx, "
        "dy) values shown above (e.g. ROI_0_circle_center: raw (-7.70, "
        "-2.50) µm vs. transformed (-7.70, -2.50) µm). In other words, "
        "the -6.0/-2.8 µm offset above comes directly from the "
        "underlying raw measurements themselves, not from any artifact "
        "introduced by the affine-transform step — the transform is "
        "methodologically correct and consistent with the rest of this "
        "pipeline, but is not doing meaningful work to produce this "
        "particular number. See the generated README's "
        "\"Follow-up verification\" note for the full explanation.\n"
    )

    sections.append(
        "\n## Question 4: ROI registration accuracy — the real \"how close will the LMD actually land\" metric\n"
    )
    sections.append(
        "The most operationally important number this study can produce, "
        "per direct user direction: not just how well the FIDUCIALS "
        "themselves fit, but how close a TRANSFORMED ROI coordinate "
        "lands relative to that ROI's own independently-measured "
        "position. Slide position 1's other-instrument files serve as "
        "ground truth (they contain real measurements of BOTH the "
        "fiducials and the ROIs); each slidepos2/slidepos3 test file's "
        "own fiducials are used to fit the transform, which is then "
        "applied to that file's own ROI coordinates and compared against "
        "the matching slidepos1 ground-truth ROI measurement.\n"
    )
    sections.append(_build_roi_registration_accuracy_summary(roi_accuracy_rows))
    sections.append(
        "\n### Residual distribution (visual, log scale)\n\n"
        "Each dot is one ROI target's registration residual, grouped by "
        "sub-mark type and slide position. A LOG scale is used because "
        "the `square_LL`/slidepos3 group (34–244 µm) is roughly 100x "
        "larger than every other group (sub-5 µm) — on a normal linear "
        "scale, all of the clean groups would be crushed into an "
        "unreadable line at the bottom of the plot:\n\n"
        f"![ROI registration accuracy by group]({OUTPUT_ROI_REGISTRATION_ACCURACY_PLOT_PNG.name})\n"
    )
    sections.append(
        "\n**Important finding**: `square_LL` ROI targets show a large, "
        "systematic error ONLY at slide position 3 (not slidepos2, not "
        "`circle_center` anywhere) — confirmed via a full all-pairs "
        "distance-matrix check to NOT be a ROI-renumbering mixup, and "
        "confirmed via a hand-worked geometric test to be consistent "
        "with slide position 3's mirror+180°-rotation causing an "
        "orientation-dependent \"lower-left\" corner label to no longer "
        "refer to the same physical corner. See "
        "`test_input_files/generated/README.md`'s \"ROI registration "
        "accuracy\" section for the full investigation. **This is a real "
        "data-quality issue in the slidepos3 source file, not a "
        "limitation of the registration pipeline or this analysis "
        "script.**\n"
    )
    sections.append("\n<details><summary>All individual ROI registration residuals</summary>\n\n")
    sections.append(_build_roi_registration_accuracy_table(roi_accuracy_rows))
    sections.append("\n\n</details>\n")

    sections.append(
        f"\n## Appendix B — Best/worst-case plots\n\n"
        f"Combined plots PDF (6 pages: 3 pages for the best-performing "
        f"real condition, 3 for the worst): "
        f"[{OUTPUT_APPENDIX_PDF.name}]({OUTPUT_APPENDIX_PDF.name})\n\n"
        f"- **Best**: `{best['filename']}` "
        f"(full-fit RMS = {float(best['full_fit_rms']):.2f} µm)\n"
        f"- **Worst**: `{worst['filename']}` "
        f"(full-fit RMS = {float(worst['full_fit_rms']):.2f} µm)\n\n"
        "Each 3-page block shows (in order): the fiducial fit overview "
        "(expected vs. predicted fiducial positions with residual "
        "vectors), the residuals-vs-target-radius plot, and the measured "
        "fiducials plus transformed ROI/target positions."
    )

    OUTPUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_MD.write_text("\n".join(sections) + "\n")

    print(f"Wrote {OUTPUT_MD}")
    print(f"Wrote {OUTPUT_APPENDIX_PDF}")


if __name__ == "__main__":
    main()
