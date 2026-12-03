# Item 2 — End-to-end `lmd-register` run on generated calibration files

## Status
Planned, not yet executed. Item 1 (QC threshold calibration) is **parked** until
lab tests settle fiducial pattern (cross vs. circle), objectives, etc.

## Goal
Run the full `lmd-register` pipeline (not just `lmd-preview-qc`) on real data for
the first time, to confirm the QC gates, interactive prompts, writer, report and
plots PDF behave correctly on real (non-synthetic) data.

## Runs (6 total)
Reference (`--lmd-fiducials`) is always the slidepos1 file matching the test
file's pattern AND etching objective (avoids the objective confound documented
in `test_input_files/generated/README.md`).

| # | `--instrument` file | `--lmd-fiducials` reference |
|---|---|---|
| 1 | `other_instrument_slidepos2_cross_center_40X.txt` | `lmd_fiducials_slidepos1_cross_center_40X.txt` |
| 2 | `other_instrument_slidepos2_circle_center_40X.txt` | `lmd_fiducials_slidepos1_circle_center_40X.txt` |
| 3 | `other_instrument_slidepos3_cross_center_40X.txt` | `lmd_fiducials_slidepos1_cross_center_40X.txt` |
| 4 | `other_instrument_slidepos3_circle_center_40X.txt` | `lmd_fiducials_slidepos1_circle_center_40X.txt` |
| 5 | `other_instrument_slidepos3_circle_center_63X_variantA.txt` | `lmd_fiducials_slidepos1_circle_center_63X.txt` |
| 6 | `other_instrument_slidepos3_circle_center_63X_variantB.txt` | `lmd_fiducials_slidepos1_circle_center_63X.txt` |

- `--instrument-type palmrobo` for all runs.
- `--intended-fiducials`: the same slidepos1 reference file (a **stand-in**; the
  dataset has no separate etched-layout file). The measured-vs-intended check is
  therefore trivially passing and is NOT being validated here.
- `--config`: a throwaway copy of `config/qc_thresholds.example.yaml` (thresholds
  are uncalibrated placeholders; failures against them are information, not bugs).
- `--target-radius`: default (15).
- Interactive prompts: answered via injected `prompt_fn` in a driver script, with
  every prompt and answer logged.

## What to observe per run
1. Completes, or fails at which gate; is the failure message clear?
2. Shear/flip handling on mirrored slidepos3 data (recovered shear is near
   +/-180 degrees with `flip_detected=True`; example config `shear_range` is
   `[-45, 45]`) — does `check_transform_sanity` wrongly fail legitimate mirrored
   data? Also `expected_flip: false` vs. real flip on slidepos3 (expect a "warn"
   from `check_flip_expectation`).
3. Output file, QC Markdown report and `*_plots.pdf` produced and sensible.
4. Interactive prompt behavior on real data (correspondence, out-of-bounds).
5. Variants A vs. B: does QC visibly distinguish them?

## Constraints
- No changes to `src/`. Only a new script under `scripts/` and artifacts under
  `test_input_files/generated_qc_runs/register_e2e/` (gitignored directory).
- Nothing committed without user approval.

## Deliverable
A short findings summary appended to `test_input_files/generated/README.md`'s
"Not yet done" section (or a new section), only after discussing results with the
user.
