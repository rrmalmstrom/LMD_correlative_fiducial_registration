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
  cross-center file and a circle-center file **of the same etching
  objective** (see the IMPORTANT correction immediately below — NOT
  against a reference of a different objective) tests whether one
  marking style is intrinsically more precise/repeatable than the other.
- **Objective axis (10X vs. 40X vs. 63X)**: **IMPORTANT, corrected
  understanding (see "Findings from the first analysis pass" below) —
  "10X"/"40X"/"63X" in a mark's name denotes which objective was used to
  *etch* that specific physical dot, not which objective was used to
  *measure/image* it during a later re-export.** At every fiducial, the
  three objective-labeled marks of a given pattern are three SEPARATE,
  PHYSICALLY DISTINCT etched dots, offset from each other by a real,
  substantial amount (tens to hundreds of micrometers — see below), not
  the same dot measured three different ways. Comparing an
  other-instrument file's `_10X`/`_63X`-labeled fiducials against a
  `_40X` reference of the SAME pattern and SAME slide position (e.g. a
  slidepos1 `_10X` file against the slidepos1 `_40X` reference) does
  **not** measure registration precision at all — both files are built
  from the exact same source rows for a DIFFERENT etched dot than the
  reference, so the "residual" obtained is actually the fixed physical
  distance between the two etched dots, already fully characterized by
  the Comment-column name alone. The genuine, informative
  objective-axis comparison requires matching BOTH pattern AND objective
  between the other-instrument file and its reference (e.g. a slidepos3
  `circle_center_63X` file against the slidepos1
  `lmd_fiducials_slidepos1_circle_center_63X.txt` reference) — this
  isolates real slide-repositioning/remeasurement variability at a given
  objective, which is the quantity actually worth comparing across 10X,
  40X, and 63X. The TRUE measuring-objective-precision question (does
  imaging the SAME physical mark with a different instrument objective
  change the result) is NOT testable from the fiducial files in this
  dataset at all — see the ROI-measuring-objective axis below, which is
  the one place this dataset actually holds a physical mark fixed and
  varies only which objective was used to locate it.
- **ROI-measuring-objective axis (roi10x vs. roi63x, slide position 1
  only)**: these two variants use IDENTICAL fiducial coordinates (same
  file) but DIFFERENT target/ROI coordinates (the same 4 physical ROIs,
  each measured once at 10x and once at 63x). Comparing the registered
  target positions between these two tests whether the objective used to
  locate a target on the non-LMD instrument affects how precisely it can
  be registered. **This is the dataset's only genuine
  measuring-objective-precision comparison** — unlike the fiducial
  objective axis above, which actually encodes which objective
  ETCHED a given mark, not which objective measured it.
- **Slide-position axis (slidepos1 vs. slidepos2 vs. slidepos3)**: these
  use physically different fiducial AND target coordinates (the slide
  was literally remounted between measurements), so differences here
  reflect real stage-repositioning/mounting repeatability, not marking
  precision. **IMPORTANT, corrected understanding**: slidepos1-vs-
  slidepos1 registration (any other-instrument file at a given pattern+
  objective, compared against the matching slidepos1 reference of that
  SAME pattern+objective) is not merely "expected to be near-perfect" —
  it is a **trivial self-comparison** (residual ≈ 0 to floating-point
  precision), since `scripts/generate_test_subsets.py` builds both roles
  from the exact same underlying source rows for a given (pattern,
  objective) combination; it carries no independent information and
  should not be read as a precision result. The genuinely informative
  slide-position comparisons are slidepos2-vs-slidepos1 (tests recovery
  of a real rotation+translation) and slidepos3-vs-slidepos1 (additionally
  tests recovery of a reflection, mirrored + rotated 180°) — both are
  real, independent remeasurements of the same physical etched marks
  after genuine remounting, and (per the objective-axis correction above)
  must be compared against a reference matching BOTH pattern AND
  objective to isolate genuine repositioning/remeasurement variability
  from the fixed inter-objective etching offset.
- **Mislabeled-row variants (slidepos3 circle_center_63X, variant A vs.
  B)**: these differ in EXACTLY ONE fiducial's coordinates (M3) — every
  other fiducial and every ROI row is byte-for-byte identical between
  the two files. Any residual difference between running variant A vs.
  variant B through the pipeline is attributable entirely to which of
  the two candidate M3 readings is used.

## Findings from the first analysis pass (lmd-preview-qc batch run)

A first analysis pass was run against all 21 "other-instrument" files via
`scripts/run_preview_qc_batch.py` (results under
`test_input_files/generated_qc_runs/`, gitignored — regenerate by running
the script). This section documents what was learned, including two real
corrections to the test design made mid-analysis after direct review —
preserved here so the reasoning isn't lost, not just the final numbers.

**IMPORTANT CAVEAT, applying to every number below**: this is an
IDEALIZED real-world test. All of this data comes from the SAME physical
slide, re-measured by the SAME technician who originally created the
fiducials, on LMD-class measurement equipment — not a genuine different
non-LMD instrument. Any variability reported here reflects minimal,
best-case same-technician/same-equipment measurement + repositioning
noise, NOT the real-world cross-instrument/cross-operator variability
this tool is ultimately designed to handle (which has not yet been
characterized).

### Correction 1 — "objective" in a fiducial's name means ETCHING objective, not MEASURING objective

The first analysis attempt scored every other-instrument file against a
single circle_center_40X reference, then against a same-pattern-but-
always-40X reference, before realizing (via `scripts/
analyze_etching_mark_scatter.py`, which measures the raw pairwise
distances between the `_10X`/`_40X`/`_63X`-labeled marks of the SAME
pattern at each fiducial directly from the source files) that these are
three separate, physically distinct etched dots, not one dot imaged three
ways. The offsets are real and substantial: **145–458 µm** between
objective-label pairs, consistent to within ~1 µm between slide position
1 and slide position 3 at every fiducial (confirming these are fixed
properties of the physical slide, invariant to remounting/rotation/
mirroring, as expected for distances between points on the same rigid
body). `cross_center` marks showed much tighter consistency ACROSS the 5
fiducials (stdev 0.77–2.78 µm around the mean) than `circle_center` marks
(stdev 22–48 µm) — meaning the cross pattern's inter-objective offset
behaves almost like one uniform shift of the whole constellation, while
the circle pattern's offset varies independently fiducial-to-fiducial.

A follow-up, direct computation of the (dx, dy) offset vector from each
`cross_center` mark to its same-fiducial, same-objective `circle_center`
mark (`scripts/analyze_cross_circle_offset_direction.py`), confirmed
visually first via `scripts/plot_etching_mark_positions.py`, found an
exceptionally clean geometric pattern at slide position 1: the circle
mark sits in a CONSISTENT compass direction relative to the cross mark at
a given fiducial, across all three etching objectives — directly North of
the cross at M0 and M1, directly South at M3, directly West at M2, and
directly East at M4 — with the offset MAGNITUDE shrinking monotonically
from 10X (largest) to 40X to 63X (smallest) at every single fiducial.
This points at a specific, physically plausible mechanism (e.g. a
field-position-dependent or lens-distortion-like offset in the etching
tool that scales with objective magnification) rather than unexplained
random imprecision, and is worth raising directly with the technician who
performed the etching.

**Practical consequence**: comparing an other-instrument file's `_10X` or
`_63X` fiducials against a `_40X` reference (as the first two analysis
passes did) does not measure registration precision — it just re-measures
this same fixed inter-objective etching offset through the affine-fit
machinery. The dataset's genuine measuring-objective-precision question
is only answerable via the ROI-measuring-objective axis (roi10x/roi63x),
not the fiducial files.

### Correction 2 — slidepos1-vs-slidepos1 comparisons are trivial, not a precision result

A second, independent issue was caught before final numbers were
reported: comparing a slidepos1 other-instrument file against the
slidepos1 reference of the SAME pattern+objective is NOT an independent
measurement at all — both are built from the identical source coordinates
by `scripts/generate_test_subsets.py`. The corrected analysis
(`--reference-mode matched-pattern-objective` in
`scripts/run_preview_qc_batch.py`, matching BOTH pattern and objective,
not pattern alone) flags every such row as `is_trivial_self_comparison`
and correctly reports residual ≈ 0 for all 12 of them — expected, not a
real finding.

### Follow-up on the mislabeled-row variants — LOO-CV suggests M3 itself may be the problem

A direct question raised during review: both variant A and variant B
showed elevated full-fit RMS relative to the other, cleaner circle_center
comparisons (2.64–3.43 µm vs. ~0.83–0.96 µm for circle_center at 10X/40X)
— does this point toward the two candidate "M3_line_1_63X" rows actually
being LINE-alignment marks (a different mark type near the circle/cross
marks, not analyzed elsewhere in this dataset) rather than the true
missing circle_center_63X reading?

A naive per-fiducial full-fit-residual breakdown does NOT show M3 as a
clear outlier — every one of the 5 fiducials' residuals is elevated by a
similar proportion in variant A vs. variant B (not M3 specifically). This
is NOT actually evidence against M3 being the problem, though — it is the
EXPECTED signature of any single bad point contaminating a full-fit
affine transform (the same structural finding already documented
elsewhere in this project's own history, see `src/lmd_fiducial_matching/qc.py`'s
module docstring and PROGRESS.md's `find_residual_outlier` redesign
entry): a bad point still participates in fitting the one shared
transform, smearing its error across every point's residual rather than
staying isolated on its own.

`leave_one_out_cv` (run via `scripts/investigate_variantA_B_outlier.py`)
gives a more informative picture: in BOTH variants, **M3 has the single
largest LOO-CV error** (14.25 µm in variant A, 10.85 µm in variant B),
with M1 and M4 close behind (11–14 µm), while M0 and M2 are much cleaner
(2.7–4.6 µm). `find_residual_outlier` itself reports no DECISIVE single
outlier for either variant (consistent with this detector's own
documented blind spot when background noise is elevated on multiple
points, not just one). This pattern is SUGGESTIVE of M3 being a genuinely
mismatched/wrong point (if M3's true position is wrong, held-out folds
that predict it from the other 4 good points would show exactly this:
elevated error concentrated on M3 itself), but the asymmetric spread to
M1/M4 specifically (not M0/M2) means this is not fully conclusive by
itself — it may reflect some additional geometric sensitivity in the
constellation rather than a single, cleanly-isolated contaminant. Worth
raising directly with the technician as a real possibility (the two
candidate rows may indeed be line-alignment marks, not circle_center),
not treated as definitively resolved by this analysis alone.

### Corrected, final precision numbers (full-fit RMS, matched pattern+objective)

With both corrections applied, the genuinely informative rows are
slidepos2/slidepos3 vs. the matching slidepos1 reference (same pattern,
same objective) — real independent remeasurements of the same physical
marks after genuine remounting (and, for slidepos3, mirroring+rotation):

| Slide position | Pattern | Objective | Full-fit RMS (µm) |
|---|---|---|---|
| slidepos2 | circle_center | 40X | 0.71 |
| slidepos2 | cross_center | 40X | 0.56 |
| slidepos3 | circle_center | 10X | 0.83 |
| slidepos3 | circle_center | 40X | 0.96 |
| slidepos3 | circle_center | 63X (variant A) | 3.43 |
| slidepos3 | circle_center | 63X (variant B) | 2.64 |
| slidepos3 | cross_center | 10X | 0.36 |
| slidepos3 | cross_center | 40X | 0.38 |
| slidepos3 | cross_center | 63X | 1.18 |

Observations (all subject to the idealized-data caveat above):
- Every value is sub-micrometer to a few micrometers — consistent with
  "minimal real-world variability under same-technician/same-LMD
  conditions," as expected.
- `cross_center` outperforms `circle_center` at every matching objective
  (e.g. 10X: 0.36 vs. 0.83 µm; 40X: 0.38 vs. 0.96 µm) — now a clean,
  deconfounded finding.
- **CORRECTED, per direct user challenge during review**: 63X-etched
  fiducials show higher residuals than 10X/40X in this dataset (cross
  63X: 1.18 µm vs. cross 10X/40X: ~0.36–0.38 µm; circle 63X: 2.64–3.43 µm
  vs. circle 10X/40X: ~0.83–0.96 µm), but this should NOT be read as "63X
  is a worse objective" — it is CONFOUNDED with slide position. ALL of
  this dataset's 10X and 63X fiducial data comes from slide position 3
  ONLY (slide position 2 has no 10X or 63X fiducial data at all, only
  40X). It is equally possible that slide position 3 (the mirrored/
  rotated mounting) is simply a harder case to register in general,
  independent of which objective etched the mark. Only 40X has a
  genuinely controlled comparison spanning BOTH slide positions 2 AND 3
  independently (0.56–0.71 µm for cross, 0.71–0.96 µm for circle) — and
  within that controlled comparison, 40X performs consistently well for
  both patterns. Resolving the 10X/63X question would require slide-
  position-2 data at those objectives, which does not exist in this
  dataset.
- The slidepos3 `circle_center_63X` variant A vs. B difference (3.43 vs.
  2.64 µm) is itself now legitimate evidence toward the mislabeled-row
  question above — variant B produces a measurably better fit.

### ROI-measuring-objective axis (roi10x vs. roi63x) — a consistent systematic offset, not random noise

**Verified directly from the raw `Objective` column (9th tab-field),
not assumed** -- across EVERY fiducial row in all 21 generated files,
regardless of its `_10X`/`_40X`/`_63X` etching-objective label, the
`Objective` column is ALWAYS `"40x - LD Plan-Neofluar 40x/0.6 Korr
M27"` -- i.e. every fiducial in this entire dataset was physically
imaged/located using the SAME 40x objective; only the ETCHING session
(which tool originally made the physical dot) ever varies for
fiducials. This confirms the pattern/objective comparison tables
elsewhere in this README are measuring the etching-objective effect in
complete isolation, with zero possible contamination from a
measuring-objective difference (which never occurs for fiducial rows).

For ROI/target rows specifically, the `Objective` column genuinely DOES
vary: 48 rows read `"10x - Fluar 10x/0.50 M27"` (exactly the 6
`roi10x`-suffixed files x 8 targets each) and 120 rows read `"63x - LD
Plan-Neofluar 63x/0.75 Korr M27"` (the 6 `roi63x`-suffixed files PLUS
ALL of slide position 2's and slide position 3's ROI data, which is
63x-only -- see the main slide-position-axis description above). This
means the dataset's ONE genuine measuring-objective-precision
comparison (per the correction above — the fiducial `_10X`/`_40X`/`_63X`
labels denote ETCHING objective, not measuring objective) is available
ONLY at slide position 1, where both a 10x and 63x measurement of the
SAME physical ROI targets exist side by side. Analyzed via
`scripts/analyze_roi_measuring_objective.py`: for each of the 6
(pattern, objective) slide-position-1 combinations with a roi10x/roi63x
pair, fit the (nearly-identical, since fiducials are byte-identical
within a pair — verified directly, not assumed) affine transform from
each file's own fiducials, apply it to that file's own 8 ROI/sub-mark
targets, then compare the registered (LMD-frame) position of each target
between the 10x and 63x measurement.

Because the fit is close to the identity transform for every
pattern/objective combination (slidepos1-vs-slidepos1, same caveat as
above), all 6 combinations produce the SAME 8 target-level results —
confirming the result is a genuine property of the 10x-vs-63x
measurement itself, independent of which fiducial pattern/objective
happened to be used for the registration.

**Follow-up verification, per direct user question** ("if the transform
values have this consistent offset, shouldn't the RAW values also have a
similar consistent offset?"): checked directly by comparing the roi10x
and roi63x files' RAW, untransformed coordinates with NO affine fit
applied at all. The raw-coordinate (dx, dy) values are IDENTICAL,
target-for-target, to the pipeline's transformed results above (e.g.
ROI_0_circle_center: raw (-7.70, -2.50) µm vs. transformed (-7.70,
-2.50) µm). This confirms directly (not just inferred) that because the
roi10x/roi63x pair's fiducials are byte-identical, their two
independently-fitted affine transforms are close enough to the SAME
transform that applying "the same transform to both sides" doesn't
change the relative comparison at all here — the result is mathematically
equivalent to a raw-coordinate comparison in this specific case. The
affine step is methodologically correct and consistent with the rest of
this project's pipeline, but is NOT doing meaningful work to produce
this particular number.

**Result**: switching from a 10x to a 63x objective to locate the same
physical ROI target shifts the resulting LMD-frame position by, on
average, **6.6 µm** (range 5.7–8.1 µm across the 8 targets). Critically,
per a direct follow-up question during review ("is there a systematic
vector, like 63x is always up-and-to-the-left of 10x?") — **yes**: the
(dx, dy) offset (63x position minus 10x position) is **consistently
negative in both components at every single one of the 8 targets**
(mean (dx, dy) = (-6.0, -2.8) µm, i.e. consistently to the Southwest,
with a tight stdev of only (0.74, 0.69) µm across all 4 ROIs and both
sub-mark types). This is a real, repeatable DIRECTIONAL bias, not random
measurement scatter — consistent with a parfocality/parcentration
calibration offset between these two specific objectives on this
instrument, and (like the etching-objective offsets above) worth raising
with whoever manages that instrument's objective calibration, since it
is a fixable, systematic effect rather than unpredictable imprecision.

**LIMITATION — single measurement session, not yet replicated**: this
entire finding rests on exactly ONE pair of measurement sessions (the
slide-position-1 roi10x/roi63x files) — the only place in this dataset
where the same physical ROI targets were measured at two different
objectives. Slide positions 2 and 3 only have 63x ROI data (no 10x
counterpart), so there is currently no independent second measurement to
confirm whether this specific (-6.0, -2.8) µm bias is a STABLE property
of this instrument's 10x/63x objective pair (e.g. a fixed parfocality/
parcentration calibration offset, which would be expected to recur
identically in a repeat measurement) or something specific to that one
measurement run (e.g. a one-time stage drift or operator variation during
that particular session). Before treating this as a general, correctable
instrument property, this would need to be independently repeated at
least once more (ideally at a different slide position/mounting) to
confirm the offset recurs with the same direction and magnitude.

**IMPORTANT CORRECTION — the "comparison in context" below this line was
INCORRECT and has been removed, per direct user challenge during
review.** An earlier version of this section compared the ~6.6 µm
ROI measuring-objective bias directly against the 145–458 µm RAW
etched-mark-pair distances and concluded the etching-objective effect
"matters far more." This was an invalid, apples-to-oranges comparison:
the 6.6 µm figure is a POST-AFFINE-FIT residual (the error remaining
AFTER registration already corrects for instrument/objective
differences), while the 145–458 µm figures are RAW, pre-correction
distances between two physically different etched dots, measured
directly from source coordinates with no correction applied at all. The
two are not comparable as stated. A fair, apples-to-apples comparison
would need to use the etching-objective axis's own POST-correction
full-fit RMS values instead (0.36–3.43 µm, from the "Corrected, final
precision numbers" table above) — and those are actually comparable to,
or in some cases smaller than, the 6.6 µm ROI bias, NOT larger. No
dedicated apples-to-apples analysis comparing these two effects' relative
importance has been done; this remains an open question, not a
conclusion this dataset currently supports.

## ROI registration accuracy: a real, resolved data issue found at slide position 3 (`square_LL` only)

Per direct user insistence during review ("the residual around ROI is
the most important metric... we need to know when we translate an ROI
coordinate into the LMD coordinate how close we will be to that actual
target ROI"), a NEW analysis was built
(`scripts/analyze_roi_registration_accuracy.py`) that computes the
genuinely operationally-relevant number none of the earlier analyses in
this README actually measured: for a slidepos2/slidepos3 file, fit the
affine transform from ITS OWN fiducials onto the matching slidepos1
file's fiducials (same pattern + same fiducial-etching-objective, to
avoid the already-documented confound), apply that transform to ITS OWN
8 ROI coordinates, and compare each transformed ROI position against the
matching slidepos1 file's OWN real ROI measurement (ground truth,
matched by ROI name). **This is distinct from every other residual
number in this README**, which are ALL fiducial-only (the 5 M0-M4
marks) -- no earlier analysis ever transformed and checked an actual ROI
coordinate against ground truth.

### Finding: `circle_center` ROI targets register accurately; `square_LL` ROI targets do NOT, at slide position 3 specifically

- **`circle_center` targets**: sub-5 µm registration residual across
  every slidepos2 AND slidepos3 comparison (9 file pairs, 4 ROIs each) --
  accurate, as expected.
- **`square_LL` targets at slidepos2**: ALSO sub-3 µm -- accurate.
- **`square_LL` targets at slidepos3**: a LARGE, systematic error that is
  essentially IDENTICAL regardless of which fiducial pattern/etching-
  objective was used for the transform (ROI_0 ~241-244 µm, ROI_1
  ~116-119 µm, ROI_2 ~77-81 µm, ROI_3 ~34-37 µm, consistent across all 7
  slidepos3 test files checked).

A full all-pairs distance-matrix check (every ground-truth ROI vs. every
transformed test ROI, not just same-numbered pairs) RULED OUT a simple
ROI-renumbering/clerical-mixup explanation: for BOTH sub-mark types, each
ROI's closest match by far is still its own same-numbered counterpart
(e.g. for `circle_center`, the diagonal values were 0.5-2.4 µm vs. 550+
µm for every off-diagonal pair) -- the correspondence itself is correct;
only the position is off, and only for `square_LL`, and only at slidepos3.

### Root cause, confirmed via direct hand-worked geometric test (per user's own proposed verification)

Per the user's own hypothesis and proposed check: slide position 3 is
the slide that was deliberately mirrored/inverted AND rotated 180°
relative to positions 1/2 (see the main slide-position-axis description
above). "`square_LL`" denotes a SPECIFIC, ORIENTED corner of a square
(lower-left) -- unlike `circle_center`, which has no orientation and is
unaffected by any rotation/mirror. The user's hypothesis: if the
technician/instrument software identifies "lower-left" relative to how
the square currently APPEARS on screen (rather than a fixed physical
reference), then under slide position 3's inversion, the corner that
visually looks "lower-left" on screen is a DIFFERENT physical corner
than the one labeled "lower-left" at slide positions 1/2.

**Direct confirmation via the actual `square_LL - circle_center` offset
vector** (computed directly from raw coordinates, not transformed):

| Slide position | ROI_0 | ROI_1 | ROI_2 | ROI_3 |
|---|---|---|---|---|
| slidepos1 (ground truth) | (+89.0, -105.5) | (+43.4, -43.9) | (+29.8, -28.7) | (+12.7, -12.6) |
| slidepos2 | (+88.7, -106.7) | (+44.4, -44.5) | (+30.0, -29.3) | (+12.5, -12.5) |
| slidepos3 | (+88.2, -137.1) | (+44.3, -75.0) | (+29.7, -50.7) | (+12.5, -21.9) |

The x-component is essentially UNCHANGED across all three slide
positions at every ROI -- only the y-component grows substantially more
negative at slidepos3 (by a roughly consistent ~30-35 µm at every ROI).

A hand-worked geometric test (per the user's own direct request --
construct a test square, identify its true lower-left corner, then
apply slide position 3's actual combined mirror+180°-rotation and ask
which corner that label now lands on) confirms WHY this is specifically
a y-axis effect, not a full diagonal swap: a PURE 180° rotation alone
would send "lower-left" to the DIAGONALLY OPPOSITE corner
(upper-right) -- changing BOTH x and y. But slide position 3's actual
transformation is a MIRROR combined with a 180° rotation, which is
mathematically equivalent to a single-axis flip -- e.g. mirroring
specifically along the y-axis sends "lower-left" to "upper-left" (an
ADJACENT corner, same x, flipped y) rather than the diagonal opposite.
This EXACTLY matches the observed signature (x unchanged, y shifted) --
strong, specific confirmation that the root cause is an
orientation-dependent "lower-left" labeling convention colliding with
slide position 3's physical mirror-plus-rotation, not a software/
transform bug, not a correspondence/numbering mixup (already ruled out
above), and not a general `square_LL`-vs-`circle_center` precision
difference (slidepos2's `square_LL` is clean).

**Practical implication**: any downstream use of this generated
dataset's `square_LL` targets specifically at slide position 3 should
account for this known, real, ~30-35 µm y-axis-specific offset (or
treat slidepos3 `square_LL` results with reduced confidence) until the
raw source data is corrected at the technician/instrument level. This
does NOT affect `circle_center` targets, NOT affect `square_LL` at
slide positions 1/2, and does NOT affect any fiducial-only residual
reported elsewhere in this README.

## Why are clean ROI registration residuals higher than fiducial full-fit RMS?

Per direct observation during review: even EXCLUDING the known
`square_LL`/slidepos3 contamination above, the remaining CLEAN ROI
registration residual (~1.9 µm mean) is consistently somewhat HIGHER
than the SAME file's fiducial full-fit RMS (~0.5-1 µm at the "good"
10X/40X conditions). Two concrete hypotheses for why were tested
DIRECTLY against the real data (not assumed):

### Hypothesis 1 — REJECTED: "the affine transform extrapolates poorly outside the region it was fit to"

If an affine transform fit on the 5 fiducials generalizes worse the
farther a point is from that fiducial constellation, ROI registration
residual should INCREASE with the ROI's distance from the fiducial
centroid. Tested directly via
`scripts/analyze_roi_residual_vs_distance.py` across all 44 clean
comparisons: Pearson correlation(residual, distance-from-centroid) =
**-0.195** -- essentially flat/zero, if anything very slightly negative.
Residual does NOT grow with distance. **This hypothesis is rejected.**

### Hypothesis 2 — REJECTED: "the 6-parameter affine fit overfits noise in only 5 fiducial points, so a simpler model (fewer free parameters) should generalize better to the ROI points"

With only 5 fiducial point-pairs feeding a 6-parameter affine fit, only
4 residual degrees of freedom remain -- in principle, enough
flexibility to let the fit bend around noise in those 5 points rather
than capturing real structure. If true, a model with FEWER free
parameters (less able to overfit) should produce a SMALLER ROI
registration residual than the full affine.

Tested directly via `scripts/analyze_transform_parameter_sensitivity.py`,
comparing 3 transform models of increasing flexibility -- rigid
(rotation + translation only, 3 params, via the existing
`fit_rigid_transform()`), similarity (+ uniform scale, 4 params, ad hoc
via skimage's `SimilarityTransform`), and the current pipeline's full
affine (+ independent x/y scale + shear, 6 params) -- on the
slidepos2-only clean comparisons (slidepos3 is EXCLUDED from this
specific test: it is the mirrored/inverted slide, and neither rigid
nor similarity transforms can represent a reflection at all, so they
fail catastrophically there -- producing meaningless thousands-of-µm
residuals that reflect "this model type cannot handle a mirror," not
anything about overfitting):

| Transform model | Free parameters | n | Mean ROI residual (µm) | Range (µm) |
|---|---|---|---|---|
| rigid | 3 | 16 | 2.43 | 1.68-3.39 |
| similarity | 4 | 16 | 2.39 | 1.61-3.40 |
| affine | 6 | 16 | 2.19 | 1.46-3.18 |

**Result: the full affine (most flexible, current pipeline choice)
performs BEST, not worst** -- restricting to fewer parameters makes
the ROI residual slightly WORSE, not better. Directly inspecting the
fitted affine transform's own parameters (also printed by the script)
confirms why: scale is (1.00015, 1.00005) and (1.00022, 1.00000) for
the two slidepos2 files, rotation is about -0.04 degrees, and shear is
-0.005 to -0.012 degrees -- tiny but genuinely non-identity values,
consistent with a real (if small) physical calibration difference
between the non-LMD instrument and the LMD-class reference, not noise.
Restricting the model to rigid/similarity forces it to ignore that
real signal, which is why those simpler models perform slightly worse.
**This hypothesis is also rejected** -- the gap is not explained by
the affine model overfitting 5 points, and using fewer parameters does
not close it.

### Hypothesis 3 — Open/plausible, NOT ruled out: a 40x-fiducial-vs-63x-ROI measuring-objective offset

Per direct user question/pushback during review: ALL fiducials used to
fit the registration transform in this dataset are measured at 40x
(confirmed above), while the ROI targets on BOTH sides of every
ROI-registration-accuracy comparison are measured at 63x (confirmed
directly from the raw `Objective` column). Could a systematic 40x-vs-
63x optical offset -- the same kind of effect already confirmed for
10x-vs-63x (see the "ROI-measuring-objective axis" section above, a
real, consistent ~6.6 µm Southwest-pointing offset) -- explain some or
all of the gap?

**Step 1 -- real per-point directionality, verified directly (not an
average that hides the signal):** the ROI registration residual's
per-target (dx, dy) vectors were inspected directly (not just their
magnitude) via a new script,
`scripts/analyze_roi_registration_residual_direction.py`. For the
slidepos2 (non-mirrored) comparisons, ALL 16 individual ROI targets
across both test files have dx > 0 AND dy > 0 -- a uniform, one-
directional "Northeast" shift, not scattered noise. By contrast, the
SAME files' individual FIDUCIAL residual vectors (recomputed with
signed dx/dy via a second new script,
`scripts/analyze_fiducial_residual_direction.py`, since the existing
LOO-CV/full-fit code only stores residual magnitudes) show dx and dy
ALTERNATING in sign across the 5 fiducials (e.g. for
`slidepos2_cross_center_40X`: dx = -0.25, +0.36, -0.17, +0.34, -0.29) --
consistent with ordinary least-squares fit scatter, not a one-
directional push. (Note: the fiducial residuals' MEAN is mathematically
guaranteed to be exactly (0,0) whenever a free translation parameter is
included in the fit -- this is a property of least-squares algebra, not
a finding -- so only the INDIVIDUAL per-point values, not the average,
are informative here; the individual values above are genuinely mixed-
sign, unlike the ROI targets' uniformly-signed values.) **This
real-data contrast -- consistent one-directional ROI shift vs.
scattered fiducial shift -- is itself evidence of a real, additional,
directional effect specific to the ROI measurement, not merely
registration noise shared by both.**

**Step 2 -- an earlier "it should cancel out" argument was WRONG and is
retracted:** an initial algebraic argument claimed that because BOTH
the ground-truth ROI reading and the test ROI reading are measured at
63x, any fixed 40x/63x offset would appear on both sides and mostly
cancel after the transform (reducing to `(M - I) * delta`, negligible
for a near-identity M). **This reasoning was incorrect and was directly
disproven by simulation** (`scripts/simulate_objective_offset_injection.py`):
injecting a synthetic, consistent shift into one side only (simulating
a real measurement-session-specific offset, which is NOT guaranteed to
be identical on both sessions) and re-running the exact registration
math shows the resulting residual tracks the injected shift's magnitude
almost exactly 1:1, for any direction -- there is no cancellation. The
earlier claim was an error in applying the algebra, not a property of
the data.

**Step 3 -- simulation: what offset would be needed to fully explain
the observed residual, and does it match?** Using the REAL fitted
transform and REAL fiducial/ROI geometry from
`other_instrument_slidepos2_cross_center_40X.txt`, a synthetic
consistent shift was injected at several magnitudes (0.5-8 µm) and
directions (Northeast, Southwest, East, North), and the resulting
simulated residual was compared against the REAL observed residual
(2.146 µm, real mean (dx,dy) = (+1.16, +1.75) µm):

- Residual magnitude vs. injected magnitude is an almost-exact straight
  line (1:1) regardless of direction, crossing the real observed
  residual at an injected magnitude of **approximately 2.0-2.1 µm**.
- Only the **Northeast** direction's simulated (dx, dy) at that
  magnitude resembles the real observed (dx, dy) in both sign and rough
  proportion; the known Southwest 10x/63x-offset direction produces the
  OPPOSITE sign at every tested magnitude and cannot match the real
  data at all.

**Conclusion: a consistent ~2 µm, Northeast-pointing offset is
sufficient to fully explain the observed ROI-vs-fiducial residual gap
at slidepos2 -- smaller than, and pointing a different direction than,
the already-confirmed 6.6 µm Southwest 10x-vs-63x offset, consistent
with this being a distinct (and smaller) 40x-vs-63x effect specific to
this objective pair.** This is a plausible, quantified, and
real-data-supported hypothesis -- NOT proven, since this dataset has no
direct 40x-vs-63x same-target comparison analogous to the roi10x/
roi63x pair that confirmed the 10x/63x offset. **Unlike Hypotheses 1
and 2 above, Hypothesis 3 is NOT rejected by this dataset -- it remains
the leading open explanation.**

**Planned follow-up (per user, outside the scope of this generated
dataset):** have the technician re-measure the same physical ROI
targets using different objectives (as was already done for 10x vs.
63x) to test directly whether a consistent 40x-vs-63x directional
offset exists and reproduces in magnitude/direction. A further
follow-up could deliberately measure BOTH the fiducials and the ROIs
at the same objective in one session and at different objectives in
another, to test directly whether matching objectives removes this
specific residual gap.

### Honest conclusion so far

Hypotheses 1 (poor extrapolation with distance) and 2 (affine
overfitting with too few fiducials) are both REJECTED by direct testing
against the real data. Hypothesis 3 (a 40x-fiducial-vs-63x-ROI
measuring-objective offset, analogous to the confirmed 10x/63x offset)
is NOT rejected -- the real per-point directional evidence (consistent
ROI shift vs. scattered fiducial shift) and a quantitative simulation
(a ~2 µm Northeast offset fully reproduces the observed gap) both
support it, though it has not yet been independently confirmed with a
dedicated same-target multi-objective ROI measurement the way the
10x/63x offset was. This remains the leading, but still open, candidate
explanation pending the planned follow-up measurements described above.

## First end-to-end `lmd-register` run (2026-12-03)

`scripts/run_register_e2e.py` ran the FULL `lmd-register` pipeline (not just
`lmd-preview-qc`) on six of the generated files: slidepos2 and slidepos3
`cross_center_40X` / `circle_center_40X`, plus the slidepos3 `circle_center_63X`
variants A and B. Each was registered against the slidepos1 file with the same
pattern and etching objective. Caveats: the `--intended-fiducials` input was the
SAME slidepos1 reference file (a stand-in -- this dataset has no separate
etched-layout file), so the measured-vs-intended check passed trivially and was
NOT validated; the config thresholds are the uncalibrated placeholders; and the
data is the same idealized same-slide / same-technician / same-LMD data as the
rest of this README. Outputs are under
`test_input_files/generated_qc_runs/register_e2e/` (gitignored).

**What it found, and what changed.** The first run completed both slidepos2
files but blocked all four slidepos3 files with "shear (180 deg) is outside the
configured range" even though the fits were good (cross 40X: 0.38 um full-fit
RMS). Cause: scikit-image reports any mirrored (flipped) fit with shear near
+/-180 degrees -- the mirror itself, not a slant. The QC layer was reworked
(see `plans/rotation_shear_flip_check_plan.md` and `PROGRESS.md`): an
unexpected flip is now a hard failure (per-imager `expected_flip`), shear is
compared modulo 180 degrees, and an unexpected rotation is only a warning
(per-imager `expected_rotations`).

**Current expected outcomes on this dataset:**
- With the shipped example config (`expected_flip: false`): slidepos2 files
  complete. Slidepos3 files are blocked by the flip check -- correct, since
  slidepos3 is mirrored -- and the 63X variants A/B additionally exceed the
  1.0 um RMS placeholder (3.431 and 2.642 um; variant B fits better).
- With `expected_flip: true`: slidepos3 cross/circle 40X complete with every
  check passing (the ~180 degree rotation is within the default expected set
  and produces no warning); slidepos2 then fails the flip check in the
  opposite direction, as intended. Variants A/B still fail only on the RMS
  placeholder.

Note on variants A/B: QC distinguishes them only by RMS (B is better); neither
shows a decisive single-fiducial outlier, so the pipeline does not on its own
say which M3 reading is the right one.

## Follow-up data set: 40x vs 63x measuring objective (2026-12-04 files)

A second set of real files (`test_input_files/refiducialcoordinates_2/`) measured
the same physical fiducials and ROIs at both 40x and 63x at slide position 1,
plus a rotated slide position 3 at 40x. It was used to re-test Hypothesis 3
above with matched objectives: the ROI residuals stayed higher than the
fiducial residuals even when fiducials and ROIs were all 40x, so objective
mismatch is not supported as the main cause. See
[`test_input_files/generated_2/README.md`](../generated_2/README.md) for the
subsets, Tests A and B, the `square_LL` findings and the mark-type precision
comparison. Test C (the 40x-fiducial / 63x-ROI case) was not run.

## Third data set: repeat picks and 10 spread-out ROIs (2026-12-11 files)

A third set of real files (`test_input_files/refiducialcoordinates_3/`) holds
three picks of the same five fiducials in one mounting (slide never removed)
plus ten ROIs spread 1.8-5.7 mm from the fiducial centroid. It measures the
best-case variability of the inputs (about 0.5 um per coordinate per pick,
1.2-1.5 um RMS in pairwise vectors), what the affine transform adds for points
it was not fitted to (little: leave-one-out about 1.2 um against a raw 1.4 um)
and how far the registered ROIs move with the choice of fiducial pick (0.5-1.6
um). The README there also gives the overall conclusion across all three data
sets and its caveats: see
[`test_input_files/refiducialcoordinates_3/README.md`](../refiducialcoordinates_3/README.md).

## Not yet done (separate follow-up task)

- The interactive prompt paths (non-positional correspondence, out-of-bounds
  targets) were not exercised on real data: every run matched positional order
  and kept all targets in bounds.
- The measured-vs-intended check has not been validated on real data (it needs
  a genuine etched-layout file distinct from the measured fiducials).
- QC threshold calibration (item parked until lab tests settle the fiducial
  pattern and objectives) -- see `PROGRESS.md`'s placeholder-thresholds list.
