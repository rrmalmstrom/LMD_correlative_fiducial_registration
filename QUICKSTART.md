# Quick start for lab members

How to set up the tool and run it on your own files. It assumes all of your
files are PALMRobo exports.

> **Status: development / pre-calibration.** The QC thresholds are
> placeholders and have not been calibrated against real data. Do not rely on
> this tool for real dissections yet.

## 1. One-time setup

Get the code:

```sh
git clone https://github.com/rrmalmstrom/LMD_correlative_fiducial_registration.git
cd LMD_correlative_fiducial_registration
```

Install it (needs conda or mamba):

```sh
mamba env create -f environment.yml
conda activate lmd-fiducial-matching
pip install -e .
```

(No `mamba`? Use `conda env create -f environment.yml` instead.)

Make your own copy of the settings file:

```sh
cp config/qc_thresholds.example.yaml config.yaml
```

To get updates later, run `git pull` in the repository folder.

**Every time you open a new terminal,** run this before using the tool:

```sh
conda activate lmd-fiducial-matching
```

## 2. The files you need

Put your files in one folder, for example `~/my_slide/`. Every file is a
PALMRobo export.

| File | What it is | Where it comes from |
|---|---|---|
| **Intended fiducials** | The fiducial marks as they were **originally etched** on the slide. | Exported from the LMD right after etching. |
| **Instrument file** | The file from the **other microscope** (not the LMD). It lists the fiducials **first**, then the targets you want to cut. | Exported from the other microscope. |
| **LMD fiducials** | The fiducial marks **re-measured on the LMD today**, after the slide goes back on the LMD. | Exported from the LMD after you re-find the marks. |

Two rules for the instrument file:

- The **first rows must be the fiducials**, one for each fiducial in the LMD
  fiducials file. Everything after them is treated as a target.
- Every row needs a **unique name** (the `Comment` column).

## 3. Mode A: preview check

**When:** while the sample is still on the other microscope, before it goes
back on the LMD. It checks that your fiducial measurements are good enough
while you can still re-image. It does not make an LMD file.

```sh
lmd-preview-qc --intended-fiducials ~/my_slide/intended_fiducials.txt --instrument ~/my_slide/instrument.txt --instrument-type palmrobo --config config.yaml --output-dir ~/my_slide/preview
```

Replace the file names with yours. What each part means:

| Part | Meaning |
|---|---|
| `--intended-fiducials` | Your intended (etched) fiducials file |
| `--instrument` | Your instrument file |
| `--instrument-type palmrobo` | The format of the instrument file. Type `palmrobo` as is. |
| `--config` | Your settings file from step 1 |
| `--output-dir` | A folder to save the QC report and plots in (it is created for you) |

It prints a QC report and saves it, with plots, in the output folder.
`Overall Result: PASS` means the fiducials look good.

## 4. Mode B: full registration

**When:** once the slide is back on the LMD and you have re-measured the
fiducials. It converts your targets to LMD coordinates and writes the file you
import into the LMD, but only if QC passes.

```sh
lmd-register --lmd-fiducials ~/my_slide/lmd_fiducials.txt --intended-fiducials ~/my_slide/intended_fiducials.txt --instrument ~/my_slide/instrument.txt --instrument-type palmrobo --config config.yaml --output ~/my_slide/lmd_targets.txt
```

Replace the file names with yours. What each part means:

| Part | Meaning |
|---|---|
| `--lmd-fiducials` | Your LMD fiducials file (re-measured today) |
| `--intended-fiducials` | Your intended (etched) fiducials file. The tool compares it with the LMD fiducials to check this is the right slide. |
| `--instrument` | Your instrument file |
| `--instrument-type palmrobo` | The format of the instrument file. Type `palmrobo` as is. |
| `--config` | Your settings file from step 1 |
| `--output` | The name of the new LMD file to create. The QC report and plots are saved next to it. |

It prints a QC report. If every check passes, the new LMD import file is
written to the `--output` path.

## 5. If something goes wrong

There is no override. If a QC check fails, the report says which one and why,
the run ends with `RuntimeError: QC checks failed`, and no LMD file is
written. That is the tool working as intended, not a crash. Fix the cause
(usually a bad fiducial measurement or the wrong file) and run again.

The tool may also ask a `y/n` question, for example if the fiducials match in
a different order than listed. Read it and answer; `n` stops the run.

## More information

See [`README.md`](README.md) for the full documentation.
