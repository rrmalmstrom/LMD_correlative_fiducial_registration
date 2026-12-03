# Plan — Rotation / shear / flip QC checks: fix false 180° shear, make rotation an expectation-based warning

## Status
**IMPLEMENTED in the working tree (NOT yet committed; user approval pending).**
Written before implementation per the project's standing "document the plan
first, in case implementation stalls" practice; the sections below describe the
design as agreed, and "Implementation results" at the end records what was
actually built and verified.

Summary of what changed: `check_flip_expectation` is now severity "fail";
`check_transform_sanity` judges scale + shear only, with shear normalized modulo
180° for all fits (`_wrap_shear_degrees`); new `check_rotation_expectation`
(severity "warn") against per-imager `expected_rotations` /
`rotation_tolerance`; `rotation_range` removed from the config; the new check is
wired into `run_qc_checks`.

## How this came up
Item 2 of the current session (`plans/item2_register_e2e_plan.md`): the first
end-to-end `lmd-register` runs on real data. Four of six runs were blocked at
the QC gate. For all four slidepos3 (mirrored + rotated ~180°) runs the cause was
`check_transform_sanity` reporting "shear (180 deg) is outside the configured
range [-45, 45] deg -- likely non-orthogonal axes", even though the fits were
good (full-fit RMS 0.38 µm for cross 40X). Nothing is actually slanted.

## Verified facts (empirical, scikit-image 0.26.0 — NOT assumed)
A throwaway probe (`/tmp/skimage_shear_probe.py`, not committed) fed known
matrices through `AffineTransform.from_estimate`, exactly as
`fit_affine_transform` does:

- **No reflection (det > 0):** scale, rotation and shear recover the injected
  values exactly. A second probe (`/tmp/skimage_rotation180_probe.py`, pure
  rotations, no mirror) swept 0°, 1°, 45°, 90°, 120°, 150°, 170°, 175°, 179°,
  179.9° and the negatives: shear was 0 at every one. The single exception is a
  rotation of EXACTLY 180.000°, which returns rotation=+180°, shear=-360°
  (a wrap-around artifact; nothing is slanted). 179.9° and -179.9° are fine.
- **Reflection (det < 0):** the decomposition always reports shear ≈ ±180°
  (sign depends on the input), and splits the reflection between `rotation` and
  `shear` differently depending on the input:
  - y-flip alone → rotation 0°, shear +180°.
  - x-flip alone → rotation -180°, shear +180°.
  - y-flip with rot +0.05° → rotation -0.05°, shear +180°; rot -0.05° → +0.05°, -180°.
  - A real shear s on a y-flip shows as shear ≈ ±(180° − s) (e.g. shear +10° →
    170°); on an x-flip as ≈ ∓(180° + s).
- Our real slidepos3 fits read: rotation -0.02° to -0.07°, shear +179.9° to
  +180.0°, `flip_detected=True` — consistent with the y-flip rows above.
- The matrix itself (what actually moves targets) is correct in all cases; only
  the *reported summary numbers* are convention-dependent for reflections.

## Design decisions (agreed with the user in this session)
1. **An unexpected flip is ALWAYS a problem; an expected flip is never one.**
   Per-imager `expected_flip` in the YAML sets the expectation.
   `check_flip_expectation` changes from severity `"warn"` to severity
   `"fail"` (REVISED per user): a flip that disagrees with `expected_flip`
   hard-fails the run (no override, per the project's "fail hard, fail fast"
   principle). This applies in BOTH directions: a flip seen when none was
   expected, and no flip seen when one was expected. If the flip matches the
   expectation, nothing is reported as a problem, regardless of what rotation
   accompanies it.
2. **Rotation does not hurt the affine fit** (the fit absorbs any rotation), so
   an unexpected rotation is NOT a hard failure. It becomes a **warning**:
   "this doesn't look like the usual setup for this imager — stop and
   investigate." Rotation is only a real concern when it signals something else
   (wrong fiducial matching, wrong slide/file, operator mounting error); those
   are already covered by the correspondence-margin check, the measured-vs-
   intended check, and the bounds check.
3. **"Expected rotation" is a set of angles per imager, not a single interval.**
   Default set is `[0, 180]` (180 has clear explanations, e.g. slide
   flipped/turned). An imager mounted differently adds angles (e.g. 90, 270).
   A rotation is unexpected if it is more than `rotation_tolerance` degrees from
   EVERY expected angle (circular distance: -180° and +180° are the same angle).
   The current single-interval `rotation_range` cannot express this and is
   replaced.
4. **Shear remains a hard fail (severity "fail")** for real shear, but real shear
   must be measured correctly for flipped fits: for a reflection, shear is the
   deviation from ±180°, not the raw reported value.
5. **Slidepos3-style data (flip + ~180° rotation) outcome depends only on the
   YAML expectations (REVISED per user — the earlier wording here was wrong).**
   A rotation within the expected set is never a problem, and an unexpected
   flip always is:
   - Imager config says `expected_flip: false` and a flip is seen → HARD FAIL
     (flip check, severity "fail"). This is the correct outcome for the current
     slidepos3 e2e runs under the example config.
   - Imager config says `expected_flip: true` and a flip is seen → PASS, with NO
     warning about the accompanying ~180° rotation (180° is in the default
     expected-rotation set `[0, 180]`, and the tool cannot tell which instrument
     contributed the rotation, which does not matter: the affine fit absorbs it).
   The false "shear 180°" failure is a reporting artifact, not a real problem,
   so it must not block a run whose flip was expected.

## Changes required

### 1. Config (`config/qc_thresholds.example.yaml`, `config.py` consumers, tests)
- REMOVE `rotation_range: [min, max]` (and its "can never fire" warning comment).
- ADD `expected_rotations: [0.0, 180.0]` (degrees; list of angles) and
  `rotation_tolerance: 2.0` (degrees; PLACEHOLDER, uncalibrated — originally drafted as 5.0, set to 2.0 by the user after seeing the real rotations; lab tests still
  pending; real rotations in the idealized data are 0.02°–0.07° from expected).
- Comment: a per-instrument block may override `expected_rotations`, e.g. an
  imager that mounts slides sideways → `[0, 90, 180, 270]`.
- Comment on `shear_range`: for flipped fits the check compares deviation from
  ±180° (see below), so the same range applies to flipped and unflipped imagers.
- `config.py`: no code change expected (it merges arbitrary keys); confirm.
- `tests/test_config.py` (~line 276): the numeric-type regression test loops
  `["scale_range", "rotation_range", "shear_range"]` as lists — update to the new
  key set (`expected_rotations` list, `rotation_tolerance` number).

### 2. QC logic (`src/lmd_fiducial_matching/qc.py`)
- `check_flip_expectation(transform, config)`: severity changes from `"warn"` to
  **`"fail"`** (always; static per-function severity, as with the other checks).
  Logic is unchanged (`passed = flip_detected == expected_flip`, both
  directions). Update its docstring (currently says "always severity=warn ...
  informational, never a hard block"), the `check_transform_sanity` docstring
  that cross-references it ("always severity=warn"), and the `run_qc_checks`
  docstring/`QCResult` comments that name it as a warn-category example (qc.py
  ~lines 457-459, 543-548, 840-842). The failure message should keep the existing
  guidance ("if this instrument legitimately images from the opposite side of the
  slide, update its config's expected_flip") but drop any wording implying it is
  only informational.

Split rotation out of `check_transform_sanity` (mirrors the earlier 3.3 split
rationale: one fixed severity per function):
- `check_transform_sanity(transform, config)`: scale + **shear only**, severity
  stays `"fail"`. Shear is compared after normalizing it **modulo 180° for ALL
  fits, flipped or not** (REVISED per user — the exact-180° quirk is fixed, not
  deferred): effective shear = the reported shear wrapped into (-90°, 90°], i.e.
  `shear - 180° * round(shear / 180°)`. One rule covers every case seen in the
  probes:
  - flipped fits reporting ±180° ± s  → s;
  - an unflipped fit at exactly 180.000° rotation reporting -360° → 0°;
  - ordinary small shear, unflipped (e.g. -0.01°) → unchanged;
  - a genuinely large shear (e.g. 60°) → still 60° → still fails the range check
    (a real slant must NOT be wrapped away; verify against the 10°/60° rows).
  No separate `flip_detected` branch is needed for shear. Error message for shear
  keeps "likely non-orthogonal axes" (now only true when it really is). Report
  the RAW reported shear as well as the normalized one in `details` so a reader
  can see what the library actually returned.
- NEW `check_rotation_expectation(transform, config)`: severity always `"warn"`.
  Passes iff circular distance from `math.degrees(transform.rotation)` to the
  nearest `expected_rotations` entry ≤ `rotation_tolerance`. Message names the
  fitted rotation, the nearest expected angle, and the distance. Details dict
  includes `rotation_deg`, `expected_rotations`, `nearest_expected`,
  `deviation_deg`, `tolerance_deg`.
- `run_qc_checks`: add `check_rotation_expectation(...)` to `checks`; update the
  docstring's list of required `resolved_config` keys (remove `rotation_range`,
  add `expected_rotations`, `rotation_tolerance`).
- Circular-distance helper: private function in qc.py (pure, no mutation).
- OPEN POINT for implementation: for flipped fits the reported `rotation` depends
  on skimage's convention (x-flip alone reads ±180°, y-flip alone reads 0°).
  With the default expected set `[0, 180]` both readings land on an expected
  value, so the warning does not depend on that convention. Imagers with a
  non-default expected set and a flip need a documented note that the rotation
  is measured under skimage's convention. Decide during implementation whether
  to normalize rotation for flipped fits (e.g. against a fixed reflection axis)
  or just document it; do NOT guess — probe first, as done for shear.

### 3. Report / downstream consumers
- `scripts/run_preview_qc_batch.py` writes rotation/shear columns to CSV from the
  raw `TransformResult` — unaffected, but note in its docstring/README that
  flipped fits report shear near ±180°.
- `reporting.py` renders checks generically; verify the new check's row appears
  and the message renders (no schema change expected).
- `cli.py`: `run_preview_qc` builds a minimal `QCResult` from only
  `check_residuals` + `check_loo_cv` — confirm rotation is intentionally not
  added there (no change planned).

### 4. Tests (TDD — write each failing test first, confirm red, then implement)
`tests/test_qc.py`:
- flip expectation (REVISED): `test_check_flip_expectation_severity_is_always_warn_category`
  (currently asserts severity == "warn" for both outcomes) is REWRITTEN to assert
  severity == "fail" for both the passing and failing outcomes. The existing
  pass/fail-direction tests stay (flip matches → pass in both directions;
  flip disagrees → `passed is False`). Add an explicit test that a flip seen
  when `expected_flip=False` fails AND that no-flip seen when `expected_flip=True`
  fails.
- `run_qc_checks`: a failing flip check now sets `overall_passed=False` (add a
  test; previously a flip mismatch alone never blocked output).
- flip expected + flip seen + rotation ≈ 180° (the slidepos3 situation with
  `expected_flip=True`): flip check passes, shear check passes (flip-aware),
  rotation expectation passes (180° in default set) → `overall_passed=True`, no
  warnings about the rotation.
- shear check, unflipped: passes for small shear, fails for 60° (existing tests
  adapt: they currently also pass `rotation_range`).
- shear check, UNFLIPPED, exactly-180° rotation artifact: reported shear -360°
  (rotation +180°, `flip_detected=False`) → PASSES (normalized to 0°). This is
  the regression for the exact-180° bug.
- shear check, FLIPPED, small real shear: reported shear +179.99° → PASSES
  (this is the regression for the observed bug); reported -180.01° → passes.
- shear check, FLIPPED, large real shear: reported 170° (real 10° on a y-flip) →
  with a tight `shear_range` e.g. [-5, 5] → FAILS; confirms real shear on a
  mirrored imager is still caught.
- shear check severity is always "fail" (existing pattern).
- rotation expectation: 0.05° passes; 180° passes (default set); -179.95° passes
  (circular wrap); 45° fails with default set; 90° passes when
  `expected_rotations=[0, 90, 180, 270]`; just-inside / just-outside tolerance
  boundary; severity always "warn"; message contains fitted rotation and nearest
  expected angle; units are degrees vs radians (existing radians→degrees test
  pattern: `TransformResult.rotation` is radians).
- `run_qc_checks`: all-pass scenario includes the new check; a rotation warning
  alone does NOT set `overall_passed=False`; an unexpected-rotation warning is
  surfaced in `checks`.
- Update existing `_SANITY_CONFIG`/QC config dicts (lines ~431, ~494, ~841) to
  the new key set.
`tests/test_cli.py`: update the three inline YAML configs (lines ~131, ~537,
~655) to the new keys; the existing end-to-end tests must stay green.
`tests/test_config.py`: as in section 1.
Integration check (manual, not a unit test): re-run
`scripts/run_register_e2e.py` twice:
- With the shipped example config (`expected_flip: false`): slidepos3 runs are
  still BLOCKED, but now for the RIGHT reason — the flip check hard-fails with a
  clear message ("flip detected, none expected"), not a bogus "shear 180°"
  message. slidepos2 runs still complete.
- With a throwaway config whose `palmrobo` block sets `expected_flip: true`
  (slidepos3 only; slidepos2 would then fail the opposite way, which is also a
  useful confirmation of the both-directions rule): slidepos3 cross/circle 40X
  complete with no shear failure and no rotation warning; variants A/B still fail
  on the 1.0 µm RMS placeholder threshold (calibration is parked).
The e2e driver script currently copies the example config verbatim; extend it
with an optional per-run `expected_flip` override (writing it into the throwaway
copy only, never the shipped example).

### 5. Documentation
- Development plan (`plans/LMD_fiducial_matching_development_plan.md`): update
  Section 2.1's config schema (replace `rotation_range`), Section 3.3 (split
  into scale/shear fail check, flip check now severity FAIL, NEW
  rotation-expectation warn check; add the empirical skimage-reflection finding
  and the "rotation does not hurt the fit, unexpected rotation is a heads-up;
  an unexpected flip always fails" rationale), Section 1.2.1's "operational
  consequence" paragraph (currently describes the flip mismatch only as spurious
  QC *reporting*; it is now a hard gate), and Section 3.6's list of wired checks
  and severity notes.
- `PROGRESS.md`: dated entry covering the e2e finding, the empirical probe, the
  design discussion (including the correction of an earlier wrong mirror
  explanation), the config key change, and the placeholder-thresholds callout
  (`rotation_tolerance`, `expected_rotations` defaults are uncalibrated; remove
  the old `rotation_range` item).
- `test_input_files/generated/README.md` "Not yet done" section: record the e2e
  results and that slidepos3 is expected to hard-fail on the flip check under
  `expected_flip: false`, and to pass with `expected_flip: true`.
- `config/qc_thresholds.example.yaml`: comments as in section 1.

## Known limits / explicitly deferred
(The exact-180° shear wrap-around is NOT deferred any more: it is fixed by the
modulo-180° shear normalization in section 2, per the user's direction — a known
bug is not left in place just because real data is unlikely to hit it.)
- Which real imagers mount slides sideways (need 90°/270° in their
  `expected_rotations`) is unknown until lab tests; default `[0, 180]` applies
  everywhere for now.
- `rotation_tolerance` (2° placeholder, chosen by hand) and all other thresholds remain
  uncalibrated (item 1, parked until fiducial pattern/objectives are decided).
- The measured-vs-intended and bounds checks are the real protection against the
  failure modes an unexpected rotation can signal; not changed here.
- (RESOLVED, non-issue.) `save_transform`/`load_transform` are not called by
  either command, so no transform files are ever written, and nothing reads
  stored rotation/shear back to make a decision; the saved matrix is the full
  transform and the stored scale/rotation/shear are only a readable summary.
  The unused feature was kept deliberately (user decision).
- (RESOLVED.) The 14 older analysis scripts that `black --check .` flagged were
  reformatted in a separate formatting-only commit; the whole repo now passes.

## Sequence
1. Probe skimage for the remaining open point (rotation under flips — shear
   behavior for flips and for pure rotations incl. exactly 180° is already
   probed, see "Verified facts"), throwaway script in /tmp.  **DONE.**
2. Update this plan file with probe results.  **DONE (see below).**
3. TDD: shear-normalization tests → implement; rotation-expectation tests →
   implement; `run_qc_checks` wiring test → implement.  **DONE.**
4. Config example + existing-test config updates.  **DONE.**
5. Full `pytest` + `black --check .`.  **pytest DONE (261 passing); `black` run
   on every file touched this session. `black --check .` over the whole repo
   still reports 14 untouched analysis scripts under scripts/ as unformatted --
   that predates this work and was not changed.**
6. Re-run `scripts/run_register_e2e.py`, review reports with the user.  **DONE;
   results below, review with the user pending.**
7. Update development plan, PROGRESS.md, generated README.  **PENDING.**
8. Commit only with user approval.  **PENDING.**

## Implementation results (what was actually built and verified)

### Third probe: rotation under flips (`/tmp/skimage_flip_rotation_probe.py`)
Fed a plain left-right mirror (x-flip) and a plain up-down mirror (y-flip),
each combined with a physical rotation, through `AffineTransform.from_estimate`:
- **x-flip + rotation r** reports rotation ≈ 180° − r (e.g. r=+0.05° →
  +179.95°, r=+3° → +177°, r=+45° → +135°, r=+90° → +90°), shear ±180°.
- **y-flip + rotation r** reports rotation ≈ −r (e.g. r=+0.05° → −0.05°),
  shear ±180°.
- For BOTH conventions the circular distance to the nearest of {0°, 180°} equals
  |r| (0.05 → 0.05, 3 → 3, 45 → 45, 90 → 90, 180 → 0), so
  `check_rotation_expectation` with the default expected set gives the same
  verdict regardless of which way skimage splits a reflection between rotation
  and shear. This was the property the design relied on; it holds.
- Shear normalization `shear - 180*round(shear/180)` returned ~0 for every
  reflection-only case, left a genuine slant unchanged for unflipped fits
  (0.01°, 5°, 10°, 30°, 60°, negatives), and recovered ∓s (the slant, up to a
  sign that follows skimage's flip convention) for flipped fits with a real
  slant s of 0.01°–60°. The sign flip on mirrored fits is irrelevant to a
  symmetric range such as [-45, 45]; an ASYMMETRIC shear_range on a mirrored
  imager would see the sign inverted (noted, not acted on: none exists today).

### Tests
- Baseline 236 passing; now **261 passing** (25 new/changed behavior tests):
  flip severity (3 rewritten/added in test_qc.py + 2 `run_qc_checks` tests);
  shear normalization (7 new `check_transform_sanity` tests incl. the
  exact-180° artifact, both reflection conventions, genuine large and small
  slants on mirrored fits, raw-vs-normalized details); rotation expectation (12
  new tests incl. circular wrap, 90°/270° expected sets, tolerance boundary,
  radians→degrees conversion, details dict, slidepos3-style under both
  conventions); `run_qc_checks` wiring (3 new tests). The old
  `check_transform_sanity` radians-conversion test was replaced by
  `test_check_rotation_expectation_converts_radians_to_degrees`, since rotation
  moved to its own check. test_cli.py inline YAML configs (3) and test_config.py
  numeric-type regression test updated to the new keys.

### End-to-end re-run (`scripts/run_register_e2e.py`, 6 real files)
The driver gained `--expected-flip {true,false}` (edits ONLY the throwaway
config copy, in BOTH `defaults` and the `instruments: palmrobo:` block — the
instrument block overrides `defaults`, so editing only `defaults` silently does
nothing; found when a first attempt had no effect) and `--label` (output
sub-folder).
- **Shipped example config (`expected_flip: false`):** slidepos2 cross/circle
  40X COMPLETE. All four slidepos3 runs are blocked, now ONLY for real reasons:
  the flip check ("Flip detection (True) does NOT match ... expected_flip=False")
  for all four, plus the 1.0 µm RMS placeholder for variants A/B (3.431 and
  2.642 µm). No "shear 180°" message any more.
- **`expected_flip: true`:** slidepos3 cross 40X and circle 40X COMPLETE with
  every check passing (cross: RMS 0.377 µm, shear -0.0126°, rotation -0.064°
  within the tolerance of expected 0° (tolerance was 5° at the time of this run; now 2°), flip matches, no warnings). Slidepos2 cross/circle
  now FAIL on the flip check in the opposite direction ("Flip detection (False)
  does NOT match ... expected_flip=True") — confirming the both-directions
  rule. Variants A/B still fail only on the 1.0 µm RMS placeholder.
- Output/report/plots PDF are produced in every run; output file only for
  completed runs.

## Follow-up (2026-12-03, same session): `shear_range` replaced by `max_shear`
Prompted by discussion of the "asymmetric `shear_range` inverts on mirrored
imagers" limit. The user observed that the +/-45 degree shear range is
unrealistically large (real fitted shear was 0.005-0.012 degrees) and asked for
it to be handled like the expected rotation, with instrument-specific
expectations.
- `shear_range: [min, max]` is REPLACED by a single `max_shear` (degrees):
  the largest acceptable SIZE of the slant, direction ignored, applied to the
  shear after the modulo-180 wrap. Setting it per imager under `instruments:`
  works through the normal config merge (a block overrides `defaults`).
  Direction-independence removes the mirrored-imager sign problem entirely.
- Kept a hard "fail" (user choice), unlike rotation which only warns: shear
  that large also hints at wrong fiducial matching or a units problem.
- Placeholder `max_shear: 0.1` (user-chosen, NOT derived from any
  measurement). Real wrapped |shear| over the 9 calibration fits: 0.0053-0.0172
  degrees, except slidepos3 circle 63X variant A at 0.0942 (the suspect
  mislabeled-row file) -- so 0.1 passes all of them but with a thin margin on
  that one. Uncalibrated until the lab tests.
- Tests: 3 new `check_transform_sanity` tests (direction independence on both
  flip states, inclusive boundary, regression guard that the real slidepos
  shear values pass the 0.1 placeholder); the existing shear tests and the
  shared configs moved from `shear_range` to `max_shear`; test_config asserts
  `max_shear` is numeric and non-negative and that `shear_range` is gone.
  264 tests passing (261 before).
- Re-run of the 6 real files with the new limit: same outcomes as before
  (slidepos2 completes with `expected_flip: false`, slidepos3 40X completes
  with `expected_flip: true`, the opposite flip direction fails, variants A/B
  still fail only on the 1.0 um RMS placeholder) -- no shear failure anywhere.
