# Third data set: repeat picks of the same fiducials, and 10 spread-out ROIs

Files measured 2026-12-11 (all 40x, cross-centre fiducials, one slide, one
mounting, the slide never removed from the stage, one operator):

| File | Time | Content |
|---|---|---|
| `20261211_fiducial_measurement1.txt` | 14:11 | 5 fiducials M0-M4 (rows in scrambled order) |
| `20261211_fiducial_measurement2.txt` | 14:16 | the same 5 fiducials, picked again |
| `20261211_fiducial_measurement3.txt` | 14:33 | the same 5 fiducials, a third time |
| `20261211_ROI_marks.txt` | 15:15 | a fiducial pick identical to `measurement3` (same coordinates and Z) listed first, followed by 10 ROI points (ROI_1 to ROI_10) |

Notes on the files:

- Matching is by mark name. The row order differs between the three fiducial files.
- The five fiducial rows at the start of the ROI file (it was edited on
  2026-12-15 to list them first, so it is a valid instrument file for
  `lmd-register`: fiducials first, then targets) are exactly `measurement3`
  (max coordinate difference 0.000000 um, Z identical), so they are one
  measurement, counted once. `measurement3` is therefore the fiducial set that
  belongs to the ROIs.
- ROI row No. 64 (coordinates 130021.8, 35243.5) originally had the Comment `.`.
  It was most likely ROI_6 (ROI_6 was otherwise missing), and the file now
  names it `ROI_6` (edited 2026-12-15; the scripts' `ROI_6?` label for a `.`
  comment no longer triggers). This should still be confirmed with the
  technician.
- The ROIs are 10 points spread 1.8-5.7 mm from the fiducial centroid, more and
  farther out than the four clustered ROIs of the earlier data sets. They were
  measured once, so there is no repeat of any ROI in this data set.

**Sources of variability in these picks** The differences between the three
fiducial picks are a combination of operator pick variability and any stage or
slide drift, because the slide stayed on the stage. This data cannot separate
the two (the pick order within each pass is not known). The numbers below are
therefore the best case for the inputs: same mounting, same operator, minutes
apart. They are not a remount, objective or instrument effect.

Scripts (all run with `conda run -n lmd-fiducial-matching python scripts/<name>`):

| Script | What it does |
|---|---|
| [`scripts/analyze_repeat_pick_noise.py`](../../scripts/analyze_repeat_pick_noise.py) | Raw, fit-free repeat-pick noise across the three picks; compares with the earlier data sets |
| [`scripts/analyze_repeat_pick_affine.py`](../../scripts/analyze_repeat_pick_affine.py) | Affine fits between picks: raw vs shift-removed vs full-fit vs leave-one-out |
| [`scripts/analyze_roi_fiducial_choice_sensitivity.py`](../../scripts/analyze_roi_fiducial_choice_sensitivity.py) | Registers the 10 ROIs with each fiducial pick; writes `test_input_files/generated_qc_runs/roi_fiducial_choice_sensitivity.png` (gitignored) |

The numbers were also recomputed independently with plain numpy least squares
(no project code); the per-mark differences, session offsets, pooled sigma,
full-fit and leave-one-out values, and the ROI movements all matched.

## 1. Raw repeat-pick noise (no fit, no transform)

Per-mark difference between picks, in um (dx, dy):

| Mark | meas2 - meas1 | meas3 - meas1 | meas3 - meas2 |
|---|---|---|---|
| M0 | +0.4, +0.3 | +0.8, +1.1 | +0.4, +0.8 |
| M1 | +0.5, 0.0 | +0.8, +0.4 | +0.3, +0.4 |
| M2 | +2.1, -0.4 | +2.5, -0.2 | +0.4, +0.2 |
| M3 | +1.8, +1.3 | +2.1, -0.1 | +0.3, -1.4 |
| M4 | +1.0, +0.9 | +1.3, +1.1 | +0.3, +0.2 |
| mean | +1.16, +0.42 | +1.50, +0.46 | +0.34, +0.04 |
| median | +1.00, +0.30 | +1.30, +0.40 | +0.30, +0.20 |

- **Direction.** Every mark moves east between meas1 and each later pick (dx
  positive at 5 of 5 marks in both comparisons). The directions of the
  individual marks agree: the length of the average of the five unit vectors is
  0.93 (meas1 to meas2) and 0.92 (meas1 to meas3), where 1 means all five point
  the same way. For meas2 to meas3 it is 0.69, and the only large disagreement is
  M3 with -1.4 um in y.
- **Size.** The eastward move is not equal at every mark: from +0.4 (M0) to +2.5
  (M2) in x. Most of the shift happened between 14:11 and 14:16 (1.23 um) and
  very little between 14:16 and 14:33 (0.34 um), so it looks like a step rather
  than a steady drift. A common movement of this kind is what a stage or slide
  shift would produce, but a change in how the operator clicks cannot be
  excluded. The affine fits between picks (section 2) found no rotation or scale
  change: scale within 0.0001 of 1, rotation 0.002-0.01 degrees, shear about
  0.01 degrees.
- **Session offsets** (mean shift of all five marks of one pick, relative to the
  average of the three picks): meas1 (-0.89, -0.29), meas2 (+0.27, +0.13),
  meas3 (+0.61, +0.17) um. These sum to zero by construction.
- **Single-pick sigma per coordinate.** 0.73 um with the session shifts
  included, 0.48 um with each session's common shift removed (16 degrees of
  freedom; x 0.44, y 0.51).
- **Pairwise vectors, no fit** (the vector between every pair of marks, compared
  between two picks; a shift common to all marks cancels). RMS over the 10 mark
  pairs: meas1 vs meas2 1.45 um, meas1 vs meas3 1.41 um, meas2 vs meas3 1.19 um.
  The independent-noise prediction from sigma = 0.48 um is 1.35 um, which is
  consistent.
- **Z** (focus height) pooled spread over the three picks is 4.9 um (M4 worst,
  8.6 um).

Comparison with the earlier raw numbers, same statistic, five cross fiducials:

| Comparison | Vector RMS (um) | Vector max (um) |
|---|---|---|
| NEW: repeat pick, same mount (three pairs) | 1.19-1.45 | 1.84-2.20 |
| Slide 1, 40x vs 63x (same mount, two objectives) | 1.06 | 1.80 |
| Slide 3 vs slide 1 at 40x (remount and rotate) | 1.68 | 2.56 |
| Slide 3 vs slide 1 at 63x (remount and rotate) | 1.44 | 2.47 |

Re-picking the same marks in the same mounting disagrees by about as much as
changing objective or remounting and rotating the slide in the second data set.
For these five fiducials, picking noise alone nearly accounts for the earlier
remount disagreement. (The earlier README's reading that remounting adds about
1 um beyond the pick floor is not supported for the fiducials; it rests on one
remounted slide with five marks.)

## 2. What the affine transform adds

For each pair of picks (A to B) the affine transform was fitted from A's
fiducials onto B's. RMS over the five marks, in um:

| Pair | Raw (no fit) | Mean shift removed | Full fit | Leave-one-out |
|---|---|---|---|---|
| meas1 to meas2 | 1.54 | 0.92 | 0.50 | 1.07 |
| meas1 to meas3 | 1.80 | 0.89 | 0.62 | 1.33 |
| meas2 to meas3 | 0.83 | 0.75 | 0.47 | 1.27 |
| mean of the pairs | 1.39 | 0.85 | 0.53 | 1.22 |

- The full-fit residual is optimistic (a 6-parameter fit leaves four degrees of
  freedom on five points). Leave-one-out (fit on four marks, predict the fifth)
  is the fair figure for a point the fit did not use, such as a target. Noise
  alone at sigma = 0.48 um would give a full-fit RMS of about 0.61 um; 0.53 is
  observed.
- For points the fit has not seen, the transform adds little or nothing to the
  raw repeat-pick difference: leave-one-out (1.2 um) is about the raw level
  (1.4 um). It is below raw for the two pairs involving meas1 (70-74% of raw)
  and above raw for meas2 to meas3 (154%), where the picks already agree.
- No mark is consistently the worst in leave-one-out (M2 is highest for both
  pairs with meas1 and almost zero for meas2 to meas3; M3 is the opposite).
  Every value is under 1.8 um.

## 3. ROI sensitivity to the choice of fiducial pick

The ROIs were measured once, together with a fiducial pick identical to
`measurement3`. The affine transform was fitted from the meas3 fiducials onto
each target frame (meas1, meas2, the mean of the three picks, and the median of
the three picks) and applied to the ten ROIs; the meas3 frame is the identity.
Movement = the registered position minus the ROI's meas3 position.

| Target frame | Mean move (um) | Median | RMS | Max | Mean vector (dx, dy) |
|---|---|---|---|---|---|
| meas1 | 1.57 | 1.48 | 1.60 | 2.16 | (-1.41, -0.51) |
| meas2 | 0.57 | 0.50 | 0.62 | 1.05 | (-0.34, -0.11) |
| mean of the three picks | 0.67 | 0.68 | 0.68 | 0.86 | (-0.58, -0.21) |
| median of the three picks | 0.45 | 0.43 | 0.46 | 0.63 | (-0.34, -0.28) |

- The movement is mostly one common vector (west and slightly south, the same
  direction as the fiducials' own shift). Removing it leaves 0.3-0.55 um of
  ROI-to-ROI scatter.
- It does not grow with distance from the fiducial centroid in these data
  (Pearson r with distance -0.22, +0.52 and +0.11 for meas1, meas2 and the mean;
  n = 10, signs differ between frames, so no real trend). All ten ROIs lie
  inside the fiducial footprint, so nothing here speaks to extrapolating beyond
  it.
- The five fiducials moved by the same fits have about the same RMS as the ROIs
  (1.69, 0.68 and 0.71 um), so the transform does not amplify the pick
  differences at the ROIs.
- This is sensitivity to the fiducial pick, not ROI accuracy: there is no second
  measurement of any ROI to compare with.

## 4. Mean versus median

Differences were recomputed with medians in place of means (n = 5 marks, 10 ROIs).

- **Per-pick shift (median of the five mark differences).** meas1 to meas2
  (+1.00, +0.30) um against the mean (+1.16, +0.42); meas1 to meas3
  (+1.30, +0.40) against (+1.50, +0.46); meas2 to meas3 (+0.30, +0.20) against
  (+0.34, +0.04). The medians are 0.1-0.2 um smaller in magnitude. Direction and
  conclusion are unchanged. The mean is pulled slightly by M2 and M3, the two
  marks with the largest eastward move.
- **Median of the mark-difference magnitudes.** 1.35, 1.70 and 0.50 um,
  against means of 1.34, 1.71 and 0.73 um. The raw numbers move only for the
  meas2 to meas3 pair (0.50 against 0.73), where M3's -1.4 um in y inflates the
  mean.
- **Pairwise-vector differences.** Median 1.68, 1.42 and 0.60 um against RMS
  1.45, 1.41 and 1.19 um. The RMS is dominated by one or two large pairs for
  meas2 to meas3 (median 0.60, RMS 1.19); with ten pairs the median is noisy.
- **Leave-one-out (median over five marks).** 1.13, 1.22 and 1.13 um, against RMS
  1.07, 1.33 and 1.27 um. Full-fit median 0.32, 0.38 and 0.49 um against RMS
  0.50, 0.62 and 0.47 um. Medians are within 0.2 um of the RMS values.
- **ROI movement (median over the ten ROIs).** meas1 1.48 um (mean 1.57), meas2
  0.50 (mean 0.57), mean-of-three frame 0.68 (0.67), median-of-three frame 0.43
  (0.45). The conclusion holds.
- **Median of the three picks as the target frame** gives the smallest ROI
  movement (RMS 0.46, max 0.63 um against 0.68 and 0.86 for the mean). With only
  three picks the median is the middle pick, so this partly reflects that meas2
  and meas3 are close to each other; it should not be over-read.
- Medians are slightly lower than means, as expected when one or two points have
  larger errors. They do not change any conclusion here. With five marks and ten
  ROIs a median is itself uncertain, so the means and RMS values are kept as the
  primary figures.

## 5. Overall conclusion across the three data sets

| Data set | Measurement | Result |
|---|---|---|
| 1 ([`generated/README.md`](../generated/README.md)): 3 mountings, 4 ROIs | ROIs registered from slidepos2/3 onto slidepos1 and compared with the slidepos1 ROIs | `circle_center` ROIs sub-5 um; mean about 2 um (1.9-2.4) after excluding the mislabelled `square_LL` points |
| 2 ([`generated_2/README.md`](../generated_2/README.md)): 40x and 63x, rotated slide 3, 4 ROIs | The same ROI test with matched objectives | `circle_center` mean residual 2.7 um (Test A) and 1.3 um (Test B) |
| 3 (this one): three repeat picks, 10 ROIs | Fiducial pick variability and how far it moves the ROIs | Picks differ by 1.2-1.5 um RMS in pairwise vectors; the fit leaves 1.2 um leave-one-out; ROIs move 0.5-1.6 um depending on which pick is used |

**Statement the data support.** In idealized conditions (one slide, one
operator, LMD-class equipment, same-objective picks of centred marks, ROIs
inside the fiducial footprint), registered ROIs land typically within about
1-3 um of where they should, most often 1-2 um. That is 10-20% of the default
15 um target radius. The ground-truth comparisons (data sets 1 and 2) and the
input-variability floor (this data set) agree in size, so most of this error is
plausibly the picking and stage noise of the fiducials and ROIs themselves,
rather than something the affine transform adds.

**What the data rule out or weaken**

- Affine overfitting or poor extrapolation: simpler transforms fit slightly
  worse (data set 1), and ROI movement does not grow with distance from the
  centroid in data sets 1 and 3.
- Measuring-objective mismatch as the main cause of the ROI error: Test A with
  matched 40x objectives still showed 2.7 um (data set 2). A 40x-vs-63x raw
  shift of about 1.5 um north exists but is of the same size as the pick floor.
- Fiducial picking noise alone predicting the full 2.7 um ROI residual of data
  set 2: this is unchanged from the earlier analysis; the shared offset of the
  ROI cluster relative to the fiducials remains the open candidate.

**Caveats (these apply to every statement above)**

1. **Data set 3 does not measure ROI accuracy.** The ROIs were measured once.
   Only data sets 1 and 2 compare transformed ROIs with ground-truth ROIs, and
   they used four clustered ROIs.
2. **Best case only.** Same slide, same operator, same equipment, minutes apart.
   Remounting on another instrument, different operators and different
   objectives for fiducials and ROIs are not covered. The cross-instrument
   variability the tool is designed for has never been measured.
3. **Small samples.** Five marks, three picks, ten ROIs, one slide. Standard
   errors are about 0.3 um on the 1-1.5 um shifts. Correlations with distance
   use ten points.
4. **Drift and operator variability are mixed.** The eastward shift of about
   1.2-1.5 um between the first pick and the later ones is consistent with a
   stage or slide movement (all five marks move east) but cannot be separated
   from a change in how the picks were made.
5. **Time gap.** The ROIs were measured about an hour after the first fiducial
   pick and 42 minutes after the one used as the reference. Any stage drift in
   that time is not captured.
6. **Orientation-dependent marks.** The `square_LL` points at slidepos3 are off
   by tens to hundreds of um. A consistent labelling rule for such marks is
   needed; they are excluded from the numbers above.
7. **A systematic objective offset exists.** 10x vs 63x shifts ROIs by about
   6.6 um to the southwest (data set 1, one session, not replicated). The
   transform does not remove an objective offset between fiducials and ROIs.
8. **The row labelled `.` is assumed to be ROI_6.**
9. **No QC threshold was changed or calibrated from these numbers.**

## Suggested follow-up measurements

- Repeat picks of fiducials and ROIs in randomised order, to separate drift from
  operator variability and to give a repeat of the ROIs themselves.
- At least one remount, and a second operator or instrument, to measure the
  variability the tool actually has to handle.
- ROIs near and beyond the fiducial footprint, to test extrapolation.
- A repeat of the 40x vs 63x measurement of the same marks, to see whether the
  1.5 um northward shift reproduces.
