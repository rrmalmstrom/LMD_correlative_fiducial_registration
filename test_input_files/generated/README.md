# Generated test input files — fiducial-marking-pattern / objective study

This directory contains 27 PALMRobo-format files, all derived from the
four real source files under
[`test_input_files/refiducialcoordinates/`](../refiducialcoordinates),
by [`scripts/generate_test_subsets.py`](../../scripts/generate_test_subsets.py).
They support a calibration study investigating which fiducial-marking
strategy (mark pattern x objective) produces the most accurate
registration, using the real slide re-measured at three different stage
positions.

**To regenerate from scratch:**
```sh
conda run -n lmd-fiducial-matching python scripts/generate_test_subsets.py
```
The script is idempotent — every file it writes is deterministically
overwritten from the same four source files, so re-running it after a
source file or the selection logic changes reproduces the full set
consistently. See the script's own module docstring for the full
rationale and implementation detail behind every decision summarized
below.

## Physical background

The same physical slide was imaged at three **distinct** physical stage
positions/mountings (not simply the same position revisited) — confirmed
directly by the raw coordinates themselves, which differ by tens of
thousands of micrometers between positions, far more than an in-place
rotation alone would produce:

- **Slide position 1** ("slidepos1") — the baseline mounting.
- **Slide position 2** ("slidepos2") — a genuinely different stage
  mounting location (translation/rotation relative to position 1) --
  e.g. `M0_cross_center_40X` is at (102217.9, 35978.6) here vs.
  (135200.8, 35994.3) at slide position 1.
- **Slide position 3** ("slidepos3") — ALSO a genuinely different stage
  mounting location from BOTH position 1 and position 2, which is
  additionally **inverted and rotated 180°** relative to the others (a
  deliberate mirror-image + large-rotation test case, not merely
  position 1 flipped in place) -- e.g. `M0_cross_center_40X` is at
  (69184.9, 38641.1) here, confirming a distinct mounting location on
  top of the inversion/rotation.

At each of the slide's 5 physical fiducial markers (M0–M4), several
different sub-marks were etched/measured as part of this same
calibration study: a **cross_center** mark and a **circle_center** mark
(line-alignment sub-marks also exist in the source data but are
deliberately excluded from this study, per explicit instruction). Each
sub-mark's `Comment` column follows the convention
`{marker}_{mark_type}_{objective_used_to_make_the_mark}` (e.g.
`M0_cross_center_40X`) — the trailing token records which microscope
objective (10X/40X/63X) was used when the mark was originally
etched/placed. Separately, the file's `Objective` column records which
objective was used to **measure** (image) that row during this
particular re-export session — not necessarily the same objective as the
one embedded in the Comment.

Each physical target/ROI (`R0`/`R1`/`ROI_0`–`ROI_3`, the same four
physical regions-of-interest across all three slide positions, just with
slightly inconsistent naming between the slidepos1 ROI file and the
slidepos2/3 files) similarly has two sub-marks: `square_LL` and
`circle_center`. Both sub-marks are kept as separate target points in
every generated "other-instrument" file (no reduction to one
representative point per ROI, unlike the fiducial pattern selection
described below).

## The two file roles

**1. LMD-fiducials reference files** — stand in for the file produced by
freshly re-measuring fiducials at the start of an LMD session. Built
**only from slide position 1** (the baseline mounting), fiducials only,
no ROI/target rows. One file per (mark pattern × made-with-objective)
combination:

```
lmd_fiducials_slidepos1_{cross_center|circle_center}_{10X|40X|63X}.txt
```

6 files total — slide position 1 has complete 10X/40X/63X coverage for
both patterns.

**2. "Other-instrument" files** — stand in for a non-LMD instrument's
export (fiducials + target/ROI rows) that needs registering back onto
the LMD frame. Built from **all three slide positions**:

- **Slide position 1** (12 files): since this is the same mounting used
  to build the LMD-fiducials reference files, registering a
  slide-position-1 "other-instrument" file against the matching
  slide-position-1 LMD-fiducials file is expected to recover a
  near-identity transform (perfect coordinate matches) — a clean
  baseline/sanity case. ROI rows come from the dedicated
  `20261120_slidepos1_ROI_two objective_markers.txt` file, which has the
  same four physical ROIs measured at **both** 10x and 63x — giving two
  ROI-measuring-objective variants per fiducial combination:
  ```
  other_instrument_slidepos1_{cross_center|circle_center}_{10X|40X|63X}_{roi10x|roi63x}.txt
  ```
  (2 patterns × 3 objectives × 2 ROI variants = 12 files.)

- **Slide position 2** (2 files): registering these against the
  slide-position-1 LMD-fiducials reference requires the affine fit to
  recover a genuine rigid **translation/rotation** (different stage
  mounting) — this is the test that confirms the pipeline's transform
  fitting and QC actually detect/handle a real repositioning, not just a
  trivial identity case. Slide position 2 only has fiducial data at one
  objective (40X), so only 2 pattern variants exist:
  ```
  other_instrument_slidepos2_{cross_center|circle_center}_40X.txt
  ```
  ROI rows come from slide position 2's own single-objective (63x) ROI
  measurements (after a real-data correction — see below).

- **Slide position 3** (7 files): registering these against the
  slide-position-1 LMD-fiducials reference requires the affine fit to
  recover a genuine rigid translation/rotation to a DIFFERENT physical
  stage location **plus a reflection** (the slide was mounted at this
  distinct position AND physically inverted and rotated 180° relative
  to positions 1/2) — this is the test that confirms the pipeline's
  flip-detection (plan Section 1.2.1) correctly identifies and reports
  the expected mirror-image transform rather than misinterpreting it as
  an error. Cross-center is cleanly present at all three objectives:
  ```
  other_instrument_slidepos3_cross_center_{10X|40X|63X}.txt
  ```
  Circle-center is cleanly present at 10X and 40X:
  ```
  other_instrument_slidepos3_circle_center_{10X|40X}.txt
  ```
  Circle-center at 63X required a special resolution — see the
  "mislabeled-row variants" section below:
  ```
  other_instrument_slidepos3_circle_center_63X_variantA.txt
  other_instrument_slidepos3_circle_center_63X_variantB.txt
  ```
  All slide-position-3 files use slide position 3's own single-objective
  (63x) ROI rows as-is.

(3 + 2 + 2 = 7 files for slide position 3.)

**Total: 6 + 12 + 2 + 7 = 27 files.**

## Real data irregularities found and corrected

Three genuine data-entry issues were found in the source files while
building this subset. Each was deliberately corrected (not silently
ignored), and the correction is implemented as an explicit, named
function in the generation script so it's auditable and reversible:

1. **Slide 3 typo** (`_fix_slidepos3_typo`): row No.115's `Comment` reads
   `M4_cross_center_63X.` — a trailing-period typo — instead of
   `M4_cross_center_63X`. Corrected by stripping the stray period;
   without this fix, M4 would have been silently dropped from the
   slidepos3 cross_center/63X combination (leaving only 4 of 5
   fiducials).

2. **Slide 3 missing circle-center at 63X, mislabeled-row ambiguity**
   (`_relabel_m3_circle_63x`): there is **no** real
   `M3_circle_center_63X` row anywhere in slide position 3's data.
   Instead, two separate rows are **both** labeled `M3_line_1_63X` with
   different coordinates:
   - row **No.101** → `(63684.7, 41741.2)`
   - row **No.102** → `(63676.3, 41741.4)`

   The technician who generated this data flagged that one of these two
   duplicate "line_1" readings likely **is** the missing circle-center
   mark, mislabeled. Since there is no way to determine from the data
   alone which of the two is correct, **two separate variant files** were
   generated, each treating a different one of the two candidate rows as
   the true circle-center reading (and dropping the other entirely):

   | File | Uses row | Coordinates |
   |---|---|---|
   | `..._circle_center_63X_variantA.txt` | No.101 | (63684.7, 41741.2) |
   | `..._circle_center_63X_variantB.txt` | No.102 | (63676.3, 41741.4) |

   Both variants are otherwise-clean 5-fiducial files (M0, M1, M2, M4
   unaffected) — they disagree only about M3's true 63X circle-center
   position. Running both through the registration pipeline and
   comparing residuals is a direct way to see whether one variant
   produces a visibly better/worse fit than the other, which would be
   evidence for which of the two readings is more likely correct.

3. **Slide 2 ROI mislabeling** (`_fix_slidepos2_roi_mislabel`): row
   No.176 and row No.178 are **both** labeled `ROI_1_square_LL` with
   different coordinates, while `ROI_0_square_LL` is entirely missing
   even though its partner `ROI_0_circle_center` (No.177) **is** present.
   Corrected by relabeling No.176 → `ROI_0_square_LL` (pairing it with
   No.177's `ROI_0_circle_center`), leaving No.178 as the genuine
   `ROI_1_square_LL`.

## What "variance"/differences to expect between files

- **Pattern axis (cross_center vs. circle_center)**: for a given slide
  position and objective, these two files use the SAME physical
  fiducials but DIFFERENT sub-mark coordinates for each one (a cross
  mark vs. a circle mark etched near — but not exactly on — the same
  physical point). Comparing registration residuals between a
  cross-center file and a circle-center file (same slide, same
  objective) tests whether one marking style is intrinsically more
  precise/repeatable than the other.
- **Objective axis (10X vs. 40X vs. 63X)**: for a given slide position
  and pattern, these files use the SAME mark type but made/measured
  under different microscope objectives. Comparing residuals across
  these tests whether a particular objective's mark-making precision is
  better or worse.
- **ROI-measuring-objective axis (roi10x vs. roi63x, slide position 1
  only)**: these two variants use IDENTICAL fiducial coordinates (same
  file) but DIFFERENT target/ROI coordinates (the same 4 physical ROIs,
  each measured once at 10x and once at 63x). Comparing the registered
  target positions between these two tests whether the objective used to
  locate a target on the non-LMD instrument affects how precisely it can
  be registered.
- **Slide-position axis (slidepos1 vs. slidepos2 vs. slidepos3)**: these
  use physically different fiducial AND target coordinates (the slide
  was literally remounted between measurements), so differences here
  reflect real stage-repositioning/mounting repeatability, not marking
  precision — slidepos1-vs-slidepos1 registration is expected to be
  near-perfect (same mounting), slidepos2 tests recovery of a real
  rotation+translation, and slidepos3 additionally tests recovery of a
  reflection (mirrored + rotated 180°).
- **Mislabeled-row variants (slidepos3 circle_center_63X, variant A vs.
  B)**: these differ in EXACTLY ONE fiducial's coordinates (M3) — every
  other fiducial and every ROI row is byte-for-byte identical between
  the two files. Any residual difference between running variant A vs.
  variant B through the pipeline is attributable entirely to which of
  the two candidate M3 readings is used.

## Not yet done (separate follow-up task)

This README documents file generation only. Running these 27 files
through `lmd-register`/`lmd-preview-qc`, comparing residuals/fit quality
across the pattern/objective/slide-position combinations, and verifying
whether the pipeline (a) visibly distinguishes slide-position-3's
mislabeled-row variants from each other and (b) correctly flags/reports
the "incorrect" interpretation if one is actually wrong, is explicitly
deferred to a later task.
