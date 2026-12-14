# Second data set: 40x vs 63x measuring-objective study

Findings so far from the files in
[`test_input_files/refiducialcoordinates_2/`](../refiducialcoordinates_2),
split by measuring objective into this directory. Everything below comes from
**one slide**, **two mountings** (slide position 1 and slide position 3) and
**four ROIs**, so every number is a small-sample observation, not a calibrated
result. Test C (below) has not been run.

## Source files and what was split

| Source file | Rows | Content |
|---|---|---|
| `20261204_slidepos1_fiducial_coordinates.txt` | 26 | rows 1-13: 5 fiducials + 8 ROI points measured at **40x**; rows 14-26: the **same** 5 fiducials + 8 ROI points measured at **63x** |
| `20261204_slidepos3_rotated_fiducial_coordinates.txt` | 13 | 5 fiducials + 8 ROI points, all **40x**, slide rotated about 180 degrees |

Unlike the first data set, the 40x and 63x rows here are the same physical
marks measured twice, so the measuring objective is separated from the etching
objective (every fiducial carries the `_40X` etching label). Slidepos3 has no
63x data.

[`scripts/generate_test_subsets_2.py`](../../scripts/generate_test_subsets_2.py)
selects rows by the `Objective` column first and by name second (the same names
occur twice at slide position 1), and writes every file with fiducials in M0-M4
order, then ROIs sorted by number and sub-mark:

| File | Content |
|---|---|
| `slidepos1_obj40_reference.txt` | 5 fiducials, 40x |
| `slidepos1_obj63_reference.txt` | 5 fiducials, 63x |
| `slidepos1_obj40_ground_truth.txt` | 5 fiducials + 8 ROIs, 40x |
| `slidepos1_obj63_ground_truth.txt` | 5 fiducials + 8 ROIs, 63x |
| `slidepos3_obj40_instrument.txt` | 5 fiducials + 8 ROIs, 40x |

Regenerate with
`conda run -n lmd-fiducial-matching python scripts/generate_test_subsets_2.py`.

## Raw 40x vs 63x shift at slide position 1 (no transformation)

The same 13 physical points (5 cross fiducials, 4 `circle_center` ROI points,
4 `square_LL` ROI points) were measured at both objectives, so the 63x-minus-40x
difference of the raw coordinates can be examined directly, with no fit or
transform involved (one-off calculation, not saved as a script).

| Group | n | mean dx (um) | mean dy (um) | dx > 0 | dy > 0 |
|---|---|---|---|---|---|
| all points | 13 | -0.01 (se 0.26) | **+1.48** (se 0.16) | 5 of 13 | **13 of 13** |
| fiducials (cross) | 5 | +0.86 (se 0.31) | +1.48 (se 0.14) | 4 of 5 | 5 of 5 |
| ROI points (circle + square) | 8 | -0.55 (se 0.20) | +1.49 (se 0.25) | 1 of 8 | 8 of 8 |
| ROI `circle_center` | 4 | -0.53 (se 0.15) | +1.35 (se 0.36) | | 4 of 4 |
| ROI `square_LL` | 4 | -0.58 (se 0.40) | +1.63 (se 0.39) | | 4 of 4 |

Per-point shifts (dx, dy, um): M0 (+1.4, +1.9), M1 (-0.3, +1.3), M2 (+1.2, +1.5),
M3 (+1.2, +1.6), M4 (+0.8, +1.1); ROI_0 circle (-0.2, +0.3) / square (-1.4, +1.7);
ROI_1 circle (-0.4, +1.7) / square (-0.6, +2.6); ROI_2 circle (-0.6, +1.9) /
square (+0.5, +1.5); ROI_3 circle (-0.9, +1.5) / square (-0.8, +0.7).

What it shows:

- **A systematic northward shift of about 1.5 um at 63x relative to 40x.** All 13
  points have dy > 0 (one-sided sign test p = 0.0001; mean 9 standard errors from
  zero). It is the same in all three groups.
- **It is a constant offset, not a scale or rotation.** Regressing each component
  on position over the roughly 8 mm x 8.5 mm region gives slopes consistent with
  zero (dy: -0.007 +/- 0.074 um/mm in x, -0.046 +/- 0.075 um/mm in y; dx:
  +0.04 +/- 0.11 and -0.18 +/- 0.11 um/mm). Residual scatter after removing
  position dependence is about 0.6 um (dy) and 0.9 um (dx), a rough per-point
  measurement-noise figure.
- **The x shift differs by group.** Fiducials move east (+0.86 um, t = 2.8, 4 of
  5 positive), ROI points move west (-0.55 um, t = -2.8, 1 of 8 positive); circles
  and square corners agree (-0.53 and -0.58). The combined mean cancels to
  -0.01 um only because the groups differ. The relative x shift between
  fiducials and ROIs is about 1.4 um. Each group's shift is only about 2.8
  standard errors from zero, so this is suggestive, not established.
- **Consequence for registration.** A shift common to all points (the northward
  1.5 um) is absorbed by the affine fit's translation when fiducials and ROIs
  share an objective, but it reaches the ROIs unabsorbed when they differ (for
  example 40x fiducials with 63x ROIs, the old data set), so it can add up to
  about 1.5 um to the ROI-vs-fiducial gap in that case. The relative x shift
  between fiducials and ROIs would remain even with matched objectives; it is the
  right size to account for part of the flat dx seen in Test A below, but this
  has not been tested.
- **Limits.** Thirteen points, one slide, one session per objective, one
  operator. A repeated 40x measurement would show how much of the 1.5 um is a
  real objective offset (parcentration) and how much is session-to-session
  variation.

## Tests A and B

Slide position 1 is the ground truth. The slidepos3 fiducials are fitted
(affine) onto a slidepos1 fiducial set, the transform is applied to slidepos3's
own ROIs, and each transformed ROI is compared with the slidepos1 ROI of the
same name. Residual = transformed slidepos3 minus slidepos1.

- **Test A:** slidepos1 all 40x (fiducials and ROIs 40x on both slides).
- **Test B:** slidepos1 all 63x; slidepos3 stays 40x. Each slide is internally
  one objective; the two slides differ in objective.

Scripts: [`scripts/analyze_objective_tests_AB.py`](../../scripts/analyze_objective_tests_AB.py)
(numbers, CSV) and [`scripts/plot_objective_tests_AB.py`](../../scripts/plot_objective_tests_AB.py)
(swarm plots). Outputs are under `test_input_files/generated_qc_runs/`
(gitignored): `objective_tests_AB.csv`, `objective_tests_AB_swarm_linear.png`,
`objective_tests_AB_swarm_log.png`, `objective_tests_AB_signed_dxdy.png`.

### Fiducial fit

| | Test A | Test B |
|---|---|---|
| Scale (x, y) | 1.000082, 0.999982 | 1.000036, 0.999931 |
| Rotation | 179.985 deg | 179.986 deg |
| Flip detected | no | no |
| Full-fit RMS | 0.317 um | 0.287 um |
| Largest single fiducial residual | 0.510 um (M0) | 0.359 um (M2) |
| Leave-one-out, centre fiducial (M0) | 0.67 um | 0.25 um |
| Leave-one-out, worst fiducial | 1.04 um (M3) | 1.17 um (M4) |

The fiducial residuals alternate in sign (no consistent direction). Test B's
reported shear of -359.99 degrees is the known wrap-around artifact
(about 0 degrees modulo 360), not a real slant.

### `circle_center` ROI residuals (um)

| ROI | Test A (dx, dy) | Test A \|r\| | Test B (dx, dy) | Test B \|r\| |
|---|---|---|---|---|
| ROI_0 | -2.69, -2.53 | 3.69 | -1.72, -1.43 | 2.24 |
| ROI_1 | -2.27, -0.80 | 2.40 | -1.06, -1.12 | 1.54 |
| ROI_2 | -2.34, +0.72 | 2.45 | -0.85, +0.23 | 0.88 |
| ROI_3 | -2.27, +0.40 | 2.31 | -0.52, +0.34 | 0.61 |
| **Mean** | **-2.39, -0.55** | **2.71** | **-1.04, -0.50** | **1.32** |

### What to read from it

- **Comparing like with like.** The fiducial full-fit RMS is not the right
  yardstick for ROI error: the fiducials were used to build the transform, the
  ROIs never were. The fair fiducial number is leave-one-out (0.4-1.2 um).
  Against that, the `circle_center` ROI residuals are about 2-4 times larger in
  Test A, not 8 times as a first comparison with full-fit RMS suggested.
- **The objective-mismatch hypothesis is not supported as the main cause.** The
  earlier data had 40x fiducials and 63x ROIs, with ROI residuals above fiducial
  ones. Test A removes the mismatch (everything 40x) and the ROI residuals are
  still higher than the fiducial ones. A mismatch may still contribute
  something: moving the ground truth from 40x to 63x (Test B) changes the mean
  dx from -2.39 to -1.04 um, about 1.4 um.
- **Direction.** In Test A all four `circle_center` dx values are negative and
  close together (-2.27 to -2.69, stdev 0.18 um); dy is scattered
  (-2.53 to +0.72). A fit of the four circle ROIs alone onto slidepos1 leaves
  only 0.1-0.4 um, so the ROIs agree with each other but sit about 2.4 um (x)
  from where the fiducial transform predicts. Tests A and B share the same
  slidepos3 points, so they are not two independent samples; the effective n is
  four. Treat the dx offset as a lead to replicate, not a finding.
- **Magnitude.** 1-4 um is small compared with the tool's default 15 um target
  radius.

## `square_LL` at slide position 3

The `square_LL` residuals at slidepos3 are huge (341, 170, 115 and 50 um for
ROI_0 to ROI_3) and nearly identical in Tests A and B, so they are not an
objective effect. They match the problem already seen in the first data set.

What was established:

- At slide one the `square_LL` minus `circle_center` offset agrees between the
  40x and 63x passes to 0.8-1.8 um at all four ROIs: both passes marked the same
  corner.
- Fiducial-to-fiducial distances are preserved between slidepos1 and slidepos3
  (ratios 0.9998-1.0001) and `circle_center`-to-`circle_center` distances to
  within 0.4%; the `square_LL`-to-`square_LL` distances are not (ratios 0.88 to
  1.32). The slide is not scaled; the slidepos3 `square_LL` points are simply
  not at the same physical place as at slide one.
- Predicting the true lower-left from the fiducials alone and comparing it with
  the marked point gives a displacement along a 45 degree diagonal at every ROI:
  about (+240, -242), (+122, -119), (+83, -80), (+36, -35) um (40x reference;
  the 63x reference differs by under 3 um). This is the same displacement
  obtained through the circle, as expected.
- The displacement is proportional to each ROI's own circle-to-corner vector
  (displacement = k times that vector, k about -2.7 at ROI_1, ROI_2 and ROI_3
  with 1% scatter; ROI_0 deviates, ky = -2.29). A single k leaves about 11 um
  rms, a constant displacement leaves about 76 um.

Interpretation, with its limits:

- The direction is what a 180 degree rotation would give if the marked point
  were the diagonally opposite corner of each square (the fit reports no flip).
- **If the squares have different sizes** (about 240, 120, 80 and 34 um per
  side, from the diagonals) a wrong-corner pick on each ROI explains the data
  completely. **If all four squares are the same size, a wrong corner cannot
  explain it**, because the displacement would then be the same vector at every
  ROI.
- The squares' real sizes were not known. The sizes derived from the data are:

  | ROI | side from the diagonal (um), 40x ref / 63x ref |
  |---|---|
  | ROI_0 | 241.1 / 239.8 |
  | ROI_1 | 119.5 / 118.9 |
  | ROI_2 | 80.0 / 80.7 |
  | ROI_3 | 34.1 / 34.6 |

  **Open question for the technician:** are the four ROI squares about 240, 120,
  80 and 34 um on a side, or all the same size? How was `square_LL` chosen at
  slide position 3?
- Any "correction" of the slidepos3 `square_LL` points was built from slide
  one's own `square_LL` position, so its residual is zero (or the transform's
  own error) by construction. It cannot be used to test whether corners are
  located more precisely than circle centres. The slidepos3 `square_LL` points
  are left out of every comparison below.

## Mark-type precision (cross vs circle vs square corner)

Idea: a line intersection (cross, square corner) may be easier to locate than
the centre of a circle. Two tests that do not involve the mis-picked corner,
from
[`scripts/analyze_mark_type_precision.py`](../../scripts/analyze_mark_type_precision.py)
(outputs: `mark_type_objective_shift.csv`, `mark_type_objective_shift_swarm.png`,
`mark_type_slidepos2_roi_swarm.png`).

**Slide one, 63x minus 40x shift of the same physical points (um).** The common
shift over all 13 points is (-0.01, +1.48): everything moves about 1.5 um north
between objectives.

| Group | n | mean dx | mean dy | scatter about group mean |
|---|---|---|---|---|
| Fiducial (cross) | 5 | +0.86 | +1.48 | 0.67 |
| ROI `circle_center` | 4 | -0.53 | +1.35 | 0.67 |
| ROI `square_LL` | 4 | -0.58 | +1.63 | 0.96 |

Scatter is the RMS distance of each shift from its own group's mean; with 4-5
points per group it is uncertain by roughly 35%, so the three values are not
distinguishable. The fiducials move east and both ROI types move west, a
relative x shift of about 1.4 um; this is the size of the Test A to Test B
change in dx.

**Old data set, slide position 2 vs slide position 1, ROI registration residual
(um).** slidepos2 has no `square_LL` problem.

| Fiducial pattern | `circle_center` mean | `square_LL` mean |
|---|---|---|
| cross | 2.37 (1.98-3.05) | 1.93 (1.46-2.30) |
| circle | 2.44 (2.01-3.18) | 2.03 (1.51-2.38) |

`square_LL` is lower than `circle_center` in 6 of 8 paired ROIs, by 0.42 um on
average; ROI_1 and ROI_3 are essentially tied. The two fiducial-pattern rows
share the same four ROIs, so these are not eight independent pairs.

**Conclusion.** The slidepos2 data lean slightly toward corners being located
better than circle centres; the slide-one repeat leans the other way (corner
scatter 0.96 vs 0.67 um). Both differences are within the sampling
uncertainty. No claim is made either way; resolving it needs many more ROIs of
each type, ideally the same ROIs at two mountings with the corner marked
consistently.

## Why are the `circle_center` ROI residuals larger than the fiducial residuals?

Follow-up to Tests A and B (2026-12-07). Script:
[`scripts/analyze_roi_gap_raw_vectors_and_noise.py`](../../scripts/analyze_roi_gap_raw_vectors_and_noise.py)
(noise simulation, raw pairwise vectors, leave-one-out). The slide-one-only
self-registration check is
[`scripts/analyze_slidepos1_self_transform.py`](../../scripts/analyze_slidepos1_self_transform.py).
Everything is slide position 3 vs slide position 1 (Tests A and B) unless stated.
One slide, two mountings, four ROIs, five fiducials; Tests A and B share the same
slidepos3 points, so they are not independent.

### Slide one only, fiducials fitted onto themselves

Fitting a slidepos1 file's fiducials onto the same fiducials gives the identity
(scale 1.000000000, differences about 1e-16) and every ROI moves by 0.000000 um, for
both the 40x and the 63x file. This confirms the pipeline math; it says nothing about
real registration error. Fitting the 40x fiducials onto the 63x fiducials (same
mounting, measured twice) is not trivial: the transform moves every ROI by 1.6-1.7 um
(mean move (+0.83, +1.41) um), the ROIs actually moved (-0.55, +1.49) um on average,
and the mean absolute residual is 1.54 um (circle 1.51, square 1.57), mostly in x
(mean residual (+1.38, -0.08) um).

### Fiducial scatter alone does not explain the ROI error

The fiducial full-fit RMS is optimistic: a 5-point affine fit has only 4 degrees of
freedom left and absorbs noise. A Monte Carlo (the fitted transform treated as exact,
noise on both slides' fiducials at the level that reproduces the observed 0.29-0.32 um
RMS, about 0.25 um per coordinate per side) predicts a circle-ROI error of only
0.2 um (95th percentile 0.4-0.5 um). The observed 2.71 um (Test A) and 1.32 um (Test B)
are 6-12 times that.

### What per-ROI picking noise would be needed

Adding independent Gaussian noise to each circle ROI on both slides, the observed mean
residuals correspond to about 1.5 um (Test A) and 0.75 um (Test B) per coordinate. That
noise would scatter the four ROIs against each other: a 4-circle affine self-fit would
leave about 1.3 um (A) and 0.67 um (B), against 0.37 and 0.28 um observed. The observed
self-fit matches noise of only about 0.3-0.4 um. Independent picking noise cannot explain
the large residual and the tight self-fit together. That self-fit is itself weak evidence
(four points, six parameters, two degrees of freedom left), and it removes any shared
offset of the four ROIs by construction.

### Raw pairwise vectors (no fit, no transform)

For every pair of marks the (dx, dy) vector and the distance between them were compared
across slides (slidepos3 vectors sign-flipped to undo the roughly 180 degree rotation,
the only adjustment). A common shift of all points cancels. RMS of the vector differences
(um), with the largest single difference in brackets:

| Comparison | Circle ROIs (6 pairs) | Cross fiducials (10 pairs) |
|---|---|---|
| slide 1, 40x vs 63x (same mounting) | 1.10 (1.65) | 1.06 (1.80) |
| slide 3 vs slide 1 40x (Test A) | 2.03 (3.04) | 1.68 (2.56) |
| slide 3 vs slide 1 63x (Test B) | 1.43 (2.08) | 1.44 (2.47) |

- Crosses and circles disagree between slides by about the same absolute amount. The
  low fiducial full-fit RMS had hidden this, because the fit absorbs part of it. A
  1-2 um vector disagreement is a much smaller fraction of the fiducial vectors
  (500-11000 um long) than of the ROI vectors (660-1130 um).
- Even the same mounting measured twice (slide 1, 40x vs 63x) disagrees by about 1 um
  RMS. Remounting and rotating adds roughly 1 um more, for both mark types.
- At slide 3 the ROI distances are consistently shorter than at slide 1 (5 of 6 negative
  vs 40x, largest -2.2 and -2.9 um at the pairs with ROI_0), a compression of about 0.4%
  of a 660 um vector, against about 0.01% for the fiducial distances. The slide 3
  vector differences lean one way in y (mean (+0.25, +1.70) um for the ROIs, (+0.12,
  -0.92) um for the fiducials, both vs 40x).

Leave-one-out on the vectors (RMS in um with the named point left out; 3 pairs remain
for the ROIs, 6 for the fiducials, so these are rough):

| | all | ROI_0 out | ROI_1 out | ROI_2 out | ROI_3 out |
|---|---|---|---|---|---|
| ROIs, slide 1 40x vs 63x | 1.10 | **0.45** | 1.28 | 1.19 | 1.26 |
| ROIs, slide 3 vs 40x | 2.03 | **1.19** | 2.44 | 2.09 | 2.16 |
| ROIs, slide 3 vs 63x | 1.43 | 1.25 | 1.56 | 1.60 | 1.29 |

| | all | M0 out | M1 out | M2 out | M3 out | M4 out |
|---|---|---|---|---|---|---|
| Fiducials, slide 1 40x vs 63x | 1.06 | 1.05 | **0.59** | 1.18 | 1.18 | 1.17 |
| Fiducials, slide 3 vs 40x | 1.68 | 1.84 | 1.59 | 1.73 | **1.43** | 1.80 |
| Fiducials, slide 3 vs 63x | 1.44 | 1.66 | 1.46 | 1.37 | **0.99** | 1.61 |

On slide one a single point drives each number (ROI_0 for the circles, M1 for the
crosses); without it both sets agree to about 0.5-0.6 um. At slide 3 the disagreement
stays at about 1.2-1.8 um for both mark types after dropping the worst point, so the
remounting adds about 1 um beyond that floor. The two outlier points are on opposite
sides of the slide; whether they repeat is unknown.

### Possible sources, and how far each has been addressed

| Source | Evidence | Verdict |
|---|---|---|
| Fiducial picking noise alone | Monte Carlo predicts about 0.2 um ROI error | Ruled out |
| Extrapolation from the fiducials, affine overfitting | First data set (correlation -0.2; rigid/similarity fits slightly worse) | Ruled out there, not re-tested here |
| Measuring-objective mismatch | Test A (all 40x) still shows the gap; a 40x vs 63x shift of about 1.5 um north exists | Not the main cause; one session per objective cannot separate it from repeatability |
| Circle-specific picking noise | Noise sweep and raw vectors: crosses disagree about as much | Weakened, not excluded (ROI distances compress more at slide 3) |
| Remounting / rotating the slide | Raw vectors add about 1 um for both mark types | Likely contributor, cause unidentified |
| One poorly measured point (ROI_0, M1) | Leave-one-out | Contributes; not shown to repeat |
| A shared offset of the ROI cluster relative to the fiducials | All four circle ROIs shifted the same way by 1-2.4 um after the fiducial transform | **Not addressed**: pairwise vectors cancel any shared shift by construction |

Not done: a fit-free comparison of how the fiducial cluster and the ROI cluster each
shift as a whole (centroid) between slides; any repeat measurement of one mounting.

### Proposed follow-up experiment (not run)

Repeated measurements with the factors varied on purpose: the same marks several times
in one mounting (picking noise by mark type), again after remounting and at another
orientation (remount effect), 40x and 63x interleaved (objective effect versus drift),
crosses and circles in both the fiducial and ROI roles, and at least 12-20 ROIs spread
across the field rather than four clustered about 2 mm from the fiducial centroid.
Compare single versus averaged fiducial picks and fiducials placed near the ROIs.
Record the order and time of every measurement, and use a second operator for part.

## Test C (not run)

The 40x-fiducial / 63x-ROI mismatch test, treating one file as ground truth and
the other as the instrument file, is parked. The design was not settled. Test A
already tests the underlying hypothesis in the other direction (matched
objectives, residual gap persists).

## Follow-up: repeat picks in one mounting (third data set)

The third data set
([`test_input_files/refiducialcoordinates_3/README.md`](../refiducialcoordinates_3/README.md))
re-picked the same five fiducials three times without moving the slide. The
picks differ by 1.2-1.5 um RMS in pairwise vectors, as much as the 40x vs 63x
(1.06 um) and remount-and-rotate (1.4-1.7 um) comparisons above, so the "remount
adds about 1 um beyond the pick floor" reading in the section above is not
supported for the fiducials; the pick noise alone nearly accounts for it. That
README also gives the overall conclusion across all three data sets.

## Open items

- Repeat a 40x (and 63x) measurement of the same slide position to see whether
  the 1.5 um northward 63x-vs-40x offset, and the fiducial-vs-ROI relative x
  shift (about 1.4 um), reproduce.
- Technician: real ROI square sizes, and how `square_LL` was chosen at slide
  position 3.
- `circle_center` dx offset (about -1 to -2.5 um): needs more ROIs and more
  mountings to tell an instrument-side effect from noise.
- Circle vs cross/corner precision: needs a larger sample.
- Why ROI_0 deviates from the pattern shared by ROI_1 to ROI_3 (ky = -2.29 vs
  about -2.7 for the `square_LL` displacement).

## Caveats that apply to everything above

- One slide, two mountings, four ROIs, and a single slidepos3 file (no
  replicate). Tests A and B share the same slidepos3 points.
- Same technician and same LMD-class equipment (the idealized setting noted in
  the first study's README).
- No QC threshold was changed or calibrated from these numbers.
