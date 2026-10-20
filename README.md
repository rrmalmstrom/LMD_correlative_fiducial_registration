# LMD Fiducial Matching Tool

A coordinate correlation and co-registration tool for correlative
microscopy. It transforms object coordinates measured on a non-LMD
imaging instrument into the LMD's own coordinate frame using matched
fiducial markers, so the LMD (laser microdissection) instrument can
navigate to and dissect the intended targets.

See [`plans/LMD_fiducial_matching_development_plan.md`](plans/LMD_fiducial_matching_development_plan.md:1)
for the full design and development plan, and
[`PROGRESS.md`](PROGRESS.md:1) for implementation status.

## Setup

### 1. Create the conda/mamba environment

```sh
mamba env create -f environment.yml
conda activate lmd-fiducial-matching
```

(If you don't have `mamba`, `conda env create -f environment.yml` works too,
just slower.)

### 2. Install the package in editable mode

```sh
pip install -e .
```

This makes `import lmd_fiducial_matching` available from anywhere inside
the environment, and installs the `lmd-register` and `lmd-preview-qc`
command-line entry points.

### 3. Run the tests

```sh
pytest
```

This auto-discovers everything under `tests/`.

## Usage

### Main registration tool

Run once the sample is back on the LMD and fiducials have been
freshly re-measured for the current session:

```sh
lmd-register \
  --lmd-fiducials measured_fiducials.txt \
  --instrument scope_export.csv \
  --instrument-type generic_csv \
  --output lmd_targets.txt \
  --target-radius 15
```

Add `--intended-fiducials etched_fiducials.txt` to enable the
measured-vs-intended redundancy check (Section 2.6 of the plan).

### Early preview checkpoint

Run while the sample is still on the non-LMD instrument, before
remounting on the LMD, to catch fixable problems (a bad fiducial
measurement, or an unachievable accuracy target) while there is still
time to re-image:

```sh
lmd-preview-qc \
  --intended-fiducials etched_fiducials.txt \
  --instrument scope_export.csv \
  --instrument-type generic_csv \
  --target-radius 15
```

This produces only a QC report — no LMD output file (there is nothing
to cut yet at this stage).

## Development

- **TDD workflow**: write failing tests first, then implement.
- **Style**: functional — `typing.NamedTuple` data containers with no
  methods, free functions for all behavior. See the plan's Section 2.4
  for the full rationale.
- **Formatting**: run `black .` before committing.
