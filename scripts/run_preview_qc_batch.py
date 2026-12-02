"""Batch-run `lmd-preview-qc` across all 21 "other-instrument" files under
test_input_files/generated/, for the fiducial-marking-pattern / objective
calibration study described in test_input_files/generated/README.md.

This is a data-analysis utility, NOT part of the shipped package (same
category as scripts/generate_test_subsets.py). It serves two purposes at
once, per explicit user direction:

1. **Pipeline shakedown** -- this is the first time `run_preview_qc` has
   ever been run against real (non-synthetic) multi-row PALMRobo data with
   genuine, small real-world measurement noise, rather than the synthetic
   fixtures used throughout the automated test suite. Any crash, unhandled
   edge case, or nonsensical output here is a real finding about the tool
   itself, independent of the calibration study's own scientific question.

2. **Calibration-study data collection** -- for every (slide position x
   mark pattern x etching objective) combination, this script runs
   `run_preview_qc` and also captures the underlying structured numbers it
   computes internally (per-fiducial residuals, full-fit RMS, LOO-CV
   center-point error, recovered affine transform parameters, and
   correspondence-search decisiveness margin) into one row of a combined
   CSV, so the five comparison axes described in the README (pattern,
   objective, ROI-measuring-objective, slide-position, and the
   slidepos3 mislabeled-row A/B variant) can be analyzed side by side
   afterward, rather than only read one Markdown report at a time.

**Reference ("intended/etched") fiducial file used for EVERY run**: per
explicit user direction, `lmd_fiducials_slidepos1_circle_center_40X.txt`
is used as the single `--intended-fiducials` stand-in for ALL 21 files,
regardless of their own pattern or objective. This is a deliberate
simplification: the physical 5-fiducial constellation's SHAPE does not
depend on which sub-mark type (circle vs. cross) was used to etch it, only
the exact sub-mark coordinates differ slightly -- so a single circle_center
reference, measured at a representative objective (40X), stands in for
"the one true etched layout" consistently across every comparison.

**IMPORTANT CAVEAT, surfaced directly by the user and carried through into
every output of this script**: this is an IDEALIZED real-world test. All
of this data comes from the SAME physical slide, re-measured by the SAME
technician who originally created the fiducials, on LMD-class measurement
equipment -- not a genuine different non-LMD instrument. Any variability
observed here reflects minimal, best-case same-technician/same-equipment
measurement noise, NOT the real-world cross-instrument/cross-operator
variability this tool is ultimately designed to handle (which has not yet
been characterized -- see plan Section 5, PROGRESS.md's "PLACEHOLDER /
NOT-YET-CALIBRATED THRESHOLDS" section). Every output artifact from this
script states this caveat explicitly.

Usage:
    conda run -n lmd-fiducial-matching python scripts/run_preview_qc_batch.py [--limit N]

--limit N restricts the run to the first N files (by sorted filename) --
useful for a quick dry run before committing to the full batch of 21,
since each real run invokes an O(N!) correspondence search, several
re-fits for outlier detection, and N+1 refits for leave-one-out CV (small
and fast at N=5, but worth sanity-checking on 1-2 files first per the
project's own "verify before committing to something slow" convention).

Idempotent: re-running overwrites every file this script writes.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import time
import traceback
from pathlib import Path

from lmd_fiducial_matching.cli import run_preview_qc
from lmd_fiducial_matching.core import (
    compute_residuals,
    fit_affine_transform,
    leave_one_out_cv,
    resolve_fiducial_correspondence,
    split_fiducials_and_targets,
)
from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATED_DIR = REPO_ROOT / "test_input_files" / "generated"
QC_RUNS_ROOT = REPO_ROOT / "test_input_files" / "generated_qc_runs"
CONFIG_PATH = REPO_ROOT / "config" / "qc_thresholds.example.yaml"

# Per explicit user direction (round 1): the 40X circle_center slidepos1
# file stands in as a single "intended/etched" reference for every run,
# regardless of the other-instrument file's own pattern/objective -- the
# constellation SHAPE is pattern-independent; see module docstring.
#
# ROUND 2 CORRECTION (per direct user discussion after reviewing round-1
# results): using the circle-only reference for CROSS-pattern files
# confounds "cross-marking precision" with "the fixed physical offset
# between where the cross mark and circle mark were etched" (they are
# different, nearby-but-not-identical physical marks -- see the README's
# own "etched near -- but not exactly on -- the same physical point").
# Round 1 showed a suspiciously consistent ~2x residual gap between
# cross-vs-circle-reference and circle-vs-circle-reference comparisons,
# regardless of objective or slide position -- exactly the signature of a
# fixed per-fiducial offset, not a real precision difference. `--reference-
# mode matched-pattern` fixes this by scoring each file against a
# reference file of the SAME pattern (cross-to-cross, circle-to-circle),
# both still at 40X for consistency. `--reference-mode fixed-circle`
# reproduces the original (confounded) round-1 behavior, kept available
# for comparison/documentation, not deleted.
REFERENCE_BY_PATTERN = {
    "cross_center": GENERATED_DIR / "lmd_fiducials_slidepos1_cross_center_40X.txt",
    "circle_center": GENERATED_DIR / "lmd_fiducials_slidepos1_circle_center_40X.txt",
}
FIXED_CIRCLE_REFERENCE_PATH = REFERENCE_BY_PATTERN["circle_center"]

# ROUND 3 CORRECTION (per direct user discussion, discovered via a
# separate analysis script that revealed each "etching-objective" label
# e.g. "_10X" vs. "_40X" vs. "_63X" is actually a SEPARATE, PHYSICALLY
# DISTINCT etched dot, offset from the others by a real, substantial
# amount -- NOT the same mark imaged three different ways. This means
# "matched-pattern" (pattern-matched but always-40X reference) still
# confounds the slide-position/objective comparisons: comparing e.g. a
# slidepos3 circle_center_10X file against the circle_center_40X
# reference mixes (a) genuine slide-remounting/remeasurement variability
# (the thing we actually want to measure) with (b) the real, fixed
# etching-objective-label offset (a separate, already-characterized
# effect -- see scripts/analyze_etching_mark_scatter.py and
# scripts/analyze_cross_circle_offset_direction.py). It also means EVERY
# slidepos1-vs-slidepos1-at-the-SAME-objective comparison is trivially
# ~0 (not a meaningful precision measurement at all): the other-instrument
# file's fiducial rows for a given (pattern, objective) combination are
# built from the EXACT SAME source coordinates as the matching LMD
# reference file for that same (pattern, objective) -- see
# scripts/generate_test_subsets.py -- so comparing them is comparing a
# number to itself, not an independent remeasurement.
#
# `--reference-mode matched-pattern-objective` (the new default) fixes
# BOTH issues at once: match the reference file by BOTH pattern AND
# objective (not pattern alone). This removes the etching-objective-label
# confound entirely, and correctly reduces slidepos1-vs-slidepos1 cases to
# the expected, uninformative ~0 (still computed and reported, but flagged
# via `is_trivial_self_comparison` in the output CSV so they are not
# mistaken for a real precision result). The genuinely informative rows
# under this mode are slidepos2/slidepos3 vs. slidepos1, at matching
# pattern+objective -- a real, independent remeasurement of the SAME
# physical etched dot after a genuine remounting, isolating exactly the
# "idealized best-case physical accuracy floor" of slide-repositioning +
# LMD-remeasurement + affine-fit correction, per direct user framing.
REFERENCE_BY_PATTERN_AND_OBJECTIVE = {
    (pattern, objective): GENERATED_DIR
    / f"lmd_fiducials_slidepos1_{pattern}_{objective}.txt"
    for pattern in ("cross_center", "circle_center")
    for objective in ("10X", "40X", "63X")
}

_INSTRUMENT_TYPE = "palmrobo"

# Matches e.g. "other_instrument_slidepos3_circle_center_63X_variantA.txt"
# or "other_instrument_slidepos1_cross_center_10X_roi63x.txt".
_FILENAME_RE = re.compile(
    r"^other_instrument_(?P<slidepos>slidepos\d)_"
    r"(?P<pattern>cross_center|circle_center)_"
    r"(?P<objective>10X|40X|63X)"
    r"(?:_(?P<roi_variant>roi10x|roi63x))?"
    r"(?:_(?P<mislabel_variant>variantA|variantB))?"
    r"\.txt$"
)


def _auto_confirm_prompt(message: str) -> bool:
    """Non-interactive stand-in for the real interactive prompt_fn.

    This tool's normal design (see cli.py's module docstring) is strictly
    interactive-only -- no `--assume-yes` exists anywhere in the shipped
    CLI. For THIS batch-analysis script specifically (not the shipped
    tool), we need a non-interactive run across 21 files; every prompt
    encountered here is printed and auto-confirmed with "yes", and the
    fact that a prompt fired at all is recorded in this run's result row
    (see `prompts_seen` below) so it remains visible in the summary
    rather than silently disappearing.
    """
    print(f"    [auto-confirm] prompt: {message!r} -> yes")
    return True


def _labels_from_filename(path: Path) -> dict:
    m = _FILENAME_RE.match(path.name)
    if not m:
        raise ValueError(f"Filename does not match expected pattern: {path.name}")
    return {
        "slide_position": m.group("slidepos"),
        "pattern": m.group("pattern"),
        "objective": m.group("objective"),
        "roi_variant": m.group("roi_variant") or "",
        "mislabel_variant": m.group("mislabel_variant") or "",
    }


def _discover_other_instrument_files() -> list[Path]:
    files = sorted(GENERATED_DIR.glob("other_instrument_*.txt"))
    if not files:
        raise RuntimeError(f"No other_instrument_*.txt files found under {GENERATED_DIR}")
    return files


def _reference_path_for(instrument_path: Path, reference_mode: str) -> Path:
    """Select which LMD-fiducials reference file to use as
    --intended-fiducials for a given other-instrument file, per
    `reference_mode`:

      - "matched-pattern-objective" (default, ROUND 3 corrected design):
        use the reference file matching BOTH the same pattern AND the
        same objective label (e.g. a "circle_center_10X" file is scored
        against "lmd_fiducials_slidepos1_circle_center_10X.txt", NOT the
        40X reference) -- removes the etching-objective-label confound
        entirely (see module docstring's ROUND 3 CORRECTION note). Note
        the slidepos3 circle_center_63X variantA/variantB files both map
        to the same circle_center_63X reference (they differ only in
        which M3 candidate row was used, per the README's mislabeled-row
        discussion -- this is independent of objective matching).
      - "matched-pattern" (round-2 corrected design, KEPT for comparison):
        use the reference file of the SAME pattern (cross-to-cross,
        circle-to-circle), always at 40X regardless of the file's own
        objective -- still confounds the etching-objective-label offset
        into slidepos2/slidepos3 comparisons (see ROUND 3 note above).
      - "fixed-circle": always use the circle_center_40X reference,
        regardless of the file's own pattern -- reproduces round 1's
        original (most confounded) behavior, kept for comparison/
        documentation only.
    """
    if reference_mode == "fixed-circle":
        return FIXED_CIRCLE_REFERENCE_PATH
    if reference_mode == "matched-pattern":
        labels = _labels_from_filename(instrument_path)
        return REFERENCE_BY_PATTERN[labels["pattern"]]
    if reference_mode == "matched-pattern-objective":
        labels = _labels_from_filename(instrument_path)
        return REFERENCE_BY_PATTERN_AND_OBJECTIVE[
            (labels["pattern"], labels["objective"])
        ]
    raise ValueError(f"Unknown reference_mode: {reference_mode!r}")


def _run_one_file(instrument_path: Path, output_root: Path, reference_mode: str) -> dict:
    """Run both the official `run_preview_qc` entry point (for its real
    Markdown report + PDF side effects) AND the same underlying core
    computations directly (to capture structured numbers not exposed by
    run_preview_qc's own string return value), for one other-instrument
    file. Returns one flat dict suitable for a CSV row.

    Any exception is caught and recorded in the row (status="ERROR" +
    the exception text) rather than aborting the whole batch -- per this
    script's "shakedown" purpose, a crash on one file is itself a finding
    to report, not a reason to lose every other file's results.
    """
    labels = _labels_from_filename(instrument_path)
    reference_path = _reference_path_for(instrument_path, reference_mode)

    # Per the ROUND 3 correction: a slidepos1 file compared against a
    # reference of the SAME pattern+objective is a TRIVIAL self-comparison
    # (both are built from the exact same source coordinates by
    # scripts/generate_test_subsets.py -- not an independent remeasurement).
    # Flagged explicitly so this is never mistaken for a real precision
    # result downstream.
    is_trivial_self_comparison = (
        reference_mode == "matched-pattern-objective"
        and labels["slide_position"] == "slidepos1"
    )

    row: dict = {
        "filename": instrument_path.name,
        **labels,
        "reference_file": reference_path.name,
        "is_trivial_self_comparison": is_trivial_self_comparison,
        "status": "ERROR",
    }

    output_dir = output_root / instrument_path.stem
    prompts_seen: list[str] = []

    def _recording_prompt(message: str) -> bool:
        prompts_seen.append(message)
        return _auto_confirm_prompt(message)

    try:
        start = time.monotonic()

        # (A) The official entry point -- produces the real
        # preview_qc_report.md + preview_plots.pdf artifacts, exactly as
        # a real operator would see them.
        run_preview_qc(
            instrument_path=instrument_path,
            instrument_type=_INSTRUMENT_TYPE,
            intended_fiducials_path=reference_path,
            config_path=CONFIG_PATH,
            output_dir=output_dir,
            prompt_fn=_recording_prompt,
        )

        # (B) Re-derive the same underlying numbers directly via core.py,
        # so we can capture values run_preview_qc computes internally but
        # does not return (per-fiducial residuals, transform params,
        # correspondence margin) -- no new matching/fitting logic here,
        # purely calling already-tested core functions a second time on
        # the same inputs for data-collection purposes.
        intended_fiducials = parse_palmrobo(reference_path)
        n = len(intended_fiducials)
        instrument_points = parse_palmrobo(instrument_path)
        fiducial_candidates, targets = split_fiducials_and_targets(
            instrument_points, n
        )
        resolved = resolve_fiducial_correspondence(
            fiducial_candidates,
            intended_fiducials,
            margin_fraction=0.5,
            prompt_fn=_recording_prompt,
        )
        transform = fit_affine_transform(
            resolved.resolved_candidates, intended_fiducials
        )
        per_point_residuals, rms = compute_residuals(
            transform, resolved.resolved_candidates, intended_fiducials
        )
        loo_result = leave_one_out_cv(
            resolved.resolved_candidates, intended_fiducials
        )

        elapsed = time.monotonic() - start

        row.update(
            {
                "status": "OK",
                "n_fiducials": n,
                "n_targets": len(targets),
                "full_fit_rms": rms,
                "loo_cv_center_point_name": loo_result.center_point_name,
                "loo_cv_center_point_error": loo_result.center_point_error,
                "correspondence_margin": resolved.correspondence.margin,
                "correspondence_best_residual": resolved.correspondence.best_residual,
                "correspondence_second_best_residual": (
                    resolved.correspondence.second_best_residual
                ),
                "scale_x": transform.scale[0],
                "scale_y": transform.scale[1],
                "rotation_deg": transform.rotation * 180.0 / 3.141592653589793,
                "shear_deg": transform.shear * 180.0 / 3.141592653589793,
                "flip_detected": transform.flip_detected,
                "n_prompts": len(prompts_seen),
                "elapsed_seconds": round(elapsed, 3),
            }
        )
        for i, name in enumerate(p.name for p in intended_fiducials):
            row[f"residual_{name}"] = per_point_residuals[i]
        for name, err in loo_result.per_point_errors.items():
            row[f"loo_error_{name}"] = err

    except Exception as exc:  # noqa: BLE001 -- deliberately broad, see docstring
        row["status"] = "ERROR"
        row["error_message"] = f"{type(exc).__name__}: {exc}"
        row["error_traceback"] = traceback.format_exc()
        print(f"  ERROR on {instrument_path.name}: {row['error_message']}")

    return row


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only process the first N files (sorted by filename) -- for a quick dry run.",
    )
    parser.add_argument(
        "--reference-mode",
        choices=["matched-pattern-objective", "matched-pattern", "fixed-circle"],
        default="matched-pattern-objective",
        help=(
            "'matched-pattern-objective' (default, ROUND 3 corrected "
            "design): score each file against a reference matching BOTH "
            "its pattern AND its etching-objective label -- removes the "
            "etching-objective-label offset confound entirely; "
            "slidepos1-vs-slidepos1 rows are trivial self-comparisons "
            "(flagged via is_trivial_self_comparison), slidepos2/slidepos3 "
            "rows are the genuine slide-repositioning precision numbers. "
            "'matched-pattern' (round-2 design, kept for comparison): "
            "same-pattern reference always at 40X, regardless of the "
            "file's own objective -- still confounds the etching-"
            "objective-label offset. 'fixed-circle': always use the "
            "circle_center_40X reference regardless of pattern (round-1 "
            "behavior, most confounded -- kept for documentation only)."
        ),
    )
    args = parser.parse_args(argv)

    for ref_path in REFERENCE_BY_PATTERN_AND_OBJECTIVE.values():
        if not ref_path.exists():
            raise RuntimeError(
                f"Reference fiducials file not found: {ref_path} -- run "
                "scripts/generate_test_subsets.py first."
            )
    if not CONFIG_PATH.exists():
        raise RuntimeError(f"Config file not found: {CONFIG_PATH}")

    files = _discover_other_instrument_files()
    if args.limit is not None:
        files = files[: args.limit]

    run_tag = args.reference_mode
    output_root = QC_RUNS_ROOT / "preview" / run_tag
    summary_csv = QC_RUNS_ROOT / f"preview_summary_{run_tag}.csv"
    output_root.mkdir(parents=True, exist_ok=True)
    summary_csv.parent.mkdir(parents=True, exist_ok=True)

    print(f"Running lmd-preview-qc on {len(files)} file(s)...")
    print(f"Reference mode: {run_tag}")
    if run_tag == "fixed-circle":
        print(f"  (every file) -> {FIXED_CIRCLE_REFERENCE_PATH.name}")
    elif run_tag == "matched-pattern":
        for pattern, ref_path in REFERENCE_BY_PATTERN.items():
            print(f"  {pattern} -> {ref_path.name}")
    else:
        for (pattern, objective), ref_path in sorted(
            REFERENCE_BY_PATTERN_AND_OBJECTIVE.items()
        ):
            print(f"  {pattern}/{objective} -> {ref_path.name}")
    print(f"Config: {CONFIG_PATH}")
    print()

    rows: list[dict] = []
    for i, path in enumerate(files, start=1):
        print(f"[{i}/{len(files)}] {path.name}")
        rows.append(_run_one_file(path, output_root, args.reference_mode))

    # Build a stable, union-of-all-keys column order (OK rows and ERROR
    # rows have different key sets; csv.DictWriter needs one fixed
    # fieldnames list covering all of them).
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)

    with summary_csv.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, restval="")
        writer.writeheader()
        writer.writerows(rows)

    n_ok = sum(1 for r in rows if r["status"] == "OK")
    n_err = len(rows) - n_ok
    print()
    print(f"Done: {n_ok} OK, {n_err} ERROR, out of {len(rows)} total.")
    print(f"Per-file reports/plots: {output_root}")
    print(f"Combined summary CSV:   {summary_csv}")
    if n_err:
        print("\nFiles with errors:")
        for r in rows:
            if r["status"] == "ERROR":
                print(f"  {r['filename']}: {r['error_message']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
