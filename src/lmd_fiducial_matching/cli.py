"""Command-line entry points.

- main(): the primary `lmd-register` tool (Section 2.7) — parses the LMD
  fiducial file, the intended/etched fiducial file, and the instrument
  file, resolves correspondence, runs the required measured-vs-intended
  redundancy check, fits the affine transform, and writes the LMD output
  file. No QC gating yet (Phase 3 is not built) -- this entry point's
  Section 2.7 acceptance criteria only require a working end-to-end
  parse -> verify -> fit -> transform -> write pipeline.
- preview_main(): the `lmd-preview-qc` early-checkpoint tool (Section 2.9)
  — run while the sample is still on the non-LMD instrument, using the
  intended/etched fiducial file as a stand-in reference. Produces no LMD
  output file, only a QC report. NOT YET IMPLEMENTED (item 2.9).

This tool is only ever run interactively, by a human operator present at
the terminal (see PROGRESS.md's "fail hard, fail fast, no overrides"
design principle) -- there is no `--assume-yes`/`--force` flag anywhere,
and every confirmation prompt always requires a real interactive answer
via Python's built-in `input()`.

See plans/LMD_fiducial_matching_development_plan.md Sections 2.7 and 2.9.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from lmd_fiducial_matching.config import load_config, resolve_instrument_config
from lmd_fiducial_matching.core import (
    apply_transform,
    compare_measured_vs_intended,
    compute_residuals,
    determine_fiducial_count,
    fit_affine_transform,
    leave_one_out_cv,
    make_point_set,
    resolve_fiducial_correspondence,
    split_fiducials_and_targets,
)
from lmd_fiducial_matching.parsers import (
    build_target_metadata_rows,
    extract_row_metadata,
    parse_palmrobo,
    select_parser,
)
from lmd_fiducial_matching.plotting import (
    plot_fiducial_constellation,
    plot_residuals_vs_target_radius,
    plot_targets_overview,
)
from lmd_fiducial_matching.qc import find_residual_outlier, run_qc_checks
from lmd_fiducial_matching.reporting import generate_qc_report
from lmd_fiducial_matching.writer import write_palmrobo


def _positive_target_radius(value: str) -> float:
    """argparse `type=` callback for --target-radius: must be a positive
    number (plan Section 2.7) -- zero or negative values are rejected
    immediately at argument-parsing time, before any other processing.
    """
    try:
        parsed = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' is not a valid number")
    if parsed <= 0:
        raise argparse.ArgumentTypeError(
            f"--target-radius must be a positive number; got {parsed}"
        )
    # Preserve int-like values as int for friendlier default display/equality
    # (the plan-documented default is the integer 15).
    return int(parsed) if parsed == int(parsed) else parsed


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the argparse.ArgumentParser for the main `lmd-register` entry
    point (plan Section 2.7).

    Four required arguments: --lmd-fiducials, --instrument,
    --intended-fiducials, --config. Required --instrument-type flag
    (applies only to --instrument -- --lmd-fiducials and
    --intended-fiducials are always parsed directly with parse_palmrobo,
    per Section 1.1's provenance note). --output is required (there is
    nowhere else to write the result). --target-radius is optional,
    defaulting to 15, and must be a positive number.

    No --assume-yes/--force flags exist anywhere (see module docstring).
    """
    parser = argparse.ArgumentParser(
        prog="lmd-register",
        description=(
            "Register a non-LMD instrument's fiducial/target coordinates "
            "onto the LMD's coordinate frame, verify the registration "
            "against the intended/etched fiducial layout, and write an "
            "LMD-importable output file."
        ),
    )
    parser.add_argument(
        "--lmd-fiducials",
        required=True,
        help=(
            "Path to the freshly re-measured LMD fiducial file (PALMRobo "
            "format, exported from the LMD itself)."
        ),
    )
    parser.add_argument(
        "--instrument",
        required=True,
        help="Path to the non-LMD instrument's fiducial+target export file.",
    )
    parser.add_argument(
        "--instrument-type",
        required=True,
        help=(
            "Instrument format type for --instrument, selecting the "
            "parser/detector pair and matching QC config block (e.g. "
            "'palmrobo', 'generic_csv'). Applies ONLY to --instrument -- "
            "--lmd-fiducials and --intended-fiducials are always parsed "
            "directly as PALMRobo files."
        ),
    )
    parser.add_argument(
        "--intended-fiducials",
        required=True,
        help=(
            "Path to the intended/etched fiducial file (PALMRobo format, "
            "exported from the LMD itself at etching time). Required -- "
            "used for the mandatory measured-vs-intended redundancy check "
            "(plan Section 2.6)."
        ),
    )
    parser.add_argument(
        "--config",
        required=True,
        help=(
            "Path to the YAML QC threshold config file. Required -- there "
            "is no built-in default (see config/qc_thresholds.example.yaml "
            "for a copy-and-edit starting template)."
        ),
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Path to write the LMD-importable output file to.",
    )
    parser.add_argument(
        "--target-radius",
        type=_positive_target_radius,
        default=15,
        help=(
            "Characteristic physical radius of the dissection targets, in "
            "LMD units (e.g. micrometers). Must be a positive number. "
            "Default: 15."
        ),
    )
    return parser


def _interactive_prompt(message: str) -> bool:
    """Ask the operator a real y/n question via stdin (plan Sections 1.5,
    2.6 -- this tool is only ever run interactively, no auto-confirm path
    exists anywhere).
    """
    answer = input(f"{message} ").strip().lower()
    return answer in ("y", "yes")


def run_registration(
    lmd_fiducials_path: str | Path,
    instrument_path: str | Path,
    instrument_type: str,
    intended_fiducials_path: str | Path,
    config_path: str | Path,
    output_path: str | Path,
    target_radius: float = 15,
    prompt_fn=_interactive_prompt,
) -> None:
    """Top-level orchestration for the main `lmd-register` entry point
    (plan Section 2.7).

    Wires together, in order, functions already built in earlier phases
    -- no new matching/fitting/parsing logic is introduced here:
      1. parse_palmrobo(lmd_fiducials_path) -- the LMD reference fiducials.
      2. select_parser(instrument_type, instrument_path) -- the instrument
         file's points (fiducial candidates + targets, by position).
      3. make_point_set(instrument_points) -- hard-fails immediately on
         any duplicate or empty/whitespace-only name, before any
         fitting/transform work begins (plan Section 2.7 acceptance
         criteria).
      4. determine_fiducial_count(lmd_fiducials) -- N, from the LMD
         reference file's own row count.
      5. split_fiducials_and_targets(instrument_points, n) -- fiducial
         candidates vs. targets, by position.
      6. resolve_fiducial_correspondence(candidates, lmd_fiducials, ...)
         -- the hard correspondence gate (Section 1.5), using the
         resolved config's margin_fraction and the real interactive
         prompt_fn (never auto-confirmed).
      7. parse_palmrobo(intended_fiducials_path) -- the intended/etched
         reference (Section 1.1's provenance note: always parsed
         directly, never via select_parser).
      8. compare_measured_vs_intended(lmd_fiducials, intended_fiducials,
         ...) -- the required redundancy check (Section 2.6); raises on
         any failure, so a normal return means it passed.
      9. fit_affine_transform(resolved_candidates, lmd_fiducials) -- the
         actual instrument-to-LMD registration transform.
      10. apply_transform(transform, targets/resolved_candidates) --
          transformed target and fiducial coordinates in the LMD frame.
      11. run_qc_checks(...) (plan Section 3.6) -- runs ALL Phase 3
          checks (3.1-3.5) and surfaces the Phase 1 correspondence
          warnings + Section 2.6 measured-vs-intended result.
      12. plot_fiducial_constellation / plot_residuals_vs_target_radius /
          plot_targets_overview (plan Section 3.7) -- all THREE plots are
          ALWAYS generated (pass or fail), saved alongside output_path.
      13. generate_qc_report(...) (plan Section 3.8) -- the Markdown QC
          report is ALWAYS written (pass or fail) and also printed to the
          terminal -- its whole purpose is explaining the run's outcome,
          including WHY it failed if it did.
      14. If `qc_result.overall_passed` is False, this function raises
          RuntimeError IMMEDIATELY -- the final LMD output file is NEVER
          written in that case (though the plots/report from steps 12-13
          already were). There is no override of any kind (no
          `--force`-equivalent flag exists anywhere in this tool),
          consistent with the project's "fail hard, fail fast" design
          principle.
      15. extract_row_metadata(lmd_fiducials_path) +
          build_target_metadata_rows(...) -- real per-row metadata for
          the writer (Section 2.5).
      16. write_palmrobo(...) -- the final LMD-importable output file.
          Only ever reached if step 14's QC gate passed.
    """
    config = load_config(config_path)
    resolved_config = resolve_instrument_config(config, instrument_type)
    margin_fraction = resolved_config["margin_fraction"]
    rigid_residual_threshold = resolved_config["rigid_residual_threshold"]

    lmd_fiducials = parse_palmrobo(lmd_fiducials_path)
    n = determine_fiducial_count(lmd_fiducials)

    instrument_points = select_parser(instrument_type, instrument_path)
    make_point_set(instrument_points)

    fiducial_candidates, targets = split_fiducials_and_targets(instrument_points, n)

    resolved = resolve_fiducial_correspondence(
        fiducial_candidates,
        lmd_fiducials,
        margin_fraction=margin_fraction,
        prompt_fn=prompt_fn,
    )

    intended_fiducials = parse_palmrobo(intended_fiducials_path)
    comparison_result = compare_measured_vs_intended(
        lmd_fiducials,
        intended_fiducials,
        margin_fraction=margin_fraction,
        rigid_residual_threshold=rigid_residual_threshold,
        prompt_fn=prompt_fn,
    )

    transform = fit_affine_transform(resolved.resolved_candidates, lmd_fiducials)
    transformed_targets = apply_transform(transform, targets)
    transformed_fiducials = apply_transform(transform, resolved.resolved_candidates)
    per_point_residuals, rms = compute_residuals(
        transform, resolved.resolved_candidates, lmd_fiducials
    )

    qc_result = run_qc_checks(
        resolved_candidates=resolved.resolved_candidates,
        lmd_fiducials=lmd_fiducials,
        transform=transform,
        transformed_targets=transformed_targets,
        target_radius=target_radius,
        resolved_config=resolved_config,
        correspondence_warnings=resolved.warnings,
        measured_vs_intended_result=comparison_result,
    )

    # Plots and the Markdown QC report are ALWAYS generated (plan Sections
    # 3.7/3.8), regardless of whether QC passed or failed -- the report's
    # whole purpose is explaining WHY a run failed, so it must exist even
    # when the final LMD output file is withheld below.
    output_path = Path(output_path)
    plot_paths = {
        "overview": output_path.with_name(f"{output_path.stem}_overview.png"),
        "residuals": output_path.with_name(f"{output_path.stem}_residuals.png"),
        "targets": output_path.with_name(f"{output_path.stem}_targets.png"),
    }
    plot_fiducial_constellation(
        lmd_fiducials=lmd_fiducials,
        predicted_fiducials=transformed_fiducials,
        per_point_residuals=per_point_residuals,
        rms=rms,
        output_path=plot_paths["overview"],
    )
    plot_residuals_vs_target_radius(
        lmd_fiducials=lmd_fiducials,
        predicted_fiducials=transformed_fiducials,
        target_radius=target_radius,
        output_path=plot_paths["residuals"],
    )
    plot_targets_overview(
        lmd_fiducials=lmd_fiducials,
        transformed_targets=transformed_targets,
        output_path=plot_paths["targets"],
    )

    report_text = generate_qc_report(
        qc_result=qc_result,
        plot_paths={key: path.name for key, path in plot_paths.items()},
        run_metadata={
            "lmd_fiducials_path": str(lmd_fiducials_path),
            "instrument_path": str(instrument_path),
            "instrument_type": instrument_type,
            "intended_fiducials_path": str(intended_fiducials_path),
            "target_radius": target_radius,
        },
    )
    report_path = output_path.with_name(f"{output_path.stem}_qc_report.md")
    report_path.write_text(report_text)
    print(report_text)

    if not qc_result.overall_passed:
        failing_messages = [
            c.message for c in qc_result.checks if c.severity == "fail" and not c.passed
        ]
        raise RuntimeError(
            "QC checks failed -- refusing to write output (no override "
            "exists for this tool, per its 'fail hard, fail fast' design "
            "principle). Failing check(s): " + " | ".join(failing_messages)
        )

    fiducial_metadata = extract_row_metadata(lmd_fiducials_path)
    z_values = [m.z for m in fiducial_metadata]
    average_z = sum(z_values) / len(z_values)
    last_fiducial_no = fiducial_metadata[-1].no
    target_metadata = build_target_metadata_rows(
        first_fiducial_row=fiducial_metadata[0],
        count=len(transformed_targets),
        average_z=average_z,
        starting_no=last_fiducial_no + 1,
    )

    # Fiducial output rows use the TRANSFORMED fiducial positions (per
    # Section 2.5's design: this lets the operator physically verify the
    # transform at each fiducial mark, not a pass-through of the LMD
    # file's own ground-truth fiducial X,Y). `transformed_fiducials` was
    # already computed above (reused here, and by the plots/report) --
    # transformed_fiducials[i] corresponds to lmd_fiducials[i] (resolved
    # order matches reference order).
    output_fiducial_points = [
        lmd_fiducials[i]._replace(
            x=transformed_fiducials[i].x, y=transformed_fiducials[i].y
        )
        for i in range(n)
    ]
    output_points = output_fiducial_points + list(transformed_targets)
    output_metadata = fiducial_metadata + target_metadata

    write_palmrobo(output_points, output_metadata, output_path)


def main(argv: list[str] | None = None) -> None:
    """Entry point for the `lmd-register` console script."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    run_registration(
        lmd_fiducials_path=args.lmd_fiducials,
        instrument_path=args.instrument,
        instrument_type=args.instrument_type,
        intended_fiducials_path=args.intended_fiducials,
        config_path=args.config,
        output_path=args.output,
        target_radius=args.target_radius,
    )


def build_preview_arg_parser() -> argparse.ArgumentParser:
    """Build the argparse.ArgumentParser for the `lmd-preview-qc` early
    checkpoint entry point (plan Section 2.9).

    --intended-fiducials is required (the only fiducial reference
    available at this stage, before the LMD remount -- always parsed
    directly with parse_palmrobo). --instrument/--instrument-type behave
    exactly as in the main entry point. --config is required (no built-in
    default, same as main). --target-radius is optional, default 15, must
    be positive (same validation as main). No --output -- this entry
    point produces no LMD file.
    """
    parser = argparse.ArgumentParser(
        prog="lmd-preview-qc",
        description=(
            "Early preview QC checkpoint: run while the sample is still "
            "on the non-LMD instrument, before remounting on the LMD, "
            "using the intended/etched fiducial file as a stand-in "
            "reference. Produces a QC report only -- no LMD output file."
        ),
    )
    parser.add_argument(
        "--intended-fiducials",
        required=True,
        help=(
            "Path to the intended/etched fiducial file (PALMRobo format, "
            "exported from the LMD itself at etching time). This is the "
            "only fiducial reference available before the LMD remount."
        ),
    )
    parser.add_argument(
        "--instrument",
        required=True,
        help="Path to the non-LMD instrument's fiducial+target export file.",
    )
    parser.add_argument(
        "--instrument-type",
        required=True,
        help="Instrument format type for --instrument (e.g. 'palmrobo', 'generic_csv').",
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Path to the YAML QC threshold config file. Required -- no built-in default.",
    )
    parser.add_argument(
        "--target-radius",
        type=_positive_target_radius,
        default=15,
        help=(
            "Characteristic physical radius of the dissection targets, in "
            "LMD units. Must be a positive number. Default: 15."
        ),
    )
    return parser


def run_preview_qc(
    instrument_path: str | Path,
    instrument_type: str,
    intended_fiducials_path: str | Path,
    config_path: str | Path,
    target_radius: float = 15,
    prompt_fn=_interactive_prompt,
) -> str:
    """Top-level orchestration for the `lmd-preview-qc` early-checkpoint
    entry point (plan Section 2.9).

    Reuses the exact same Phase 1 core functions as `run_registration`
    (select_parser, make_point_set, determine_fiducial_count,
    split_fiducials_and_targets, resolve_fiducial_correspondence,
    fit_affine_transform, compute_residuals, leave_one_out_cv), with the
    intended/etched fiducial positions substituted in place of the
    not-yet-available freshly re-measured LMD positions. Produces NO LMD
    output file -- returns a human-readable report string instead.

    Order of operations (plan Section 2.9):
      1. Parse the instrument file; immediately run make_point_set on it
         to hard-fail on any duplicate/empty name -- the EARLIEST point
         in the whole operational workflow such a problem can be caught.
      2. Resolve fiducial correspondence against the intended fiducials
         (same hard-gate + interactive-confirmation flow as the main
         entry point).
      3. Fit the affine transform and compute residuals.
      4. Per-fiducial residual outlier check FIRST (find_residual_outlier)
         -- if one fiducial's residual stands out, report it by name as
         the actionable fix.
      5. LOO-CV center-point check SECOND -- compare the estimated
         interior accuracy against target_radius. If no outlier was found
         in step 4 but LOO-CV error still exceeds target_radius, report
         this plainly without speculating on cause (could be unlucky
         noise or genuine instrument nonlinear distortion -- a single run
         cannot distinguish these, per plan Section 5 item 7).

    Returns the report as a plain-text string (also suitable for printing
    to the terminal by preview_main).
    """
    intended_fiducials = parse_palmrobo(intended_fiducials_path)
    n = determine_fiducial_count(intended_fiducials)

    instrument_points = select_parser(instrument_type, instrument_path)
    make_point_set(instrument_points)

    fiducial_candidates, _targets = split_fiducials_and_targets(instrument_points, n)

    resolved = resolve_fiducial_correspondence(
        fiducial_candidates,
        intended_fiducials,
        margin_fraction=0.5,
        prompt_fn=prompt_fn,
    )

    transform = fit_affine_transform(resolved.resolved_candidates, intended_fiducials)
    _per_point_residuals, rms = compute_residuals(
        transform, resolved.resolved_candidates, intended_fiducials
    )

    lines = [
        "LMD Fiducial Matching -- Early Preview QC Report",
        "=" * 50,
        "",
        "CAVEAT: this is an ESTIMATE based on the intended/etched fiducial",
        "positions, not the final measured-at-LMD-session positions. Its",
        "validity depends on the measured-vs-intended deviation staying",
        "small and near-rigid (plan Section 2.6) -- a large deviation",
        "later would invalidate this preview's conclusions (this caveat",
        "applies primarily to a residual-outlier finding below; a clean-",
        "residuals-but-high-LOO-CV finding, if it reflects genuine",
        "instrument-level nonlinear distortion, would be expected to",
        "persist regardless of which reference frame is used).",
        "",
        f"Overall fit RMS residual: {rms:.4g}",
        "",
    ]

    outlier_name = find_residual_outlier(
        resolved.resolved_candidates, intended_fiducials
    )
    if outlier_name is not None:
        lines.append(
            f"RESIDUAL OUTLIER DETECTED: fiducial '{outlier_name}' has a "
            "residual that stands out from the others. ACTION: "
            f"re-measure fiducial '{outlier_name}' now, while the sample "
            "is still mounted on this instrument."
        )
    else:
        lines.append(
            "No single fiducial's residual stands out as an outlier -- "
            "per-fiducial residuals look consistent."
        )

    loo_result = leave_one_out_cv(resolved.resolved_candidates, intended_fiducials)
    center_error = loo_result.center_point_error
    lines.append("")
    lines.append(
        f"LOO-CV estimated interior (center-point) error: {center_error:.4g} "
        f"vs. target radius {target_radius}."
    )
    if center_error > target_radius:
        if outlier_name is None:
            lines.append(
                "WARNING: estimated interior accuracy exceeds the target "
                "radius, and no single fiducial was identified as a "
                "likely cause. This tool cannot determine from a single "
                "run whether this reflects an unlucky-but-otherwise-fine "
                "sample or a persistent, instrument-specific nonlinear "
                "distortion -- no diagnosis is claimed (see plan Section "
                "5, item 7)."
            )
        else:
            lines.append(
                "WARNING: estimated interior accuracy exceeds the target "
                f"radius -- likely related to the residual outlier at "
                f"'{outlier_name}' reported above; re-measuring it may "
                "resolve this."
            )
    else:
        lines.append("Estimated interior accuracy is within the target radius.")

    return "\n".join(lines)


def preview_main(argv: list[str] | None = None) -> None:
    """Entry point for the `lmd-preview-qc` console script (plan Section
    2.9). Produces no LMD output file -- prints a QC report to the
    terminal.
    """
    parser = build_preview_arg_parser()
    args = parser.parse_args(argv)

    report = run_preview_qc(
        instrument_path=args.instrument,
        instrument_type=args.instrument_type,
        intended_fiducials_path=args.intended_fiducials,
        config_path=args.config,
        target_radius=args.target_radius,
    )
    print(report)


if __name__ == "__main__":
    main(sys.argv[1:])
