# Implementation Progress Tracker

This file tracks implementation progress against the plan at
[`plans/LMD_fiducial_matching_development_plan.md`](plans/LMD_fiducial_matching_development_plan.md:1).

**CRITICAL — HOW TO RESUME WORK (read this first):**
1. Read the plan document above in full — it is the authoritative spec for
   every function signature, design decision, and acceptance criterion.
   Every phase/item number below (e.g. "1.8", "2.3") refers to a specific
   subsection in that plan (Section 4 "Phased task list").
2. Find the first unchecked `[ ]` item below. Items above it marked `[x]`
   are implemented AND passing tests (verify with the pytest command below).
3. Read `src/lmd_fiducial_matching/core.py` (or whichever module the
   pending item targets) to see exactly what's already implemented.
4. Read `tests/test_core.py` (or the relevant test file) to see what's
   already tested, and continue the SAME TDD pattern: write a failing
   test first (red), then implement the minimal code to pass (green).
5. Run tests with:
   `conda run -n lmd-fiducial-matching pytest tests/ -v`
   (The conda env `lmd-fiducial-matching` already exists and is fully
   set up — python 3.14, scikit-image 0.26.0 confirmed to have
   `AffineTransform.from_estimate`, numpy, pyyaml, matplotlib, pytest,
   black all installed. Package is pip-installed editable.)
6. This repo IS a git repo (`git init` already run, first commits made).
   Commit after each logical TDD unit completes with passing tests.

**WORKING STYLE / CONVENTIONS ESTABLISHED SO FAR (do not deviate):**
- TDD strictly: write failing test(s) → confirm red (run pytest, see
  ImportError or AssertionError) → implement → confirm green → commit.
- Functional style, NOT OOP: all data containers are `typing.NamedTuple`
  subclasses with ZERO methods (e.g. `Point`, `TransformResult`,
  `LooCvResult`). ALL behavior lives in free (module-level) functions.
  No mutation of input arguments — functions return NEW objects/lists.
- Every function/class has a docstring explaining WHY (not just what),
  cross-referencing the plan section number when the rationale lives there.
- Error messages must be specific/descriptive (fail-loudly philosophy
  from the plan) — e.g. "LMD fiducial reference file has only 3
  fiducial(s); at least 4 are required..." not a generic ValueError.

**PHASE 1: COMPLETE.** (All items 1.1-1.11 done, verified green, 60/60
tests passing in `tests/test_core.py` as of 2026-10-20. See "Notes /
decisions" section below for the full history of design corrections made
along the way -- notably: 1.3's shape check was built then REMOVED as
redundant with 1.4; Section 3.5's bounds check was redesigned; a real bug
in `fit_affine_transform`'s error handling on degenerate input was found
and fixed; and an unfounded "real instrument noise" claim in the plan
document itself was found and corrected. Read these Notes before touching
`core.py` further -- they explain WHY several things look the way they do.)

**PHASE 2: IN PROGRESS.** Item 2.1 (YAML config module, config.py) is
DONE — 9/9 tests passing in tests/test_config.py, full suite 69/69 green.
**NEXT: item 2.2** (instrument registry, in parsers.py — still a trivial
stub, confirmed by direct inspection). Proceed in order through items
2.2-2.9, same TDD pattern (write failing test first, then implement).
Key things to remember from the plan for the rest of Phase 2:
- PALMRobo format is tab-delimited, TWO physical lines per element (main
  data row + `.`-prefixed coordinate row `.\t{x},{y}`), name comes from
  the `Comment` column (11th column, 0-indexed 10), NO footer section.
  Real sample file: `simplifed_PALM_import:export_format.txt` in repo
  root (note: there's also an OBSOLETE old sample
  `simplified_LMD_element_list_file.csv` — do NOT use that format, it's
  superseded, see plan Section "Source material").
  Encoding: try UTF-8 first, fall back to cp1252 on UnicodeDecodeError
  (real encoding not confirmed).
- `--lmd-fiducials` and `--intended-fiducials` are ALWAYS parsed with
  `parse_palmrobo` directly (never via instrument registry/--instrument-type,
  since both are always exported from the LMD itself).
  `--instrument-type` applies ONLY to `--instrument` (the non-LMD file).
- Instrument registry: `INSTRUMENT_REGISTRY: dict[str, InstrumentSpec]`
  (InstrumentSpec = NamedTuple with parser_fn, detect_fn). Unknown
  instrument_type must raise ValueError listing all valid registered
  options (not generic KeyError).
- `--target-radius`: optional CLI arg, default 15, must be a positive
  number (reject zero/negative immediately with clear error).
- Measured-vs-intended check (2.6) is a FULL hard-fail check with:
  correspondence search (reuse same machinery as 1.4/1.5)
  + unconstrained rotation+translation-ONLY fit (NO reflection allowed,
  unlike instrument-to-LMD fits) + fiducial-count-mismatch handling
  (if fewer measured than intended: try excluding each intended fiducial
  one at a time, find decisive best exclusion via same margin logic,
  prompt operator interactively if found; if MORE measured than
  intended: hard fail immediately, no rescue flow).
- `lmd-preview-qc` CLI entry point (2.9) is a SEPARATE command, runs
  while sample still on non-LMD instrument, uses intended-fiducials as
  stand-in reference, produces NO LMD output file, only a QC report.
  Runs residual-outlier check FIRST (name a specific bad fiducial if
  found), THEN LOO-CV-vs-target-radius check SECOND. If LOO-CV fails
  with no outlier found, report plainly WITHOUT claiming a diagnosis
  (could be unlucky noise OR genuine instrument nonlinear distortion —
  cannot tell from one run, explicitly deferred to future Phase 4 work,
  see plan Section 5 item 7).

**THEN Phase 3** (Section 4.4) — qc.py checks (3.1-3.6), plotting.py
(3.7), reporting.py (3.8), integration tests (3.9), final consolidation
(3.10 — full pytest + black pass).

**Repo layout reminder** (already created, Phase 0 done):
```
src/lmd_fiducial_matching/{__init__,core,parsers,writer,qc,plotting,reporting,config,cli}.py
tests/{__init__,test_core}.py   (more test_*.py files to be added per module)
config/qc_thresholds.example.yaml
environment.yml, pyproject.toml, README.md, .gitignore
plans/LMD_fiducial_matching_development_plan.md  <- THE SPEC, read this
```

Last updated: 2026-10-20 (PHASE 1 COMPLETE -- all items 1.1-1.11 done,
60/60 tests passing in tests/test_core.py. 1.3 check_constellation_shape()
was implemented then REMOVED after design review -- found redundant with
1.4's correspondence search; Section 3.5's bounds check redesigned to be
relative to fitted fiducials (convex hull + expansion factor) instead of
an absolute stage box (Phase 3, not yet implemented); fiducial-
constellation test fixtures use real m0-m4 geometry; fit_affine_transform
fixed to raise a clear RuntimeError on degenerate/collinear input instead
of leaking a confusing skimage-internal exception; an unfounded "real
instrument noise = tenths of µm" claim was found and corrected in the
plan document itself (Section 1.2.3) -- see Notes for full details on all
of the above. NEXT: Phase 2, starting with item 2.1 (YAML config module))

## Phase 0 — Scaffolding
- [x] 0.1 Project scaffolding (conda env `lmd-fiducial-matching` created
      and verified; package dirs with stub/implemented modules; tests/
      dir; editable install verified working)
- [x] 0.2 README stub

## Phase 1 — Core library (format-independent) — src/lmd_fiducial_matching/core.py
- [x] 1.1 Point, TransformResult(placeholder-no, see below) NamedTuples +
      make_point_set() — DONE, 7 tests passing
- [x] 1.2 determine_fiducial_count() + split_fiducials_and_targets() —
      DONE, tests passing
- [x] 1.3 (REMOVED, see Notes below) check_constellation_shape() was
      implemented, then REMOVED on 2026-10-20 after design review found it
      strictly redundant with 1.4's correspondence search. No replacement
      needed — 1.4 covers this role more rigorously.
- [x] 1.4 Correspondence search + compute_r_worst_case() + mirrored-view
      test — DONE, tests passing. find_best_correspondence(candidate,
      reference) -> CorrespondenceResult(best_assignment, best_residual,
      second_best_residual, margin), using itertools.permutations over all
      N!. best_assignment is a tuple of indices into candidate_points
      (candidate_points[best_assignment[i]] corresponds to reference[i]).
      compute_r_worst_case(reference_points) -> float is a PURE function
      of reference geometry alone (verified by test). Real m0-m4
      constellation used for correctness tests (noise-free scrambled case,
      and a mirrored+scrambled+realistic-noise case per Section 1.2.1 —
      margin stays ~840 units, decisive); a synthetic symmetric square
      used only for the "ambiguous design -> R_worst_case near zero" test.
- [x] 1.5 resolve_fiducial_correspondence() full enforcement flow — DONE,
      tests passing (all 43/43, first implementation attempt). Returns
      ResolvedCorrespondence(resolved_candidates, correspondence,
      warnings: list[str]). Flow: find_best_correspondence ->
      threshold = margin_fraction * compute_r_worst_case(reference) ->
      hard-fail (RuntimeError) if margin <= threshold -> if best_assignment
      != naive positional order: assume_yes=True appends a warning string
      and proceeds; else calls prompt_fn(message)->bool (raises ValueError
      immediately if prompt_fn is None and a prompt is actually needed --
      never silently guesses); prompt declined -> RuntimeError; prompt
      confirmed -> proceeds silently. No separate CorrespondenceWarning
      NamedTuple (simplified per user request -- severity is always "warn"
      here, so a severity field added no information); warnings are plain
      strings. Ambiguous-margin test uses an exact square reference (its
      own symmetries make margin=R_worst_case~0 exactly, deterministic).
- [x] 1.6 TransformResult NamedTuple + fit_affine_transform() +
      compute_residuals() — DONE, tests passing (uses
      skimage.transform.AffineTransform.from_estimate, scikit-image
      >=0.26 pinned)
- [x] 1.7 apply_transform() pure function — DONE, tests passing
- [x] 1.8 leave_one_out_cv() — DONE, tests passing (two-coordinate-frame
      signature: leave_one_out_cv(src_fiducials, dst_fiducials); see
      Notes section below for the test-design story).
- [x] 1.9 save_transform()/load_transform() YAML persistence — DONE,
      tests passing. Matrix serialized via .tolist() (numpy arrays aren't
      directly YAML-safe), scale as a list; round-tripped back to a
      numpy array / tuple on load. metadata dict stored as-is under its
      own top-level key, no imposed schema. Round-trip tests cover a
      normal transform and a flip_detected=True transform.
- [x] 1.10 Phase 1 synthetic test suite (N=4,5,6, noise, failure paths) —
      DONE, tests passing (60/60 full suite). Also fixed a real gap found
      along the way: fit_affine_transform now raises a clear RuntimeError
      on degenerate/collinear input (skimage's from_estimate returns a
      falsy FailedEstimation object on failure rather than raising;
      previously this leaked a confusing internal
      FailedEstimationAccessError when .params was accessed). See Notes
      below for the noise-tolerance design correction (an earlier attempt
      to cite "tenths of micrometers" as real instrument noise was wrong
      -- that figure was never a measured value; fixed in both the test
      suite and the plan document itself, Section 1.2.3).
- [x] 1.11 Phase 1 exit check: full core.py pytest suite green — PASSED,
      60/60. This gates Phase 2 per the plan.

## Phase 2 — Parsers, writer, orchestration
- [x] 2.1 YAML config module — DONE, tests passing (9/9 in
      tests/test_config.py). `load_config(path=None) -> dict`: with no
      path, returns a built-in default config (`_BUILTIN_DEFAULTS` /
      `_BUILTIN_INSTRUMENTS` module constants, kept in sync with
      `config/qc_thresholds.example.yaml` by convention, not by loading
      that file at runtime); with a path, loads+parses YAML, raises a
      clear ValueError if the required top-level `defaults:` key is
      missing (not a downstream KeyError), tolerates a missing
      `instruments:` key (defaults to `{}`), and lets FileNotFoundError
      propagate as-is for a nonexistent path (already a clear, specific
      built-in exception -- not wrapped). `resolve_instrument_config(config,
      instrument_type, cli_overrides=None) -> dict`: merges
      `defaults` -> `instruments[instrument_type]` (falls back to
      defaults-only if the instrument has no block, rather than raising --
      supports onboarding a new instrument before its config block
      exists) -> `cli_overrides`, in increasing precedence, per Section
      2.1. Pure function, does not mutate its inputs (verified by a
      dedicated test). Full suite re-verified green after this addition:
      69/69.
- [ ] 2.2 Instrument registry
- [ ] 2.3 PALMRobo parser (corrected format) + detect_palmrobo()
- [ ] 2.4 Generic CSV parser template + detect_generic_csv()
- [ ] 2.5 PALMRobo writer (corrected format)
- [ ] 2.6 Measured-vs-intended check (correspondence + rigid fit + count-mismatch rescue)
- [ ] 2.7 CLI entry point (lmd-register)
- [ ] 2.8 Phase 2 integration tests
- [ ] 2.9 Early preview QC entry point (lmd-preview-qc)

## Phase 3 — Automated quality control layer
- [ ] 3.1 Residual QC checks
- [ ] 3.1.1 Zero-target warning check
- [ ] 3.2 LOO-CV QC reporting
- [ ] 3.3 Transform-parameter sanity checks
- [ ] 3.4 Degeneracy/collinearity check
- [ ] 3.5 Output-domain bounds check
- [ ] 3.6 QC aggregation & enforcement
- [ ] 3.7 Matplotlib QC plot
- [ ] 3.8 Markdown QC report generator
- [ ] 3.9 Phase 3 integration tests
- [ ] 3.10 Final consolidation

## Notes / decisions made during implementation
- scikit-image pinned to >=0.26 in environment.yml because
  `AffineTransform.from_estimate()` (the new, non-deprecated classmethod
  API) was only introduced in 0.26.0 per Context7 lookup of scikit-image
  release notes; the OLD `.estimate()` instance-method API is deprecated
  starting in that same release, so we use `from_estimate` exclusively.
- Confirmed via live Python testing in the conda env: `tform.params` is
  the 3x3 homogeneous matrix, `tform.scale` is (sx,sy),
  `tform.rotation` in radians, `tform.shear` in radians,
  `np.linalg.det(tform.params[:2,:2]) < 0` correctly detects reflection.
- Fixed a real design bug in leave_one_out_cv: it needs TWO point lists
  (src/dst frames), not one — see the two-coordinate-frame signature
  `leave_one_out_cv(src_fiducials, dst_fiducials)` in core.py.
- **2026-10-20 — resolved a test-design flaw in
  `test_leave_one_out_cv_detects_nonlinear_deviation_at_held_out_point`**
  (found while verifying 1.8 was actually complete): after the
  two-coordinate-frame rewrite, this one test still failed. Root cause
  was NOT a bug in `leave_one_out_cv` — it was a false mathematical
  assumption in the test's own assertion. The test injects a deliberate
  perturbation into ONE fiducial's dst position (simulating a bad/
  distorted measurement) and checks LOO-CV detects it. It additionally
  asserted the OTHER 4 points' LOO errors stay small (<0.5), reasoning
  "the 4 corners remain mutually affine-consistent." That's false for
  N=5: each LOO fold only has 4 points to fit a 6-parameter affine
  transform (just 2 spare degrees of freedom from 8 equations). Every
  fold EXCEPT the perturbed point's own fold trains on data that
  INCLUDES the perturbed point, so with so little redundancy, that one
  bad point measurably contaminates every other fold's fit too (observed
  corner errors ~3.7-6.1 units, not small). Verified numerically by
  hand-computing all 5 LOO folds directly in the conda env, and again by
  checking all 5 choices of "which point is bad" exhaustively.
  **What IS always true**, verified exhaustively across all 5 positions:
  the perturbed point's OWN LOO error exactly equals the injected
  perturbation magnitude (sqrt(5^2+3^2) = sqrt(34) ~= 5.831), because its
  fold is the only one mathematically guaranteed to train on fully clean
  data. (The perturbed point's error is NOT always the *maximum* of all
  5 errors, though — contamination of other folds can occasionally
  exceed it, so that property was intentionally not asserted.)
  **Fix, per user's direction**: redesigned the single test into a
  `@pytest.mark.parametrize("bad_index", [0,1,2,3,4])` test that
  perturbs each of the 5 fiducial positions in turn and asserts only the
  one property that holds unconditionally: `per_point_errors[bad_name]
  == pytest.approx(sqrt(34), abs=1e-6)`. All 5 parametrized cases pass.
  Full suite: 32/32 tests passing.
- **2026-10-20 — switched fiducial-constellation test fixtures to the REAL
  m0-m4 geometry.** Per user direction, `_CONSTELLATION_5PT` in
  `tests/test_core.py` (used by the 1.8 LOO-CV tests, and now also by 1.3's
  shape-check tests) now uses the ACTUAL 5 fiducial coordinates from
  `simplifed_PALM_import:export_format.txt` (`m0_40X_cross_center` through
  `m4_40X_cross_center`; the `ROI_*` rows in that file are targets, not
  fiducials) instead of a synthetic placeholder layout. Units are copied
  verbatim (µm in the real file) -- no units tracking happens anywhere in
  this codebase, only relative geometry matters, and using the real
  coordinates unmodified exactly preserves that real relative geometry.
  By centroid distance, **m0 (index 0)** is the point closest to the
  constellation centroid in this real geometry (not index 4, as the old
  synthetic layout had it) -- so LOO-CV's center-point-identification
  tests now expect `"FID0"`, not `"FID4"`. Per explicit user scope
  decision: ONLY fiducial-constellation-representing fixtures were
  switched (1.8 LOO-CV, 1.3 shape-check, and going forward 1.4
  correspondence-search). The unrelated generic-math fixtures in 1.6/1.7
  (e.g. unit-square `[[0,0],[1,0],[0,1],[1,1]]` used to test generic
  affine-fit/apply-transform arithmetic) were deliberately LEFT AS-IS,
  since they test generic math unrelated to the physical fiducial design
  and are easier to hand-verify with round numbers. **Going forward**:
  any new Phase 1 test needing a "the fiducial constellation" fixture
  should reuse `_CONSTELLATION_5PT` (real m0-m4 geometry) for consistency,
  not invent another synthetic layout.
- **2026-10-20 — REMOVED `check_constellation_shape()` (1.3) after design
  review with the user.** While starting 1.5 (resolve_fiducial_correspondence),
  walked through WHY the shape check exists given that 1.4's correspondence
  search already exists. Conclusion: 1.3 was found to be strictly redundant
  safety-wise. find_best_correspondence (1.4) already evaluates the naive
  positional assignment as one of its N! candidates via a FULL affine fit,
  and makes a rigorous, geometry-grounded decisiveness judgment (margin vs.
  R_worst_case) -- strictly more powerful than 1.3's crude pairwise-distance-
  ratio comparison on positional order alone. Concretely demonstrated via a
  synthetic anisotropic-scale scenario (candidate = real m0-m4 constellation
  scaled 3x in X and 0.3x in Y, same positional order, no scrambling): 1.3
  incorrectly flagged this as an 88% shape mismatch (FALSE ALARM -- pairwise-
  distance RATIOS are not invariant under anisotropic/non-uniform scaling,
  unlike uniform similarity transforms), while 1.4 correctly found the exact
  correct (positional) assignment with a large, decisive margin (860 vs.
  threshold 420), since a full affine fit DOES model anisotropic scale
  correctly. This exposed a deeper problem: 1.3's tolerance was a hardcoded
  flat 10% in the function signature (`tolerance: float = 0.1`), identical
  for every instrument regardless of that instrument's own normal/expected
  behavior -- directly analogous to the `expected_flip` problem Section
  1.2.1 already solves for mirrored instruments, but with no equivalent
  config mechanism ever built for shape deviation. User's verdict: since 1.4
  already provides strictly better protection with no such blind spot,
  remove 1.3 entirely rather than invest in fixing/calibrating a redundant
  check. **Action taken**: removed `ShapeCheckResult`, `check_constellation_shape()`,
  and the internal `_pairwise_distances()` helper from `core.py`; removed
  its 3 tests from `test_core.py`; updated plan Section 1.2 (removed step 1
  of the verification flow, renumbered remaining steps), Section 4.2 item
  1.3 (marked REMOVED/superseded), and item 1.5's wiring description
  (dropped the shape-check-warning sub-step and its acceptance-criteria
  branch). Full suite re-verified green (37/37) after removal.
- **2026-10-20 — REDESIGNED the Section 3.5 output-domain bounds check**
  (also found during the same design-review conversation, user-initiated).
  Original design: flag transformed targets outside a fixed, absolute
  `lmd_working_area_bounds` config box (min/max x,y covering the whole LMD
  stage). User's critique: an absolute whole-stage box is too permissive/
  imprecise -- a target could be nonsensically far from the actual fitted
  fiducial constellation yet still technically "in bounds" for the entire
  stage, silently masking a bad fit. **New design**: flag targets outside
  the convex hull of the FITTED LMD fiducial positions (not assumed to be a
  rectangle -- the 5 fiducials don't form a perfect box), expanded by a new
  dimensionless `bounds_expansion_factor` config placeholder (default 1.25
  = 25% beyond the fiducials' own footprint) around its centroid. This
  self-calibrates per run/per slide automatically (scales with whatever
  constellation size is actually in use) instead of relying on a separately
  maintained absolute coordinate box. Config schema updated: replaced
  `lmd_working_area_bounds: {x_min,x_max,y_min,y_max}` with
  `bounds_expansion_factor: 1.25` in both the plan document (Section 2.1)
  and `config/qc_thresholds.example.yaml`; verified the updated YAML still
  parses correctly. Plan Section 4.2 item 3.5 rewritten with the new
  design and updated acceptance criteria (including a test confirming the
  check uses the ACTUAL per-run fitted fiducial positions, not a fixed
  box, by swapping in two different synthetic constellations). **This is
  a Phase 3 item, not yet implemented in code** -- this entry documents
  the design decision for whoever implements 3.5 later; no qc.py code
  exists yet.
- **2026-10-20 — Phase 1.10 complete; fixed a real gap in
  fit_affine_transform; corrected an unfounded "real instrument noise"
  claim in the plan document.** While building 1.10's degenerate-input
  test, discovered fit_affine_transform (already committed, Phase 1.6)
  let a confusing low-level skimage-internal exception
  (`FailedEstimationAccessError: FailedEstimation has no attribute
  'params'`) leak through on perfectly collinear/degenerate input,
  instead of a clear fail-loudly error. Root cause: skimage's
  `AffineTransform.from_estimate` signals failure by returning a FALSY
  `FailedEstimation` object (not raising), so accessing `.params` on it
  raised that confusing AttributeError subclass. **Fix**: explicitly
  check `if not tform:` right after calling `from_estimate` and raise a
  clear `RuntimeError` describing the likely cause (degenerate/collinear
  input). Covered by a new test
  (`test_fit_affine_transform_raises_clear_error_on_degenerate_collinear_input`).
  While designing the N=4,5,6 noise-recovery test, initially (WRONGLY)
  tried to justify a specific Gaussian noise magnitude by citing plan
  Section 1.2.3's phrase "the instrument's measurement jitter (tenths of
  µm, at most)" as if it were a real, measured instrument noise value.
  User caught this: that figure was NEVER a measured real-world number --
  it was only ever an illustrative assumption inside Section 1.2.3's own
  argument for why the correspondence-margin check doesn't need real
  noise data, and the plan's own Section 5 item 1 already explicitly
  lists real instrument noise/repeatability as NOT YET KNOWN. **Fix,
  two-part**: (1) corrected plan Section 1.2.3 itself to no longer state
  "tenths of µm" as if established fact -- now explicitly flagged as an
  unmeasured illustrative assumption, with a pointer to Section 5 item 1;
  (2) redesigned the 1.10 noise test to use an EXPLICITLY-LABELED
  arbitrary/synthetic noise magnitude (not claimed to represent real
  instrument behavior) and assert a basic, defensible least-squares
  correctness property instead -- recovered-parameter error shrinks
  monotonically as injected synthetic noise shrinks (1.0 -> 0.1 -> 0.01),
  averaged over repeated trials per noise level to avoid single-draw
  flakiness. This is a sanity check on the MATH being correct, not a
  real-world accuracy claim. **General lesson reinforced for future
  sessions**: never cite a plan-document phrase as empirical justification
  for a test threshold without checking whether that phrase was itself
  ever claimed to be a measured value -- the plan's own Section 5 is the
  authoritative list of what is/isn't actually known yet.
  Full suite: 60/60 passing. This completes Phase 1 (items 1.1-1.10); item
  1.11 (full-suite exit check) is satisfied by this same green run, per
  the plan -- Phase 2 can now begin.
