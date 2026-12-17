"""Command-line entry points.

- main(): the primary `lmd-register` tool (Section 2.7) — parses the LMD
  fiducial file, the intended/etched fiducial file, and the instrument
  file, resolves correspondence, runs the required measured-vs-intended
  redundancy check, fits the affine transform, runs the full Phase 3 QC
  suite (run_qc_checks, Section 3.6), always generates a combined
  multi-page QC plots PDF (Section 3.7) plus a Markdown QC report
  (Section 3.8), and -- only if QC passes -- writes the LMD output file.
- preview_main(): the `lmd-preview-qc` early-checkpoint tool (Section 2.9,
  REVISED by item 3.8.1) — run while the sample is still on the non-LMD
  instrument, using the intended/etched fiducial file as a stand-in
  reference. Produces no LMD-importable output file, ever, but DOES write
  a Markdown QC report plus a combined multi-page QC plots PDF to
  --output-dir, reusing the exact same Section 3.1/3.2/3.7/3.8 functions
  the main entry point uses.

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

from lmd_fiducial_matching.config import (
    describe_config_source,
    load_config,
    resolve_instrument_config,
    shipped_config_path,
)
from lmd_fiducial_matching.core import (
    BarcodeProblem,
    OutputFolderProblem,
    OutputNames,
    apply_transform,
    output_names,
    prepare_output_folder,
    check_barcode_in_filenames,
    check_barcode_is_safe,
    compare_measured_vs_intended,
    confirm_overwrite,
    compute_residuals,
    determine_fiducial_count,
    fit_affine_transform,
    leave_one_out_cv,
    make_point_set,
    OperatorStop,
    resolve_fiducial_correspondence,
    resolve_out_of_bounds_targets,
    split_fiducials_and_targets,
)
from lmd_fiducial_matching.parsers import (
    InstrumentFileProblem,
    build_target_metadata_rows,
    extract_row_metadata,
    parse_palmrobo,
    select_parser,
)
from lmd_fiducial_matching.plotting import save_qc_plots_pdf
from lmd_fiducial_matching.qc import (
    CheckResult,
    QCResult,
    check_bounds,
    check_loo_cv,
    check_residuals,
    find_residual_outlier,
    run_qc_checks,
)
from lmd_fiducial_matching.reporting import generate_qc_report
from lmd_fiducial_matching.session import QCFailed, stop_message
from lmd_fiducial_matching.version import packages_line, version_line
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


def verify_barcode(
    barcode: str | None,
    ignore_barcode: bool,
    files: dict[str, str | Path],
    required: bool,
) -> str:
    """Run the barcode check FIRST in a run, before any file is read or any
    folder is created, and return the one-line status for the QC report.

    - Both `barcode` and `ignore_barcode` given: error (contradiction).
    - Neither given: an error when `required` (register), "NOT CHECKED" when
      not (preview). Calling the engine directly can therefore never skip the
      check by accident.
    - `ignore_barcode`: prints a loud notice on screen and returns an
      "IGNORED ... not verified" status, so a result can never be mistaken for
      a verified one.
    - Otherwise the barcode must be safe and be in every covered file NAME;
      a ValueError naming each offending file stops the run.
    """
    if barcode is not None and ignore_barcode:
        raise BarcodeProblem(
            "Barcode: give either a barcode or ignore the check, not both."
        )
    if ignore_barcode:
        print(
            f"\n{_RULE}\n  WARNING: the barcode check was ignored. The files are "
            f"NOT verified to belong to the same slide.\n{_RULE}\n"
        )
        return "IGNORED (files NOT verified to belong to one slide)"
    if barcode is None:
        if required:
            raise BarcodeProblem(
                "Barcode: a barcode is required. Give --barcode TEXT, or "
                "--ignore-barcode to skip the check on purpose."
            )
        return "NOT CHECKED (no barcode given)"
    checked = check_barcode_is_safe(barcode)
    check_barcode_in_filenames(checked, {k: str(v) for k, v in files.items()})
    return f"PASSED for barcode {checked}"


def _add_barcode_arguments(parser: argparse.ArgumentParser, required: bool) -> None:
    """Add --barcode and --ignore-barcode (item 11).

    `required=True` (lmd-register): the operator must give EXACTLY ONE of the
    two, so skipping the check is always a deliberate act, never an accident.
    `required=False` (lmd-preview-qc): both may be left out, in which case the
    report says the barcode was not checked. Giving both is always an error.
    """
    group = parser.add_mutually_exclusive_group(required=required)
    group.add_argument(
        "--barcode",
        default=None,
        help=(
            "The slide's barcode. Its exact text (capital letters matter) must "
            "appear in the FILE NAME (not the folder) of the LMD fiducials file "
            "and of the instrument file; the intended-fiducials file is "
            "exempt. A file name without it stops the run before any work. "
            "Letters, digits, '_', '-' and '.' only, at most 64 characters."
        ),
    )
    group.add_argument(
        "--ignore-barcode",
        action="store_true",
        help=(
            "Deliberately skip the barcode check. The screen and the QC report "
            "will say the barcode was NOT verified."
        ),
    )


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
        default=None,
        help=(
            "OPTIONAL. Path to a YAML QC threshold config file. Leave it out "
            "to use the settings file that ships with the tool (its values "
            "are uncalibrated placeholders, and every report says which "
            "file was used). A path that does not exist is an error; it "
            "never falls back to the shipped file."
        ),
    )
    _add_barcode_arguments(parser, required=True)
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument(
        "--output",
        default=None,
        help="Path to write the LMD-importable output file to.",
    )
    where.add_argument(
        "--output-dir",
        default=None,
        help=(
            "Folder to write the results to; the tool chooses the file names "
            "from the barcode (BARCODE_lmd_targets.txt, "
            "BARCODE_lmd_targets_qc_report.md, BARCODE_lmd_targets_plots.pdf; "
            "without a barcode: lmd_targets.txt, ...). Created if missing. "
            "Give this OR --output, not both."
        ),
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


def ensure_utf8_console_output() -> None:
    """Make printing the QC report safe on any terminal.

    The report contains a micro sign. A terminal whose encoding cannot
    represent it would otherwise make `print` raise UnicodeEncodeError in the
    middle of a run (after the work is done, before the operator sees the
    verdict). Reconfigure stdout/stderr to UTF-8, with `errors="replace"` as a
    last resort so a character the terminal still cannot show becomes a
    placeholder instead of crashing the run.

    Best effort only: some environments replace stdout with an object that has
    no `reconfigure` method (a test capture, an embedded console). That must
    never stop the tool, so such streams are left alone.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            continue


_RULE = "=" * 72


def print_qc_report(report_text: str) -> None:
    """Show the QC report between a heading and a closing banner.

    The ONE place the report banners are produced: both entry points use it, so
    the text an operator sees cannot differ between `lmd-register` and
    `lmd-preview-qc`, and an interface that captures output (session.py) shows
    exactly what the terminal would.
    """
    print(f"\n\n{_RULE}\n  QC REPORT\n{_RULE}\n")
    print(report_text)
    print(f"\n{_RULE}\n  END OF QC REPORT\n{_RULE}\n")


def _format_prompt(message: str) -> str:
    """Frame a question so it stands out from the surrounding output: blank
    lines above and below, a heavy rule line top and bottom, and a clear
    ">>>" marker on the line the operator types their answer on.
    """
    return (
        f"\n\n{_RULE}\n"
        f"  QUESTION -- your answer is needed\n"
        f"{_RULE}\n\n"
        f"{message}\n\n"
        f"{_RULE}\n"
        f">>> Your answer (y/n): "
    )


def _interactive_prompt(message: str) -> bool:
    """Ask the operator a real y/n question via stdin (plan Sections 1.5,
    2.6 -- this tool is only ever run interactively, no auto-confirm path
    exists anywhere).

    The question is framed with blank lines and rule lines (see
    `_format_prompt`) so it is easy to spot in the terminal; a blank line
    is printed after the answer so the output that follows starts clearly
    separated from it.
    """
    answer = input(_format_prompt(message)).strip().lower()
    print()
    return answer in ("y", "yes")


def run_registration(
    lmd_fiducials_path: str | Path,
    instrument_path: str | Path,
    instrument_type: str,
    intended_fiducials_path: str | Path,
    config_path: str | Path | None,
    output_path: str | Path | None,
    target_radius: float = 15,
    prompt_fn=_interactive_prompt,
    barcode: str | None = None,
    ignore_barcode: bool = False,
    output_dir: str | Path | None = None,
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
      11. check_bounds(...) (plan Section 3.5, REVISED by item 3.9 to
          severity="warn") + resolve_out_of_bounds_targets(...) (NEW,
          core.py) -- a THIRD interactive hard-gate, alongside
          correspondence-resolution (step 6) and measured-vs-intended
          (step 8): if any transformed target falls outside the fitted
          fiducial constellation's expanded hull, the operator is
          prompted to proceed or abort, then (if proceeding) to include
          or exclude those specific targets (default: exclude) from
          everything downstream. Declining the first prompt raises
          RuntimeError immediately -- no plots/report/output file are
          produced in that case, since this runs before any of them are
          generated.
      12. run_qc_checks(...) (plan Section 3.6) -- runs ALL Phase 3
          checks (3.1-3.5) and surfaces the Phase 1 correspondence
          warnings + Section 2.6 measured-vs-intended result.
      13. save_qc_plots_pdf (plan Section 3.7) -- all QC plots are ALWAYS
          generated as pages of ONE combined multi-page PDF (pass or
          fail), saved alongside output_path.
      14. generate_qc_report(...) (plan Section 3.8) -- the Markdown QC
          report is ALWAYS written (pass or fail) and also printed to the
          terminal -- its whole purpose is explaining the run's outcome,
          including WHY it failed if it did.
      15. If `qc_result.overall_passed` is False, this function raises
          RuntimeError IMMEDIATELY -- the final LMD output file is NEVER
          written in that case (though the plots PDF/report from steps
          13-14 already were). There is no override of any kind (no
          `--force`-equivalent flag exists anywhere in this tool),
          consistent with the project's "fail hard, fail fast" design
          principle.
      16. extract_row_metadata(lmd_fiducials_path) +
          build_target_metadata_rows(...) -- real per-row metadata for
          the writer (Section 2.5).
      17. write_palmrobo(...) -- the final LMD-importable output file.
          Only ever reached if step 15's QC gate passed.
    """
    # The version line is the FIRST thing on screen, even if the run stops a
    # moment later, so every outcome says which code was running (item 15).
    # The packages line follows it: which package versions did the maths.
    version = version_line()
    packages = packages_line()
    print(version)
    print(packages)

    # Exactly one way of saying where results go: a file path (`output_path`,
    # the original behaviour) or a folder (`output_dir`, the tool then chooses
    # the three file names from the barcode). Checked before anything else so a
    # contradictory call creates nothing.
    if (output_path is None) == (output_dir is None):
        raise ValueError(
            "run_registration needs exactly one of output_path (a file) or "
            "output_dir (a folder) to say where the results go."
        )

    # The barcode check runs FIRST: nothing is read or written for files that
    # may belong to a different slide. The intended-fiducials file is exempt.
    barcode_status = verify_barcode(
        barcode,
        ignore_barcode,
        {"LMD fiducials": lmd_fiducials_path, "instrument": instrument_path},
        required=True,
    )

    # A folder typed by the operator is checked, created and announced right
    # away (before any other work), so an unusable folder stops the run now,
    # not after the long calculation.
    if output_dir is not None:
        output_dir = prepare_output_folder(output_dir)
        print(f"Output folder: {output_dir}")
        names = output_names(
            output_dir, None if ignore_barcode else barcode, "register"
        )
    else:
        output_path = Path(output_path)
        names = OutputNames(
            lmd_file=output_path,
            report=output_path.with_name(f"{output_path.stem}_qc_report.md"),
            plots=output_path.with_name(f"{output_path.stem}_plots.pdf"),
        )

    # Earlier results at these names? Ask BEFORE any work; only a yes continues,
    # and then the old files are deleted so a new FAIL report can never sit next
    # to an old PASS LMD file.
    confirm_overwrite(names, prompt_fn)

    # config_path=None means "use the settings file shipped with the tool"; an
    # explicit path is used as given and is NEVER replaced by the shipped file
    # (a mistyped path must fail, not fall back silently).
    config = load_config(shipped_config_path() if config_path is None else config_path)
    resolved_config = resolve_instrument_config(config, instrument_type)
    margin_fraction = resolved_config["margin_fraction"]
    rigid_residual_threshold = resolved_config["rigid_residual_threshold"]

    lmd_fiducials = parse_palmrobo(lmd_fiducials_path)
    n = determine_fiducial_count(lmd_fiducials)

    # The intended/etched file ALSO drives a factorial correspondence search
    # (compare_measured_vs_intended), so it gets the same fiducial-count
    # check, and BEFORE any search runs. Previously it was parsed only after
    # resolve_fiducial_correspondence, so an oversized intended file reached a
    # search first and was reported only by a later, different message.
    intended_fiducials = parse_palmrobo(intended_fiducials_path)
    determine_fiducial_count(intended_fiducials)

    instrument_points = select_parser(instrument_type, instrument_path)
    make_point_set(instrument_points)

    fiducial_candidates, targets = split_fiducials_and_targets(instrument_points, n)

    resolved = resolve_fiducial_correspondence(
        fiducial_candidates,
        lmd_fiducials,
        margin_fraction=margin_fraction,
        prompt_fn=prompt_fn,
    )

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

    # Out-of-bounds-target resolution (plan Section 3.5's second design
    # correction, item 3.9) -- runs BEFORE run_qc_checks/plots/report, so
    # every downstream artifact reflects the operator's final, possibly-
    # filtered target set. check_bounds is now severity="warn" (it never
    # blocks the run on its own); the actual proceed/exclude decision is
    # made here, interactively, via resolve_out_of_bounds_targets. A
    # decline at the first prompt hard-fails immediately (RuntimeError,
    # propagated from resolve_out_of_bounds_targets) -- no output file,
    # report, or plots are produced in that case, since it happens before
    # any of those are generated.
    bounds_check_result = check_bounds(
        transformed_targets,
        lmd_fiducials,
        resolved_config["bounds_expansion_factor"],
    )
    transformed_targets = resolve_out_of_bounds_targets(
        transformed_targets,
        bounds_check_result.details,
        prompt_fn=prompt_fn,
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

    # The combined QC plots PDF and the Markdown QC report are ALWAYS
    # generated (plan Sections 3.7/3.8), regardless of whether QC passed
    # or failed -- the report's whole purpose is explaining WHY a run
    # failed, so it must exist even when the final LMD output file is
    # withheld below.
    output_path = names.lmd_file
    plots_pdf_path = names.plots
    report_path = names.report
    output_path.parent.mkdir(parents=True, exist_ok=True)
    save_qc_plots_pdf(
        lmd_fiducials=lmd_fiducials,
        predicted_fiducials=transformed_fiducials,
        per_point_residuals=per_point_residuals,
        rms=rms,
        target_radius=target_radius,
        transformed_targets=transformed_targets,
        output_path=plots_pdf_path,
    )

    report_text = generate_qc_report(
        qc_result=qc_result,
        plots_pdf_path=plots_pdf_path,
        run_metadata={
            "Version": version.removeprefix("Version: "),
            "Packages": packages.removeprefix("Packages: "),
            "lmd_fiducials_path": str(lmd_fiducials_path),
            "instrument_path": str(instrument_path),
            "instrument_type": instrument_type,
            "intended_fiducials_path": str(intended_fiducials_path),
            "settings_file": describe_config_source(config_path),
            "Barcode check": barcode_status,
            "target_radius": target_radius,
        },
    )
    # Explicit UTF-8: the report contains a micro sign, and the file must read
    # the same on every machine, not in the OS's default code page.
    report_path.write_text(report_text, encoding="utf-8")
    print_qc_report(report_text)

    if not qc_result.overall_passed:
        failing_messages = [
            c.message for c in qc_result.checks if c.severity == "fail" and not c.passed
        ]
        raise QCFailed(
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


# `QCFailed` is defined in session.py (so that module never imports cli.py) and
# imported above; it stays importable from here for existing callers and tests.


def _exit_with(message: str, code: int = 1) -> None:
    """Print a short, plain message (no traceback) and end the program."""
    print(f"\n{message}\n", file=sys.stderr)
    sys.exit(code)


def _run_cli(func) -> None:
    """Run a command-line entry point body and turn every EXPECTED way a run
    can end early into one short plain message and a non-zero exit code,
    instead of a Python traceback:

    - the operator answering "no" to a question (a deliberate stop);
    - a blocking QC check failing (the QC report already explains why);
    - Ctrl-C, or input that is closed/missing when a question is asked;
    - a missing input file.

    The wording and exit codes come from `session.stop_message`, the single
    place that decides them, so a browser interface shows identical text.
    Anything else is a genuine problem and still shows its full traceback.
    """
    try:
        func()
    except (
        OperatorStop,
        QCFailed,
        BarcodeProblem,
        OutputFolderProblem,
        InstrumentFileProblem,
        KeyboardInterrupt,
        EOFError,
        FileNotFoundError,
    ) as ended_early:
        stopped = stop_message(ended_early)
        # stop_message recognises every type caught above.
        assert stopped is not None
        message, code = stopped
        _exit_with(message, code)


def main(argv: list[str] | None = None) -> None:
    """Entry point for the `lmd-register` console script."""
    ensure_utf8_console_output()
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    _run_cli(
        lambda: run_registration(
            lmd_fiducials_path=args.lmd_fiducials,
            instrument_path=args.instrument,
            instrument_type=args.instrument_type,
            intended_fiducials_path=args.intended_fiducials,
            config_path=args.config,
            output_path=args.output,
            output_dir=args.output_dir,
            target_radius=args.target_radius,
            barcode=args.barcode,
            ignore_barcode=args.ignore_barcode,
        )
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
    point produces no LMD-importable file, ever. --output-dir (ADDED for
    item 3.8.1) is REQUIRED -- the Markdown QC report and combined QC
    plots PDF this entry point now produces (per Section 3.8.1's revision)
    need somewhere to be written; consistent with this project's "no
    silent defaults" convention, there is no default output directory.
    """
    parser = argparse.ArgumentParser(
        prog="lmd-preview-qc",
        description=(
            "Early preview QC checkpoint: run while the sample is still "
            "on the non-LMD instrument, before remounting on the LMD, "
            "using the intended/etched fiducial file as a stand-in "
            "reference. Produces a QC report + plots (no LMD output file)."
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
        default=None,
        help=(
            "OPTIONAL. Path to a YAML QC threshold config file. Leave it out "
            "to use the settings file that ships with the tool. A path that "
            "does not exist is an error; it never falls back to the shipped "
            "file."
        ),
    )
    _add_barcode_arguments(parser, required=False)
    parser.add_argument(
        "--output-dir",
        required=True,
        help=(
            "Directory to write the Markdown QC report (preview_qc_report.md) "
            "and combined multi-page QC plots PDF (preview_plots.pdf) to. "
            "Created if it does not already exist. No LMD-importable output "
            "file is ever produced by this entry point -- there is nothing "
            "to cut yet."
        ),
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
    config_path: str | Path | None,
    output_dir: str | Path,
    target_radius: float = 15,
    prompt_fn=_interactive_prompt,
    barcode: str | None = None,
    ignore_barcode: bool = False,
) -> str:
    """Top-level orchestration for the `lmd-preview-qc` early-checkpoint
    entry point (plan Section 2.9, REVISED by item 3.8.1 to use the same
    Markdown/plot reporting as the main `lmd-register` entry point -- see
    PROGRESS.md for the full discussion).

    Reuses the exact same Phase 1 core functions as `run_registration`
    (select_parser, make_point_set, determine_fiducial_count,
    split_fiducials_and_targets, resolve_fiducial_correspondence,
    fit_affine_transform, compute_residuals, leave_one_out_cv), with the
    intended/etched fiducial positions substituted in place of the
    not-yet-available freshly re-measured LMD positions. Produces NO
    LMD-importable output file, ever -- there is nothing to cut yet at
    this stage. It DOES now write a Markdown QC report
    (`preview_qc_report.md`) and a combined multi-page QC plots PDF
    (`preview_plots.pdf`) to `output_dir` (previously it wrote no files
    of any kind, only returning a plain-text string).

    Order of operations (plan Section 2.9, now reusing Section 3.1-3.8
    machinery directly rather than hand-rolling its own outlier/LOO-CV
    checks and report formatting):
      1. Parse the instrument file; immediately run make_point_set on it
         to hard-fail on any duplicate/empty name -- the EARLIEST point
         in the whole operational workflow such a problem can be caught.
      2. Resolve fiducial correspondence against the intended fiducials
         (same hard-gate + interactive-confirmation flow as the main
         entry point).
      3. Fit the affine transform, compute residuals, apply the transform
         to both the fiducials (for the overview/residuals plots) and
         any targets (for the targets plot, skipped entirely if there are
         none -- Section 3.1.1's calibration-only case).
      4. `check_residuals` (3.1, reusing `find_residual_outlier`) and
         `check_loo_cv` (3.2) are run as real `CheckResult`s -- the SAME
         functions the main entry point uses -- wrapped into a minimal
         `QCResult` (only these two checks apply meaningfully to this
         intended-fiducials-as-stand-in-reference scenario; the other
         Section 3.3-3.6 checks either need data this entry point doesn't
         have yet (e.g. the measured-vs-intended comparison, Section 2.6,
         which BY DEFINITION cannot run before the LMD remount) or aren't
         meaningful outside the main registration flow).
      5. save_qc_plots_pdf (3.7) renders all QC plots as pages of ONE
         combined PDF (the targets page is skipped if there are zero
         targets), and `generate_qc_report` (3.8) renders everything into
         one Markdown document, with the preview-specific caveat text
         passed via `extra_notes`.

    Returns the report as a plain-text string (also what's printed to the
    terminal by preview_main, and written verbatim to
    `output_dir/preview_qc_report.md`).
    """
    # Version line first, then the packages line, as in run_registration.
    version = version_line()
    packages = packages_line()
    print(version)
    print(packages)

    # Barcode check FIRST, before the output folder is even created. Optional
    # here: with no barcode the report says "NOT CHECKED". The LMD fiducials
    # file does not exist yet at this stage, so only the instrument file is
    # covered; the intended-fiducials file is exempt.
    barcode_status = verify_barcode(
        barcode,
        ignore_barcode,
        {"instrument": instrument_path},
        required=False,
    )

    output_dir = prepare_output_folder(output_dir)
    print(f"Output folder: {output_dir}")
    names = output_names(output_dir, None if ignore_barcode else barcode, "preview")
    confirm_overwrite(names, prompt_fn)

    # None = the shipped settings file; an explicit path never falls back.
    config = load_config(shipped_config_path() if config_path is None else config_path)
    resolved_config = resolve_instrument_config(config, instrument_type)

    intended_fiducials = parse_palmrobo(intended_fiducials_path)
    n = determine_fiducial_count(intended_fiducials)

    instrument_points = select_parser(instrument_type, instrument_path)
    make_point_set(instrument_points)

    fiducial_candidates, targets = split_fiducials_and_targets(instrument_points, n)

    resolved = resolve_fiducial_correspondence(
        fiducial_candidates,
        intended_fiducials,
        margin_fraction=0.5,
        prompt_fn=prompt_fn,
    )

    transform = fit_affine_transform(resolved.resolved_candidates, intended_fiducials)
    per_point_residuals_list, rms = compute_residuals(
        transform, resolved.resolved_candidates, intended_fiducials
    )
    per_point_residuals = {
        intended_fiducials[i].name: per_point_residuals_list[i]
        for i in range(len(intended_fiducials))
    }
    predicted_fiducials = apply_transform(transform, resolved.resolved_candidates)
    transformed_targets = apply_transform(transform, targets)

    outlier_name = find_residual_outlier(
        resolved.resolved_candidates, intended_fiducials
    )
    loo_result = leave_one_out_cv(resolved.resolved_candidates, intended_fiducials)

    checks: list[CheckResult] = [
        check_residuals(
            per_point_residuals,
            rms,
            resolved_config,
            outlier_name=outlier_name,
        ),
        check_loo_cv(loo_result, target_radius, resolved_config["tolerance_fraction"]),
    ]
    overall_passed = all(not (c.severity == "fail" and not c.passed) for c in checks)
    qc_result = QCResult(
        overall_passed=overall_passed,
        checks=checks,
        accuracy_estimate={
            "full_fit_rms": rms,
            "loo_cv_center_error": loo_result.center_point_error,
        },
    )

    plots_pdf_path = names.plots
    save_qc_plots_pdf(
        lmd_fiducials=intended_fiducials,
        predicted_fiducials=predicted_fiducials,
        per_point_residuals=per_point_residuals_list,
        rms=rms,
        target_radius=target_radius,
        transformed_targets=transformed_targets,
        output_path=plots_pdf_path,
    )

    caveat = (
        "CAVEAT: this is an ESTIMATE based on the intended/etched fiducial "
        "positions, not the final measured-at-LMD-session positions. Its "
        "validity depends on the measured-vs-intended deviation staying "
        "small and near-rigid (plan Section 2.6) -- a large deviation "
        "later would invalidate this preview's conclusions (this caveat "
        "applies primarily to a residual-outlier finding; a clean-"
        "residuals-but-high-LOO-CV finding, if it reflects genuine "
        "instrument-level nonlinear distortion, would be expected to "
        "persist regardless of which reference frame is used)."
    )

    report_text = generate_qc_report(
        qc_result=qc_result,
        plots_pdf_path=plots_pdf_path,
        run_metadata={
            "Version": version.removeprefix("Version: "),
            "Packages": packages.removeprefix("Packages: "),
            "instrument_path": str(instrument_path),
            "instrument_type": instrument_type,
            "intended_fiducials_path": str(intended_fiducials_path),
            "settings_file": describe_config_source(config_path),
            "Barcode check": barcode_status,
            "target_radius": target_radius,
        },
        extra_notes=caveat,
    )
    names.report.write_text(report_text, encoding="utf-8")

    return report_text


def preview_main(argv: list[str] | None = None) -> None:
    """Entry point for the `lmd-preview-qc` console script (plan Section
    2.9/3.8.1). Produces no LMD output file -- writes a Markdown QC report
    + a combined multi-page QC plots PDF to --output-dir, and prints the
    same report to the terminal.
    """
    ensure_utf8_console_output()
    parser = build_preview_arg_parser()
    args = parser.parse_args(argv)

    def _go() -> None:
        report = run_preview_qc(
            instrument_path=args.instrument,
            instrument_type=args.instrument_type,
            intended_fiducials_path=args.intended_fiducials,
            config_path=args.config,
            output_dir=args.output_dir,
            target_radius=args.target_radius,
            barcode=args.barcode,
            ignore_barcode=args.ignore_barcode,
        )
        print_qc_report(report)

    _run_cli(_go)


if __name__ == "__main__":
    main(sys.argv[1:])
