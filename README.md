# LMD Fiducial Matching Tool

A coordinate correlation and co-registration tool for correlative
microscopy. It transforms object coordinates measured on a non-LMD
imaging instrument into the LMD's (laser microdissection) own coordinate
frame using matched fiducial markers, so the LMD can navigate to and
dissect the intended targets.

> **STATUS: development / pre-calibration.** The software pipeline
> (Phases 1-3 of the plan) is complete and tested, but every QC threshold
> in the configuration is an uncalibrated placeholder. **Do not rely on
> this tool for real dissections until the thresholds have been replaced
> with values derived from real data.** See
> [Status and known limitations](#status-and-known-limitations).

**New to the tool? Start with the [quick start guide](QUICKSTART.txt)**: clone,
set up, and try both modes on the example files in a few minutes.

Documents:

- [`plans/LMD_fiducial_matching_development_plan.md`](plans/LMD_fiducial_matching_development_plan.md:1)
  — the authoritative design and development plan.
- [`PROGRESS.md`](PROGRESS.md:1) — implementation status, design history,
  and the list of placeholder thresholds.
- [`LMD_fiducial_matching_background.txt`](LMD_fiducial_matching_background.txt:1)
  — the original design discussion.
- [`test_input_files/generated/README.md`](test_input_files/generated/README.md:1)
  — the real-data calibration-study files and what was learned from them.

## How it works

1. A sample is imaged on the LMD, which etches fiducial markers (current
   design: 5 fiducials — four corners plus one off-centre point, laid out
   asymmetrically so exactly one point-to-point correspondence fits).
2. The sample is imaged on another instrument, which exports fiducial and
   target coordinates.
3. The slide goes back on the LMD, and the fiducials are re-measured at the
   start of the session. Those freshly measured positions are the
   reference frame.
4. The tool fits an affine transform (least squares) from the instrument's
   fiducials to the re-measured LMD fiducials, applies it to the targets,
   runs a battery of QC checks, and — only if every blocking check passes —
   writes a PALMRobo-format file the LMD can import.

Key behaviours:

- **Fail hard, fail fast, no overrides.** There is no `--force` or
  `--assume-yes` flag. Every blocking failure stops the run and no output
  file is written. The tool is meant to be run interactively by an operator
  at the terminal.
- **No silent defaults.** The QC config file is required; every
  `--instrument-type` must have its own block in it.
- **Correspondence is never blindly trusted.** The first `N` rows of the
  instrument file are taken as fiducial candidates (where `N` is the number
  of rows in the LMD fiducial file), but a brute-force search verifies which
  candidate matches which reference fiducial, and refuses to proceed if the
  best match is not decisively better than the runner-up. The order of the
  fiducials in the files does not matter: if the best match differs from the
  file's row order, it is used silently.
- **Fiducials are always PALMRobo files.** `--lmd-fiducials` and
  `--intended-fiducials` are always exported from the LMD itself and parsed
  as PALMRobo. `--instrument-type` applies only to `--instrument`.
- **No units handling.** The affine fit absorbs scale differences between
  instruments; a units mismatch shows up as an implausible recovered scale.

## Setup

### 1. Create the conda environment

```sh
conda env create -f environment.yml
conda activate lmd-fiducial-matching
```

### 2. Install the package in editable mode

```sh
pip install -e .
```

This makes `import lmd_fiducial_matching` available inside the environment
and installs the `lmd-register`, `lmd-preview-qc` and `lmd-web` commands.

Supported computers: **macOS** (and Linux, which is what the automated tests run
on). **Windows is not supported.** conda must be installed first
(Miniconda is enough). After every `git pull`, run `pip install -e ".[test]"`
again so newly required packages are installed.

### 3. Run the tests

```sh
pytest
```

This auto-discovers everything under `tests/`.

## Configuration (optional)

The QC thresholds live in a YAML file. The tool ships one inside the package
(`src/lmd_fiducial_matching/data/qc_thresholds.yaml`, an exact copy of
[`config/qc_thresholds.example.yaml`](config/qc_thresholds.example.yaml:1); a
test keeps the two identical) and uses it when `--config` is left out. Every
QC report has a `settings_file` line naming the file that was used. To use your
own values, copy the example, review every value, and pass
`--config <path>`. A `--config` path that does not exist is an error; it never
falls back to the shipped file.

The file has a `defaults:` section and an `instruments:` section. Settings
in an instrument's block override `defaults` for that instrument only. Every
instrument type you run with `--instrument-type` (for example `palmrobo`,
`generic_csv`) **must** have a block under `instruments:`; an empty block
(`my_instrument: {}`) is a valid, deliberate opt-in to the defaults, but a
missing block is an error.

| Key | Meaning |
|---|---|
| `residual_rms_threshold` | Maximum full-fit RMS residual at the fiducials (LMD units, µm). |
| `tolerance_fraction` | LOO-CV and full-fit accuracy limit = `tolerance_fraction × --target-radius`. |
| `scale_range` | Plausible `[min, max]` recovered scale (catches units mismatches). Blocking. |
| `max_shear` | Largest acceptable shear (degrees, size only, taken modulo 180°). Blocking. |
| `expected_rotations`, `rotation_tolerance` | Per-instrument list of expected slide rotations and slack, in degrees. An unexpected rotation is a warning only. |
| `expected_flip` | Whether this instrument is expected to give a mirrored view. A mismatch in either direction is blocking. |
| `margin_fraction` | Correspondence decisiveness, as a fraction of the constellation's own worst-case geometric separation. |
| `bounds_expansion_factor` | How far beyond the fiducials' convex hull a target may land before it is flagged. |
| `max_condition_number` | Degeneracy/collinearity limit on the fit's design matrix. |
| `rigid_residual_threshold` | Maximum residual of the rotation+translation alignment between measured and intended fiducials. |

Remember that **all of these are placeholders** until calibrated.

## Usage

### Main registration tool — `lmd-register`

Run once the sample is back on the LMD and fiducials have been freshly
re-measured for the current session:

```sh
lmd-register \
  --lmd-fiducials measured_fiducials.txt \
  --intended-fiducials etched_fiducials.txt \
  --instrument scope_export.csv \
  --instrument-type generic_csv \
  --barcode S001 \
  --output-dir results \
  --target-radius 15
```

| Argument | Required | Description |
|---|---|---|
| `--lmd-fiducials` | yes | Freshly re-measured fiducials, PALMRobo format, exported from the LMD. |
| `--intended-fiducials` | yes | The originally etched fiducial layout, PALMRobo format, exported from the LMD at etching time. Used for the mandatory measured-vs-intended check. |
| `--instrument` | yes | The non-LMD instrument's fiducial + target export. |
| `--instrument-type` | yes | Parser/config key for `--instrument` (`palmrobo`, `generic_csv`, ...). |
| `--barcode` or `--ignore-barcode` | exactly one | The slide barcode: its exact text (case-sensitive) must be in the file **name** of `--lmd-fiducials` and `--instrument` (the intended file is exempt), or the run stops before any work. Letters, digits, `_ - .`, at most 64 characters. `--ignore-barcode` skips the check on purpose; the screen and the report then say the barcode was NOT verified. |
| `--output-dir` or `--output` | exactly one | `--output-dir`: a folder; the tool names the files `BARCODE_lmd_targets.txt`, `BARCODE_lmd_targets_qc_report.md`, `BARCODE_lmd_targets_plots.pdf` (without a barcode: `lmd_targets.*`). Created if missing, checked to be writable, full path printed. `--output FILE`: the LMD file's own path; report and plots go next to it. |
| `--config` | no | QC threshold YAML (see above); the shipped file is used when omitted. |
| `--target-radius` | no (default 15) | Characteristic radius of the dissection targets in LMD units (µm). Must be positive. |

Outputs (names shown without a barcode; with `--barcode S001` each starts with `S001_`;
with `--output FILE` they sit next to FILE):

- `lmd_targets.txt` — the LMD-importable PALMRobo file. **Only written if
  QC passes.** Fiducial rows carry the *transformed* fiducial positions (so
  you can drive the stage to each one and confirm the transform lands on the
  physical marks) and their own metadata; target rows copy the first
  fiducial row's metadata, with `Z` set to the average fiducial Z and `No`
  continuing to count up.
- `lmd_targets_qc_report.md` — Markdown QC report (always written, pass or
  fail, and also printed to the terminal).
- `lmd_targets_plots.pdf` — multi-page plots PDF (always written): fiducial
  fit overview, fiducial residuals versus the target radius, and the
  measured fiducials with the transformed targets (this page is omitted when
  there are no targets).

Before any work, if results from an earlier run are already at the output
names, the tool lists them and asks `Overwrite them? [y/N]`. Only `y`
continues, and then the old files (including an old LMD file) are deleted, so an
old PASS can never sit next to a new FAIL. Anything else stops with nothing
changed. A folder at an output name is never deleted.

The first line of every run is `Version: <short commit id> (<commit date>)`, and
the same line is in every QC report. `, with UNSAVED CHANGES` is added if the tool's
folder has uncommitted edits; `Version: UNKNOWN (could not read git)` if git cannot
be read. It is a label only and never stops a run.

The second line is `Packages: python 3.x.x, numpy ..., scipy ..., scikit-image ...,
matplotlib ..., pyyaml ...`: the exact package versions installed on that computer
(also in every QC report). If two computers ever disagree on a result, compare these
lines first. A package that is missing is shown as `NOT INSTALLED`. The package
versions in `environment.yml` and `pyproject.toml` have a floor (the tested version)
and a ceiling (the next big release); they must be identical in both files, which
`tests/test_dependency_files.py` checks. To allow a newer big release, test on it and
raise the ceiling in BOTH files.

Interactive prompts you may see (always a real y/n answer, never
auto-confirmed). Each one is framed by a row of `=` signs and blank lines so
it stands out from the rest of the output:

0. Overwrite the earlier results? (see above)
1. Fewer fiducials were measured than were etched, and one specific fiducial
   was decisively identified as missing: continue with the remaining ones?
2. One or more transformed targets fall outside the expanded fiducial hull:
   proceed at all? If yes, include them in the output? (default: exclude;
   excluded targets are omitted from the output entirely.)

Declining prompt 1 or the first question of prompt 2 stops the run.

The order of the fiducials in your files does not matter, so there is no
question about it: the tool matches them by geometry and refuses to continue
only if the match is ambiguous.

### Early preview checkpoint — `lmd-preview-qc`

Run while the sample is still on the non-LMD instrument, before remounting on
the LMD, to catch fixable problems (a bad fiducial measurement, or an
unachievable accuracy target) while there is still time to re-image:

```sh
lmd-preview-qc \
  --intended-fiducials etched_fiducials.txt \
  --instrument scope_export.csv \
  --instrument-type generic_csv \
  --barcode S001 \
  --output-dir preview_out \
  --target-radius 15
```

`--barcode` / `--ignore-barcode` are optional here (neither: the report says
`NOT CHECKED`); with a barcode only the instrument file name is checked and the
output names start with it (`S001_preview_qc_report.md`, `S001_preview_plots.pdf`).
The same overwrite question applies.

It uses the etched layout as a stand-in reference, checks name uniqueness
first, then looks for a single outlier fiducial (and names it if found),
then compares the leave-one-out accuracy estimate to the target radius.
It writes `preview_qc_report.md` and `preview_plots.pdf` to `--output-dir`
(required) and **no LMD output file**. The report carries a caveat: it is an
estimate based on the etched positions, not the final measured ones.

### Browser page — `lmd-web` and the launcher

`lmd-web` starts a form in your browser for the same two jobs (an LMD fiducials
file chosen means Register mode, none means Preview mode; the banner says
which). Everything runs on your own computer: the server listens on `127.0.0.1`
only, every address contains a random per-run code, and nothing is uploaded
anywhere. The output folder cannot be picked with a folder window (a web page is never
told a folder's real path), so the page shows the Finder steps for copying the path
(right-click the folder, hold Option, "Copy ... as Pathname", paste); nothing is
pre-filled. **Quit the tool** (bottom of the page, asks for confirmation, refused while a
run is going) ends the program normally, so the launcher does not start it again.
The black text panel shows exactly what the command line would print
(starting with the Version line), questions appear with Yes / No buttons, and a
question nobody answers never counts as yes. After a successful run the form is
locked ("one run per start"); **Restart for next slide** ends the program with exit
code 75. A failed or stopped run leaves the form editable.

`launcher/LMD_fiducial_matching.command` is the double-click way to start it on a
Mac: it finds conda, creates the environment on the first start, fetches the
`main` branch on every start (asking before it runs the installed version if
the update cannot be checked or applied), and starts again when the page asks for a
restart. See QUICKSTART.txt, step 8.

The launcher also keeps the conda environment in step with the code, so nobody has to
update it by hand. It saves a small record (`launcher/.env_stamp_<environment name>`,
ignored by git) of the `environment.yml` + `pyproject.toml` the environment was last
built from. On every start it compares that record with the current files; if they
differ (after an update, after a manual `git pull`, or after an earlier setup that was
interrupted) it runs `conda env update --prune` and `pip install -e .` before the tool
starts, and saves the record only when both succeed (so a failed attempt is retried on
the next start). Deleting that file simply makes the next start repeat the update once.
Starting the tool by hand with `lmd-web` does NOT do this check; only the launcher does.

## QC checks

Run by `lmd-register` (see plan Section 4.4 for details). **Blocking** checks
stop the run; **warnings** appear in the report only.

| Check | Severity |
|---|---|
| Residual RMS and single-outlier identification | blocking |
| Full-fit residual versus target radius | blocking |
| Leave-one-out CV center-point error versus target radius (a deliberately conservative estimate) | blocking |
| Scale and shear sanity | blocking |
| Flip versus the instrument's `expected_flip` | blocking |
| Geometry degeneracy / collinearity | blocking |
| Rotation versus `expected_rotations` | warning |
| Targets outside the expanded fiducial hull | warning (plus the interactive prompts above) |
| Zero targets in the instrument file | warning |

Hard gates that raise before QC even runs: fewer than 4 fiducials, duplicate
or empty names, ambiguous or declined correspondence, and a failed
measured-vs-intended check (wrong or damaged slide, scrambled labels).

## Adding a new instrument

1. Write a parser in `src/lmd_fiducial_matching/parsers.py` (copy
   `parse_generic_csv` as a template) and a detector function, and register
   both in `INSTRUMENT_REGISTRY`.
2. Add an `instruments:` block for it in your QC config (an empty `{}` block
   uses the defaults; set `expected_flip` etc. there).
3. Add a real example export as a test fixture under `tests/fixtures/`.

No changes to the core library are needed.

## Repository layout

```
src/lmd_fiducial_matching/
  core.py        point types, correspondence search, fits, residuals, LOO-CV
  parsers.py     PALMRobo and generic CSV parsers, instrument registry
  writer.py      PALMRobo writer
  qc.py          QC check functions and the aggregator
  plotting.py    QC plots (combined PDF)
  reporting.py   Markdown QC report
  config.py      YAML config loading and per-instrument resolution
  cli.py         lmd-register and lmd-preview-qc
config/          example QC threshold config (copy and edit)
plans/           development plan and per-topic plans
scripts/         one-off analysis and batch-run scripts (not part of the package)
test_input_files/  real source files and generated calibration-study files
tests/           pytest suite and fixtures
```

## Status and known limitations

- **Placeholder thresholds.** Every numeric threshold in the config is a
  hand-chosen placeholder. The tests prove the code's logic, not that any
  threshold is right. The authoritative list is at the top of
  [`PROGRESS.md`](PROGRESS.md:1). Calibration is waiting on lab tests
  (fiducial pattern, objectives).
- **Untested on real data:** the measured-vs-intended check (the
  real-data runs used the measured file as a stand-in for the etched
  layout) and the interactive prompt paths.
- **Real-data findings so far** (idealized same-slide, same-technician data):
  cross-shaped fiducial marks register more tightly than circles; there are
  consistent systematic offsets between objectives. Details are in
  [`test_input_files/generated/README.md`](test_input_files/generated/README.md:1).
- **Phantom extra fiducial not detected:** if more fiducials were imaged on
  the non-LMD instrument than were re-measured on the LMD, the extra
  fiducial row is treated as a target (plan Section 5, item 8).
- **PALMRobo import encoding is unconfirmed.** The parser tries UTF-8 then
  cp1252; the writer refuses any non-ASCII text, tabs or newlines in the
  text it copies, rather than guess an encoding.
- **The fiducial layout may not be final.** Margin figures in the docs are
  properties of the current sample layout.
- **Not yet built:** cross-instrument consistency checking, and plan
  Phases 4-5 (validation against ground truth and physical closed-loop
  testing; operator protocol documentation).

## Development

- **TDD workflow**: write failing tests first, then implement.
- **Style**: functional — `typing.NamedTuple` data containers with no
  methods, free functions for all behavior, no mutation of inputs. See the
  plan's Section 2.4 for the rationale.
- **Formatting**: run `black .` before committing.
- **Tests**: `pytest` from the repository root (a test-only dependency,
  `pypdf`, is included in `environment.yml`).
