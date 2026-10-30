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
    determine_fiducial_count,
    fit_affine_transform,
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
      10. apply_transform(transform, targets) -- transformed target
          coordinates in the LMD frame.
      11. extract_row_metadata(lmd_fiducials_path) +
          build_target_metadata_rows(...) -- real per-row metadata for
          the writer (Section 2.5).
      12. write_palmrobo(...) -- the final LMD-importable output file.

    No QC gating here (Phase 3's qc.py is not yet built) -- this
    function's job, per Section 2.7's acceptance criteria, is a working
    end-to-end pipeline; QC blocking will be layered on top of this same
    orchestration once Phase 3 exists (Section 3.6).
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
    compare_measured_vs_intended(
        lmd_fiducials,
        intended_fiducials,
        margin_fraction=margin_fraction,
        rigid_residual_threshold=rigid_residual_threshold,
        prompt_fn=prompt_fn,
    )

    transform = fit_affine_transform(resolved.resolved_candidates, lmd_fiducials)
    transformed_targets = apply_transform(transform, targets)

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
    # file's own ground-truth fiducial X,Y).
    transformed_fiducials = apply_transform(transform, resolved.resolved_candidates)
    # transformed_fiducials[i] corresponds to lmd_fiducials[i] (resolved
    # order matches reference order) -- but we want the LMD fiducials'
    # own names/metadata with the transformed coordinates.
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


def preview_main(argv: list[str] | None = None) -> None:
    """Entry point for the `lmd-preview-qc` console script (plan Section
    2.9). NOT YET IMPLEMENTED.
    """
    raise NotImplementedError(
        "lmd-preview-qc (plan Section 2.9) is not yet implemented."
    )


if __name__ == "__main__":
    main(sys.argv[1:])
