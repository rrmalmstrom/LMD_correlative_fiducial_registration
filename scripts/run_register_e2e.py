"""End-to-end `lmd-register` run on a handful of generated calibration files.

Data-analysis utility, NOT part of the shipped package (same category as
scripts/run_preview_qc_batch.py). See plans/item2_register_e2e_plan.md for
the full rationale.

Purpose: this is the first time the FULL `run_registration` pipeline (not
just `run_preview_qc`) runs against real, non-synthetic multi-row PALMRobo
data. For each run it records:
  - whether it completed, or failed (and the exact exception + message);
  - every interactive prompt that was raised and the answer given;
  - whether the output file, QC report and plots PDF were produced;
  - the per-check QC results parsed from the Markdown report.

IMPORTANT CAVEATS:
  - `--intended-fiducials` is the SAME slidepos1 reference file used for
    `--lmd-fiducials` (a stand-in; the dataset has no separate etched-layout
    file), so the measured-vs-intended check is trivially passing and is NOT
    being validated here.
  - The config is a throwaway copy of config/qc_thresholds.example.yaml with
    UNCALIBRATED placeholder thresholds. A failure against those is
    information, not necessarily a bug.
  - All data is same-slide / same-technician / same-LMD (idealized).

Prompt policy: every interactive prompt is answered "n" (decline) by
default so a run can never silently proceed past a gate; pass
`--answer-yes` to answer "y" to everything instead. Every prompt message
and the answer given is logged either way.

Usage:
    conda run -n lmd-fiducial-matching python scripts/run_register_e2e.py [--answer-yes]

Idempotent: re-running overwrites every file this script writes under
test_input_files/generated_qc_runs/register_e2e/ (gitignored).
"""

from __future__ import annotations

import argparse
import shutil
import traceback
from pathlib import Path

from lmd_fiducial_matching.cli import run_registration

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATED_DIR = REPO_ROOT / "test_input_files" / "generated"
OUTPUT_ROOT = REPO_ROOT / "test_input_files" / "generated_qc_runs" / "register_e2e"
EXAMPLE_CONFIG = REPO_ROOT / "config" / "qc_thresholds.example.yaml"

# (instrument file, matching slidepos1 reference file) -- reference matches
# BOTH pattern and etching objective, per the README's objective-confound
# correction.
RUNS: list[tuple[str, str]] = [
    (
        "other_instrument_slidepos2_cross_center_40X.txt",
        "lmd_fiducials_slidepos1_cross_center_40X.txt",
    ),
    (
        "other_instrument_slidepos2_circle_center_40X.txt",
        "lmd_fiducials_slidepos1_circle_center_40X.txt",
    ),
    (
        "other_instrument_slidepos3_cross_center_40X.txt",
        "lmd_fiducials_slidepos1_cross_center_40X.txt",
    ),
    (
        "other_instrument_slidepos3_circle_center_40X.txt",
        "lmd_fiducials_slidepos1_circle_center_40X.txt",
    ),
    (
        "other_instrument_slidepos3_circle_center_63X_variantA.txt",
        "lmd_fiducials_slidepos1_circle_center_63X.txt",
    ),
    (
        "other_instrument_slidepos3_circle_center_63X_variantB.txt",
        "lmd_fiducials_slidepos1_circle_center_63X.txt",
    ),
]


def _with_expected_flip(config_text: str, expected_flip: bool) -> str:
    """Return config_text with `expected_flip` rewritten in BOTH places that
    matter for a `palmrobo` run: the `defaults:` value (two-space indent) AND
    the `instruments: palmrobo:` block (four-space indent). The instrument
    block takes precedence over `defaults` in the config merge, so changing
    only `defaults` would silently have no effect. `generic_csv` is left
    alone (these runs never use it). Fails loudly if either line is not found,
    rather than silently running with the wrong expectation."""
    value = "true" if expected_flip else "false"
    lines = config_text.splitlines(keepends=True)

    defaults_idx = next(
        (i for i, ln in enumerate(lines) if ln.startswith("  expected_flip:")), None
    )
    if defaults_idx is None:
        raise RuntimeError("no '  expected_flip:' line found under defaults")
    lines[defaults_idx] = f"  expected_flip: {value}\n"

    palmrobo_idx = next(
        (i for i, ln in enumerate(lines) if ln.startswith("  palmrobo:")), None
    )
    if palmrobo_idx is None:
        raise RuntimeError("no '  palmrobo:' block found under instruments")
    for j in range(palmrobo_idx + 1, len(lines)):
        if lines[j].startswith("    expected_flip:"):
            lines[j] = f"    expected_flip: {value}\n"
            break
        if lines[j].strip() and not lines[j].startswith("    "):
            break  # left the palmrobo block without finding the line
    else:
        raise RuntimeError("no '    expected_flip:' line found in the palmrobo block")
    if not lines[j].startswith(f"    expected_flip: {value}"):
        raise RuntimeError("no '    expected_flip:' line found in the palmrobo block")
    return "".join(lines)


def _run_one(
    instrument_file: str,
    reference_file: str,
    answer_yes: bool,
    expected_flip: bool | None = None,
    label: str = "",
) -> dict[str, object]:
    """Run `run_registration` once; never raise -- always return a summary."""
    run_name = Path(instrument_file).stem
    run_dir = OUTPUT_ROOT / label / run_name if label else OUTPUT_ROOT / run_name
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)

    # Throwaway config copy, per the plan: never point at the shipped example
    # directly, so editing it for a one-off experiment can't leak back.
    config_copy = run_dir / "config_used.yaml"
    shutil.copyfile(EXAMPLE_CONFIG, config_copy)

    output_path = run_dir / "output.txt"
    prompts: list[str] = []

    def logging_prompt(message: str) -> bool:
        prompts.append(message)
        return answer_yes

    if expected_flip is not None:
        # Edit ONLY the throwaway copy, never the shipped example config.
        config_copy.write_text(
            _with_expected_flip(config_copy.read_text(), expected_flip)
        )

    outcome: dict[str, object] = {
        "run": run_name,
        "instrument_file": instrument_file,
        "reference_file": reference_file,
        "completed": False,
        "exception_type": "",
        "exception_message": "",
        "prompts": prompts,
        "output_exists": False,
        "report_exists": False,
        "plots_pdf_exists": False,
        "report_path": str(run_dir / "output_qc_report.md"),
    }

    try:
        run_registration(
            lmd_fiducials_path=GENERATED_DIR / reference_file,
            instrument_path=GENERATED_DIR / instrument_file,
            instrument_type="palmrobo",
            # Stand-in: same slidepos1 reference used as the "intended" layout.
            intended_fiducials_path=GENERATED_DIR / reference_file,
            config_path=config_copy,
            output_path=output_path,
            target_radius=15,
            prompt_fn=logging_prompt,
        )
        outcome["completed"] = True
    except BaseException as exc:  # noqa: BLE001 -- record EVERYTHING, incl. SystemExit
        outcome["exception_type"] = type(exc).__name__
        outcome["exception_message"] = str(exc)
        (run_dir / "traceback.txt").write_text(traceback.format_exc())

    outcome["output_exists"] = output_path.exists()
    outcome["report_exists"] = (run_dir / "output_qc_report.md").exists()
    outcome["plots_pdf_exists"] = (run_dir / "output_plots.pdf").exists()
    return outcome


def _print_summary(outcomes: list[dict[str, object]]) -> None:
    print("\n" + "=" * 78)
    print(
        "lmd-register END-TO-END SUMMARY (idealized same-LMD data, stand-in intended file)"
    )
    print("=" * 78)
    for o in outcomes:
        status = "COMPLETED" if o["completed"] else "FAILED"
        print(f"\n[{status}] {o['run']}")
        print(f"  reference : {o['reference_file']}")
        if not o["completed"]:
            print(f"  exception : {o['exception_type']}")
            print(f"  message   : {o['exception_message']}")
        prompts = o["prompts"]
        print(f"  prompts   : {len(prompts)}")  # type: ignore[arg-type]
        for p in prompts:  # type: ignore[union-attr]
            print(f"    - {p}")
        print(
            "  artifacts : output={} report={} plots_pdf={}".format(
                o["output_exists"], o["report_exists"], o["plots_pdf_exists"]
            )
        )
        print(f"  report    : {o['report_path']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--answer-yes",
        action="store_true",
        help='Answer "y" to every interactive prompt (default: answer "n").',
    )
    parser.add_argument(
        "--expected-flip",
        choices=["true", "false"],
        default=None,
        help=(
            "Override `expected_flip` in each run's THROWAWAY config copy "
            "(the shipped example config is never modified). Default: leave "
            "the example config's value (false)."
        ),
    )
    parser.add_argument(
        "--label",
        default="",
        help=(
            "Sub-folder under register_e2e/ for this batch's outputs, so "
            "different batches (e.g. expected_flip_true) do not overwrite "
            "each other."
        ),
    )
    args = parser.parse_args()
    expected_flip = None if args.expected_flip is None else args.expected_flip == "true"

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    outcomes = [
        _run_one(
            instrument_file,
            reference_file,
            args.answer_yes,
            expected_flip=expected_flip,
            label=args.label,
        )
        for instrument_file, reference_file in RUNS
    ]
    _print_summary(outcomes)


if __name__ == "__main__":
    main()
