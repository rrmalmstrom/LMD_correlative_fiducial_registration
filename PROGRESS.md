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

**PLACEHOLDER / NOT-YET-CALIBRATED THRESHOLDS -- READ THIS BEFORE REAL USE:**
This tool is NOT yet safe to use on real slides/instruments until every
value below is replaced with a real, data-derived number. Every one of
these is currently an arbitrary placeholder chosen only to make a
specific test pass/fail deterministically -- NONE of them represent a
real measured instrument capability, real LMD repeatability, or any
other empirical quantity. See plan Section 5 ("Open questions / items
still needing real-world data") for the authoritative list and the
reasoning behind each. Summary, so this is impossible to miss during a
future resumption of work:
- `residual_rms_threshold` (config, used by Phase 3's not-yet-built
  `check_residuals`, 3.1) -- needs real instrument noise/repeatability
  data. NOT YET SET to any real value anywhere.
- `tolerance_fraction` (config, Phase 3's `check_loo_cv`, 3.2) -- default
  placeholder 1.0; needs real-world validation against actual target
  sizes/LMD cutting precision.
- `scale_range` (config, Phase 3's `check_transform_sanity`, 3.3) --
  placeholder sanity bound; not yet tied to any real instrument's expected
  behavior.
- `max_shear` (placeholder 0.1 degrees, chosen by hand, NOT derived from any
  measurement) (config, `check_transform_sanity`, 3.3, a hard FAIL) -- ONE
  per-imager limit on the size of the slant, direction ignored. The idealized
  calibration data showed 0.005-0.012 degrees, with one outlier at 0.094
  (slidepos3 circle 63X variant A), so 0.1 leaves only a thin margin there.
  (The old `rotation_range` and signed `shear_range` pair were REMOVED on
  2026-12-03: see the dated entry at the end of this file.)
- `expected_rotations` (default `[0.0, 180.0]`) / `rotation_tolerance`
  (placeholder 2.0 degrees, chosen by hand, not derived from any measurement)
  (config, `check_rotation_expectation`, 3.3,
  severity "warn" only) -- uncalibrated. The default expected set is a
  guess; which real imagers mount slides sideways (and so need 90/270) is
  unknown until lab tests. The idealized same-LMD calibration data only
  showed rotations 0.02-0.07 degrees from expected.
- `margin_fraction` (config; used by BOTH `resolve_fiducial_correspondence`
  (1.5) AND `compare_measured_vs_intended` (2.6), via `compute_r_worst_case`
  and the pairwise-leave-one-out analogue in `identify_missing_fiducial`)
  -- this is the ONE threshold in the whole plan argued (Section 1.2.3) to
  NOT need real instrument noise data, since it's a pure fraction of a
  geometry-only quantity (`R_worst_case`). Still, the fraction itself
  (e.g. 0.5, or 1.0 used in one stricter test this session) is an
  arbitrary placeholder -- it has never been validated against a real
  constellation's actual achieved margins in practice.
- `bounds_expansion_factor` (config placeholder 1.25, Phase 3's not-yet-
  built `check_bounds`, 3.5) -- arbitrary 25%-beyond-fiducials margin, not
  yet validated.
- `rigid_residual_threshold` (config; used by `compare_measured_vs_intended`,
  2.6) -- **used throughout this session's new tests as the arbitrary
  value `1.0`**, chosen only to make specific pass/fail test scenarios
  deterministic (e.g. a deliberately-injected 20-25 unit perturbation
  needed to clearly exceed it, while a clean noise-free rigid-shift case
  needed to clearly stay under it). This is NOT a real session-to-session
  LMD repeatability number -- per plan Section 5 item 6, that requires
  real data on how much residual remains after optimal rotation+
  translation alignment across repeated normal remounts (possibly across
  different mount slots), which does not exist yet.
- `max_condition_number` (config, Phase 3's not-yet-built
  `check_geometry_degeneracy`, 3.4) -- placeholder `1.0e+6`; not yet
  validated against the real constellation's actual condition numbers at
  realistic noise levels.
- `find_residual_outlier`'s `decisive_ratio` (qc.py, default `3.0`,
  item 2.9/3.1) -- the ratio the best exclusion's remaining RMS must beat
  the second-best exclusion's remaining RMS by, to be reported as a
  decisive single-fiducial outlier. Verified numerically to cleanly
  separate positive cases (one bad fiducial, down to 10 micrometers) from
  negative cases (clean fit; generally-noisy-fit-with-no-culprit) for the
  REAL m0-m4 constellation -- but this specific 3.0x value has not been
  validated against real instrument noise statistics or a different
  constellation design, and should be revisited once real data exists
  (same category as `margin_fraction` -- a pure-geometry/ratio heuristic,
  not yet a calibrated-against-real-noise value).
- `--target-radius` (CLI arg default 15, used by Phase 3's `check_loo_cv`)
  -- a plan-documented default, but still just a placeholder "typical"
  dissection target size; real operators will need to supply their own
  real value per-run, and the default itself has not been validated
  against any real target.
- **Real fiducial constellation geometry**: all tests (including every
  test added this session) use the REAL m0-m4 pixel coordinates from
  `simplified_PALM_import_export_format.txt`, but this is still only a
  SAMPLE etched layout, not necessarily the final production constellation
  design -- confirm the final physical design before relying on any
  margin/threshold numbers computed from it (e.g. the specific
  `R_worst_case ~= 840.85` or the `~1090.8` missing-fiducial margin cited
  in the 2026-10-26 Notes entries below are properties of THIS SPECIFIC
  sample layout, not a guarantee about the real production slide design).
- **PALMRobo file encoding** (Section 2.5/5 item 4) -- the LMD's import
  encoding is still unconfirmed (ask in the lab); parser guesses
  UTF-8-first/cp1252-fallback. Every real file in the repo was checked on
  2026-12-03 and is plain ASCII, so it has no effect on them, and
  `write_palmrobo` now refuses non-string, tab/newline/carriage-return, or
  non-ASCII text (see the 2026-12-03 item-6a entry at the end of this file).
Bottom line: every test in this suite proves the CODE'S LOGIC/BRANCHING is
correct, NOT that any specific numeric threshold is correct for real use.
Before running this tool on an actual slide, revisit every item above
against real measured data.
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

**PHASE 2: COMPLETE.** All items 2.1-2.9 are DONE (2026-10-30 -- config.py,
parsers.py, writer.py, the measured-vs-intended check, the lmd-register
CLI entry point, Phase 2 integration tests, and the lmd-preview-qc entry
point). Full suite 153/153 green at last check -- see the dedicated
2026-10-30 Notes entries below, and the "PLACEHOLDER /
NOT-YET-CALIBRATED THRESHOLDS" callout further down, for full detail.
**NEXT: PHASE 3** (Section 4.4) -- qc.py's remaining checks (NOTE:
`find_residual_outlier`, the outlier-identification piece item 3.1
needs, was already built during 2.9 -- don't re-implement it), 3.1.1,
3.2-3.6, plotting.py (3.7), reporting.py (3.8), integration tests (3.9),
final consolidation (3.10). NOTE on sequencing (historical, Phase 2): 2.3
(PALMRobo parser) and
2.4 (generic CSV parser) were deliberately built BEFORE 2.2 (instrument
registry), per explicit user direction, even though the plan lists 2.2
first -- registry dispatch isn't meaningfully testable without real
parser/detector functions to dispatch to.
**IMPORTANT -- read the 2026-10-23 Notes entry below before touching
config.py or any CLI work that uses it**: `load_config`/
`resolve_instrument_config` were REVISED post-implementation to remove
all built-in defaults and silent fallbacks -- `--config` is now a
REQUIRED CLI arg (no "omit it to get defaults" path), and every
`instrument_type` used MUST have its own explicit block (even an empty
`{}`) under the config file's `instruments:` section, or
`resolve_instrument_config` raises. Keep this same "no silent fallback,
fail loudly on anything unconfigured" philosophy in mind when building
the CLI (2.7/2.9) -- `--config` must be parsed as required, not optional.
**IMPORTANT -- read the 2026-10-26 Notes entry below in full before
continuing 2.6**: `--intended-fiducials` is now a REQUIRED CLI arg
everywhere (plan Sections 1.1/2.6/2.7/3.6/3.10 all updated) -- NOT
optional as originally planned. `identify_missing_fiducial` uses
`fit_rigid_transform`-based correspondence search (NOT the affine
`find_best_correspondence`), since both measured/intended are always
same-instrument LMD-frame coordinates. A NEW open limitation was added to
plan Section 5 (item 8): the tool cannot currently detect a "phantom
extra fiducial" in the non-LMD instrument file when fewer fiducials were
measured at the LMD session than were imaged on that instrument -- this
is explicitly acknowledged and deferred, not solved.
**IMPORTANT -- also read the 2026-10-26 (continued) Notes entry below**:
`find_best_rigid_correspondence` + `RigidCorrespondenceResult` are ALSO
now done (core.py) -- the LMD-measured-vs-LMD-intended correspondence
step uses THIS (rigid-fit), NOT the affine `find_best_correspondence`
(1.4), for the same reason as `identify_missing_fiducial` above. Plan
Section 2.6's "Correspondence is not assumed either" paragraph was
rewritten accordingly.
**ITEM 2.6 IS NOW COMPLETE** (as of 2026-10-30 -- see the dedicated
2026-10-30 Notes entry below for the full implementation story).
`compare_measured_vs_intended` + `ComparisonResult` were added to
core.py, implemented as a THIN ORCHESTRATOR ONLY -- it introduces NO new
matching/fitting math, it just calls (in order) `identify_missing_fiducial`
(count-mismatch rescue), `find_best_rigid_correspondence` (correspondence
resolution), `compute_r_worst_case` (decisiveness threshold, reused
verbatim from 1.2.3), `fit_rigid_transform`, and `compute_residuals` --
all already-built, already-tested functions. Following the SAME pattern
already established by `resolve_fiducial_correspondence` (Section 1.5):
it returns a `ComparisonResult` NamedTuple ONLY on success, and `raise`s
(never returns a `passed=False` sentinel) on every failure path --
count-mismatch that isn't a clean rescuable "exactly one missing,
decisively identified" case, ambiguous correspondence, decline at the
interactive confirmation prompt, and residual-over-threshold all raise
`RuntimeError` (or `ValueError` for pure input-shape problems, consistent
with existing functions in core.py). `ComparisonResult` fields (as
actually shipped): `resolved_correspondence` (the
`RigidCorrespondenceResult` used), `transform` (the fitted
`TransformResult`), `residual: float`, and `missing_fiducial_excluded:
int | None` (set only when the rescue flow fired). 6 new TDD-lite tests
(one per decision branch, not an exhaustive combinatorial sweep -- see
the 2026-10-30 Notes entry for the explicit discussion of why this is
intentional, not a shortcut). Full suite: 136/136 green.
**NEXT: item 2.7** (CLI entry point, `lmd-register`). Key things to
remember from the plan for the rest of Phase 2:
- PALMRobo format is tab-delimited, TWO physical lines per element (main
  data row + `.`-prefixed coordinate row `.\t{x},{y}`), name comes from
  the `Comment` column (11th column, 0-indexed 10), NO footer section.
  Real sample file: `simplified_PALM_import_export_format.txt` in repo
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
- [x] 2.1 YAML config module — DONE, tests passing (12/12 in
      tests/test_config.py). **REVISED post-implementation** to remove
      built-in defaults and silent fallbacks -- see the dedicated Notes
      entry below ("2026-10-23 -- removed built-in config defaults...")
      for the full story; this checklist entry describes the FINAL,
      corrected design actually shipped. `load_config(path) -> dict`:
      `path` is a REQUIRED argument (no `None` case, no built-in default
      config baked into the code) -- every run must point at an explicit,
      operator-reviewed YAML file. Loads+parses YAML, raises a clear
      ValueError if the required top-level `defaults:` key is missing
      (not a downstream KeyError), tolerates a missing `instruments:` key
      (defaults to `{}`, though that then makes EVERY instrument_type
      unconfigured -- see below), and lets FileNotFoundError propagate
      as-is for a nonexistent path (already a clear, specific built-in
      exception -- not wrapped). `resolve_instrument_config(config,
      instrument_type, cli_overrides=None) -> dict`: merges
      `defaults` -> `instruments[instrument_type]` -> `cli_overrides`, in
      increasing precedence, per Section 2.1. **`instrument_type` MUST
      have its own explicit block under `instruments:`** (even an empty
      `{}` block counts as a valid, deliberate opt-in) -- raises
      `ValueError` naming the missing instrument_type and listing which
      instruments ARE configured if it does not; NO silent fallback to
      defaults-only for an unconfigured instrument. Pure function, does
      not mutate its inputs (verified by a dedicated test).
      `config/qc_thresholds.example.yaml` is now explicitly documented
      (in its own header comment) as a copy-and-edit STARTING TEMPLATE,
      never read automatically by any code path. Also fixed a real latent
      bug found while manually verifying the example file still loads
      correctly: `max_condition_number: 1.0e6` (no explicit exponent
      sign) silently parses as the STRING `'1.0e6'` under PyYAML's
      `safe_load`, not the float 1000000.0 -- YAML's float grammar
      requires a signed exponent (`1.0e+6`) to be recognized as numeric.
      Fixed the example file to `1.0e+6` and added a regression test
      (`test_example_config_file_loads_with_correct_numeric_types`)
      loading the REAL shipped example file and asserting every
      numeric-looking default key has a numeric Python type, specifically
      to prevent this exact silent-stringification bug from reappearing
      unnoticed if the example file is edited later. Full suite
      re-verified green after all of the above: 91/91; `black --check`
      clean.
- [x] 2.3 PALMRobo parser (corrected format) + detect_palmrobo() — DONE,
      tests passing (12/12 of the parser-only subset in
      tests/test_parsers.py). Built BEFORE 2.2 per explicit user direction
      (plan lists 2.2 first, but registry dispatch is only meaningfully
      testable once real parser/detector functions exist -- see the note
      at the top of tests/test_parsers.py). `parse_palmrobo(path) ->
      list[Point]`: reads text via UTF-8-first/cp1252-fallback
      (`_read_text_with_encoding_fallback`, Section 2.5), locates the
      column-header row by scanning for a line starting with "Type\t"
      (robust to exact header-block line-count assumptions), then walks
      body lines as repeating (main-data-line, coordinate-line,
      blank-line) element triples. Name = field at
      `_COMMENT_COLUMN_INDEX = 10` (0-indexed) of the main-data line.
      Coordinate line must start with ".\t"; raises a clear ValueError
      (matching "coordinate|truncat|incomplete") if a main-data line has
      no following coordinate line (file ends mid-element) or the
      coordinate line is malformed/non-numeric. `is_fiducial` is always
      set True by this parser (see its docstring: the fiducial/target
      split is a positional decision made later by
      core.split_fiducials_and_targets, not something any parser
      determines -- this also covers this same parser's dual direct use
      for the LMD reference file and optional intended/etched file, where
      every row genuinely is a fiducial). `detect_palmrobo(path) -> bool`:
      sniffs the literal first line "PALMRobo Elements"; never raises,
      returns False on any read/decode error. New fixtures added under
      tests/fixtures/: `palmrobo_fiducials_only.txt` (5 elements, mirrors
      the real m0-m4 sample exactly), `palmrobo_fiducials_and_targets.txt`
      (the full 9-element real-sample-like file, fiducials + 4 ROI
      targets), `palmrobo_truncated.txt` (deliberately cut off mid-element
      for the truncation-error test). Encoding fallback verified with a
      real cp1252-only byte (degree sign U+00B0) injected into a
      comment-free area of the file, confirming the fallback path
      actually engages (not just silently succeeding because content
      happened to be plain ASCII either way).
- [x] 2.4 Generic CSV parser template + detect_generic_csv() — DONE, tests
      passing (4/4 of the parser-only subset). `parse_generic_csv(path) ->
      list[Point]`: trivial `csv.DictReader` over a `name,x,y` header CSV;
      `is_fiducial` always True (same rationale as parse_palmrobo above).
      `detect_generic_csv(path) -> bool`: sniffs the first line, comma-
      split + lowercased + whitespace-trimmed, for an exact
      `["name","x","y"]` match; never raises. New fixtures:
      `generic_instrument.csv` (7 rows: 5 "fiducial-like" + 2 ROI-like,
      name/x/y), `generic_instrument_with_extra_column.csv` (4 rows with a
      4th "notes" column -- used later by 2.2's no-detector-match test,
      since DictReader tolerates the extra column but detect_generic_csv's
      exact-header check correctly rejects it).
- [x] 2.2 Instrument registry — DONE, tests passing (7/7 of the registry-
      specific subset; 19/19 total in tests/test_parsers.py). Built AFTER
      2.3/2.4 (see note above). `InstrumentSpec` = NamedTuple(parser_fn,
      detect_fn). `INSTRUMENT_REGISTRY: dict[str, InstrumentSpec]` with
      "palmrobo" and "generic_csv" entries wired to the real functions
      from 2.3/2.4. `select_parser(instrument_type, path, registry=None)
      -> list[Point]`: `registry` defaults to the module-level
      INSTRUMENT_REGISTRY but is INJECTABLE -- added specifically so the
      dispatch/warning LOGIC could be tested in isolation from any real
      parser's ability to handle mismatched file content (e.g.
      parse_palmrobo raises outright on a non-PALMRobo file, which would
      make some mismatch scenarios untestable against the real registry
      alone). Unknown `instrument_type` raises ValueError immediately
      listing the bad value and all valid registered options (sorted,
      comma-joined) -- never a bare KeyError. After successful parsing,
      runs EVERY registered detector (including instrument_type's own)
      against `path` for the auto-detect verification safety net (plan
      Section 1.2.2): own-matches -> silent; own-doesn't-match but exactly
      one OTHER detector matches -> `logger.warning` naming both types;
      own-doesn't-match and NO detector matches at all -> a softer
      `logger.warning`; own-doesn't-match and MULTIPLE others match ->
      treated as an inherently ambiguous sniff result, silent (not
      explicitly required by the plan's acceptance criteria, a reasonable
      judgment call to avoid a confusing "matches 3 other things" message).
      Tests use Python's `caplog` fixture (pytest's built-in log-capture)
      to assert on `logger.warning` calls -- NOT the `warnings` module
      (consistent with core.py's existing choice of plain strings /
      logging over `warnings.warn`, plan Section 2.4). Most mismatch/
      no-match tests inject a tiny FAKE registry (two trivial
      always-True/always-False lambda-based InstrumentSpecs) specifically
      to isolate select_parser's branching logic from real-parser
      compatibility; one additional end-to-end test exercises the REAL
      registry's no-match branch using `generic_instrument_with_extra_column.csv`
      (fails both real detectors' exact-match checks, but
      parse_generic_csv's actual DictReader-based parser still succeeds
      on it since extra CSV columns are harmlessly ignored).
      Full suite re-verified green after 2.2+2.3+2.4 together: 88/88.
      `black .` reformatted tests/test_parsers.py (no logic changes);
      re-verified green again after formatting.
- [x] 2.5 PALMRobo writer (corrected format) — DONE, tests passing
      (11/11 in tests/test_writer.py). `write_palmrobo(points, path,
      encoding="utf-8")` in `writer.py`: reproduces the exact structure of
      the real, authoritative sample file
      `simplified_PALM_import_export_format.txt` -- same header block
      (`PALMRobo Elements`, `Version:`, `Date, Time :` with a dummy
      timestamp, blank line, `MICROMETER`, `Elements :`, blank line), same
      literal tab-separated column header row, then for each point: a
      blank separator line, a main-data row (dummy/placeholder values in
      every column except `No` -- a simple running index -- and `Comment`,
      set to the point's real `name`, with a TRAILING EMPTY `Coordinates`
      column per Section 1.5), followed by a `.\t{x},{y}` coordinate line
      using the point's real `x, y`. No footer section (confirmed absent
      via an explicit test). Handles 0, 1, and many points correctly;
      names containing spaces (e.g. the real `ROI_0_center circle_40x`)
      round-trip exactly, since the Comment field is just one more
      tab-separated value with no extra internal delimiting. `encoding`
      param defaults to "utf-8" but is fully respected if overridden
      (e.g. "cp1252") -- per Section 2.5's still-unconfirmed real-encoding
      open question, this writer doesn't hardcode an assumption either
      way. **Per explicit user direction**, added a dedicated test
      (`test_write_palmrobo_matches_real_sample_file_structure_exactly`)
      that round-trips the REAL sample file's own 9 points (parsed
      directly from `simplified_PALM_import_export_format.txt` via the
      already-verified `parse_palmrobo`, not a second hand-copied fixture)
      through `write_palmrobo` and verifies: the literal first line, the
      exact column header row, matching per-element Comment/coordinate
      values, the same two-line-element-plus-blank-line body pattern
      (verified independently on both the real file and the written
      file), and no footer in either -- a direct structural comparison
      against the real sample file itself, not just the plan's prose
      description of the format. Full suite re-verified green after this
      addition: 102/102; `black .` reformatted tests/test_writer.py only
      (no logic changes), re-verified green again after formatting.
- [x] 2.5 REVISION (2026-10-23) — real Z-column support + numeric
      formatting fixes, per explicit user direction after reviewing a
      generated example output file. **Design clarified by user**: the
      LMD fiducial reference file's own Z values are REAL measured data;
      the non-LMD instrument file is NEVER a source of usable Z data for
      this pipeline (ignored even if present). Output file semantics:
      fiducial rows carry their OWN real per-fiducial Z value (matched by
      identity, NOT averaged/transformed) AND their X,Y must be the
      TRANSFORMED coordinates (not a raw pass-through of the LMD file's
      own fiducial X,Y) -- this is deliberate, so the operator can
      physically drive the LMD stage to each of the 5 output fiducial
      positions and visually confirm the transform actually landed on the
      real fiducial marks (a pass-through would make this check
      meaningless, since it wouldn't depend on the transform at all).
      Target/ROI rows carry the AVERAGE of the LMD fiducial file's real Z
      values (no non-LMD instrument provides real per-target Z) and their
      transformed X,Y. **New functions in parsers.py**: `extract_z_values(path)
      -> list[float]` (reads the Z column, 8th column/0-indexed 7, from
      every main-data row of a PALMRobo file, in row order; shares the
      same body-walking/error-handling structure as parse_palmrobo) and
      `average_z_values(z_values) -> float` (simple arithmetic mean,
      raises ValueError on an empty list). Both are SEPARATE from Point
      (which stays 2D-only, no `z` field -- Z is purely a writer/output-
      format concern, confined to parsers.py/writer.py, not something the
      core 2D affine-fitting math needs). New fixture
      `tests/fixtures/palmrobo_bad_z.txt` (non-numeric Z) for the
      error-path test. **`write_palmrobo`'s signature CHANGED** (breaking
      change from the original 2.5 entry above) to
      `write_palmrobo(points, z_values, path, encoding="utf-8")` --
      `z_values` is a REQUIRED, parallel-to-`points` argument (same
      length, same order, no default), raising ValueError immediately on
      a length mismatch -- consistent with this session's broader
      "no silent defaults, fail loudly" correction (see the 2026-10-23
      config.py entry above). The function itself is agnostic to HOW
      z_values was built; that's the caller's (eventually the CLI
      orchestration's, item 2.7) responsibility. **Numeric formatting bug
      also found and fixed during the SAME review** (a second, independent
      correction from the user after inspecting the example file): the Z
      column must be a PLAIN INTEGER string (e.g. '6612', matching the
      real sample exactly) -- `_format_z()` now does `str(round(z))`,
      so an averaged non-integer Z (e.g. 6611.8) is rounded, not
      truncated or left as a decimal. X,Y coordinates must have EXACTLY
      ONE decimal place (e.g. '132289.3', matching the real sample
      exactly, even though raw transform math can produce long floating-
      point tails) -- `_format_coordinate()` now does `f"{value:.1f}"`.
      Updated `tests/test_writer.py` throughout: `_sample_z_values()`
      fixture changed to integer-valued Z's (matching the real format's
      actual convention); added 4 new dedicated numeric-formatting tests
      (Z-as-integer for both a non-integer and an exact-integer input,
      X/Y-one-decimal for both a long-tailed float and an exact whole
      number); the real-sample-file structural-comparison test and the
      new end-to-end Z-design test were both updated to also verify Z
      values (not just names/coordinates) and to expect the ROUNDED
      average, not the raw float average. Regenerated
      `examples/example_writer_output.txt` (a real, hand-reviewed example
      output file created specifically for this user review cycle,
      written via `write_palmrobo` from the real sample file's own 9
      points) and visually confirmed correct by the user before
      committing. Full suite re-verified green after all of the above:
      115/115; `black .` reformatted parsers.py/test_parsers.py/
      test_writer.py (no logic changes), re-verified green again after
      formatting. **Open follow-up, explicitly deferred by user for a
      later discussion** (not yet designed): what values should populate
      the REMAINING dummy/placeholder columns (Type, Color, Thickness,
      Laser function, CutShot, Area, Well, Objective) -- currently all
      fixed constants, same for every row. This is a known, acknowledged
      gap, not an oversight -- revisit before considering the writer
      "final" for real LMD use, likely right after or alongside item 2.6/
      2.7 (CLI orchestration) once it's clearer what data (if any) the
      pipeline has access to for these columns.
- [x] 2.5 SECOND REVISION (2026-10-23) — full real per-row metadata
      pass-through, per explicit user direction, resolving the "open
      follow-up" deferred in the FIRST revision entry above. **Design
      clarified by user**: there is NO remaining tool-invented dummy data
      anywhere in the output file. Fiducial rows: EVERY column (Type,
      Color, Thickness, No, Laser function, CutShot, Area, Z, Well,
      Objective) copied VERBATIM from that same fiducial's own row in the
      LMD fiducial reference file (matched by identity/order) -- only
      X,Y (the transformed coordinates, per the first revision's already-
      established reasoning) and Comment (the name) are not part of this
      pass-through. Target/ROI rows: every column copied from the LMD
      fiducial file's FIRST row SPECIFICALLY (positionally first -- user
      explicitly clarified this means "whichever fiducial is in row 1 of
      the LMD input file," NOT a name-based lookup for any particular
      fiducial like "m0"), except Z (the average, as before) and No
      (user's explicit correction: No continues INCREMENTING past the
      last fiducial's No, e.g. last fiducial No=51 -> first target
      No=52, next 53, ... -- NOT a fixed/copied value).
      **New in parsers.py**: `PalmroboRowMetadata` (NamedTuple: type,
      color, thickness, no, laser_function, cutshot, area, z, well,
      objective -- every non-coordinate, non-Comment column);
      `extract_row_metadata(path) -> list[PalmroboRowMetadata]`
      (generalizes extract_z_values to the full row; shares the same
      body-walking/error-handling structure; also validates `No` is
      numeric, raising a clear ValueError if not); `build_target_metadata_rows(
      first_fiducial_row, count, average_z, starting_no) ->
      list[PalmroboRowMetadata]` (returns `count` entries, each
      `first_fiducial_row._replace(no=starting_no+i, z=average_z)` --
      trivially simple once PalmroboRowMetadata exists, thanks to
      NamedTuple's built-in `_replace`). `extract_z_values`/
      `average_z_values` from the FIRST revision are UNCHANGED and kept
      as Z-only convenience functions (not removed) -- extract_row_metadata
      is a true superset/generalization, not a replacement. 11 new tests
      in tests/test_parsers.py (29 total in that file now).
      **writer.py's `write_palmrobo` signature CHANGED AGAIN** (second
      breaking change) from `write_palmrobo(points, z_values, path,
      encoding="utf-8")` to `write_palmrobo(points, metadata, path,
      encoding="utf-8")` -- `metadata: list[PalmroboRowMetadata]` is now
      the required parallel argument (same length-mismatch-raises-
      ValueError behavior as before, just generalized from a bare
      `z: float` to a full `PalmroboRowMetadata`). `_format_main_data_row`
      rewritten to pull every column from the given PalmroboRowMetadata
      instead of module-level `_DUMMY_*` constants (which were DELETED
      entirely -- no dummy constants remain anywhere in writer.py).
      `_format_z`/`_format_coordinate` (the numeric-formatting helpers
      from the FIRST revision) are UNCHANGED, still applied to
      `metadata.z` and the point's x/y respectively.
      Updated `tests/test_writer.py` throughout (rewritten in multiple
      targeted apply_diff passes after write_to_file repeatedly failed on
      this larger file -- see the session's tool-use history; this is a
      process note, not a design note): `_sample_z_values()` replaced
      with `_sample_metadata()` returning 4 full PalmroboRowMetadata
      entries (2 "fiducial-like" verbatim entries + 2 "target-like"
      entries built via `_replace`); every test updated to pass/assert
      full metadata instead of a bare z value; the real-sample-file
      structural-comparison test now compares EVERY metadata field (not
      just Z) using the real file's own `extract_row_metadata` output;
      the end-to-end design test rewritten to use the REAL
      `extract_row_metadata`/`build_target_metadata_rows` functions
      directly (not hand-built lists), confirming fiducial rows pass
      through verbatim and target rows copy the first fiducial's row
      verbatim except Z/No, with No correctly continuing to increment
      (52, 53, ... past last_fiducial_no=51 in the real sample's case).
      Regenerated `examples/example_writer_output.txt` one more time
      (now showing ROI rows with No=52..55 continuing from fiducial
      m4's No=51, and Objective correctly matching m0's real
      "63x - LD Plan-Neofluar 63x/0.75 Korr M27" instead of the old dummy
      "40x..." placeholder) and visually confirmed correct by the user
      before committing -- this closes out the Section 2.5 writer design
      completely; no further open/deferred items remain for this item.
      Full suite re-verified green after all of the above: 119/119;
      `black .` reported no changes needed on the final pass.
- [x] 2.6 Measured-vs-intended check (correspondence + rigid fit +
      count-mismatch rescue) — DONE (completed 2026-10-30; see that
      dated Notes entry below for the full implementation story).
      Sub-pieces completed so far:
      `fit_rigid_transform`, `identify_missing_fiducial` +
      `MissingFiducialResult`, and `find_best_rigid_correspondence` +
      `RigidCorrespondenceResult` (all core.py), all with full TDD test
      coverage (131/131 full suite at the time these were built; a LATER
      commit removed `--force`/`--assume-yes` project-wide and deleted one
      test outright, so the CURRENT full suite count is 130/130 -- see the
      2026-10-26 "Remove --force/--assume-yes" Notes entry below; this is
      expected, not a regression). `find_best_rigid_correspondence` is
      structurally identical to the existing `find_best_correspondence`
      (1.4)/`CorrespondenceResult` but scores every candidate permutation
      with `fit_rigid_transform` instead of `fit_affine_transform` -- this
      resolves the LMD-measured-vs-LMD-intended correspondence question
      (a genuinely separate correspondence problem from 1.4's instrument-
      vs-LMD one, confirmed via direct back-and-forth discussion, see the
      dated Notes entry below). `_best_rigid_correspondence_residual`
      (identify_missing_fiducial's internal helper) was refactored to a
      thin one-line wrapper around `find_best_rigid_correspondence(...)
      .best_residual`, removing duplicated permutation-search code.
      `compare_measured_vs_intended` (the main orchestrating check) and
      the more-measured-than-intended hard-fail path are now ALSO DONE
      (added 2026-10-30 -- see that dated Notes entry below for full
      detail). This completes item 2.6 in its entirety.
      **MAJOR DESIGN DISCUSSION this session** (see the dated Notes entry
      below for the full blow-by-blow) resulted in TWO real design
      corrections to the plan itself, not just implementation details:
      (1) `identify_missing_fiducial`'s correspondence search now uses
      `fit_rigid_transform` instead of the affine `find_best_correspondence`
      (since both measured/intended are always same-instrument LMD-frame
      coordinates, never two different instruments); (2) the
      `--intended-fiducials` file was changed from OPTIONAL to REQUIRED
      across the whole plan (Sections 1.1, 2.6, 2.7, 3.6, 3.10) --
      `identify_missing_fiducial`'s entire rescue flow is only possible
      when this file exists, so requiring it removes a confusing
      "optional file this rescue flow silently depends on" asymmetry.
      A new open limitation (item 8) was also added to plan Section 5:
      the tool currently cannot detect a "phantom extra fiducial" in the
      non-LMD instrument file when fewer fiducials were measured at the
      LMD than were imaged on that instrument, since the non-LMD
      instrument file's format is unknown/variable and there's no
      generic way to distinguish an extra real fiducial row from a
      legitimate nearby target without per-instrument format knowledge.
- [x] 2.7 CLI entry point (lmd-register) — DONE (2026-10-30, same session
      as 2.6; see the dated Notes entry below for full detail).
      `build_arg_parser()` (argparse, 4 required args --lmd-fiducials/
      --instrument/--intended-fiducials/--config, required
      --instrument-type applying only to --instrument, required --output,
      optional --target-radius default 15 rejecting zero/negative at
      parse time via a custom `type=` callback -- no --assume-yes/--force
      anywhere) + `run_registration()` (thin orchestrator -- no new
      matching/fitting logic, just wires together parse_palmrobo,
      select_parser, make_point_set, determine_fiducial_count,
      split_fiducials_and_targets, resolve_fiducial_correspondence,
      compare_measured_vs_intended (2.6), fit_affine_transform,
      apply_transform, extract_row_metadata, build_target_metadata_rows,
      write_palmrobo, in the plan's specified order) + `main()`
      (console-script entry point). No QC gating yet (Phase 3's qc.py
      doesn't exist). `prompt_fn` defaults to a real `input()`-based
      interactive prompt. 8 new tests in tests/test_cli.py (TDD-lite):
      target-radius default/validation, required-arg enforcement, --help
      content, a full end-to-end `run_registration` test (synthetic
      rotated+scaled instrument, verifies recovered LMD-frame target
      coordinates against independently-computed expected values via a
      separately-constructed inverse transform), and a duplicate-name
      early-hard-fail test. Full suite: 144/144 passing; black formatted.
- [x] 2.8 Phase 2 integration tests — DONE (2026-10-30, same session as
      2.6/2.7). Added `tests/fixtures/palmrobo_matching_generic_instrument.txt`
      (a PALMRobo-format LMD fiducial file whose 5 fiducial positions are
      IDENTICAL to the existing `generic_instrument.csv` fixture's own
      FID0-FID4 coordinates) plus one new test in tests/test_cli.py,
      `test_phase_2_integration_palmrobo_lmd_fiducials_plus_generic_csv_instrument`,
      matching the plan's literal 2.8 scenario: synthetic PALMRobo
      fiducials-only LMD file + synthetic generic-CSV instrument file
      (matching fiducials in correct position plus target points) ->
      confirms the output file is produced, is parseable by
      `parse_palmrobo`, and target positions match expected (near-
      identity-transform) coordinates within tolerance. Passed on first
      run (the underlying `run_registration` orchestration from 2.7
      already covers this path generically). Full suite: 145/145
      passing; `black .` reported no changes needed.
- [x] 2.9 Early preview QC entry point (lmd-preview-qc) — DONE (2026-10-30,
      same session as 2.6-2.8; this completes PHASE 2 IN FULL). Required
      pulling ONE small piece of Phase 3 forward: `find_residual_outlier`
      (qc.py) -- a standalone, minimal outlier-identification function
      (median + MAD-based, robust at small N), deliberately NOT the full
      `check_residuals` CheckResult/severity machinery, which remains
      Phase 3 scope (item 3.1). This was a deliberate, explicitly-
      confirmed decision after verifying by READING THE ACTUAL CODE (not
      just the plan) that qc.py was still an empty 8-line stub and no
      outlier logic existed anywhere -- `compute_residuals` (raw
      per-point numbers) already existed from Phase 1, but outlier
      DETECTION on top of it did not.
      `build_preview_arg_parser()` (--intended-fiducials/--instrument/
      --instrument-type/--config all required, --target-radius optional
      default 15, no --output since this entry point writes no file) +
      `run_preview_qc()` (reuses the exact same Phase 1 core functions as
      run_registration -- select_parser, make_point_set,
      determine_fiducial_count, split_fiducials_and_targets,
      resolve_fiducial_correspondence, fit_affine_transform,
      compute_residuals, leave_one_out_cv -- with intended/etched
      fiducials substituted for the not-yet-available LMD-measured
      positions; runs name validation FIRST, then residual-outlier-check,
      then LOO-CV-vs-target-radius, per the plan's exact ordering; returns
      a plain-text report string, writes NO file) + `preview_main()`
      (console-script entry point, prints the report).
      4 new tests in test_cli.py: duplicate-name-fails-first,
      injected-bad-fiducial-identified-by-name, high-LOO-CV-with-no-
      outlier-reported-without-diagnosis, and no-output-file-produced.
      **Numerically explored (not guessed) which perturbation scenario
      produces a clean, decisive single-outlier signature** for the real
      m0-m4 constellation before writing the outlier-detection test --
      several bad-fiducial-index/magnitude combinations either failed
      correspondence resolution's own margin gate first, or spread error
      too broadly across all 5 points (an affine fit with only 5 points
      has very little redundancy to localize one bad measurement -- the
      same underlying phenomenon already documented for LOO-CV in the
      2026-10-20 Notes entry). Perturbing "m0_40X_cross_center" (the
      centroid-closest point) by (+500,-500) was confirmed to produce a
      clean, correctly-identified outlier and was used for the test.
      4 new tests in test_qc.py for `find_residual_outlier` itself
      (single-standout-detected, all-similar-returns-None,
      generally-bad-fit-returns-None, too-few-points-raises).
      Full suite (at this point): 153/153 passing; `black .` reported no
      changes needed.
- [x] 2.9 FOLLOW-UP CORRECTION (same session, immediately after the above)
      -- **`find_residual_outlier` was REDESIGNED after a real structural
      blind spot was discovered via direct numeric exploration against
      the real m0-m4 constellation, prompted by the user asking for
      concrete evidence of what magnitude of error the detector could
      actually catch, rather than accepting a vague "it works"
      assurance.** Full story:
      1. User asked how large a fiducial deviation had to be before the
         outlier detector (and, separately, LOO-CV) would flag it. Initial
         exploration showed the ORIGINAL median/MAD-based
         `find_residual_outlier` (comparing each point's own residual
         under the FULL fit) required an implausibly large ~500-700
         micrometer error (~8-10% of the entire constellation's physical
         span) to fire reliably for the one fiducial it HAD been tested
         against (m0, the point closest to the centroid).
      2. User then asked the key follow-up: do the OTHER existing checks
         (LOO-CV, direct transformed-vs-measured comparison) have the
         same insensitivity? Testing this directly (a full sweep of all 5
         fiducials x multiple perturbation magnitudes, output as a table)
         revealed something more serious than a calibration question: the
         ORIGINAL outlier detector **only ever fired for m0 -- NEVER for
         any of the other 4 (corner) fiducials, at ANY magnitude tested,
         up to 700 micrometers.** This is a structural blind spot, not a
         threshold-tuning issue: perturbing a corner fiducial distorts the
         FITTED TRANSFORM ITSELF (since the bad point still participates
         in the least-squares fit alongside 3 good corners), smearing
         elevated residual across multiple points rather than isolating
         it on the bad one. LOO-CV, by contrast, showed clear, steadily-
         growing signal for EVERY fiducial at every tested magnitude --
         it does NOT share this blind spot, because it directly measures
         held-out prediction error rather than relying on the current
         fit's own residual distribution.
      3. User asked whether substituting LOO-CV's own per-point errors as
         the input to the SAME median/MAD statistical rule would fix it.
         Tested directly: it did NOT -- it just shifted WHICH single point
         could be detected (m4 instead of m0), still blind to the other
         4. This confirmed the flaw was in the STATISTICAL COMPARISON
         approach itself, not merely which residual numbers were fed into
         it.
      4. This prompted implementing the actual approach already described
         in the plan's own Section 3.1 text ("refit the transform
         excluding that fiducial and report the RMS improvement") instead
         of the ad-hoc statistical rule. **New `find_residual_outlier`
         signature**: takes `candidate_points, reference_points` (not a
         bare residuals dict) -- for EACH point, refits the transform
         EXCLUDING it (`fit_affine_transform`, already-built) and computes
         the RMS of the REMAINING points under that refit
         (`compute_residuals`, already-built); the point whose exclusion
         yields the lowest remaining RMS is reported as a decisive
         outlier only if that RMS is at least `decisive_ratio` (default
         3.0) times smaller than the second-best exclusion's RMS. This
         works by construction: excluding the TRUE bad point removes the
         only error source (remaining RMS -> ~0); excluding any GOOD
         point still leaves the bad point's error in the fit (remaining
         RMS stays high).
      5. **Verified numerically, exhaustively, BEFORE committing to the
         new design** (via throwaway /tmp scripts, deleted after use, per
         this project's established process convention): all 5 fiducials
         x perturbations down to 10 micrometers ALL correctly identified
         with a large decisive margin; a clean noise-free fit correctly
         returns None; generally-noisy-fits-with-no-single-culprit (both
         a uniform-small-jitter case and a direct re-test of the
         ORIGINAL near-ambiguous case) correctly return None.
      6. `tests/test_qc.py` rewritten: `test_find_residual_outlier_detects_bad_fiducial_at_every_position`
         is now a `@pytest.mark.parametrize("bad_index", [0,1,2,3,4])`
         test (mirroring the exact pattern already established for LOO-CV
         in the 2026-10-20 Notes entry) -- this is THE test that would
         have caught the original blind spot immediately, had it existed
         from the start; a key lesson for future QC-check test design.
         Uses a modest 20-micrometer perturbation (not an extreme value)
         to confirm realistic sensitivity. 5 tests total (was 4):
         all-5-positions (parametrized), clean-fit-returns-None,
         generally-noisy-returns-None, too-few-points-raises,
         mismatched-lengths-raises.
      7. `tests/test_cli.py`'s `test_run_preview_qc_identifies_injected_bad_fiducial_by_name`
         rewritten to perturb a CORNER fiducial (m2, not m0) by a modest
         20 micrometers (not the original 500) -- directly demonstrating
         the blind-spot fix at a realistic magnitude, not merely
         retained as a passing-by-coincidence large-magnitude test.
      8. `cli.py`'s `run_preview_qc` updated to call the new
         `find_residual_outlier(resolved.resolved_candidates,
         intended_fiducials)` signature (previously built a
         `residuals_by_name` dict first; that intermediate dict is no
         longer needed since the new function does its own refitting
         internally).
      9. `qc.py`'s module docstring rewritten with the full design-history
         explanation (why the simpler approach was abandoned, what the
         new approach is, and a pointer to this PROGRESS.md entry) --
         written specifically so a future reader does NOT rediscover this
         same blind spot by re-deriving a simpler-looking approach from
         the plan's prose alone.
      **Full suite after this correction: 158/158 passing** (153 + 5 new
      qc.py tests, 9 total in test_qc.py vs. the original 4 -- no tests
      were net-removed, one existing cli.py test was modified in place,
      not added/removed). `black .` reformatted test_qc.py and cli.py (no
      logic changes beyond the signature/call-site updates described
      above); re-verified green after formatting.
      **Process lesson, explicitly reinforced by this exchange**: a
      plausible-sounding, successfully-passing-its-own-test QC check can
      still have a serious, undetected blind spot if its test suite only
      exercises ONE scenario (here: one specific fiducial position) --
      this is precisely why the project's established pattern of
      parametrizing checks across ALL fiducial positions (first used for
      LOO-CV, 2026-10-20) matters, and why a direct, specific, numbers-
      based user question ("how far does it have to deviate, show me")
      was far more effective at surfacing this than continuing to accept
      a general "yes it works" claim.
      **THIS COMPLETES PHASE 2 IN FULL** (items 2.1-2.9 all done).
      **NEXT: Phase 3** (Section 4.4) -- qc.py's remaining checks
      (3.1's full check_residuals CheckResult machinery -- NOTE:
      find_residual_outlier from THIS item is the outlier-identification
      piece 3.1 needs; don't re-implement it -- 3.1.1, 3.2-3.6),
      plotting.py (3.7), reporting.py (3.8), integration tests (3.9),
      final consolidation (3.10).

## Phase 3 — Automated quality control layer
- [x] 3.1 Residual QC checks (DONE, 2026-10-30 -- see the dated Notes
      entry below for the full design discussion). `CheckResult`
      (NamedTuple: passed, severity, message, details) added to qc.py.
      `check_residuals(per_point_residuals, rms, config, outlier_name) ->
      CheckResult` is a PURE judgment function over already-computed
      numbers -- it does NOT take raw Point lists and does NOT refit
      anything itself; `outlier_name` (from `find_residual_outlier`,
      already built in 2.9) is computed by the CALLER and passed in. This
      deliberately deviates from the plan's literal 3-argument signature
      (`per_point_residuals, rms, config`) -- see the dated Notes entry
      for why, resolved via explicit user discussion before any code was
      written, by analogy to how `check_loo_cv`/`leave_one_out_cv` (3.2)
      already splits the same way. `severity` is always "fail" for this
      check (a STATIC category, not a restatement of `passed` -- mirrors
      3.1.1's always-"warn" zero-target check). Three distinct outcomes:
      clean pass, single-outlier-identified-by-name failure (even if
      overall RMS looks fine), and generally-bad-fit failure (high RMS,
      no single culprit). 6 new tests in tests/test_qc.py (1 CheckResult
      shape test + 5 check_residuals branch tests). Full suite: 164/164
      passing; `black .` reformatted test_qc.py only, re-verified green.
- [x] 3.1.1 Zero-target warning check (DONE, 2026-10-30 -- see the dated
      Notes entry below). `check_zero_targets(targets) -> CheckResult`
      added to qc.py: ALWAYS `severity="warn"` (never hard-blocks output
      on its own, per Section 3.6), regardless of whether it triggers --
      a calibration-only run (zero targets) is a legitimate, intentional
      use case. 3 new tests in tests/test_qc.py. Full suite: 167/167
      passing; `black .` reformatted test_qc.py only, re-verified green.
- [x] 3.1.2 Full-fit residual-vs-target-radius check (ADDED, 2026-10-30 --
      see the dated Notes entry below for the full discussion that
      surfaced this gap during item 3.6's design kickoff). Raised
      directly by the user: `check_loo_cv` (3.2) is explicitly a
      deliberately CONSERVATIVE/pessimistic estimate (built from N-1
      fiducials); nothing compared the more direct, realistic FULL-FIT
      residual at the fiducials themselves against `--target-radius`.
      `check_target_radius_fit(rms, target_radius, tolerance_fraction) ->
      CheckResult` added to qc.py: same pure-judgment-function signature
      style as `check_loo_cv` (strict `>`, exactly-at-threshold passes),
      always `severity="fail"`. Verified numerically against the real
      m0-m4 constellation that this is NOT redundant with `check_loo_cv`
      (LOO-CV averaged ~1.7x the full-fit RMS in one illustrative noise
      trial) -- both are kept, surfaced independently, neither replaces
      the other. 6 new tests in tests/test_qc.py. Full suite: 198/198
      passing; `black .` reformatted test_qc.py only, re-verified green.
- [x] 3.2 LOO-CV QC reporting (DONE, 2026-10-30 -- see the dated Notes
      entry below). `check_loo_cv(loo_result, target_radius,
      tolerance_fraction) -> CheckResult` added to qc.py: a PURE judgment
      function over an already-computed `LooCvResult` (Phase 1's
      `leave_one_out_cv`) -- it does NOT take raw Point lists and does
      NOT call `leave_one_out_cv` itself. This is in fact the ORIGINAL
      precedent the plan's own 3.2 text already specified; `check_residuals`
      (3.1) was later designed BY ANALOGY to this one, not the other way
      around. Compares `loo_result.center_point_error` against
      `tolerance_fraction * target_radius` (operator-supplied
      `--target-radius`, not a config value), strict `>` (exactly-at-
      threshold passes). Always `severity="fail"`. Message ALWAYS
      includes the plan-required "deliberately conservative/pessimistic
      estimate" caveat (pass or fail), per Section 3.2's explicit
      acceptance criteria. 7 new tests in tests/test_qc.py (pass/fail
      boundary cases, exact-threshold-passes, tolerance_fraction scaling,
      caveat-text-present in both outcomes, severity-always-"fail", and
      an end-to-end test confirming real `leave_one_out_cv` output is
      actually compatible with this signature). Full suite: 174/174
      passing; `black .` reformatted test_qc.py only, re-verified green.
- [x] 3.3 Transform-parameter sanity checks (DONE, 2026-10-30, SPLIT INTO
      TWO FUNCTIONS -- see the dated Notes entry below for the full
      design discussion, resolved via explicit user discussion before any
      code was written). The plan's original single-function design
      conflated two checks with two different, FIXED severities: scale/
      rotation/shear range violations (serious, "fail") vs. a flip-vs-
      expected_flip mismatch (explicitly only "warn" per the plan's own
      text). Split into `check_transform_sanity(transform, config) ->
      CheckResult` (scale/rotation/shear only, always severity="fail")
      and `check_flip_expectation(transform, config) -> CheckResult`
      (flip vs. config["expected_flip"], always severity="warn") -- both
      in qc.py, mirroring the fixed-severity pattern already established
      by check_residuals/check_zero_targets. **UNITS NOTE**:
      `TransformResult.rotation`/`.shear` are in RADIANS but
      `rotation_range`/`shear_range` in config are DEGREES --
      `check_transform_sanity` converts radians->degrees via
      `math.degrees()` before comparing; tested explicitly with a
      dedicated conversion test. **Open calibration note documented**:
      the example config's `rotation_range: [-180, 180]` spans the ENTIRE
      possible range of a 2D rotation and can therefore NEVER fail as
      shipped -- this is a no-op placeholder, not a validated default;
      added an explicit warning comment in
      config/qc_thresholds.example.yaml next to `rotation_range` and
      updated the plan (Section 4.4 item 3.3) with the same callout. 8
      new tests in tests/test_qc.py. Full suite: 182/182 passing;
      `black .` reformatted test_qc.py only, re-verified green.
- [x] 3.4 Degeneracy/collinearity check (DONE, 2026-10-30 -- see the dated
      Notes entry below for the full interactive debugging story, a
      REAL BUG found and fixed through direct user questioning before
      any incorrect code shipped). `check_geometry_degeneracy(fiducials,
      config) -> CheckResult` added to qc.py: computes the condition
      number of the affine-fit design matrix built from fiducial
      coordinates CENTERED on their own centroid FIRST (critical fix --
      raw uncentered LMD stage coordinates, e.g. ~130,000 micrometers,
      artificially inflate the condition number by orders of magnitude,
      unrelated to the constellation's actual shape). Always
      `severity="fail"`. **Verified numerically (not assumed) that this
      check essentially never fires for the real production constellation**:
      full 5-point condition number ~3,670; excluding ANY single fiducial
      (Section 2.6 rescue scenario) stays in the ~3,770-4,050 range
      regardless of which point is dropped. 6 new tests in
      tests/test_qc.py (collinear-fails, clustered-fails, well-spread-
      passes, severity-always-"fail", position-invariance, and a
      per-fiducial-exclusion test covering the rescue scenario). Full
      suite: 188/188 passing; `black .` reformatted test_qc.py only,
      re-verified green.
- [x] 3.5 Output-domain bounds check (DONE, 2026-10-30 -- see the dated
      Notes entry below for a real, interactive conceptual discussion
      that preceded implementation). `check_bounds(transformed_targets,
      lmd_fiducials, expansion_factor) -> CheckResult` added to qc.py:
      computes the convex hull of the fitted LMD fiducial positions (via
      `scipy.spatial.ConvexHull`), expands every hull vertex outward from
      the hull's own centroid by `expansion_factor`, and flags any
      transformed target falling outside that expanded region via
      `scipy.spatial.Delaunay`-based point-in-polygon testing, by name.
      `scipy` added as an explicit, declared dependency (environment.yml,
      plan Section 2.2) -- it was already present transitively via
      scikit-image, but the project's convention is explicit, reviewed
      dependencies, not implicit transitive ones. Always `severity="fail"`.
      4 new tests in tests/test_qc.py, using a simple hand-computable
      4-corner square constellation (not the real m0-m4 layout) so the
      expanded boundary could be verified by exact arithmetic. Full
      suite: 192/192 passing; `black .` reformatted qc.py only (not
      test_qc.py this time), re-verified green.
      **[x] REVISED again, 2026-11-06, during item 3.9's kickoff
      discussion, and IMPLEMENTED the same session (see the dated
      2026-11-06 Notes entries below for the full discussion)**:
      `check_bounds` changed from `severity="fail"` to `severity="warn"`
      (a single out-of-bounds target no longer unconditionally fails the
      whole run), its `details` gained per-target distance-outside-
      boundary and percent-of-total, and a NEW `resolve_out_of_bounds_targets`
      function (core.py) adds a two-prompt interactive warn-and-ask flow
      (proceed? -> include-or-exclude?, default exclude) wired into
      `run_registration` before QC/plots/report. Full suite: 232/232.
- [x] 3.6 QC aggregation & enforcement (DONE, 2026-10-30 -- see the dated
      Notes entry below for the full design discussion, including two
      real clarifications resolved via explicit user pushback before
      implementation). `QCResult` (NamedTuple: `overall_passed: bool`,
      `checks: list[CheckResult]`, `accuracy_estimate: dict`) and
      `run_qc_checks(resolved_candidates, lmd_fiducials, transform,
      transformed_targets, target_radius, resolved_config,
      correspondence_warnings, measured_vs_intended_result) -> QCResult`
      added to qc.py -- a PURE WIRING function introducing no new
      matching/fitting logic, calling `compute_residuals`/
      `leave_one_out_cv`/`find_residual_outlier` and feeding their
      outputs into all 7 already-built check functions (3.1, 3.1.1,
      3.1.2, 3.2, 3.3's two functions, 3.4, 3.5), plus wrapping
      `correspondence_warnings`/`measured_vs_intended_result` into their
      own transparency `CheckResult`s. `accuracy_estimate` is the labeled
      `{"full_fit_rms": ..., "loo_cv_center_error": ...}` dict (per item
      3.1.2's discussion -- both numbers, never collapsed to one).
      `overall_passed=False` iff any `severity="fail"` check has
      `passed=False`.
      **`run_registration` (cli.py) WIRED to actually call `run_qc_checks`
      for the first time** -- this is the literal point where the live
      CLI path starts consuming `compute_residuals`/`leave_one_out_cv`/
      etc., which previously only the test suite exercised directly. On
      `overall_passed=False`, raises `RuntimeError` naming the specific
      failing check message(s); the output file is NEVER written in that
      case -- no `--force`-equivalent exists anywhere, consistent with
      this project's established "fail hard, fail fast" principle.
      `tests/test_cli.py`'s `_write_config` helper updated to include
      every QC threshold key now actually needed (previously only had
      `margin_fraction`/`rigid_residual_threshold`, since QC didn't exist
      yet). 5 new tests in tests/test_qc.py (all-pass scenario,
      accuracy_estimate has both keys, blocks on any failing check,
      includes all expected check categories, surfaces correspondence
      warnings) + 2 new tests in tests/test_cli.py (blocks output when QC
      fails via an impossible `residual_rms_threshold=0.0`, writes output
      normally when QC passes -- a regression guard confirming the 2.8
      integration scenario still works now that QC actually runs). Full
      suite: 205/205 passing; `black .` reported no changes needed on the
      final pass.
- [x] 3.7 Matplotlib QC plots (REVISED TWICE: first to THREE plot
      functions, designed interactively via draft PNGs in
      tmp_plot_drafts/ before any plotting.py code was written; SECOND
      REVISION, 2026-11-09, combines all three plots into ONE multi-page
      PDF instead of three separate PNG files -- see the dated Notes
      entries below for both design sessions AND both implementation
      sessions). CURRENT design (post-second-revision): each plot
      function (`plot_fiducial_constellation`,
      `plot_residuals_vs_target_radius`, `plot_targets_overview`) now
      takes an `ax: Axes` parameter and draws onto a caller-provided
      Axes instead of saving its own file; a new orchestrator
      `save_qc_plots_pdf(...)` creates ONE `matplotlib.backends.
      backend_pdf.PdfPages` file with 3 pages (2 if there are zero
      targets, skipping `plot_targets_overview`'s page). 9/9 tests
      passing in tests/test_plotting.py, including 2 new PDF-page-count
      tests using `pypdf.PdfReader` (new test-only dependency, added to
      environment.yml). Plot semantics unchanged from the first revision:
      (1) `plot_fiducial_constellation` (overview, mm axes,
      expected-vs-predicted fiducials + residual arrows, fixed production
      title "Overview of fiducial fit"); (2)
      `plot_residuals_vs_target_radius` (ΔX/ΔY in µm relative to origin,
      target-radius reference circle, fiducial-name-only labels, no
      numeric magnitudes on the plot itself -- those go in the 3.8 report
      table instead); (3) `plot_targets_overview` (mm axes, the 5 MEASURED
      LMD fiducials labeled m0-m4, plus transformed target/ROI points
      numbered 1,2,3... by instrument-file order, numbers rendered INSIDE
      each marker, no residuals for targets).
- [x] 3.8 Markdown QC report generator (REVISED TWICE: first to embed all
      3 plots from 3.7 above plus a per-fiducial residual table carrying
      the exact µm values deliberately omitted from plot #2; SECOND
      REVISION, 2026-11-09, replaces the embedded-images "Plots" section
      with a plain text link to the new combined PDF, since Markdown
      cannot preview a multi-page PDF inline). CURRENT design:
      `generate_qc_report(qc_result, plots_pdf_path, run_metadata) -> str`
      in reporting.py, taking a single `plots_pdf_path: Path` instead of
      a `plot_paths: dict[str, Path]`; WIRED into `run_registration`
      (cli.py), which now always generates the combined plots PDF +
      writes/prints the Markdown report, pass or fail, before the QC-gate
      raise.
- [x] 3.8.1 Upgrade `lmd-preview-qc` to use the new Markdown/plot reporting
      (IMPLEMENTED 2026-11-06, updated again 2026-11-09 for the PDF
      revision above -- see the dated Notes entries below for the full
      design discussions and the new `--output-dir` argument). Section
      2.9's own text always said the preview report should use "the same
      Markdown/terminal format as the main QC report (3.8)," but this
      couldn't be built during Phase 2 since reporting.py/plotting.py
      didn't exist yet. `run_preview_qc` now builds a minimal `QCResult`
      from `check_residuals`+`check_loo_cv` and renders it through
      `generate_qc_report` + `save_qc_plots_pdf` (producing
      `preview_plots.pdf`, 2 or 3 pages depending on whether targets
      exist).
- [x] 3.9 Phase 3 integration tests (DONE, 2026-11-06 -- SCOPE CLARIFIED
      via direct user discussion before any test was written; see the
      dated Notes entries below for the full discussion). Of the plan's
      original 5 corrupted-input scenarios, only 2 needed DEDICATED
      integration-test coverage here: `test_run_registration_integration_wrong_fiducial_count_through_real_cli`
      and `test_run_registration_integration_ambiguous_correspondence_through_real_cli`
      (both confirm an early-hard-gate function's already-unit-tested
      behavior survives being wired into the REAL `run_registration` CLI
      pipeline -- real file parsing/config loading included -- which
      their existing test_core.py unit tests, testing the functions in
      isolation, do not cover). The units-error and collinearity
      scenarios were confirmed redundant with their own existing
      dedicated unit tests (check_transform_sanity, check_geometry_degeneracy)
      and deliberately NOT duplicated; the out-of-bounds-target scenario
      is covered by `test_run_registration_out_of_bounds_exclude_flow_omits_only_bad_target`/
      `test_run_registration_out_of_bounds_decline_raises_no_output`
      (added earlier the same session, alongside the `check_bounds`
      warn-and-ask redesign these tests exercise). Full suite: 234/234.
- [x] 3.10 Final consolidation (DONE, 2026-11-09 -- see the dated Notes
      entry below for the full session, including the mid-session PDF
      design-change detour described in the 3.7/3.8 revisions above).
      Full `pytest` suite: 236/236 passing. `black --check .`: clean, 21
      files unchanged. Manual end-to-end verification run via the real
      installed `lmd-register` and `lmd-preview-qc` console scripts
      (not just direct Python function calls) against files placed in
      examples/manual_3_10_check/ (a Finder-accessible, git-tracked
      location, not /tmp): confirmed `output_plots.pdf` (3 pages) +
      `output_qc_report.md` (linking to it) + a valid LMD-importable
      `output.txt`, and separately `preview_plots.pdf` (3 pages) +
      `preview_qc_report.md` for the preview entry point. This completes
      the plan's Section 4.4 item 3.10 exit criteria.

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
  `simplified_PALM_import_export_format.txt` (`m0_40X_cross_center` through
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
- **2026-10-22/23 — Phase 2 items 2.1, 2.3, 2.4, 2.2 implemented** (in
  that build order -- see the sequencing note on the 2.3 checklist entry
  above for why 2.3/2.4 were built before 2.2 despite the plan's literal
  numbering). Full suite reached 88/88 at this point. Details of each are
  captured directly in their respective checklist entries above (2.1,
  2.2, 2.3, 2.4) rather than repeated here.
- **2026-10-23 — removed built-in config defaults and silent
  instrument-config fallback from `config.py` (2.1), post-implementation,
  on explicit user direction.** After 2.1-2.4+2.2 were implemented and
  committed-ready (88/88 passing), user flagged a concern before allowing
  the commit: `load_config(path=None)` silently returning a built-in
  default config when `--config` is omitted, and
  `resolve_instrument_config` silently falling back to shared `defaults`
  for any `instrument_type` with no explicit block under `instruments:`,
  BOTH violate this project's own "fail loudly, never silently"
  philosophy (plan Section 2.4) -- an operator could get a fully
  functional run using QC thresholds they never saw, reviewed, or
  consciously approved. User's explicit direction: "nothing should ever
  fail silently... I don't want built-in defaults," confirmed to apply
  specifically to `--config`/`load_config` and to the
  per-instrument-config fallback, while leaving OTHER already-plan-
  specified defaults alone (`--target-radius` default of 15,
  `expected_flip` default of `false` are both fine and unchanged -- those
  are deliberate, plan-documented, operator-visible defaults for
  individual CLI/config VALUES, not a wholesale "skip configuring this
  entirely" escape hatch like the two removed behaviors were).
  **Changes made:**
  1. Plan document (Section 2.1) rewritten with a design-correction note
     at the top of the item, `load_config(path=None)` changed to
     `load_config(path)` (now required) throughout the item's prose and
     acceptance criteria, and `resolve_instrument_config`'s behavior for
     an unconfigured `instrument_type` changed from "fall back to
     defaults-only" to "raise ValueError." Section 2.7's CLI entry-point
     description updated: `--config` moved from "optional, YAML
     thresholds" to a third REQUIRED argument alongside
     `--lmd-fiducials`/`--instrument`. Section 2.9's preview-QC entry
     point updated identically for its own `--config` flag.
  2. `config.py` rewritten: removed `_BUILTIN_DEFAULTS` /
     `_BUILTIN_INSTRUMENTS` module constants and `_builtin_config()`
     entirely (no built-in config of any kind exists in the code anymore).
     `load_config(path)` -- `path` is now a plain required positional
     argument, no default value, no `None`-handling branch.
     `resolve_instrument_config` now looks up
     `config.get("instruments", {})`, and if `instrument_type` is not a
     key in it, raises `ValueError` naming the missing instrument_type and
     listing (sorted, comma-joined, or the literal string "(none)" if
     empty) which instruments ARE configured -- only AFTER that check
     passes does it proceed to merge `defaults -> instrument_block ->
     cli_overrides` as before.
  3. `tests/test_config.py` rewritten to match: replaced the old
     `test_load_config_returns_builtin_defaults_when_no_path_given` with
     `test_load_config_path_is_a_required_argument` (asserts via
     `inspect.signature` that `path` has no default -- tests the API shape
     itself, not just one misuse of it); replaced
     `test_resolve_instrument_config_unknown_instrument_falls_back_to_defaults_only`
     with `test_resolve_instrument_config_raises_for_unconfigured_instrument_type`
     (asserts the ValueError message names both the missing type and the
     configured ones); added a NEW test
     `test_resolve_instrument_config_empty_instrument_block_is_a_valid_explicit_opt_in`
     to explicitly cover the distinction the user's design draws between
     "instrument has an empty `{}` block" (valid, deliberate opt-in to
     defaults) vs. "instrument is absent from `instruments:` entirely"
     (now a hard error) -- these are NOT the same thing under the revised
     design and conflating them would have been an easy mistake to make
     here.
  4. `config/qc_thresholds.example.yaml` header comment rewritten to state
     explicitly that `--config` is required with no built-in fallback,
     that this file is a copy-and-edit STARTING TEMPLATE never read
     automatically by any code path, and that every instrument_type used
     must have its own explicit `instruments:` block (empty `{}` is a
     valid deliberate opt-in; a MISSING block is a configuration error).
  5. **A real, previously-undetected bug was found and fixed while
     manually re-verifying the example config file still loads correctly
     after these changes**: `max_condition_number: 1.0e6` (written without
     an explicit exponent sign) silently parses under PyYAML's
     `safe_load` as the STRING `'1.0e6'`, NOT the float `1000000.0` --
     confirmed interactively (`yaml.safe_load('x: 1.0e6')` ->
     `{'x': '1.0e6'}` vs. `yaml.safe_load('x: 1.0e+6')` ->
     `{'x': 1000000.0}`). This is a genuine YAML-spec quirk (the float
     grammar requires a signed exponent for scientific notation to be
     recognized as numeric), not anything introduced by this session's
     config.py changes -- it had been silently present in the example
     file since Phase 0/1. Had this threshold ever actually been compared
     against a numeric residual/condition-number value downstream (Phase
     3's not-yet-built `check_geometry_degeneracy`, item 3.4), it would
     have raised a confusing `TypeError` (or silently misbehaved,
     depending on comparison direction) far from its true root cause --
     exactly the kind of silent-until-much-later failure this project's
     philosophy exists to prevent. **Fix**: changed the example file to
     `1.0e+6`, and added a NEW regression test
     `test_example_config_file_loads_with_correct_numeric_types` that
     loads the REAL shipped example file (not a synthetic fixture) and
     asserts every numeric-looking default key has an actual numeric
     Python type -- specifically so this class of mistake can't silently
     reappear if the example file is hand-edited later. Also added
     `test_example_config_file_has_explicit_blocks_for_shipped_instruments`
     confirming the example file itself remains compatible with the new
     required-instrument-block design for both `palmrobo` and
     `generic_csv`.
  **Full suite re-verified green after all of the above: 91/91** (88 + 2
  replaced/added config tests + 1 new regression test = net +3 vs. the
  pre-correction 88). `black .` run, no reformatting needed on the final
  pass. **Lesson for future sessions**: when a design choice trades
  "convenience" (auto-detected/implicit defaults) for "safety"
  (explicit-everything, fail loudly), that tradeoff should be checked
  against the project's own stated philosophy (plan Section 2.4) BEFORE
  implementation, not after -- in this case the original 2.1 design in
  the plan document itself already baked in the silent-fallback pattern,
  so simply "following the plan as written" was not sufficient to catch
  this; it took an explicit second-pass user review to surface it.
- **2026-10-26 -- Phase 2.6 started: `fit_rigid_transform` +
  `identify_missing_fiducial` built, with a significant mid-implementation
  design correction discovered through direct user questioning rather
  than silently guessed at.** Full suite: 128/128 passing at the end of
  this entry; `black .` reformatted core.py/test_core.py (no logic
  changes), re-verified green.

  **Part 1 -- `fit_rigid_transform` (core.py), clean TDD, no surprises.**
  Implemented via the classic Kabsch algorithm (SVD of the cross-
  covariance matrix between centered src/dst points), with the standard
  reflection-correction step (negate the last singular vector if
  det(R) < 0) KEPT rather than removed -- this is exactly what makes the
  fit a genuine rotation-only fit instead of a reflection-permitting one,
  unlike fit_affine_transform (1.6) which allows reflection freely.
  Returns a TransformResult with scale always (1.0, 1.0), shear always
  0.0, flip_detected always False (no reflection is EVER fitted, by
  construction, regardless of input). 6 tests: exact noise-free recovery,
  a large-but-legitimate rotation+translation (simulating a different
  mount slot, per Section 2.6's design note -- confirms the fit isn't
  fooled by large offsets), a deliberate 2x-scale-only input confirming
  the fit does NOT silently absorb scale (residual stays large, proving
  this really is rotation+translation-only), a deliberate mirror-image
  input confirming reflection is REJECTED even when it would obviously
  fit better (residual stays large -- the defining behavioral difference
  from fit_affine_transform), and two error-path tests (mismatched
  lengths, fewer than 2 points). All passed on first implementation
  attempt -- no corrections needed for this part.

  **Part 2 -- `identify_missing_fiducial`: a real design flaw was caught
  BEFORE being silently shipped, through direct user pushback on an
  unexplained tool-use pattern.** First implementation attempt reused
  `find_best_correspondence` (the AFFINE correspondence search from 1.4)
  for each candidate exclusion, with a decisiveness threshold borrowed
  directly from `compute_r_worst_case` applied to the single
  best-scoring candidate's reduced intended set. This FAILED two of its
  own tests immediately: a realistic "one fiducial truly missing" case
  came back `identified=False` (threshold too strict), and a deliberately
  symmetric 4-point square came back `identified=True` with a margin of
  ~1e-15 (floating-point noise was being treated as a decisive signal,
  since a perfectly symmetric R_worst_case is itself ~0). When debugging
  this by running ad-hoc exploratory Python snippets without first
  explaining the reasoning, the user correctly stopped and asked "what
  are you doing? how does this fit into the plan?" -- a fair challenge,
  since several diagnostic commands had been run with no narration of
  what was being checked or why. This prompted a proper plain-language
  design discussion (not more silent trial-and-error), which surfaced
  TWO real, previously-unaddressed design questions:

  1. **User question: "how would we even know which fiducial is missing
     if we didn't have the LMD's intended/etched coordinates?"** This
     reframed the whole problem correctly: `identify_missing_fiducial`
     is ONLY possible, and ONLY needed, when the optional intended/etched
     file is supplied -- without it, N simply comes from however many
     rows the LMD session file has (per the existing Section 1.2 rule),
     and there is no "missing fiducial" concept at all from the tool's
     point of view. This directly motivated design correction #2 below.
     A SEPARATE, adjacent concern was also raised and explicitly
     deferred (NOT solved): if the non-LMD instrument file was imaged
     with 5 real fiducials but the LMD session only re-measured 4 (one
     damaged), the existing "first N rows = fiducial candidates" rule
     (N=4 here) would silently misclassify the instrument file's 5th
     real fiducial row as an ordinary target. This is NOT fixable right
     now without per-instrument format knowledge the tool explicitly
     doesn't have (per Section 1.2.2's three-part onboarding model) --
     documented as a new, explicit open limitation, plan Section 5 item
     8, rather than attempted speculatively.
  2. **Design correction: `--intended-fiducials` changed from OPTIONAL
     to REQUIRED, project-wide.** Per direct user decision ("let's just
     make that part of the overall tool design... let's make it
     required"), updated plan Sections 1.1 (session-model bullet), 2.6
     (header + intro + severity paragraph + acceptance criteria), 2.7
     (CLI args: now 4 required args, not 3), 3.6 (QC aggregation: this
     check always runs now, no "not run" branch), and 3.10 (final
     consolidation wording). Section 2.9 (the preview-QC entry point)
     needed NO change -- it already required this file for an
     independent reason (it's the only fiducial reference available
     before the LMD remount), so this change brings the two entry
     points into alignment rather than introducing a new asymmetry.
  3. **Design correction: the correspondence search inside
     `identify_missing_fiducial` now uses `fit_rigid_transform`, not the
     affine `find_best_correspondence`.** User-prompted realization:
     `measured` and `intended` here are BOTH always real LMD-frame
     coordinates from the SAME instrument (the LMD itself) -- never two
     different instruments needing scale/shear absorption. The only
     legitimate difference between them is a rigid repositioning
     (different mount slot, slight rotation) -- exactly what
     `fit_rigid_transform` models, and exactly why the rest of Section
     2.6 is already built around rigid-fit residuals, not affine ones.
     Using the affine search had been silently "too permissive" -- its
     extra scale/shear degrees of freedom could force deceptively good
     fits onto genuinely mismatched point counts, which was very likely
     the real cause of the original threshold misbehavior, not a flaw
     in the threshold formula itself.
  4. **New threshold design, directly analogous to but NOT identical to
     `compute_r_worst_case` (1.2.3), reasoned out loud and NUMERICALLY
     VERIFIED on the real m0-m4 constellation before being implemented
     (per explicit user instruction: "run this idea using the proposed
     5 point constellation and see what you get").** The key insight:
     `R_worst_case` (1.2.3) is a property of ONE fixed point set
     scrambled against itself; here, every candidate exclusion produces
     a DIFFERENT point subset, so there's no single fixed set to
     self-scramble. The correct analogue: for every pair of DIFFERENT
     candidate exclusions i, j, compute how well their two resulting
     leave-one-out shapes can be rigidly fit to EACH OTHER (best
     permutation) -- this measures "how geometrically distinguishable
     is excluding i from excluding j," a pure property of the intended
     5-point design alone, no measured data involved. The smallest such
     pairwise similarity, times margin_fraction, is the threshold.
     **Verified via a throwaway exploration script** (written to /tmp,
     run, inspected, and deleted once its purpose was served -- not left
     in the repo) against the REAL m0-m4 constellation: for a realistic
     "fiducial 3 truly missing" scenario, the correct exclusion scores a
     rigid-fit residual of 0.000000, the best wrong exclusion (4) scores
     1090.8071, and -- independently -- the worst-case PAIRWISE
     leave-one-out similarity computed from the intended geometry alone
     (no measured data) is ALSO exactly 1090.8071 (the "exclude 3 vs.
     exclude 4" pair). This is not a coincidence: the real margin in a
     clean single-missing-fiducial scenario is lower-bounded by exactly
     this pure-geometry quantity, mirroring how R_worst_case behaves in
     the original 1.2.3 design. Implemented as `_best_rigid_correspondence_residual`
     (a private helper generalizing the brute-force-permutation pattern
     to rigid fits) plus the pairwise double-loop inside
     `identify_missing_fiducial` itself.
  5. **Test redesign, twice, following the same "verify numerically
     before asserting" discipline the user required for the main
     implementation.** The first "ambiguous case" test used a perfectly
     symmetric square, which produced a margin AND threshold both at
     ~1e-15/1e-16 -- a numerically meaningless, rounding-error-dependent
     comparison (confirmed this empirically: the test failed with
     `identified=True, margin=7.2e-16`, i.e. pure floating-point noise
     happened to land on the "decisive" side). Per the user's own
     earlier observation ("we won't have a perfectly symmetrical case"),
     replaced this with a deliberately NEAR-ambiguous but NOT exactly
     symmetric 5-point layout, numerically explored first (via another
     throwaway /tmp script) to find a real, non-degenerate case where
     the true margin (~0.1205) is almost exactly equal to the
     pure-geometry worst-case threshold baseline (~0.1205) -- using
     `margin_fraction=1.0` (stricter than the 0.5 default) to correctly
     register this as NOT decisive, without relying on floating-point
     noise at all. This is a more honest, realistic test of the
     decisiveness gate's actual judgment than an exactly-symmetric
     degenerate case could ever be.
  6. **6 tests total for `identify_missing_fiducial`** (clean single-
     missing-fiducial case with an exact margin assertion of
     `pytest.approx(1090.8071, abs=0.01)`, the near-ambiguous
     not-identified case described above, and a wrong-length-relationship
     error-path test) -- all passing.

  **Process note for future sessions, explicitly called out by the user
  during this session:** several ad-hoc diagnostic Python commands were
  run via `execute_command` with heredocs/temp scripts WITHOUT first
  explaining what was being checked or why, which the user correctly
  flagged twice as confusing/unexplained tool use. The corrected pattern
  going forward: narrate the reasoning and the specific question being
  investigated BEFORE running an exploratory script, keep such scripts
  in `/tmp` (never committed to the repo) and delete them once their
  one-time purpose is served, and prefer proper editing tools
  (`apply_diff`/`write_to_file`) over ad-hoc `python3 -c "..."` one-liners
  for actually modifying tracked repository files (a separate incident
  this same session, modifying the plan document) -- even when those
  tools require a few retries to get exact-match search blocks right,
  they are the correct, auditable way to make tracked changes, not a
  workaround-of-last-resort.
- **2026-10-26 (continued) -- `find_best_rigid_correspondence` +
  `RigidCorrespondenceResult` built, resolving a real inconsistency the
  user caught by asking direct clarifying questions rather than letting
  an inconsistent design slide through.** Full suite: 131/131 passing;
  `black .` reported no changes needed.

  **How this came up**: after committing `fit_rigid_transform` +
  `identify_missing_fiducial`, the agent moved to start
  `compare_measured_vs_intended` and noticed the plan's existing
  "Correspondence is not assumed either" paragraph says this step
  "reuses the same correspondence-search machinery from Section 1.4" --
  i.e. the AFFINE `find_best_correspondence`. This is inconsistent with
  the rigid-fit correction just made to `identify_missing_fiducial`
  right above it, for the exact same pair of files (measured vs.
  intended). Rather than silently picking one or the other, the agent
  raised this explicitly. The user then asked a sequence of genuinely
  good clarifying questions in response, each of which the agent
  answered in plain language before proceeding to the next:
    1. "What scenario is this section meant to resolve, and how does the
       plan say to resolve it?" -- answered: it resolves whether the
       LMD's OWN re-measurement step correctly labeled which physical
       fiducial is which (comparing measured vs. intended), using the
       plan's current (affine) wording.
    2. "Didn't we already address this in Section 1.4? Why do it again?"
       -- answered: NO, these are two DIFFERENT correspondence problems
       on two DIFFERENT file pairs. 1.4 resolves instrument-vs-LMD
       correspondence (for the main registration transform); this new
       check resolves LMD-measured-vs-LMD-intended correspondence (a
       sanity check on the LMD's own remeasurement) -- 1.4 never touches
       the intended/etched file at all.
    3. "Can't we just reuse the exact same solution from 1.4?" --
       answered: mechanically yes (find_best_correspondence is generic
       and could literally be called on this file pair), but doing so
       would reopen the exact same risk just fixed in
       identify_missing_fiducial: an affine-permissive search could mask
       a genuinely wrong correspondence (e.g. LMD mislabeling) by
       quietly absorbing it via scale/shear, since these two files
       should never legitimately differ by more than a rigid
       repositioning.
    4. "Are you proposing a rigid transformation instead?" -- confirmed:
       yes, specifically reuse 1.4's ALGORITHMIC PATTERN (brute-force
       permutation search + best/second-best/margin) but score each
       permutation with `fit_rigid_transform` instead of
       `fit_affine_transform` -- essentially promoting the already-
       existing private `_best_rigid_correspondence_residual` helper
       (built for identify_missing_fiducial) into a full public,
       CorrespondenceResult-shaped function.

  **Implementation**: `RigidCorrespondenceResult` (NamedTuple:
  `best_assignment: tuple[int, ...]`, `best_residual: float`,
  `second_best_residual: float`, `margin: float`) -- structurally
  IDENTICAL to `CorrespondenceResult` (1.4), differing only in which
  transform-fitting function scores each permutation.
  `find_best_rigid_correspondence(candidate_points, reference_points) ->
  RigidCorrespondenceResult` -- same brute-force all-permutations
  structure as `find_best_correspondence` (1.4), scored by
  `fit_rigid_transform` + `compute_residuals` instead of
  `fit_affine_transform`. `_best_rigid_correspondence_residual`
  (identify_missing_fiducial's internal helper) was refactored from a
  30-line duplicated permutation loop down to a single-line wrapper:
  `return find_best_rigid_correspondence(a, b).best_residual` -- no
  behavior change, confirmed by re-running all of
  identify_missing_fiducial's existing tests (all still pass unchanged).

  **3 new tests**: a scrambled-real-constellation test (confirms the
  search recovers the correct unscrambled correspondence, residual ~0,
  decisive margin), a deliberate-mislabeling test (two fiducials swapped
  relative to reference order -- confirms the TRUE correspondence is
  found and wins decisively over the swapped/naive order, by RIGID-fit
  residual specifically, which is the whole point of this function), and
  a mismatched-lengths error-path test.

  **Plan document updated**: Section 2.6's "Correspondence is not
  assumed either" paragraph rewritten to describe `find_best_rigid_correspondence`/
  `RigidCorrespondenceResult` instead of a verbatim reuse of 1.4's
  machinery, with an explicit design-correction note explaining why (the
  same scale/shear-masking risk already identified for
  identify_missing_fiducial). The "Severity -- hard fail by default"
  paragraph's correspondence-resolution sub-step (0)/(1) updated to name
  `find_best_rigid_correspondence` explicitly instead of a generic
  "Section 1.4/1.5's margin-based gate" reference.

  **STILL NOT YET BUILT for item 2.6**: the actual
  `compare_measured_vs_intended` orchestrating function itself (which
  will USE `find_best_rigid_correspondence` + `identify_missing_fiducial`
  + `fit_rigid_transform` + `rigid_residual_threshold` together, per the
  plan's "Severity -- hard fail by default" paragraph's numbered steps),
  and the more-measured-than-intended immediate-hard-fail path. These
  are the next things to build, continuing the same TDD pattern.
- **2026-10-26 (continued) -- MAJOR PROJECT-WIDE DESIGN DECISION:
  `--force` and `--assume-yes` removed entirely from the whole plan and
  from already-committed Phase 1 code.** This came up while designing
  `compare_measured_vs_intended`'s severity model and was resolved
  through a careful, multi-step clarifying conversation (NOT guessed at
  or assumed) -- the full back-and-forth is worth preserving here since
  it's a significant behavioral change to already-shipped code.

  **How this was discovered**: while about to implement
  `compare_measured_vs_intended`, the agent needed to know whether its
  various failure modes should raise exceptions (never overridable) or
  return `ComparisonResult(passed=False, ...)` (overridable by a later
  `--force` flag, per the plan's existing wording "...blocking the final
  LMD output file unless `--force` is explicitly passed"). Rather than
  guessing, the agent asked the user directly -- which led to a back-
  and-forth where the agent initially over-complicated its own questions
  (conflating multiple distinct scenarios in a single question, prompting
  the user to push back with "wait a minute, I thought that was what you
  were asking about, now you're saying this is a third situation" --
  a fair correction). Working through it scenario-by-scenario eventually
  surfaced the user's actual, simple, decisive governing principle:
  **"If things are not perfect the script needs to fail hard and fail
  fast. That's a fundamental design instruction."**

  **User's own reasoning, direct quote**: "the script is only meant to
  be run with a human interactively, so --force is not needed for that
  scenario. All other issues are governed by the notion of fail hard
  fail fast." This single sentence resolved BOTH `--force` (an override
  for ANY detected failure) AND `--assume-yes` (an auto-confirm for a
  non-interactive/scripted run) at once, since neither's original
  justification (unattended/scripted operation) applies to a tool that
  is only ever run interactively.

  **Verification before acting, not just agreement**: when the user
  asked "are you sure this wasn't added just to get through testing?",
  the agent actually checked rather than asserting an answer -- searched
  the original background document (confirmed: no mention of
  `assume_yes`/`--force` there at all) and confirmed the ALREADY-BUILT
  test suite uses a completely separate, proper mechanism for testing
  prompts (`prompt_fn` dependency injection, explicitly noted in the
  plan's own 1.5 acceptance criteria: "Stdin/prompt is mocked/injected,
  not read from real stdin in tests") -- so `--assume-yes` was never a
  testing shortcut; it was a real, deliberate (now-obsolete) design
  decision for real non-interactive production runs, present in the plan
  since before this session.

  **Scope confirmed explicitly, not assumed**: the agent found and
  listed ALL 4 locations `--force` appeared in the plan (Sections 1.2,
  2.6, 2.7, 3.6) and explained concretely what `--force` would do in
  each one (always boiling down to "write the output file anyway despite
  a detected problem") BEFORE asking for a go/no-go on removing all 4 --
  rather than removing just the one relevant to the immediate task
  (2.6) and leaving the other 3 as a latent inconsistency.

  **Code changes (not just plan-document wording)**: `--assume-yes`
  removal required a REAL change to already-committed, already-tested
  Phase 1 code: `resolve_fiducial_correspondence`'s `assume_yes: bool =
  False` parameter was REMOVED ENTIRELY (not just deprecated) --
  `prompt_fn` is now unconditionally required whenever the non-
  positional-order confirmation branch is reached (raises `ValueError`
  immediately if not provided, same as before, but now with no
  `assume_yes=True` escape hatch at all). The dedicated test
  `test_resolve_fiducial_correspondence_assume_yes_skips_prompt_but_warns`
  was DELETED (not adapted -- the behavior it tested no longer exists).
  Five other existing tests had their now-meaningless `assume_yes=False`
  keyword argument removed (no logic changes, since `False` was already
  the only supported value in every passing test). `ResolvedCorrespondence.warnings`
  is now ALWAYS an empty list in practice (its only populating code path,
  the assume-yes auto-proceed branch, no longer exists) -- the field
  itself was deliberately KEPT (not removed) since it's still
  structurally useful (a `QCResult`-renderable list of strings, per plan
  Section 2.4) for any FUTURE non-blocking warning this function might
  need to report, and removing+re-adding a NamedTuple field later is
  more disruptive than leaving an currently-always-empty one in place;
  its docstring was updated to explain this clearly.

  **Plan document updated in all 4 locations**: Section 1.2 (step 2 of
  the verification flow -- now says "require interactive confirmation"
  instead of describing a non-interactive auto-proceed branch), Section
  1.5 (`resolve_fiducial_correspondence`'s signature and acceptance
  criteria -- `assume_yes` parameter removed, "assume-yes-skips-prompt-
  but-warns" acceptance-criterion bullet replaced with "prompt-required-
  raises-if-not-provided"), Section 2.6 (both the missing-fiducial-rescue
  prompt paragraph AND the "Severity" paragraph, now titled "always hard
  fail, no override" -- explicitly states "`--force` does not exist
  anywhere in this tool"), and Section 2.7 (the CLI flags list --
  `--assume-yes`/`--force` bullet removed entirely, replaced with an
  explicit note that no such flags exist and every failure unconditionally
  stops the run). Section 3.6's own `--force` reference received the
  same treatment in the immediately following commit (`bbe71e9`, "Complete
  --force removal: Section 3.6 QC aggregation") -- it now says the
  aggregation step "unconditionally blocks file writing... no override
  mechanism of any kind." **All 5 locations are now fully consistent;
  `--force`/`--assume-yes` do not exist anywhere in the plan or codebase
  as of this entry.**

  Full suite re-verified green after the code change: 130/130 (131 - 1,
  since the dedicated assume_yes test was deleted outright, not
  replaced 1-for-1); `black --check` clean.

  **General lesson reinforced**: a plan-document detail (`--force`)
  that predates the current session's explicit governing principles can
  still be a real, undiscovered inconsistency -- it takes an active,
  skeptical re-read against those principles (prompted here by the user
  asking "why are we doing this a second time?" and "how would --force
  be used in these cases?") to surface it, not just trusting that
  earlier plan text was already fully reviewed for consistency.

- **2026-10-27 -- `compare_measured_vs_intended` return-type design
  decision made, NOT YET IMPLEMENTED (no code or tests written for this
  function yet -- this is a pure planning note for whoever picks this up
  next).** Having just finished removing `--force`/`--assume-yes`
  project-wide (see entry above), the agent asked the user how
  `compare_measured_vs_intended` should report failure: raise on every
  failure path (fully consistent with the new "fail hard, fail fast, no
  overrides" principle and with the already-shipped
  `resolve_fiducial_correspondence` pattern), or return some
  `ComparisonResult(passed=False, ...)` sentinel for the caller to check.
  The user's answer was "I have no idea" -- a clear signal this is a
  pure implementation detail with no remaining open design question, not
  something requiring further discussion. The agent therefore decided
  (not guessed without basis -- reasoned from existing, already-approved
  precedent) to follow the EXACT pattern `resolve_fiducial_correspondence`
  already established: `compare_measured_vs_intended` returns a
  `ComparisonResult` NamedTuple ONLY on success; every failure path
  (ambiguous correspondence, decisive-but-declined interactive
  confirmation, more-measured-than-intended, an
  `identify_missing_fiducial`-rescue that itself fails to identify a
  decisive single missing fiducial, and residual-over-
  `rigid_residual_threshold`) raises an exception (`RuntimeError` for
  judgment-call/threshold failures, `ValueError` for pure input-shape
  problems -- consistent with the error-type conventions already used
  elsewhere in core.py) instead of returning a `passed=False` value.
  There is therefore no real `passed: bool` field needed on the result
  object in practice (if the function returns at all, it passed) -- the
  plan's own existing draft field list for this NamedTuple predates the
  `--force` removal and should be revisited/simplified during TDD rather
  than implemented as originally drafted. Suggested (NOT final --
  finalize exact field names/types test-first) `ComparisonResult`
  fields: `resolved_correspondence` (the `RigidCorrespondenceResult`
  used), `transform` (the fitted `TransformResult`), `residual: float`,
  and `missing_fiducial_excluded: int | None` (set only when the
  `identify_missing_fiducial` rescue flow fired and succeeded). This
  note exists specifically so the next agent does not have to re-ask the
  user this exact question or re-derive the answer from scratch --
  proceed straight to TDD (write a failing test for the first, simplest
  case -- e.g. clean exact-count match, decisive correspondence, residual
  comfortably under threshold -- first) using this design.
- **2026-10-30 -- `compare_measured_vs_intended` + `ComparisonResult`
  IMPLEMENTED, completing item 2.6 in full.** This followed the exact
  design decision already recorded in the 2026-10-27 entry immediately
  above (no re-derivation needed). Per explicit user direction at the
  start of this session: a **TDD-lite** approach (one small, focused test
  per real decision branch -- NOT an exhaustive combinatorial sweep, since
  the underlying 5-point constellation geometry is simple and doesn't
  warrant it), and **no reinvented matching/fitting math** -- this
  function is a THIN ORCHESTRATOR ONLY over already-built, already-tested
  pieces (`identify_missing_fiducial`, `find_best_rigid_correspondence`,
  `compute_r_worst_case`, `fit_rigid_transform`, `compute_residuals`).

  **Implementation** (core.py, after `load_transform`): `ComparisonResult`
  (NamedTuple: `resolved_correspondence: RigidCorrespondenceResult`,
  `transform: TransformResult`, `residual: float`,
  `missing_fiducial_excluded: int | None`) -- returned ONLY on success,
  per the established `resolve_fiducial_correspondence` pattern.
  `compare_measured_vs_intended(measured, intended, margin_fraction,
  rigid_residual_threshold, prompt_fn=None) -> ComparisonResult` runs, in
  order: (0) count-mismatch handling -- equal counts proceed directly;
  exactly-one-fewer-measured calls `identify_missing_fiducial`, and on a
  decisive identification, calls `prompt_fn` for interactive y/n
  confirmation (raises `ValueError` if `prompt_fn` is None and actually
  needed, same pattern as 1.5; raises `RuntimeError` on decline or on a
  non-decisive/ambiguous rescue attempt); more-measured-than-intended
  raises `RuntimeError` immediately, no rescue attempted; any other
  count relationship (off by more than one) also raises `RuntimeError`;
  (1) correspondence resolution via `find_best_rigid_correspondence`
  against whichever `intended` set applies after step 0; (2) decisiveness
  gate: `threshold = margin_fraction * compute_r_worst_case(intended_for_fit)`
  (the SAME pure-geometry function from 1.2.3, reused verbatim -- not
  reimplemented), raising `RuntimeError` if the margin doesn't decisively
  clear it; (3) `fit_rigid_transform` on the resolved correspondence;
  (4) residual check via `compute_residuals` against
  `rigid_residual_threshold`, raising `RuntimeError` if exceeded. Returns
  the `ComparisonResult` only if every step passes.

  **6 new tests added to `tests/test_core.py`** (TDD-lite: one per
  branch, built and verified ONE AT A TIME -- write test, confirm red,
  implement/extend, confirm green, before moving to the next -- per
  explicit user correction mid-session to stop trying to do everything
  in one pass):
  1. `test_compare_measured_vs_intended_clean_pass_equal_counts` -- equal
     counts, small legitimate rigid shift (3 degrees + translation),
     noise-free -- confirms a `ComparisonResult` is returned with
     `residual ~= 0` and `missing_fiducial_excluded is None`. This test
     ALONE drove the first implementation (written, confirmed red via
     ImportError, then the full function was implemented and confirmed
     green against just this one test, before any other branch).
  2. `test_compare_measured_vs_intended_more_measured_than_intended_hard_fails`
     -- 5 measured vs. 4 intended -- confirms immediate `RuntimeError`
     ("exceeds"), no rescue attempted.
  3. `test_compare_measured_vs_intended_ambiguous_correspondence_hard_fails`
     -- an exact square (4-fold symmetric) intended/measured pair --
     confirms `RuntimeError` ("ambiguous"/"margin"/"decisive") rather than
     silently picking an arbitrary correspondence.
  4. `test_compare_measured_vs_intended_excessive_residual_hard_fails` --
     correct correspondence (real chiral constellation, small legitimate
     rigid shift) but ONE point additionally perturbed by a non-rigid
     (20, -15) offset -- confirms `RuntimeError` ("residual") even though
     correspondence itself was never ambiguous, proving the residual
     check is a genuinely separate gate from the correspondence gate.
  5. `test_compare_measured_vs_intended_missing_fiducial_rescue_confirmed`
     -- reuses the EXACT SAME scenario already numerically verified in
     `identify_missing_fiducial`'s own test (fiducial index 3 missing,
     12-degree rotation + translation, real m0-m4 constellation) --
     operator confirms "yes" -- confirms the prompt was called exactly
     once, `missing_fiducial_excluded == 3`, and `residual ~= 0`.
  6. `test_compare_measured_vs_intended_missing_fiducial_rescue_declined_raises`
     -- same scenario, operator confirms "no" -- confirms `RuntimeError`
     ("declined"/"confirm"/"abort").

  All 6 use the project's existing real m0-m4 constellation fixture
  (`_CONSTELLATION_5PT`) and existing helper functions
  (`_points_from_xy`, `_apply_matrix`, `_rotation_translation_matrix`) --
  no new fixture infrastructure was created.

  **Process note, explicitly corrected mid-session by the user:** the
  agent initially ran several redundant/duplicate `search_files` calls
  re-confirming line numbers and function names already found moments
  earlier, without clearly narrating why -- the user interrupted twice to
  ask directly what was being done and whether the TDD-lite/no-
  reinvention instructions had been understood. The agent then explained
  its reasoning plainly (confirming exact existing function
  signatures before wiring them together, not re-deriving matching
  logic) and, per explicit user direction ("stop trying to do everything
  in one go... break this process into many small pieces"), switched to
  an explicit `update_todo_list`-tracked one-test-at-a-time loop for the
  remainder of the session: write ONE test -> run it (confirm red/green
  as appropriate) -> move to the next todo item. This is the process
  that produced the 6 tests above, each verified independently before
  the next was written.

  **Full suite: 136/136 passing** (130 before this session's 6 new
  tests). `black .` reformatted `tests/test_core.py` only (no logic
  changes); re-verified green (136/136) after formatting.

  **Threshold values used in these tests are ALL arbitrary placeholders**
  chosen only to deterministically trigger each test's intended pass/fail
  branch (e.g. `margin_fraction=0.5` or `1.0`, `rigid_residual_threshold=1.0`)
  -- see the new "PLACEHOLDER / NOT-YET-CALIBRATED THRESHOLDS" callout
  near the top of this file (added this same session, per explicit user
  request) for the full, consolidated list of every such placeholder
  across the whole project that must be revisited with real data before
  production use.

  **NEXT: item 2.7** (CLI entry point, `lmd-register`) -- per the plan,
  accepts four required args (`--lmd-fiducials`, `--instrument`,
  `--intended-fiducials`, `--config`), the required `--instrument-type`
  flag (applying only to `--instrument`), `--output`, and optional
  `--target-radius` (default 15, must be positive). Wires together, in
  order: `parse_palmrobo` (LMD fiducials) + `select_parser` (instrument
  file) + `make_point_set` (name validation) + `determine_fiducial_count`
  + `split_fiducials_and_targets` + `resolve_fiducial_correspondence`
  (1.5) + `parse_palmrobo` again (intended fiducials) +
  `compare_measured_vs_intended` (2.6, now complete) + `fit_affine_transform`
  (1.6) + `apply_transform` (1.7) + `extract_row_metadata` /
  `build_target_metadata_rows` (2.5) + `write_palmrobo` (2.5). No QC
  gating yet (Phase 3 is not built) -- 2.7's acceptance criteria per the
  plan do not require QC blocking, just a working end-to-end write. See
  plan Section 4.3 item 2.7 for the full flag list and acceptance
  criteria before starting.
- **2026-10-30 (continued) -- AD-HOC EXPLORATORY SIMULATION: does adding
  more fiducials (N=6 or N=7) meaningfully improve outlier detection,
  affine-fit quality, or LOO-CV accuracy vs. the current N=5 design?**
  This was a pure data-gathering/discussion exercise, NOT a code change
  to the shipped tool -- no production code or tests were modified by
  this exercise; it directly informed the discovery of the
  `find_residual_outlier` blind spot documented in the entry above, and
  is recorded here since it's directly relevant to future fiducial-
  constellation design decisions (plan Section 1.1/1.2).

  **Method** (final, corrected version -- two earlier flawed attempts
  were iterated past before reaching this one; see the process note
  below): extended the real m0-m4 constellation with 2 additional points
  (`m5`, `m6`) placed at nudged edge-midpoints of the EXISTING 4-corner
  footprint (nudged 3% outward from the midpoint, away from centroid, to
  avoid exact collinearity) -- ONE concrete, plausible placement choice,
  NOT a claim of optimal design. All N=5/6/7 comparisons use PAIRED
  random noise draws (the same underlying random array per trial, sliced
  to the first 5/6/7 rows) for a statistically valid head-to-head
  comparison. The outlier-detection test uses REALISTIC background noise
  (3 micrometers IID Gaussian on every point) PLUS one additional,
  randomly-chosen point also receiving an extra 15-micrometer shift --
  1000 trials per N. Correspondence resolution (`resolve_fiducial_correspondence`,
  an O(N!) permutation search) was deliberately SKIPPED in this synthetic
  test since points are never scrambled -- `find_residual_outlier` and
  `leave_one_out_cv` both accept already-corresponding point lists
  directly, making the N=7 case computationally tractable (an earlier
  attempt that DID call `resolve_fiducial_correspondence` for N=7 took
  so long it had to be killed -- 7! = 5040 permutations x 500 trials).

  **Results:**
  1. DOF redundancy (pure arithmetic, not simulated): N=5 has 4 redundant
     equations beyond the 6 needed for an affine fit; N=6 has 6; N=7 has
     8.
  2. Design-matrix condition number (geometric stability): N=5=6,072,108;
     N=6=6,045,992; N=7=5,957,977 -- ESSENTIALLY FLAT. Adding points
     INSIDE the existing convex hull (edge-midpoints) does almost nothing
     for geometric stability; conditioning is dominated by the spread of
     the original 4 corners, not point count.
  3. Outlier-detection success rate (the headline, most actionable
     result): N=5 correctly identified the deliberately-shifted point in
     14.7% of 1000 trials; N=6 in 9.3%; N=7 in only 3.9% -- **MORE
     FIDUCIALS MADE OUTLIER DETECTION WORSE, NOT BETTER**, for this
     specific placement and this specific detector
     (`find_residual_outlier`'s refit-and-compare-RMS approach, item
     2.9). Mechanism: that detector's decisiveness test compares the RMS
     remaining after excluding each candidate point; with MORE points,
     every exclusion (including excluding the true bad point) still
     leaves MORE background-noisy points in the remaining set, raising
     the noise floor each exclusion must be compared against, making it
     harder for the true bad point's exclusion to clear the required
     3.0x decisive-margin threshold over the runner-up.
  4. LOO-CV center-point error and full-fit RMS under paired 3-micrometer
     noise (1000 trials): LOO-CV improved only marginally with more
     points (4.310 -> 4.277 -> 4.156, within ~2 SEM of each other --
     not a clearly significant improvement) while full-fit RMS actually
     INCREASED with more points (2.485 -> 2.852 -> 3.067) -- expected,
     standard least-squares behavior: more independent noisy
     measurements means the fit is held accountable to more noise
     simultaneously and can no longer bend to absorb any single point's
     error as freely as an under-determined fit can.

  **Conclusion (specific to this exact placement + this exact detector --
  NOT a general "more fiducials are worse" claim)**: for the SPECIFIC
  placement strategy tested here (2 extra points at INNER edge-midpoints
  of the existing 4-corner hull), going from N=5 to N=6 or N=7 provided
  NO meaningful benefit and MEASURABLY WORSENED outlier-detection
  reliability, while only marginally improving LOO-CV accuracy. This
  result was NOT tested against a different placement strategy (e.g.
  extra points placed further OUTSIDE the existing hull, expanding the
  footprint rather than filling it in) -- user explicitly declined to
  pursue that follow-up test for now; this remains an open question for
  a future session if fiducial-count/placement redesign is revisited.
  This finding is a genuine, specific, numerically-grounded argument
  AGAINST a reflexive "more fiducials = more robust" assumption for
  THIS checking methodology, though it should not be over-generalized
  beyond the exact placement/detector combination tested.

  **Process note**: two earlier simulation attempts were run and
  DISCARDED before reaching the above because they had real statistical/
  performance flaws -- (a) an overly coarse perturbation grid that made
  the outlier-sensitivity test trivially pass at 0.1 micrometers for
  every N regardless of real redundancy benefit (a degenerate test, since
  with ZERO background noise ANY nonzero perturbation is detectable
  regardless of N -- it wasn't actually probing what more fiducials buy
  you); and (b) an unpaired-noise-draw design across different N values
  (statistically invalid for head-to-head comparison) plus an
  accidentally-included O(N!) correspondence search that made N=7
  computationally intractable at the intended trial count. Per explicit
  user instruction, the final summary presented here reports ONLY the
  corrected, final methodology and results -- the flawed intermediate
  attempts were not to be shown/relied upon as conclusions, only used
  internally to arrive at a valid final method.
- **2026-10-30 (continued) -- Phase 3 kickoff discussion; one new plan item
  added (3.8.1) before any Phase 3 code was written.** At the start of
  this session, the user asked two clarifying questions that were
  important enough to resolve explicitly before starting TDD, rather than
  assuming an answer:
  1. **"Is Phase 3 only about the preview-while-still-on-the-instrument
     step?"** Answered by reading the actual current `cli.py`/`qc.py`
     code (not just the plan prose): NO -- that step is `lmd-preview-qc`
     (Section 2.9), already built in Phase 2. Phase 3 is the QC layer that
     gates the MAIN `lmd-register` entry point (2.7) -- the run that
     happens AFTER the sample is remounted on the LMD and fiducials are
     freshly re-measured there. Confirmed directly from `run_registration`
     (cli.py) that it currently has NO QC gating at all (an explicit
     comment in the function's own docstring says so), and per Section
     3.6's acceptance criteria, Phase 3 must make it unconditionally
     refuse to write output on any failing check.
  2. **"The preview happens before remounting -- doesn't it need to give
     the user actionable output to fix problems before moving back to the
     LMD? And is Phase 3 redundant with Phase 1, or just where Phase 1's
     functions get used?"** Both answered by reading the actual code:
     - `run_preview_qc` (cli.py, already built in 2.9) DOES already return
       a human-readable report string, printed by `preview_main` -- so
       actionable pre-remount output already exists today. BUT Section
       2.9's own text says this report should use "the same Markdown/
       terminal format as the main QC report (3.8)" -- which could not be
       built during Phase 2 since `reporting.py`/`plotting.py` didn't
       exist yet. `run_preview_qc` currently hand-assembles a plain-text
       string instead. This is a real, previously-untracked gap -- neither
       the Phase 3 task list (Section 4.4) nor PROGRESS.md's own "NEXT"
       notes called out upgrading the preview report as its own step.
       **Action taken**: added a NEW plan item, Section 4.4's **3.8.1**
       ("Upgrade `lmd-preview-qc` to use the new Markdown/plot reporting"),
       inserted between 3.8 and 3.9 (no renumbering of existing items) to
       close this gap once 3.7/3.8 exist. Mirrored into this file's Phase 3
       checklist above.
     - Phase 3 is NOT redundant with Phase 1 -- confirmed directly by
       reading `run_registration`'s actual call list: it calls
       `fit_affine_transform`/`apply_transform` (Phase 1) but currently
       NEVER calls `compute_residuals`, `leave_one_out_cv`, or anything
       that judges `scale`/`rotation`/`shear`/bounds/collinearity against
       a threshold. Phase 1 built the pure MATH (numbers in, numbers out,
       no judgment); Phase 3's job is (a) wrapping each already-built
       computation in pass/warn/fail judgment against a configurable
       threshold (`CheckResult`), and (b) literally being the point where
       `run_registration` gets edited to start CALLING that Phase 1 math
       in the live CLI path for the first time -- today only the test
       suite exercises `compute_residuals`/`leave_one_out_cv` directly;
       the real end-to-end tool never does.
  **No code was written in this entry** -- this is a pure planning/
  clarification note, written BEFORE the first Phase 3 test. The plan
  document (Section 4.4, new item 3.8.1) and this file's Phase 3 checklist
  were both updated as part of this discussion. Full suite unchanged at
  158/158 (no code touched).
- **2026-10-30 (continued) -- item 3.1 (`check_residuals` + `CheckResult`)
  implemented.** Before writing any code, a real signature conflict in
  the plan itself was surfaced and resolved via explicit discussion
  (prompted by the user asking for a plain-language explanation, then
  independently suggesting comparing against how `check_loo_cv`/
  `leave_one_out_cv` (3.2) already handles the same kind of problem --
  which turned out to be exactly the right precedent and settled the
  question cleanly): the plan's literal `check_residuals(per_point_residuals,
  rms, config)` signature cannot, by itself, support the plan's own
  instruction to "refit the transform excluding that fiducial" to find a
  single outlier, since a bare residuals dict carries no raw point
  coordinates to refit with. Resolved by making `check_residuals` a PURE
  judgment function that takes an ALREADY-COMPUTED `outlier_name` (from
  `find_residual_outlier`, already built in 2.9) as a 4th argument --
  mirroring how `check_loo_cv` (3.2, not yet built) will take an
  already-computed `LooCvResult` rather than calling
  `leave_one_out_cv` itself. No raw Point lists, no refitting, inside
  `check_residuals` itself.
  **Implementation** (qc.py, appended after `find_residual_outlier`):
  `CheckResult` (NamedTuple: `passed: bool`, `severity: str`,
  `message: str`, `details: dict`) -- the shared result type EVERY Section
  3.1-3.5 check will return. `severity` is a STATIC property of which
  check this is (does failure here hard-block output, or just warn?), NOT
  a restatement of the current `passed` value -- `check_residuals` always
  reports `severity="fail"` (an excessive/localized residual is a
  serious, blocking problem per Section 3.6), exactly mirroring how
  3.1.1's (not yet built) zero-target check will always report
  `severity="warn"` regardless of outcome. `check_residuals(per_point_residuals,
  rms, config, outlier_name) -> CheckResult`: three distinct outcomes,
  per the plan's own text distinguishing "one bad fiducial" from
  "generally bad fit" -- (1) RMS within `config["residual_rms_threshold"]`
  AND no outlier -> passed=True; (2) outlier_name is not None -> ALWAYS
  passed=False and named in the message, regardless of whether the
  overall RMS still looks acceptable (a localized bad fiducial is a real
  problem even if it doesn't move the average much at N=5); (3) RMS
  exceeds threshold but outlier_name is None -> passed=False with
  "generally bad fit" wording, no fiducial blamed by name.
  **6 new tests** in tests/test_qc.py (1 `CheckResult` field-shape test +
  5 `check_residuals` branch tests: clean pass, outlier-named-failure,
  outlier-fails-even-with-acceptable-RMS [proving the two gates are
  independent], generally-bad-fit-no-outlier, and a dedicated
  severity-is-always-"fail"-regardless-of-passed test). A detailed
  design-note block was added to tests/test_qc.py's own module docstring
  (not just this file) explaining the signature decision, specifically so
  a future reader hits the reasoning immediately next to the tests
  themselves, not only in this progress log.
  **Full suite: 164/164 passing** (158 + 6); `black .` reformatted
  tests/test_qc.py only (the new test block's initial formatting didn't
  match black's style), re-verified green after formatting.
  **NEXT: item 3.1.1** (`check_zero_targets`) -- the plan's simplest
  remaining Phase 3 item (a single `len(targets) == 0` check, always
  `severity="warn"`), good next TDD unit before 3.2's `check_loo_cv`.
- **2026-10-30 (continued) -- item 3.1.1 (`check_zero_targets`)
  implemented.** Straightforward, single-TDD-cycle item per the plan:
  `check_zero_targets(targets: list[Point]) -> CheckResult` added to
  qc.py, appended after `check_residuals`. ALWAYS `severity="warn"` --
  regardless of whether `len(targets) == 0` triggers or not -- since a
  calibration-only run (fiducials only, no targets/ROIs) is a legitimate,
  intentional use case per the plan's own text, not an error. This is the
  direct mirror-image of `check_residuals`' always-`severity="fail"`
  design from the immediately preceding item: `severity` is a static
  property of the CHECK's category (does failure here ever hard-block
  output, or only warn?), confirmed again here for the "warn"-category
  side of that same design principle. 3 new tests in tests/test_qc.py
  (empty-list warns, non-empty-list passes, and a dedicated
  severity-is-always-"warn"-regardless-of-outcome test, mirroring
  check_residuals' equivalent always-"fail" test). Full suite: 167/167
  passing (164 + 3); `black .` reformatted tests/test_qc.py only,
  re-verified green.
  **NEXT: item 3.2** (`check_loo_cv`) -- wires the already-built
  `leave_one_out_cv` (Phase 1, item 1.8) into a `CheckResult`, comparing
  the center-point LOO error against `tolerance_fraction * target_radius`
  (per the operator-supplied `--target-radius`, not a fixed config
  threshold). Per this same session's design-note precedent (see the 3.1
  entry above), `check_loo_cv` should take an ALREADY-COMPUTED
  `LooCvResult` as input (not raw points) -- `leave_one_out_cv` itself
  does the heavy refitting work, exactly the precedent used to resolve
  `check_residuals`' signature. Must also include the plan's required
  "deliberately conservative/pessimistic estimate" caveat text in the
  check's message (Section 3.2's own acceptance criteria explicitly test
  for this wording being present).
- **2026-10-30 (continued) -- item 3.2 (`check_loo_cv`) implemented.**
  Unlike 3.1's `check_residuals` (which required resolving a real
  signature conflict first), this item had NO open design question --
  the plan's own text for 3.2 already specifies exactly the
  pure-judgment-function split that was later adopted BY ANALOGY for
  `check_residuals`. `check_loo_cv(loo_result, target_radius,
  tolerance_fraction) -> CheckResult` added to qc.py, appended after
  `check_zero_targets`: takes an already-computed `LooCvResult` (Phase
  1's `leave_one_out_cv`), compares `center_point_error` against
  `tolerance_fraction * target_radius` using a STRICT `>` comparison
  (exactly-at-threshold passes -- the plan's own wording is "exceeds").
  Always `severity="fail"` (mirrors `check_residuals`). The message
  ALWAYS includes the plan-required "deliberately conservative
  (pessimistic) estimate" caveat text, in BOTH the pass and fail cases
  (Section 3.2's acceptance criteria explicitly require this wording to
  be present, tested directly by searching for "conservative" in the
  message for both a passing and a failing `LooCvResult`).
  **7 new tests** in tests/test_qc.py: basic pass/fail, an explicit
  exactly-at-threshold-passes boundary test (confirms the strict `>`
  decision), a `tolerance_fraction`-scaling test (confirms the threshold
  is `tolerance_fraction * target_radius`, not `target_radius` alone),
  the caveat-text-present test (both outcomes), a
  severity-always-"fail" test, and -- per this session's established
  pattern of confirming cross-function compatibility, not just each
  function in isolation -- an end-to-end test that calls the REAL
  `leave_one_out_cv` (not a hand-built `LooCvResult`) on the real m0-m4
  constellation and feeds its actual output directly into
  `check_loo_cv`, confirming the two functions' data shapes are genuinely
  compatible right now (this specific wiring -- `leave_one_out_cv` feeding
  `check_loo_cv` inside `run_registration` -- is still Section 3.6's job
  to actually perform; this test only confirms the function signatures
  themselves already line up).
  **Full suite: 174/174 passing** (167 + 7); `black .` reformatted
  tests/test_qc.py only, re-verified green.
  **NEXT: item 3.3** (`check_transform_sanity`) -- judges the already-
  fitted `TransformResult`'s `scale`/`rotation`/`shear` fields against
  config-supplied sanity ranges, and reports `flip_detected` as
  informational, escalating to a warning only when it disagrees with
  `config["expected_flip"]` (Section 1.2.1/2.1). This is naturally a PURE
  judgment function over an already-computed `TransformResult` -- no new
  design-split question expected here, since `TransformResult` is already
  a plain NamedTuple with the needed fields, not something requiring a
  separate "heavy computation" step the way outlier-finding or LOO-CV do.
- **2026-10-30 (continued) -- item 3.3 implemented, but the prediction in
  the entry immediately above ("no new design-split question expected
  here") turned out to be WRONG -- a real, different kind of design
  question surfaced and was resolved via explicit user discussion before
  any code was written.** Unlike 3.1's split (a signature/data-shape
  conflict) or 3.2 (no conflict at all), 3.3's issue was a SEVERITY
  conflict: the plan's single-function design covers two genuinely
  different problems with two different, PLAN-SPECIFIED FIXED severities
  -- scale/rotation/shear range violations are described as a serious
  problem (consistent with 3.1/3.2's "fail" category), while a flip-vs-
  expected_flip mismatch is explicitly described as escalating only to a
  warning. A single `CheckResult` can only carry one severity, and this
  module's established pattern (every check so far) treats severity as a
  STATIC property of which check a function IS, not something that
  changes based on what it happens to find on a given call. Making
  severity depend on which sub-condition fired would have been a new,
  inconsistent precedent.
  **User's question-driven process, notable for this session:** rather
  than immediately picking an option, the user first asked for the
  tradeoff to be re-explained in plain, non-technical language (the first
  explanation used terms like "signature"/"severity" without grounding
  them), then asked THREE genuinely clarifying questions before deciding
  anything: (1) does this check actually consult the YAML config to know
  what's "expected" for a given instrument -- confirmed yes, via the
  already-established `expected_flip` config mechanism (Section 1.2.1/
  1.2.2); (2) how could a rotation be "unbelievable" at all, and what are
  the actual criteria -- answered honestly: the code has NO built-in
  physics knowledge, it purely compares the fitted value against whatever
  `rotation_range`/`scale_range`/`shear_range` a human configured; (3)
  this led directly to discovering and disclosing, UNPROMPTED by the
  user's original question, that the example config's own
  `rotation_range: [-180, 180]` is a literal no-op (it spans the entire
  mathematically possible range of a 2D rotation, so nothing can ever
  fall outside it) -- a real, previously-undocumented gap found only
  because the user kept asking "how, concretely, does this work" instead
  of accepting a general description.
  **Decision**: user explicitly said "I don't care if we split it into
  two checks" -- confirmed as approval for Option B (two functions).
  **Implementation**: `check_transform_sanity(transform, config) ->
  CheckResult` (scale/rotation/shear only, always `severity="fail"`) and
  `check_flip_expectation(transform, config) -> CheckResult` (flip vs.
  `config["expected_flip"]`, always `severity="warn"`) -- both appended
  to qc.py after `check_loo_cv`. **A second, independent implementation
  detail surfaced and was resolved while reading the actual code (not
  guessed at)**: `TransformResult.rotation`/`.shear` are documented in
  `core.py` as being in RADIANS, but the config schema (plan Section 2.1,
  `config/qc_thresholds.example.yaml`) documents `rotation_range`/
  `shear_range` in DEGREES -- confirmed by directly reading both
  docstrings side-by-side before writing any comparison logic.
  `check_transform_sanity` converts via `math.degrees()` before
  comparing; a DEDICATED test
  (`test_check_transform_sanity_converts_radians_to_degrees_before_comparing`)
  uses a rotation value specifically chosen to PASS if compared as raw
  radians against a tight degree-based range but correctly FAIL once
  properly converted -- proving real unit conversion is happening, not
  just "looks right" on an ambiguous case.
  **Plan and config documentation updated per the discussion**: plan
  Section 4.4 item 3.3 rewritten with the full design-correction note
  (split rationale + the rotation_range no-op finding); `config/
  qc_thresholds.example.yaml` given an explicit multi-line warning
  comment directly above `rotation_range` explaining it currently cannot
  fail and must be narrowed to the real instrument's expected mounting
  tolerance before use.
  **8 new tests** in tests/test_qc.py: `check_transform_sanity`
  normal-pass, units-mismatch-scale-fails (~1000x scale, naming "units"
  in the message), excessive-shear-fails, the radians-to-degrees
  conversion test described above, and a severity-always-"fail" test;
  `check_flip_expectation` flip-matches-passes (tested both
  False-vs-False and True-vs-True/expected_flip=true cases in one test),
  flip-disagrees-fails, and a severity-always-"warn" test.
  **Full suite: 182/182 passing** (174 + 8); `black .` reformatted
  tests/test_qc.py only, re-verified green.
  **Process lesson reinforced**: this is the second time this session
  (after 3.1's signature conflict) that a plan item's literal text didn't
  survive first contact with this module's own established conventions --
  reinforcing that each new check should be checked against the PATTERN
  already set by prior checks, not just implemented from the plan's prose
  in isolation. It's also a concrete example of how a user's insistence
  on concrete, plain-language "how does this actually work, what are the
  real criteria" questions surfaced a real, independent documentation gap
  (the rotation_range no-op) that would NOT have been found by simply
  answering the original severity-split question alone.
  **NEXT: item 3.4** (`check_geometry_degeneracy`) -- computes a
  collinearity/condition-number measure from the fiducial point set
  BEFORE fitting, flagging fragile/near-collinear or clustered
  configurations against `config.max_condition_number`. Likely a PURE
  judgment-plus-computation function over raw fiducial Point lists (the
  condition-number computation itself is cheap/direct from coordinates,
  unlike outlier-finding or LOO-CV's refitting -- probably does not need
  the same heavy/pure split as 3.1/3.2). Worth confirming against
  `np.linalg.cond` or an equivalent on the design matrix, consistent with
  the plan's own suggested approach, before implementing.
- **2026-10-30 (continued) -- item 3.4 implemented, but with a REAL BUG
  found and fixed through direct, persistent user questioning -- the user
  caught something the implementer did not, twice in a row, by refusing
  to accept vague explanations and insisting on concrete numbers and
  plain language.** This is one of the more important interactive-
  debugging episodes in this project's history and is documented here in
  full detail for that reason.
  **What happened, step by step:**
  1. First implementation attempt built `check_geometry_degeneracy`
     exactly as described in the plan's prose: a design matrix straight
     from each fiducial's RAW (x, y) coordinates (two rows per point:
     `[x,y,1,0,0,0]` and `[0,0,0,x,y,1]`), condition number via
     `np.linalg.cond`, compared against `config["max_condition_number"]`.
     The test suite's "well-spread real constellation should PASS" test
     (using the real m0-m4 fixture, the exact same fixture used
     throughout this session as the project's one real example of a
     known-good layout) FAILED: the computed condition number came out
     to ~6.07 million against the shipped default threshold of 1.0e6.
  2. The implementer initially framed this to the user as "a real,
     reproducible property of this constellation" and asked how to
     proceed (e.g. raise the threshold) -- effectively proposing to
     adjust the THRESHOLD to accommodate what was actually a bug in the
     CHECK itself. The user's response, verbatim in spirit: "I don't know
     what you're talking about or why it matters" -- a direct, correct
     refusal to accept an unexplained technical claim.
  3. Asked to re-explain in plain language, the implementer did so (what
     a condition number intuitively means: "how wobbly/fragile a fit
     is"), and proposed three options for reconciling the test with the
     shipped default. The user asked a DIFFERENT, sharper question
     instead of picking an option: "this constellation is chiral and has
     no problem with collinearity -- whatever you're using to assess it
     is WRONG." This was a direct challenge to the IMPLEMENTATION's
     correctness, not a request to adjust a threshold -- and the user was
     right to make that distinction.
  4. Rather than continuing to argue the number was correct, the
     implementer ran a direct numeric comparison (raw vs. centered vs.
     centered+scaled coordinates) and found the TRUE root cause
     immediately: raw LMD stage coordinates are large absolute offsets
     from the stage's own origin (e.g. ~130,000 micrometers for this real
     sample) that have NOTHING to do with the constellation's actual
     relative shape. Mixing these large raw values into the SAME design
     matrix alongside a column of constant 1's (needed for the affine
     translation term) creates an enormous, ARTIFICIAL scale disparity
     between matrix columns -- this inflates the condition number by
     orders of magnitude as a pure artifact of WHERE the slide happens to
     sit on the stage, not any real property of the fiducials' shape.
     Centering the coordinates on their own centroid first (a standard,
     correct practice for this exact kind of numerical-conditioning
     computation) dropped the condition number from ~6.07 million to
     ~3,670 -- confirming the user's instinct was correct and the ORIGINAL
     IMPLEMENTATION had the bug, not the threshold or the constellation.
  5. The user THEN asked a second, equally important design question,
     unprompted by any specific implementation detail: "why does this
     check matter at all if the other checks already passed? This feels
     like something you'd only need before you even designed the
     constellation." The implementer's first answer (hypothetically,
     "the 2.6 missing-fiducial rescue could produce a different, possibly
     worse-conditioned 4-point subset") was explicitly challenged by the
     user a THIRD time: "you can just test that right now, you don't have
     to guess -- we've already built leave-one-out, just check all 5
     single-fiducial-exclusion cases directly." This was, again, the user
     correctly refusing to accept a hypothetical answer where a concrete,
     checkable one was available using tools already in hand.
  6. Ran the direct computation: excluding ANY single one of the real
     m0-m4 fiducials (all 5 cases) keeps the condition number in the
     ~3,770-4,050 range -- indistinguishable, in practical terms, from the
     full 5-point value of ~3,670. This CONFIRMED, with real numbers
     rather than a hypothetical, that the real production constellation
     has no meaningful conditioning fragility in ANY of its realistic
     single-fiducial-missing variants either.
  **Final resolution**: fixed `check_geometry_degeneracy` to center
  fiducial coordinates on their own centroid before building the design
  matrix (the real, correct fix -- not a threshold adjustment, which
  would have papered over a genuine implementation bug). Kept the check
  in the codebase per the plan, but its docstring and the plan document
  (Section 4.4, item 3.4) now BOTH explicitly document, with the exact
  numbers derived above, that this check is NOT expected to ever
  meaningfully fire for the current production constellation design --
  it is kept as a cheap, always-on safety net against a FUTURE
  constellation redesign or a corrupted/wrong input, not because the
  current 5-point design is itself suspected of any real fragility.
  **2 new tests added specifically targeting what was just learned** (in
  addition to the original collinear/clustered/well-spread/severity
  tests): `test_check_geometry_degeneracy_is_invariant_to_absolute_stage_position`
  (translates the whole real constellation by a large arbitrary offset,
  e.g. +1,000,000/-500,000 micrometers, and confirms the computed
  condition number is UNCHANGED -- this is the exact regression test that
  would have caught the original bug immediately had it existed first)
  and `test_check_geometry_degeneracy_missing_any_single_fiducial_still_passes`
  (loops over all 5 single-fiducial exclusions of the real constellation
  and confirms every single one passes -- directly encodes the numeric
  finding from step 6 above as a permanent regression test, not just a
  one-time manual check). **6 tests total** for this item. Full suite:
  188/188 passing; `black .` reformatted test_qc.py only, re-verified
  green.
  **Process lesson, explicitly reinforced by this exchange, arguably the
  most important one logged in this file so far**: the user demonstrated,
  three separate times in one short exchange, the value of refusing to
  accept an unexplained or hypothetical technical claim and instead
  demanding either plain-language grounding or a concrete, directly-
  computed number. Every one of those challenges ("I don't understand
  why this matters," "this constellation has no collinearity problem,
  your assessment is wrong," "don't guess about the missing-fiducial
  case, just compute it") led directly to catching a REAL bug that would
  otherwise have shipped with an incorrect design-matrix formulation,
  silently fragile for ANY future real instrument data with large
  absolute stage coordinates (which is to say: all of them). This is a
  stronger, more direct illustration of the project's "fail loudly, never
  silently" philosophy being applied to the DEVELOPMENT PROCESS itself,
  not just the shipped code's own error handling.
  **NEXT: item 3.5** (`check_bounds`) -- per the REDESIGNED Section 3.5
  (already superseded during Phase 1, see the 2026-10-20 Notes entry
  above), computes the convex hull of the FITTED LMD fiducial positions,
  expands it by `config.bounds_expansion_factor` around its centroid, and
  flags any transformed target falling outside that expanded region, by
  name. Will likely need a convex-hull utility (e.g. `scipy.spatial.ConvexHull`
  or an equivalent point-in-polygon test) -- check what's already
  available in the pinned environment before adding a new dependency.
- **2026-10-30 (continued) -- item 3.5 (`check_bounds`) implemented, after
  a genuinely useful CONCEPTUAL discussion (not a bug hunt this time) that
  the user insisted on before any code was written.** Unlike 3.3/3.4
  (which surfaced real design/implementation bugs), this discussion
  surfaced no bug -- it was the user systematically building up a correct
  mental model of what this check actually does and why, refusing to
  accept hand-wavy explanations at each step, which is recorded here
  because it's a good model for how future sessions should approach any
  new check before implementing it.
  **The conversation, step by step:**
  1. Before any code, the implementer flagged a real, legitimate
     dependency question: `scipy` (needed for convex-hull computation) is
     already present in the pinned environment, but only TRANSITIVELY
     (as a dependency of scikit-image) -- not explicitly declared, which
     violates this project's own "explicit, reviewed dependencies"
     convention (plan Section 2.2). Asked the user how to proceed rather
     than silently either adding it or avoiding it.
  2. The user didn't answer that question yet -- instead asked what a
     "convex hull" even IS and why it matters for this check, in plain
     language. The implementer explained it as a rubber-band-stretched-
     around-the-points analogy, and explained the check's PURPOSE: after
     fitting, does the final computed target position land somewhere
     physically sensible near the real fiducial constellation, or
     somewhere nonsensically far away (a final "does the end result make
     physical sense" sanity gate, independent of whether the math
     technically succeeded).
  3. The user then asked a sharper, more specific follow-up: "is there no
     way to trust the transform for points just outside the hull? What
     about a point close to the border but just outside?" -- correctly
     intuiting that a hard cutoff at the exact hull boundary would be an
     odd design choice. The implementer confirmed: the fitted affine
     transform itself doesn't become mathematically less valid the
     instant a point crosses the hull boundary -- this check is about
     PHYSICAL PLAUSIBILITY (is this where a real dissection target should
     be), not mathematical validity of the transform. This is exactly WHY
     the design already includes an expansion factor rather than using
     the raw hull edge as a hard line.
  4. The user asked a final, concrete clarifying question: "will this
     test apply the buffer to the defined convex hull? What is the scale
     of the buffer?" -- again refusing to accept the expansion factor as
     an abstract concept without a concrete mechanism and magnitude. The
     implementer explained the exact mechanism (push each hull vertex
     outward from the hull's OWN centroid by the configured multiplier,
     e.g. 1.25x its original offset -- a proportional scale-up of the
     hull shape, not a fixed absolute margin added everywhere) and worked
     out the real-world scale using the actual m0-m4 constellation's
     dimensions (~8mm x 8.9mm footprint -> roughly 1-1.5mm of real margin
     at the default 1.25x factor, varying by location since it's a
     proportional, not uniform, expansion).
  5. ONLY after all of this was clearly understood did the user answer
     the original dependency question directly: use
     `scipy.spatial.ConvexHull`, and add `scipy` explicitly to
     `environment.yml` as a declared dependency (not left as an implicit
     transitive one).
  **Implementation**: `check_bounds(transformed_targets, lmd_fiducials,
  expansion_factor) -> CheckResult` added to qc.py. **Signature design
  note**: takes `expansion_factor` as a plain value (not a full `config`
  dict), mirroring `check_loo_cv`'s (3.2) `target_radius`/
  `tolerance_fraction` pattern of direct values rather than a config
  dict -- chosen by analogy to that existing precedent, not a new
  question requiring discussion. `_expand_hull_vertices` (private helper):
  computes the hull's own centroid, then returns
  `centroid + expansion_factor * (hull_points - centroid)` -- exactly the
  mechanism explained to the user above. Uses `scipy.spatial.ConvexHull`
  to get the real fiducial footprint's hull vertices, then
  `scipy.spatial.Delaunay` on the EXPANDED hull vertices for the actual
  point-in-polygon test (`find_simplex(point) >= 0` is the standard,
  robust way to test point-inside-convex-region membership via Delaunay
  triangulation). Always `severity="fail"`.
  **`scipy` added as an explicit dependency**: `environment.yml` (new
  line) and plan Section 2.2's dependency table (new row, with a note
  explaining it was already present transitively via scikit-image but is
  now declared explicitly per this project's own dependency-review
  convention).
  **4 new tests** in tests/test_qc.py, DELIBERATELY using a simple,
  hand-computable 4-corner square constellation ((0,0),(10,0),(10,10),
  (0,10), centroid (5,5)) rather than the real m0-m4 layout -- chosen
  specifically so the expanded hull's exact boundary could be verified by
  hand arithmetic (e.g. corner (0,0) at offset (-5,-5) from centroid moves
  to (5,5) + 1.25*(-5,-5) = (-1.25,-1.25) under the default 1.25x
  expansion), rather than relying on the real constellation's more
  complex, less hand-verifiable irregular quadrilateral for the exact-
  boundary tests. Tests: all-targets-within-expanded-hull-passes
  (including a point inside the ORIGINAL hull and a point inside only the
  EXPANDED hull, both passing); a target outside the expanded hull fails
  and is named correctly in the message (while a passing target's name is
  confirmed ABSENT from the failure message, proving only the actual
  out-of-bounds point is named); a test confirming the SAME target
  coordinates pass for a larger constellation and fail for a smaller one
  (directly verifying the check uses the ACTUAL per-run fitted fiducial
  positions, not a fixed box); and a severity-always-"fail" test.
  **Full suite: 192/192 passing** (188 + 4) -- passed on the FIRST
  implementation attempt, no bugs found this time (unlike 3.3's units
  conversion and 3.4's centering bug) -- likely because the conceptual
  groundwork from the user's questions above meant the implementation
  plan was already fully correct before any code was written. `black .`
  reformatted qc.py only this time (not test_qc.py), re-verified green.
  **Process lesson reinforced, distinct from the 3.3/3.4 lessons**: not
  every round of user questioning is bug-hunting -- sometimes (as here)
  it's legitimate, valuable CONCEPT-BUILDING before implementation, and
  the eventual question-free, first-try-green implementation is itself
  evidence that this up-front conceptual rigor paid off, not that the
  questioning was unnecessary.
  **NEXT: item 3.6** (`run_qc_checks` -- QC aggregation & enforcement) --
  per the plan, aggregates ALL checks built so far (3.1, 3.1.1, 3.2, 3.3's
  two functions, 3.4, 3.5) plus the Phase 1 correspondence warnings and
  the Section 2.6 measured-vs-intended result into one `QCResult`
  (overall_passed, checks: list[CheckResult], accuracy_estimate). Any
  severity="fail" check with passed=False must set overall_passed=False.
  This is also where `run_registration` (cli.py) will finally be WIRED to
  actually CALL all of these checks and the Phase 1 math they depend on
  (compute_residuals, leave_one_out_cv, etc.) for the first time in the
  live CLI path, and unconditionally refuse to write output when
  overall_passed=False -- no override of any kind, consistent with this
  project's "fail hard, fail fast" principle already established
  throughout Phase 2.
- **2026-10-30 (continued) -- item 3.1.2 (`check_target_radius_fit`)
  ADDED mid-session, surfacing a real, previously-unaddressed gap in the
  plan's own design, found through direct user pushback during item 3.6's
  design kickoff -- not a bug, but a genuine missing piece of the QC
  design.** Full story:
  1. While discussing `run_qc_checks`'s design, the implementer proposed
     using `check_loo_cv`'s center-point error as the sole
     `QCResult.accuracy_estimate` ("headline" accuracy number), since it's
     the only number the plan explicitly calls out that way.
  2. The user pushed back directly: "why is leave-one-out the best
     measure of accuracy? ... the thing I really want to know is when I
     fit these things, am I going to hit a target within the radius of
     the target? I don't know that leave-one-out is providing the best
     estimate of that." This correctly identified that LOO-CV answers a
     DIFFERENT, more conservative/theoretical question (how well does a
     4-point fit predict a held-out 5th point) than the one the user
     actually cares about operationally (how well does the REAL,
     production 5-point fit land on real targets).
  3. Rather than asserting an answer, the implementer verified this
     numerically on the real m0-m4 constellation (synthetic illustrative
     noise, 2000 trials): full-fit RMS at the fiducials averaged ~2.53
     units; LOO-CV center-point error averaged ~4.41 units -- a ~1.7x
     gap, confirming these are genuinely DIFFERENT quantities, not
     redundant restatements of the same thing. This also surfaced a real
     design gap: the plan NEVER compared the full-fit RMS against
     `--target-radius` anywhere -- only LOO-CV was ever compared to it,
     even though the full-fit RMS is the more direct, realistic answer to
     "how well will the production fit actually do."
  4. Asked how to resolve this, the user's direction was explicit and
     important: ADD a new check comparing full-fit RMS to target radius,
     do NOT replace LOO-CV with it or pick one over the other -- "both of
     these numbers are important for understanding accuracy, we should
     not select just one." This reframes `QCResult.accuracy_estimate`
     (still to be finalized when 3.6 itself is implemented) as needing to
     report BOTH numbers, not a single collapsed value.
  **Action taken**: added NEW plan item **3.1.2**
  (`check_target_radius_fit`), inserted between 3.1.1 and 3.2 (no
  renumbering of existing items). Implemented
  `check_target_radius_fit(rms, target_radius, tolerance_fraction) ->
  CheckResult` in qc.py -- deliberately mirrors `check_loo_cv`'s exact
  signature style (pure judgment function, strict `>` comparison,
  `tolerance_fraction * target_radius` threshold, always
  `severity="fail"`) rather than inventing a new pattern. A dedicated
  test (`test_check_target_radius_fit_is_a_separate_gate_from_check_residuals`)
  confirms this check and `check_residuals` (3.1) can reach OPPOSITE
  verdicts on the SAME `rms` value, proving they are genuinely
  independent gates comparing against different thresholds (a fixed
  config value vs. the operator-supplied target radius), not duplicates.
  **6 new tests**, full suite: 198/198 passing (192 + 6); `black .`
  reformatted test_qc.py only, re-verified green.
  **Process lesson, distinct from the 3.3/3.4 bug-hunting lessons and the
  3.5 concept-building lesson**: this is a THIRD distinct kind of value
  user questioning provided in this session -- not finding an
  implementation bug, not building shared understanding of an already-
  planned check, but identifying a genuine GAP in what the plan asked for
  in the first place, by questioning whether the existing design choice
  (LOO-CV as sole accuracy headline) actually answered the real
  operational question an operator would ask. This came from the user
  applying hands-on domain reasoning ("what do I actually want to know
  when I go to cut this slide") rather than just reviewing the plan's own
  stated acceptance criteria, which never flagged this gap on their own.
  **NEXT: item 3.6 proper** (`run_qc_checks` aggregation + wiring into
  `run_registration`) -- now informed by this addition: `QCResult`'s
  `accuracy_estimate` field design (finalize exact shape test-first, but
  expected to carry BOTH the full-fit RMS and the LOO-CV center-point
  error, not a single collapsed number) and `run_qc_checks` must call
  BOTH `check_target_radius_fit` and `check_loo_cv`, surfacing both
  results independently in the aggregated `checks` list.
- **2026-10-30 (continued) -- item 3.6 proper (`QCResult` + `run_qc_checks`
  + wiring into `run_registration`) implemented, after TWO rounds of
  design clarification the user insisted on before accepting a plan --
  neither surfaced a code bug, but both materially shaped the final
  design.** Full story:

  **Round 1 -- `accuracy_estimate` shape.** Proposed using `check_loo_cv`'s
  center-point error alone as `QCResult.accuracy_estimate` (the only
  number the plan's original prose called "headline"). Immediately
  corrected against item 3.1.2's just-finished decision: it must be a
  labeled dict carrying BOTH `full_fit_rms` and `loo_cv_center_error`,
  never a single collapsed value -- this was already settled in 3.1.2,
  not a new discussion, just a reminder to actually apply it here.

  **Round 2 -- correspondence_warnings/measured_vs_intended_result
  "pass-through" design, the more substantive discussion.** Explained
  (ini­tially too tersely) that these two items would be surfaced in
  `run_qc_checks`'s report "as always passing, since their producing
  functions already raise on real failure." The user pushed back hard
  and correctly: "that seems like it's going against the fail-hard-
  fail-fast motto... no silent failures." This was the right instinct to
  push on, and required a full, concrete walkthrough (not just a
  restatement) to resolve: the implementer traced the ACTUAL call
  sequence step-by-step (parse -> resolve_fiducial_correspondence
  [raises immediately on real failure] -> compare_measured_vs_intended
  [raises immediately on real failure] -> fit -> run_qc_checks) to show
  that by construction, a real failure in either of those two steps
  ALREADY halts the program loudly, long before `run_qc_checks` is ever
  reached -- so there is no new silent-failure path being introduced;
  the only live question was whether to additionally echo their
  (necessarily successful) outcome into the final report for
  transparency. User explicitly confirmed this resolved the concern and
  approved: "yes that's clear now -- still show them in the report for
  transparency."

  **Implementation** (qc.py, appended after `check_bounds`): `QCResult`
  (NamedTuple: `overall_passed: bool`, `checks: list[CheckResult]`,
  `accuracy_estimate: dict`). `run_qc_checks(resolved_candidates,
  lmd_fiducials, transform, transformed_targets, target_radius,
  resolved_config, correspondence_warnings, measured_vs_intended_result)
  -> QCResult` -- a PURE WIRING function: calls `compute_residuals` +
  `find_residual_outlier` + `leave_one_out_cv` (all already-built) to
  produce the raw numbers, then calls all 7 already-built check functions
  with those numbers, exactly as each is already built and tested. No new
  matching/fitting logic introduced anywhere in this function.
  **A real bug WAS found here, caught by running the tests rather than
  by discussion**: `compute_residuals` returns `per_point_residuals` as a
  plain `list[float]` (positional, matching `lmd_fiducials` order), but
  `check_residuals` expects a `dict[name, float]` -- the first test run
  crashed with `TypeError: object is not iterable` inside
  `dict(per_point_residuals)`. Fixed by building
  `{lmd_fiducials[i].name: per_point_residuals_list[i] for i in
  range(len(lmd_fiducials))}` before calling `check_residuals` --
  confirmed this is a genuine data-shape mismatch between two already-
  independently-tested functions, not a new design question, so resolved
  directly without further discussion.
  `overall_passed = all(not (c.severity == "fail" and not c.passed) for c
  in checks)`.

  **CLI wiring** (cli.py's `run_registration`): captured
  `compare_measured_vs_intended`'s previously-discarded return value as
  `comparison_result` (it was being called for its side-effect/raise
  behavior only before; now its `ComparisonResult` is actually needed by
  `run_qc_checks`). Inserted the `run_qc_checks(...)` call immediately
  after `apply_transform` (targets), BEFORE any of the writer-metadata/
  `write_palmrobo` steps. On `overall_passed=False`, raises `RuntimeError`
  listing every failing check's message, joined; the function returns
  (and therefore writes nothing) before reaching `write_palmrobo` in that
  case. Docstring renumbered (steps 11-13) to describe the new QC gate
  explicitly.

  **Test updates**: `tests/test_cli.py`'s `_write_config` helper (used by
  nearly every existing CLI test) expanded to include every QC threshold
  key `run_qc_checks` now actually needs (`residual_rms_threshold`,
  `tolerance_fraction`, `scale_range`, `rotation_range`, `shear_range`,
  `expected_flip`, `max_condition_number`, `bounds_expansion_factor`) --
  all deliberately lenient/permissive values, since this helper is shared
  by many already-passing scenarios that should remain passing now that
  QC actually runs. Verified NUMERICALLY (not assumed) before writing
  any new test that the existing synthetic `generic_instrument.csv`
  fixture's small coordinate values (range ~8-30) produce a perfectly
  healthy condition number (~3.65) once centered -- confirming
  `check_geometry_degeneracy`'s 3.4 centering fix also correctly handles
  small synthetic test coordinates, not just large real LMD stage
  coordinates.

  **2 new tests** in tests/test_cli.py:
  `test_run_registration_blocks_output_when_qc_fails` (reuses the clean,
  already-passing 2.8 integration fixture pair, but overrides
  `residual_rms_threshold` to an impossible `0.0` -- guaranteed to fail
  `check_residuals` regardless of the otherwise-clean geometry -- confirms
  `RuntimeError` is raised and NO output file is written) and
  `test_run_registration_writes_output_when_qc_passes` (same scenario,
  lenient config -- a regression guard confirming wiring in QC didn't
  break the already-working integration path).
  **5 new tests** in tests/test_qc.py for `run_qc_checks` itself: an
  all-pass scenario (real `fit_affine_transform(_INTENDED, _INTENDED)` --
  trivially a perfect identity fit -- plus a clean hand-built
  `ComparisonResult`), `accuracy_estimate` contains both expected keys
  with `float` values, a deliberately-strict config blocks
  `overall_passed`, a check that distinguishing vocabulary from every
  check category actually appears in the aggregated messages (confirming
  all 7+ checks genuinely ran, not just some), and a test confirming
  `correspondence_warnings` text is actually surfaced in the report.

  **Full suite: 205/205 passing** (198 + 5 qc.py + 2 cli.py); `black .`
  reported no changes needed on the final pass (one intermediate
  reformat of qc.py during the TDD cycle, re-verified green after).

  **THIS COMPLETES ITEM 3.6 IN FULL** -- `run_registration` now actually
  calls ALL of Phase 1's residual/LOO-CV math and ALL of Phase 3's
  checks in the live CLI path for the first time (previously only the
  test suite exercised these functions directly), and unconditionally
  refuses to write output on any QC failure, with no override of any
  kind anywhere in the tool.

  **Process lesson, distinct from every other lesson logged this
  session**: Round 2 above is a case where the user's FIRST instinct
  ("this sounds like it violates our own stated principle") was
  reasonable to raise and worth taking seriously, but turned out, on
  careful tracing of the actual existing call sequence, to NOT indicate
  a real problem -- the existing code's control flow already fully
  satisfied the principle being invoked. The value of the exchange was
  not in finding a flaw, but in forcing a concrete, step-by-step
  justification ("here is EXACTLY why this is safe") rather than
  allowing an assertion ("trust me, this is fine") to stand unexamined.
  This is a useful complement to the 3.3/3.4 entries (where user
  pushback DID find real bugs) and the 3.5 entry (pure concept-building)
  -- sometimes the right outcome of pushback is a well-justified
  "no change needed," and that is a legitimate, valuable result of the
  process, not a wasted round of discussion.

  **NEXT: item 3.7** (plotting.py) -- scatter-plot the LMD-frame expected
  fiducial positions and the instrument-frame fiducials after applying the
  fitted transform, draw labeled residual vectors (arrows) connecting
  expected->predicted for each fiducial, label each point by name, save as
  PNG. Always generated for every run (not only on failure). `matplotlib`
  is already a pinned dependency (environment.yml, Phase 0) -- no new
  dependency expected.
- **2026-11-06 -- item 3.7 plot DESIGN finalized via an interactive,
  draft-PNG-based review session, BEFORE any plotting.py code was
  written.** Per explicit user direction at the session's start: this was
  an interactive back-and-forth, generating real draft PNGs into a
  dedicated scratch directory (`tmp_plot_drafts/`, already present as an
  empty placeholder from an earlier session with a `.gitkeep`) for the
  user's own visual review, round-by-round, refining each plot's design
  before moving to the next. **Critical process rule, stated explicitly
  and repeatedly by the user and followed throughout**: the agent must
  NEVER attempt to open/analyze/visually-inspect the generated .png files
  itself (via any image-reading tool) -- only the human operator reviews
  them. All reasoning about what a draft looks like is grounded in the
  KNOWN INPUT DATA fed into the plotting code (e.g. "m2 was perturbed by
  (500,-350)um, so its residual arrow should be large"), never in any
  attempted visual inspection of the output file itself.

  **Three distinct plot types were identified and designed, not one** --
  this was itself a correction to the plan's original Section 3.7 (which
  specified only `plot_fiducial_constellation`), surfaced directly by the
  user at the very start: "I want to make three different plots."

  **Plot #1 -- `plot_fiducial_constellation` (the "overview" plot).**
  Shows the LMD-frame expected (measured-at-LMD) fiducial positions and
  the instrument-frame fiducials after applying the fitted transform,
  overlaid with labeled residual-vector arrows (expected->predicted) and
  each point labeled by fiducial name (m0-m4). Two example draft PNGs were
  generated using the REAL core functions (`fit_affine_transform`,
  `apply_transform`, `compute_residuals`) and the real m0-m4 constellation
  geometry, not hand-faked pictures: a noise-free "perfect fit" case
  (residual ~0 everywhere) and an "imperfect fit" case (one fiducial's
  expected position deliberately perturbed). **Iteration history**: (1)
  the user's FIRST request for the imperfect-fit example used only a
  40um nudge on m2, which the user correctly flagged as "tiny, I can
  barely tell the difference" against the real constellation's
  ~8000x8900um footprint -- fixed by increasing the perturbation to
  (500,-350)um (several percent of the footprint, unmistakably visible at
  that scale); (2) the user requested the title be simplified to a fixed,
  non-scenario-specific "Overview of fiducial fit" (earlier drafts used
  descriptive titles like "Example 1: Perfect fit (synthetic, noise-free)"
  purely for the reviewer's benefit -- the user correctly identified these
  parenthetical scenario notes should NOT appear in a real production
  report, since a real run has no "synthetic/perfect-fit" concept); (3)
  the user requested axes be converted from micrometers to MILLIMETERS
  (the constellation's multi-mm physical footprint reads more naturally in
  mm than as 6-digit micrometer numbers) -- implemented as a pure
  display-time division by 1000 in the plotting code, with the underlying
  `Point.x/y` data remaining micrometers throughout (no change to any core
  math). Once satisfied, the user confirmed "Plot #1 (overview) is good."

  **Plot #2 -- `plot_residuals_vs_target_radius` (NEW function, not in the
  original plan at all).** Per the user's own description: "I want to
  plot just the residuals of the fitted fiducials... the axes [should be]
  delta X and delta Y... plotted relative to the 0,0 point... [which]
  should also show, for reference, the target radius range." This answers
  a genuinely different operator question than plot #1: not "where are my
  fiducials physically on the slide," but "how far off is my fit landing,
  relative to how forgiving my target size actually is." Implemented as a
  scatter of each fiducial's (predicted-expected) delta vector relative to
  a common origin, with a dashed reference circle at the operator-supplied
  `--target-radius` (15um in the draft example; a real per-run value in
  production) and an explicit origin marker. **Iteration history**: (1)
  the user asked for a scenario specifically exercising "4 fiducials
  including the center... all less than the target radius and... one
  fiducial that is two [times] larger than the target radius" -- built as
  a THIRD, hand-crafted (not fit-derived) example with exact deltas
  specified directly in code (not emergent from a real perturbation) so
  the magnitudes could be verified precisely via console output rather
  than visual inspection: m0=7.07um, m1=8.54um, m3=11.66um, m4=8.06um (all
  under 15um), m2=30.00um (exactly 2x) -- printed to the console
  explicitly so the exact numeric design could be confirmed independent of
  the image itself; (2) the user requested removing the per-point numeric
  residual label (e.g. "m1 (8.5um)") from the plot, since "those residuals
  can go into a table in the [Markdown] report" -- the plot's job is
  simplified to "which fiducials are inside vs. outside the tolerance
  circle, at a glance," with exact numbers deferred entirely to 3.8's
  report; (3) same production-title fix as plot #1 (fixed string "Fiducial
  fit residuals vs. target radius", no scenario-specific parenthetical
  text). A real matplotlib usage bug was also found and fixed during this
  plot's draft iteration (not user-reported, caught via the tool's own
  stderr warning): setting `ax.set_xlim`/`set_ylim` AFTER
  `ax.set_aspect("equal", adjustable="datalim")` caused matplotlib to
  silently override the requested limits ("Ignoring fixed y limits to
  fulfill fixed data aspect..."), which would have distorted the
  target-radius circle into an ellipse at non-square figure extents --
  fixed by setting limits FIRST, then `adjustable="box"` (not
  `"datalim"`), confirmed by the warning disappearing on the next run. The
  user confirmed "Plot #2 (residuals) is good" once this visual-distortion
  bug was gone and both direction's requests were satisfied.

  **Plot #3 -- `plot_targets_overview` (NEW function, not in the original
  plan at all).** Per the user's own description: unlike plot #1, this
  "won't look very much like the full constellation" plot -- it shows
  "just the 5 measured fiducials, not the transformed coordinates,"
  PLUS "the locations of the regions of interest," labeled "1,2,3,4 and
  so on based upon how they are ordered in the input file provided from
  the other instrument," with explicitly "no residual calculations for
  those regions of interest" (there is no independent ground-truth target
  position to compare against, unlike fiducials). This answers a third,
  distinct operator question: "given this fit, where will my actual
  dissection targets end up, physically, relative to the real fiducial
  constellation on the slide" -- a final, practical "does this look like a
  sane place to cut" sanity view. Implemented with the 5 measured LMD
  fiducials (labeled m0-m4) plus synthetic transformed target/ROI points
  (labeled numerically by instrument-file order, NOT by whatever name
  string the instrument file itself used for them), axes in millimeters
  (consistent with plot #1), no residual arrows/calculations drawn for any
  target. **Iteration history**: the user's only requested change was
  "put the region of interest number inside the symbol" without making
  "the symbols much bigger than they are right now" -- implemented by
  modestly increasing the triangle marker size (s=70 -> s=140, enough to
  legibly fit one centered digit, explicitly NOT a dramatic size increase)
  and rendering each number as white, bold, centered text directly inside
  its marker via a small negative y-offset (accounting for a "^" triangle
  marker's visual centroid sitting slightly above its (x,y) anchor point).
  The user confirmed "Good, this plot design is done" after this change.

  **A related design/workflow question was asked and answered before
  moving to implementation**: "can [the plots] be part of the .md output
  file?" -- confirmed yes, this is exactly how Section 3.8
  (`generate_qc_report`) was already designed: Markdown's standard image
  syntax (`![alt](relative/path.png)`) embeds a saved PNG directly, so
  once `plotting.py` saves the three PNGs to disk, `reporting.py` only
  needs to reference their relative paths in the generated `.md` file
  (both files living in the same output directory makes this a simple
  relative filename reference, not an absolute path).

  **Plan document updated accordingly, BEFORE any plotting.py code was
  written** (per explicit user direction: "update the plan and progress
  docs first, then begin TDD"): Section 4.4 item 3.7 rewritten in full
  with all three function signatures, their distinct purposes, and the
  specific design decisions above (mm vs. um axis choice per plot,
  fixed-vs-scenario-specific titles, no-magnitude-labels-on-plot-#2,
  numbers-inside-markers-on-plot-#3); Section 3.8 rewritten to accept a
  `plot_paths: dict[str, Path]` (keyed by a stable plot identifier, e.g.
  `{"overview":..., "residuals":..., "targets":...}`) instead of a single
  `plot_path`, and to specify a NEW per-fiducial residual table carrying
  the exact micrometer values deliberately omitted from plot #2; Section
  3.8.1 updated to reference "all three plots" instead of a single
  constellation plot, and to note `plot_targets_overview` is skipped (or
  rendered fiducials-only) when the preview instrument file has zero
  targets (Section 3.1.1's calibration-only-run case); Section 3 (repo
  structure)'s `plotting.py`/`reporting.py` module-responsibility summary
  line updated to mention three plot functions instead of one.

  **Four scratch files exist in `tmp_plot_drafts/` as of this entry, NONE
  of which are part of the shipped package** (all `*.png` outputs there
  are gitignored; the three `draft_*.py` scripts themselves are NOT
  gitignored and remain as a record of exactly how each example was
  constructed, in case useful as a reference while implementing the real
  `plotting.py`): `draft_constellation_plot.py` (plot #1),
  `draft_residual_plot.py` (plot #2), `draft_targets_plot.py` (plot #3).

  **No `plotting.py` code was written in this entry** -- this was a pure,
  interactive DESIGN session using throwaway draft scripts, exactly
  mirroring this project's established "numerically verify / concretely
  demonstrate before implementing" discipline (see the 3.4/3.5 entries
  above), but for VISUAL design review instead of numeric verification.
  Full suite unchanged at 205/205 (no package code touched).

  **NEXT: begin TDD implementation of the three finalized plot functions
  in `plotting.py`** (`plot_fiducial_constellation`,
  `plot_residuals_vs_target_radius`, `plot_targets_overview`), per the
  now-finalized Section 4.4 item 3.7 designs above -- one function at a
  time, write a failing test first (confirms the PNG is produced,
  non-empty, and structurally sane -- e.g. via `matplotlib`'s object
  introspection, NOT via any visual/pixel inspection, consistent with the
  project's "never examine the .png output files" rule), then implement,
  then move to the next. After all three are done, item 3.8
  (`generate_qc_report`) needs its `plot_paths` dict wiring and new
  per-fiducial residual table.
- **2026-11-06 (continued) -- item 3.7 IMPLEMENTED in full, all three plot
  functions, TDD, first implementation attempt green across the board.**
  Since the design itself was already fully finalized interactively in the
  immediately-preceding session (every function signature, axis unit,
  title string, and visual element had already been agreed via the
  draft-PNG review), this item involved essentially zero NEW design
  questions -- it was a direct, mechanical translation of the three
  `tmp_plot_drafts/draft_*.py` scripts' already-reviewed logic into real,
  tested `plotting.py` functions.

  **`tests/test_plotting.py` created** (7 tests, written first): 2 tests
  for `plot_fiducial_constellation` (produces a non-empty PNG; raises
  `ValueError` on mismatched `lmd_fiducials`/`predicted_fiducials`/
  `per_point_residuals` lengths), 3 for `plot_residuals_vs_target_radius`
  (produces a non-empty PNG; a dedicated test confirming the target-radius
  reference circle is rendered at the EXACT configured radius -- verified
  via a `plt.Circle`-constructor spy/monkeypatch capturing the `.radius`
  attribute at call time, NOT via any visual/pixel inspection of the saved
  image, consistent with the project's "never examine the .png output
  files" rule; raises on mismatched lengths), 2 for `plot_targets_overview`
  (produces a non-empty PNG with fiducials+targets; explicitly handles the
  zero-targets/calibration-only case, per Section 3.1.1, without raising).

  **`src/lmd_fiducial_matching/plotting.py` implemented** (previously an
  8-line docstring-only stub): all three functions ported directly from
  the already-reviewed draft scripts, with the following REAL
  (non-draft-script) additions appropriate for shipped, tested code that
  the drafts didn't need: (1) explicit `ValueError`-raising length checks
  on `plot_fiducial_constellation`/`plot_residuals_vs_target_radius`'s
  paired-list arguments (the drafts had no such guard, since the drafts'
  own hand-built example data was always correct by construction); (2)
  `plot_targets_overview` explicitly tested AND confirmed to handle an
  EMPTY `transformed_targets` list without error (guarded by `if
  len(target_xy):` before any target-specific scatter/annotation calls);
  (3) module-level docstring rewritten to describe all three functions'
  distinct purposes together (mirroring the now-revised plan Section 3.7
  text) rather than the original single-function description.

  **All 7 tests passed on the FIRST run** -- no bugs found, no corrections
  needed. This is attributed directly to the preceding interactive design
  session having already surfaced and fixed the two real issues that
  WOULD otherwise have been bugs here (the too-small-to-see perturbation
  magnitude, and the `set_xlim`/`set_aspect` ordering bug that would have
  distorted the target-radius circle) BEFORE any shipped code was written
  -- a concrete illustration of why the user's "let's design this
  interactively with draft PNGs first" approach paid off at implementation
  time, directly parallel to the 3.5 entry's own observation that prior
  conceptual rigor produced a bug-free first implementation.

  **Full suite: 212/212 passing** (205 + 7); `black .` reported no changes
  needed on `plotting.py`/`test_plotting.py` (both were already
  black-formatted, likely because the draft scripts they were adapted from
  had themselves been kept reasonably tidy throughout the design session).

  **NEXT: item 3.8** (`generate_qc_report`, reporting.py) -- per the
  REVISED Section 4.4 item 3.8 text (updated during the same design
  session as 3.7, before any 3.7 code existed): accepts a
  `plot_paths: dict[str, Path]` (keyed by a stable identifier, e.g.
  `{"overview": ..., "residuals": ..., "targets": ...}`) instead of a
  single `plot_path`; must render a NEW per-fiducial residual table (name,
  residual magnitude in µm) carrying the exact numeric values deliberately
  omitted from `plot_residuals_vs_target_radius`'s own visual design; must
  embed all three images via standard Markdown image syntax; and must
  still include the overall PASS/FAIL banner, the (now two-key)
  `accuracy_estimate` dict, a per-check breakdown table, and the
  correspondence/measured-vs-intended warnings log, per the plan's
  existing (now-revised) acceptance criteria.
- **2026-11-06 (continued) -- items 3.7, 3.8, and 3.8.1 all IMPLEMENTED in
  one session, following directly from the design session recorded
  immediately above.** Full suite: 222/222 passing at the end of this
  entry; `black .` clean.

  **3.7 (`plotting.py`)**: all three plot functions implemented exactly
  per the finalized designs above, ported directly from the already-
  reviewed `tmp_plot_drafts/draft_*.py` scripts. 7 new tests in
  `tests/test_plotting.py` (2 for `plot_fiducial_constellation`
  including a mismatched-lengths `ValueError` test; 3 for
  `plot_residuals_vs_target_radius` including a dedicated test
  confirming the target-radius reference circle renders at the EXACT
  configured radius, verified via a `plt.Circle`-constructor
  spy/monkeypatch capturing `.radius` at call time -- NOT via any visual/
  pixel inspection of the saved image, per this project's standing "never
  examine the .png output files" rule; 2 for `plot_targets_overview`
  including explicit zero-targets handling). All 7 passed on the FIRST
  implementation attempt -- attributed directly to the preceding
  interactive design session having already caught and fixed the two
  real issues (too-small perturbation magnitude; the `set_xlim`/
  `set_aspect` ordering bug) that would otherwise have surfaced here.

  **3.8 (`reporting.py`)**: `generate_qc_report(qc_result, plot_paths,
  run_metadata) -> str` implemented as a pure string-building function
  (no file I/O inside it, consistent with this project's functional-style
  conventions) assembling: a PASS/FAIL banner, the two-key
  `accuracy_estimate` section, a per-check Markdown table (severity +
  passed + message for every `CheckResult`), a NEW per-fiducial residual
  table (pulled from whichever check's `details` happens to carry
  `per_point_residuals` -- currently `check_residuals`, 3.1 -- via a
  small `_find_per_point_residuals` helper, rather than requiring a
  dedicated `QCResult` field), all three embedded plot images (missing
  `plot_paths` keys are tolerated/omitted, not an error -- needed later
  by 3.8.1's zero-targets case), a warnings log (every `severity="warn"`
  check's message, pulled out separately for quick scanning), and a Run
  Information section rendering `run_metadata` verbatim. 3 new tests in
  `tests/test_reporting.py` (all-pass case, mixed pass/fail case, and a
  per-check-table severity/passed-presence check).

  **CLI wiring (`cli.py`, `run_registration`)**: after computing
  `transform`/`transformed_targets`/`transformed_fiducials`/
  `per_point_residuals`/`rms` and running `run_qc_checks`, the function
  now ALWAYS (pass or fail) generates all three plots (named
  `<output_stem>_overview.png`/`_residuals.png`/`_targets.png`, alongside
  the eventual output file) and writes+prints the Markdown report
  (`<output_stem>_qc_report.md`) -- only AFTER that does it check
  `qc_result.overall_passed` and raise (skipping the final
  `write_palmrobo` call) if QC failed. This was a deliberate ordering
  choice, not incidental: the report's whole purpose is explaining a run's
  outcome, including WHY it failed, so it must exist even when the final
  LMD file is withheld. 2 new tests in `tests/test_cli.py`
  (`test_run_registration_always_produces_plots_and_qc_report` confirms
  all 4 artifacts -- 3 plots + report -- exist and the report references
  all 3 plot filenames + "PASS"; `test_run_registration_produces_qc_report_even_when_qc_fails`
  confirms the report (with "FAIL") and plots are STILL written even
  though the final output file is correctly withheld).

  **User-driven verification BEFORE proceeding to 3.8.1** (explicitly
  requested, not something the agent did unprompted): rather than taking
  "the plots/report are correct" on faith, the user asked (1) for a
  plain-language summary of what was built and how it fits the bigger
  picture, and (2) a direct, skeptical check that nothing was hardcoded
  (sample-specific fiducial names/coordinates, a fixed target radius,
  etc.) given that this tool must handle DIFFERENT samples with different
  fiducial layouts and target radii per run. The agent verified this
  directly via `search_files` against the actual shipped `src/` code (not
  tests, not the throwaway `tmp_plot_drafts/` scripts) and confirmed:
  every occurrence of a real sample name/coordinate (e.g. "m0"-"m4",
  132289.3) found anywhere in `src/` is ONLY inside docstrings/comments
  describing PAST verification work, never inside executable logic;
  `plotting.py` itself contains ZERO occurrences of any sample-specific
  name or number; fiducial labels in every plot come from each `Point`'s
  own `.name` field, and `target_radius`/`lmd_fiducials`/
  `predicted_fiducials`/`transformed_targets` are always passed in as
  real function arguments sourced from that run's actual input files.
  The user ALSO asked to physically open and view a real generated
  report + its 3 plots directly (not just read a description of them) --
  the agent generated a real example run's full output into a scratch
  `examples/example_qc_report/` directory (explicitly temporary, deleted
  immediately after the user confirmed the review was satisfactory; NOT
  committed) specifically so the user could open the actual `.md` file
  and actual `.png` files in their own editor. Per the project's standing
  rule, the agent at no point attempted to open/analyze those image files
  itself.

  **3.8.1 (`cli.py`, `run_preview_qc` + `build_preview_arg_parser`)**: a
  real, necessary design gap was found and resolved via direct user
  discussion before implementation (not guessed at): the plan's revised
  Section 3.8.1 text said this entry point should now write a Markdown
  report + plot PNGs to disk, but `run_preview_qc` had NO output-location
  argument of any kind (it previously wrote zero files, only returning a
  string). The agent proposed adding a REQUIRED `--output-dir` argument
  (consistent with this project's "no silent defaults" convention used
  everywhere else, e.g. `--config`/`--output` on the main entry point) --
  confirmed directly with the user via a plain-language explanation of
  what the two CLI tools do and why this specific gap existed, after an
  initial overly-technical explanation attempt was correctly called out
  as unclear ("I don't understand").

  **Design decision, confirmed directly by the user's own description of
  intent**: "I want the same sort of analysis outputs whether we are
  looking at the sample on the LMD instrument or we're comparing the
  fiducials while it's on the other instrument versus the expected
  fiducials" -- i.e. `lmd-preview-qc` should produce the SAME KIND of
  report+plots as `lmd-register`, just using intended/etched fiducials as
  the stand-in reference, confirming the whole premise of item 3.8.1
  rather than introducing any new design question.

  **Implementation, confirmed explicitly as "pretty much just calling the
  same functions... no new calculations or new functions" (user's own
  characterization, confirmed accurate) -- a pure wiring exercise**:
  `run_preview_qc` now builds a minimal `QCResult` from exactly TWO real
  `CheckResult`s -- `check_residuals` (3.1, reusing the already-built
  `find_residual_outlier`) and `check_loo_cv` (3.2) -- the only two
  checks that meaningfully apply to the intended-fiducials-as-stand-in-
  reference scenario (the other 3.3-3.6 checks either need data this
  entry point fundamentally doesn't have yet -- e.g. the measured-vs-
  intended comparison, Section 2.6, which BY DEFINITION cannot run before
  the LMD remount -- or aren't meaningful outside the main registration
  flow, e.g. `check_bounds` needs REAL transformed targets from a
  committed fit, not a preview estimate). Generates all three Section 3.7
  plots (skipping `plot_targets_overview` when `transformed_targets` is
  empty -- the calibration-only case, Section 3.1.1) and renders
  everything through the SAME `generate_qc_report` (3.8) the main entry
  point uses.

  **One small, genuinely NEW addition to `generate_qc_report` itself**
  (not scope creep -- directly required by 3.8.1's own needs): a new
  optional `extra_notes: str | None = None` parameter, rendered as a
  Markdown blockquote directly under the PASS/FAIL banner when provided,
  letting `run_preview_qc` surface its "this is an estimate based on
  intended/etched positions, not final LMD-measured positions" caveat
  through the SAME shared report generator -- rather than adding a
  preview-specific field to `QCResult` (which would be semantically wrong,
  since this caveat is about the REFERENCE DATA's provenance, not a
  property of any individual check) or building a second, parallel
  ad-hoc formatter (which is exactly what 3.8.1 exists to eliminate). 2
  new tests in `tests/test_reporting.py` confirm `extra_notes` is
  included when provided and the notes section is omitted entirely when
  not (the default, used by the main `lmd-register` entry point, which
  has no such caveat).

  **`build_preview_arg_parser` updated**: new REQUIRED `--output-dir`
  argument (no default -- consistent with `--config`/`--output` on the
  main entry point's own no-silent-defaults design), with a help string
  documenting the three files it will contain and explicitly reiterating
  that no LMD-importable file is ever produced here.

  **7 existing/new tests in `tests/test_cli.py`** (all now passing,
  updated/added together): the 3 pre-existing duplicate-name/outlier-
  identification tests updated to pass the new required `output_dir`
  parameter (no behavior change to their own assertions, since name
  validation and outlier identification are unchanged); the LOO-CV-
  warning test's assertions REWRITTEN (not merely updated) to check for
  the SHARED `check_residuals`/`check_loo_cv` functions' own real message
  text ("no residual outlier detected", "EXCEEDS the tolerance
  threshold") instead of the OLD hand-rolled report's now-nonexistent
  phrasing ("No single fiducial's residual stands out", "cannot
  determine") -- a deliberate, expected consequence of 3.8.1's whole
  point (reusing real check messages instead of inventing preview-
  specific wording), not a regression; the "no LMD output file" test
  REWRITTEN to additionally confirm the QC report + plots ARE now
  produced (previously it asserted NO files of any kind were written,
  which is no longer true by design); 2 genuinely NEW tests added
  (`test_run_preview_qc_report_includes_caveat_text`,
  `test_run_preview_qc_skips_targets_plot_when_no_targets`,
  `test_run_preview_qc_terminal_summary_matches_returned_report` -- the
  last confirming `preview_main`'s printed terminal output matches the
  same Markdown report written to disk, per 3.8's "Markdown file +
  terminal summary" pattern now also followed here).

  **Full suite: 222/222 passing** (205 baseline this session's start + 7
  plotting + 3 reporting + 2 cli-registration-wiring + 5 cli-preview-
  updates = 222); `black .` reformatted `cli.py` only on the final pass
  (one leftover unformatted block from the 3.8.1 edit), re-verified green.

  **THIS COMPLETES PHASE 3 ITEMS 3.7, 3.8, AND 3.8.1 IN FULL.**

  **NEXT: item 3.9** (Phase 3 integration tests) -- extend the existing
  Phase 2.7-style end-to-end test with deliberately corrupted synthetic
  inputs (mismatched/wrong fiducial count, simulated units error/huge
  scale, collinear fiducials, out-of-bounds transformed targets, an
  ambiguous-correspondence scenario reusing the Phase 1.4 ambiguous
  fixture), confirming each is caught and correctly reported by the QC
  layer with `overall_passed=False` and a report clearly naming which
  check(s) failed. Followed by item 3.10 (final consolidation: full
  `pytest` + `black --check .` across the whole package, confirming the
  Phase 1-3 exit criteria are jointly met).
- **2026-11-06 (continued) -- item 3.9 kickoff discussion, a fully
  conversational design-review session (NO code written yet) that
  surfaced and resolved several real questions/corrections before any
  integration tests were written. Per explicit user direction mid-session
  ("summarize in plain language," repeated direct pushback on jumping
  ahead to code), this was handled as a pure discussion phase first.**

  **Part 1 -- clarifying what 3.9 is actually for, in plain language.**
  The user asked for a plain-language summary of 3.9's goal before any
  further discussion. Answered: 3.9 is a final "does the whole machine
  work together end-to-end on realistic bad inputs" check -- previously
  every check/function was tested in isolation with hand-built data; 3.9
  runs the REAL `run_registration` CLI pipeline (real file parsing, real
  config loading, the works) against several kinds of corrupted sample
  data, confirming each is actually caught with a clear explanation,
  not silently mishandled.

  **Part 2 -- a real distinction surfaced for the plan's "wrong fiducial
  count" and "ambiguous correspondence" scenarios.** Both are caught by
  an EARLY HARD GATE (`split_fiducials_and_targets` / `resolve_fiducial_correspondence`)
  that raises BEFORE a transform is ever fit -- meaning neither ever
  reaches `run_qc_checks`/`QCResult` at all, unlike the plan's literal
  text implying all 5 scenarios should show up as `overall_passed=False`.
  The user asked a genuinely important clarifying question here: "didn't
  these already have tests? why test them again?" -- answered by
  confirming directly (via `search_files`, not assumption) that the
  EXISTING tests for these two scenarios (in `test_core.py`) test the
  underlying `core.py` functions in ISOLATION with hand-built `Point`
  lists -- a genuinely different, narrower claim than "this behavior
  survives being wired into the real, full CLI pipeline" (real file I/O,
  config loading, parser dispatch, etc.), which is what 3.9 specifically
  adds and what was confirmed to NOT already exist anywhere (`grep`'d
  `test_cli.py` directly for "fewer rows"/"ambiguous"/`RuntimeError` --
  zero hits outside the already-known QC-gate tests).

  **Part 2b -- a real, important clarification about N and the
  missing-fiducial rescue (Section 2.6), raised by the user.** The user
  correctly flagged a potential conflict: doesn't the tool already allow
  using FEWER than N fiducials in some cases (the Section 2.6 rescue
  flow)? Resolved by distinguishing TWO genuinely different "fewer
  fiducials" scenarios that don't conflict: (1) the Section 2.6 rescue
  ONLY applies to the LMD-measured-vs-intended/etched comparison (both
  always LMD-frame files) -- it can identify and exclude ONE missing
  fiducial there, changing what `N` ends up being; (2) separately, ONCE
  `N` is determined (potentially already reduced by the rescue flow), the
  tool checks whether the OTHER (non-LMD) instrument's file has at LEAST
  `N` total rows to split into fiducial-candidates-vs-targets --
  `split_fiducials_and_targets` raises immediately if not, since there's
  no plausible rescue for a file that simply doesn't have enough rows to
  work with at all (the user's own words: "if the total [row] count was
  just less than the total number of fiducials... it should just fail,
  there are not enough fiducials or regions of interest to be worth our
  time" -- confirming the CURRENT behavior is already correct here, not
  requesting a change).

  **Part 3 -- the user asked to discuss the other 3 scenarios (units
  error, collinearity, out-of-bounds) IN FULL before any test-writing
  began**, resulting in THREE separate, substantive outcomes per
  scenario -- NOT a uniform "just write all 5 tests" conclusion:

  1. **Units error**: the user asked directly, "how would you even know
     the expected units of the other instrument?" -- a sharp, correct
     challenge. Verified directly (read `config.py`) that the answer is:
     the tool does NOT know any instrument's real units; it only checks
     the recovered affine scale against a single GENERIC
     `scale_range` plausibility bound (confirmed from the shipped example
     config: `[0.001, 1000.0]`), the same for every instrument by
     default. This is NOT a real units detector, just a coarse sanity
     check that happens to also catch a gross (1000x) units error as one
     possible cause among others. The user then asked whether
     `resolve_instrument_config`'s existing per-instrument config-merging
     (`defaults -> instruments[type] -> cli_overrides`) ALREADY lets an
     operator set an instrument-specific, tight `scale_range` (rather
     than one shared global range) -- verified directly by reading
     `config.py` that YES, this already works today, with zero code
     changes needed; `check_transform_sanity` already reads the fully-
     resolved, per-instrument config. **Resolution: no new `units` field
     or code change needed** -- this is purely a DOCUMENTATION/usage
     gap (the shipped example config sets one generic `scale_range`
     under `defaults` and never demonstrates narrowing it per-instrument)
     needing a future config-example update, not a design change. No
     dedicated 3.9 units-error test is planned, since
     `check_transform_sanity`'s own existing unit tests in `test_qc.py`
     already directly prove this generic mechanism works; an integration
     test would only re-prove "the already-tested check still gets
     called," not add new coverage of a units-specific mechanism (since
     none exists to add coverage of).
  2. **Collinearity**: the user said directly "I don't think we need a
     separate test for [collinearity]... all the other fiducial tests
     will catch that... why focus on this one way fiducials can differ?"
     -- confirmed as correct: `check_geometry_degeneracy`'s OWN dedicated
     unit tests (test_qc.py, built during item 3.4) already directly
     prove it fires on collinear input and does not on the real
     constellation, with no CLI-specific behavior to additionally prove.
     **Resolution: no dedicated 3.9 collinearity integration test either**
     -- same reasoning as the units case (re-testing an already-proven,
     CLI-agnostic pure function adds no new coverage).
  3. **Out-of-bounds target**: the user asked "what actually happens if
     this occurs? Does it ask if the user wants to proceed, or exclude
     the weird object?" Verified directly (read `qc.py`/`cli.py`) that
     the CURRENT, as-shipped behavior is NOT that -- `check_bounds` is
     unconditionally `severity="fail"`, with NO interactive prompt and NO
     partial-exclusion path anywhere: a SINGLE out-of-bounds target fails
     the ENTIRE run, full stop, no output file at all, regardless of how
     many other targets in the same run are perfectly fine. Confirmed
     this explicitly with the user before accepting it as either
     "correct as-is" or "needs to change" -- the user explicitly REJECTED
     the current all-or-nothing behavior as "way too strict."

  **Part 4 -- a genuinely NEW design (not originally in the plan at all)
  was worked out collaboratively, resolved into a precise, unambiguous
  specification through several rounds of clarifying questions** (the
  user twice corrected the agent's over-engineered or confusing framing
  of its own clarifying questions -- "what the fuck are you asking me
  here, I don't understand the details" -- a fair correction; the agent
  then dropped an internal code-organization question that didn't
  actually need user input, and re-asked the REMAINING real design
  questions in concrete, example-driven terms):
    - `check_bounds` changes from `severity="fail"` to `severity="warn"`
      -- an out-of-bounds target is now a WARNING, never an automatic
      block on its own.
    - Its message/details are enriched to report, per out-of-bounds
      target: its name, how far outside the boundary it is (in LMD
      units), and the overall percentage of all targets affected -- not
      just a bare name list as before.
    - A NEW function, `resolve_out_of_bounds_targets(transformed_targets,
      bounds_check_result, prompt_fn) -> list[Point]` (core.py), mirrors
      the EXISTING `resolve_fiducial_correspondence` interactive-prompt
      pattern (not a novel mechanism) with TWO sequential prompts, which
      the user explicitly confirmed are NOT redundant (three genuinely
      distinct outcomes, not two overlapping questions): (1) "N
      out-of-bounds target(s) found (X% of all targets): [details].
      Proceed? [y/N]" -- declining HARD-FAILS the run immediately (no
      output, no exception to this -- consistent with the project's
      "fail hard, fail fast, no `--force`-equivalent anywhere" principle
      already established for the correspondence and measured-vs-
      intended gates); (2) only if the operator proceeds: "Include these
      out-of-bounds target(s) in the output? [y/N]" -- **default is N
      (exclude)**, per explicit user direction. Excluded targets are
      OMITTED from the final output file ENTIRELY, as if they had never
      existed in the input (not flagged/marked in the output in any way)
      -- also explicit user direction, confirmed directly (not assumed)
      after the agent asked.
    - This new step runs in `run_registration` (cli.py) immediately after
      `check_bounds`, BEFORE `run_qc_checks`/the Section 3.7 plots/the
      Section 3.8 report are generated -- so every downstream artifact
      (report, plots, final output file) reflects the operator's actual,
      final confirmed target set, not the pre-filter one.

  **Per explicit user direction ("why don't you update the plan
  documentation first... in case implementation stalls or freezes
  unintentionally midway, we'll know what we were trying to do"), the
  plan document was updated BEFORE any code was written** -- Section 3.5
  rewritten with the full "SECOND design correction" narrative and
  revised acceptance criteria; Section 3.6 given a new NOTE explaining
  `check_bounds`'s severity change and its "transparency entry, no longer
  contributes to `overall_passed`" role; Section 2.7 given a new
  paragraph describing the new `resolve_out_of_bounds_targets` orchestration
  step as a third interactive hard-gate, alongside the existing
  correspondence-resolution (1.5) and measured-vs-intended (2.6) gates.

  **No code has been written yet for this design** -- `check_bounds`'s
  severity, `resolve_out_of_bounds_targets`, and the `run_registration`
  wiring are all still TODO as of this entry; this is a pure, confirmed
  design specification ready for TDD implementation next. The 3.9
  integration tests themselves (wrong-fiducial-count and ambiguous-
  correspondence, confirmed scoped to JUST these two per explicit user
  direction: "let's focus on just the two early gate failures right now,
  then we'll discuss the others") are ALSO still not yet written -- this
  entire entry is pure discussion/design, consistent with the user's
  explicit instruction to talk before writing any test or implementation
  code.

  **NEXT**: implement the revised `check_bounds` (severity + enriched
  details) and the new `resolve_out_of_bounds_targets` function (TDD,
  core.py first), wire it into `run_registration` (cli.py), then return
  to the two originally-scoped 3.9 integration tests (wrong fiducial
  count, ambiguous correspondence) through the real CLI entry point.
- **2026-11-06 (continued) -- the `check_bounds` warn-and-ask revision
  designed above was fully IMPLEMENTED (TDD), followed by the two
  originally-scoped 3.9 integration tests. Full suite: 232/232 passing;
  `black .` reports no changes needed.**

  **`check_bounds` (qc.py) revised**: `severity` changed from `"fail"` to
  `"warn"` (unconditionally, regardless of outcome). `details` gained two
  new keys: `out_of_bounds_distances` (`dict[name, float]`, the Euclidean
  distance from each out-of-bounds target to the nearest point on the
  EXPANDED hull boundary -- computed via a new private helper,
  `_distance_to_hull`, using the standard point-to-line-segment distance
  formula across every hull edge and taking the minimum) and
  `out_of_bounds_percentage` (what fraction of ALL targets are affected).
  2 new tests (severity-is-always-warn, details-include-distance-and-
  percentage, the latter using 3 targets -- 2 bad at different distances
  -- to confirm per-target distances are genuinely DIFFERENT real
  numbers, not a placeholder/shared value).

  **`resolve_out_of_bounds_targets` (core.py, NEW) implemented**: takes
  `transformed_targets: list[Point]`, `bounds_check_details: dict` (a
  PLAIN DICT -- `check_bounds`'s own `CheckResult.details` -- deliberately
  NOT the full `CheckResult` object, to avoid a circular import: core.py
  is this project's lower dependency layer and must never import from
  qc.py, which already imports from core.py), and `prompt_fn`. Mirrors
  `resolve_fiducial_correspondence`'s (1.5) existing interactive-prompt
  pattern exactly. 6 new tests in test_core.py: no-out-of-bounds-skips-
  prompt-entirely (prompt_fn never called), decline-first-prompt-raises,
  confirm-and-include-keeps-all, confirm-and-exclude-removes-only-
  flagged (confirmed by NAME, not just count), default-is-exclude
  (simulates a non-"y" second answer, confirms exclusion), and
  requires-prompt_fn-when-needed (raises ValueError if prompt_fn is None
  and a real decision is actually needed).

  **`run_registration` (cli.py) wired**: a new step calls `check_bounds`
  then immediately `resolve_out_of_bounds_targets` on `transformed_targets`,
  positioned BEFORE `run_qc_checks`/the three Section 3.7 plots/the
  Section 3.8 report -- confirmed deliberately, not incidentally, so
  every downstream artifact (report, plots, final output file) reflects
  the operator's actual, final confirmed target set. The function's own
  docstring step-numbering was updated (now 17 steps, previously 16) to
  document this as a THIRD interactive hard-gate alongside the existing
  correspondence-resolution and measured-vs-intended gates. 2 new
  end-to-end tests in test_cli.py, using the real
  `palmrobo_matching_generic_instrument.txt` fixture's own real fiducial
  coordinates (an earlier draft of these tests accidentally used
  mismatched placeholder coordinates not matching that fixture's real
  values -- caught and fixed before committing, by directly re-reading
  the fixture file rather than assuming its contents):
  `test_run_registration_out_of_bounds_exclude_flow_omits_only_bad_target`
  (one good + one wildly-out-of-bounds target; confirms the EXCLUDE path
  produces a normal, successful output file containing only the good
  target) and `test_run_registration_out_of_bounds_decline_raises_no_output`
  (confirms declining the first prompt hard-fails immediately, with NO
  output file AND no QC report produced, since this gate runs before
  either is generated).

  **Process note**: one `apply_diff` mistake during this session
  (editing the second new cli.py test) accidentally duplicated several
  lines, producing a syntactically broken file (an `if` statement with no
  indented body, immediately followed by duplicated setup code) --
  caught immediately by re-reading the file's actual current content
  (not assuming the edit succeeded as intended) before attempting to run
  any tests, and fixed with a clean, complete replacement of the broken
  block. This is consistent with this project's established practice of
  verifying file state directly after any edit that doesn't look
  obviously correct, rather than proceeding on faith.

  **Remaining for item 3.9**: the two ORIGINALLY-scoped integration tests
  (wrong fiducial count via `split_fiducials_and_targets`, ambiguous
  correspondence via `resolve_fiducial_correspondence`) -- both early
  hard-gate scenarios, confirmed via direct user discussion (see the
  entry above) to be the ONLY two scenarios still needing dedicated 3.9
  integration-test coverage; the units-error and collinearity scenarios
  were explicitly ruled out as redundant with already-existing unit
  tests, and the out-of-bounds scenario is now covered by the two new
  tests described above (arguably MORE thoroughly than the plan's
  original single-scenario description, since the design itself changed
  substantially during this session's discussion). These two remaining
  tests are NOT yet written as of this entry.
- **2026-11-06 (continued) -- the two remaining 3.9 integration tests
  (wrong fiducial count, ambiguous correspondence) WRITTEN and PASSED on
  the first attempt, completing item 3.9 in full. Full suite: 234/234
  passing; `black .` reformatted test_cli.py only, re-verified green.**

  `test_run_registration_integration_wrong_fiducial_count_through_real_cli`:
  uses the real `palmrobo_fiducials_only.txt` fixture (N=5) as the LMD
  reference, a deliberately 3-row instrument CSV (fewer than the required
  5 fiducial candidates), and confirms `run_registration` raises
  `ValueError` matching "fewer rows" (the exact message from
  `split_fiducials_and_targets`), with no output file, QC report, or
  plot PNGs produced.

  `test_run_registration_integration_ambiguous_correspondence_through_real_cli`:
  hand-writes a synthetic PALMRobo-format fixture (via a small local
  helper function, since the real m0-m4 fixture is deliberately chiral/
  asymmetric and can never produce an ambiguous-correspondence scenario)
  containing an exact SQUARE 4-fiducial layout -- used identically for
  the LMD reference, intended/etched reference, AND instrument file (all
  noise-free, correct order) -- so the square's own 4-fold rotational
  symmetry makes the correspondence search's margin genuinely ~0,
  undecidable. Confirms `run_registration` raises `RuntimeError` matching
  "ambiguous" (the message from `resolve_fiducial_correspondence`), with
  no output file, QC report, or plot PNGs produced.

  Both tests are deliberately positioned as end-to-end confirmations of
  ALREADY-unit-tested behavior (both `split_fiducials_and_targets` and
  `resolve_fiducial_correspondence` already have their own dedicated,
  passing unit tests in `test_core.py`, exercising the same logic in
  isolation with hand-built `Point` lists) -- the NEW claim these two
  tests add is specifically that this behavior survives being wired into
  the REAL, full `run_registration` CLI pipeline (actual file parsing via
  `parse_palmrobo`/`select_parser`, actual YAML config loading via
  `load_config`/`resolve_instrument_config`, actual parser dispatch),
  which no existing test (before this entry) actually exercised for
  either scenario.

  **THIS COMPLETES ITEM 3.9 IN FULL.** Per the extensive discussion
  recorded in the preceding entries this session, 3.9's FINAL scope
  (deliberately narrower than the plan's original literal 5-scenario
  list, via explicit, reasoned user decisions at every step) is:
    - wrong fiducial count -- dedicated integration test (this entry).
    - ambiguous correspondence -- dedicated integration test (this entry).
    - out-of-bounds target -- dedicated integration tests (added earlier
      this same session, alongside the `check_bounds` severity/warn-and-
      ask redesign those tests exercise).
    - units error -- NO dedicated integration test; confirmed redundant
      with `check_transform_sanity`'s own existing unit tests, and
      clarified (no code change) that per-instrument `scale_range`
      overrides ALREADY let an operator configure a tight, instrument-
      specific sanity range via the existing config-merging system.
    - collinear/degenerate geometry -- NO dedicated integration test;
      confirmed redundant with `check_geometry_degeneracy`'s own existing
      unit tests, per direct, unprompted user pushback ("why focus on
      this one way fiducials can differ... all the other tests will
      catch that").

  **NEXT: item 3.10** (final consolidation) -- run the full `pytest`
  suite and a `black --check .` pass across the entire package one more
  time, confirming the Phase 1-3 exit criteria from the plan's own
  Section 4.4 item 3.10 are jointly met: a tested core library; a working
  end-to-end CLI that ingests an LMD fiducial file + one instrument file
  + a required intended-fiducial file and emits a validly-structured LMD
  output file; and a QC layer that blocks or prominently warns on
  failure, always producing a human-readable Markdown report with
  (THREE, per the revised Section 3.7) plots and a quantified accuracy
  estimate. This is the final gate before Phases 1-3 of the plan are
  considered complete in full.
- **2026-11-09 -- item 3.10 (final consolidation) session, including a
  mid-session design change: the three separate Section 3.7 plot PNGs
  are now combined into ONE multi-page PDF.** Started 3.10 per plan:
  full `pytest` (234/234 green at the start of the session) and
  `black --check .` (found exactly one file needing reformatting --
  `tmp_plot_drafts/draft_residual_plot.py`, a scratch design-session
  script, not shipped code; reformatted after explicit user approval).
  Then ran a REAL manual end-to-end check using the actually-installed
  `lmd-register` console script (not a direct Python function call) --
  per the plan's own 3.10 intent of confirming the real CLI entry point
  works, not just its underlying function.

  **User feedback on the manual check's output artifacts prompted a new,
  unplanned design discussion** (not something the agent initiated):
  reviewing the three separate PNG files plus the Markdown report, the
  user asked for them to be combined into a single multi-page PDF file
  instead -- one file, one page per plot, replacing the PNGs entirely
  (not adding the PDF alongside them). Clarified via direct discussion,
  confirmed before any code was touched:
    - The PDF REPLACES the three PNGs; `plotting.py`'s public API changes
      from three `..._path: Path`-returning/saving functions to three
      functions taking a caller-provided `ax: Axes` (so they can each
      draw onto one page of a shared multi-page figure), plus a new
      orchestrator `save_qc_plots_pdf(...)` that creates the PDF itself.
    - The Markdown report's "Plots" section becomes a plain text link
      to the PDF's filename (`[output_plots.pdf](output_plots.pdf)`),
      not embedded images -- Markdown renderers cannot preview a
      multi-page PDF inline the way they can a single PNG, so embedding
      doesn't make sense anymore.
    - `lmd-preview-qc` (3.8.1) gets the same treatment: `preview_plots.pdf`
      with 2 or 3 pages depending on whether targets exist, replacing its
      three separate preview_*.png files.
    - Per this session's standing instruction ("update the plan
      documentation first... in case implementation stalls"), the plan
      document's Sections 3.7 and 3.8 were rewritten to describe this
      PDF-based design BEFORE any implementation code was touched.

  **Implementation, TDD throughout:**
    - `environment.yml`: added `pypdf` as a new dependency, documented
      inline as test-only (needed to READ a PDF's page count back for
      test assertions; matplotlib's own `PdfPages`, used in production
      code, needs no extra dependency to WRITE PDFs). Installed via
      `conda install -c conda-forge pypdf`.
    - `plotting.py`: all three plot functions rewritten to accept
      `ax: Axes` and draw onto it (no longer save their own files); new
      `save_qc_plots_pdf(lmd_fiducials, predicted_fiducials,
      per_point_residuals, rms, target_radius, transformed_targets,
      output_path)` orchestrator opens one `PdfPages`, creates one
      figure+Axes per page, calls the corresponding plot function, saves
      the page, and closes the figure -- skipping the third page
      entirely when `transformed_targets` is empty (mirroring the
      existing zero-targets behavior). `tests/test_plotting.py` rewritten
      to match: each plot-function test now builds its own `fig, ax` and
      asserts something was drawn via `ax.collections`/`ax.patches`; two
      new tests use `pypdf.PdfReader` to assert the combined PDF has
      exactly 3 pages (normal run) or 2 pages (zero targets). 9/9 passing.
    - `reporting.py`: `generate_qc_report` signature changed from
      `plot_paths: dict[str, Path]` to `plots_pdf_path: Path`; the
      "Plots" section rewritten to a one-line text link as described
      above. `tests/test_reporting.py` updated to match (single
      `_plots_pdf_path(tmp_path)` helper replacing the old
      `_plot_paths(tmp_path)` dict helper). 5/5 passing.
    - `cli.py`: `run_registration` now computes a single
      `plots_pdf_path = output_path.with_name(f"{output_path.stem}_plots.pdf")`,
      calls `save_qc_plots_pdf(...)` once, and passes `plots_pdf_path`
      into `generate_qc_report`. `run_preview_qc` does the same with
      `preview_plots.pdf` under `output_dir`. All module/function
      docstrings referencing "three plots"/"plot PNGs" throughout the
      file (module header, `run_registration`, `build_preview_arg_parser`,
      `run_preview_qc`, `preview_main`) were swept and rewritten to
      describe the combined-PDF design instead, confirmed via a
      `search_files` pass for any remaining stale "PNG"/"three plots"
      references (none found afterward).
    - `tests/test_cli.py`: the 3 tests that directly asserted on the old
      three-PNG filenames were rewritten to check for the new PDF
      (`output_plots.pdf`/`preview_plots.pdf`) and its page count via
      `pypdf.PdfReader`, including the zero-targets case (2 pages instead
      of 3). Tests that only assert NO output was produced at all (e.g.
      the declined-prompt/hard-fail scenarios) were left as-is since
      "no PNG exists" and "no PDF exists" are both still valid checks of
      "nothing was written."

  **Full suite after all of the above: 236/236 passing.
  `black --check .`: clean, 21 files unchanged.**

  **Manual end-to-end re-verification with the NEW PDF design**, again
  via the real installed console scripts (not direct function calls),
  using files placed in `examples/manual_3_10_check/` (a Finder-
  accessible, git-tracked project location -- NOT `/tmp`, per this
  session's explicit, repeatedly-emphasized requirement that any file
  the human operator needs to review directly must be reachable through
  Finder/the GUI, not a hidden system path):
    - A real instrument CSV was generated by applying a known affine
      transform's inverse to the real m0-m4 fiducial positions from
      `tests/fixtures/palmrobo_fiducials_only.txt` (reused directly as
      both the LMD-fiducials and intended-fiducials input, for a clean,
      trivially-passing measured-vs-intended check) plus two target
      points -- mirroring the construction already used in
      `test_run_registration_end_to_end_produces_valid_output`. (An
      initial attempt reusing `tests/fixtures/generic_instrument.csv`
      verbatim correctly hard-failed with "ambiguous correspondence,"
      since that fixture's coordinates have no real geometric
      relationship to these particular fiducials -- expected behavior,
      not a bug, since that fixture was designed for a different test's
      own synthetic reference positions.)
    - `lmd-register` run: QC passed; `output_plots.pdf` confirmed to have
      exactly 3 pages via `pypdf.PdfReader`; `output_qc_report.md`
      confirmed to contain the text link to the PDF; `output.txt`
      confirmed to be a valid LMD-importable file with 5 transformed
      fiducials + 2 transformed targets.
    - `lmd-preview-qc` run against the same files: also produced a
      3-page `preview_plots.pdf` and a `preview_qc_report.md` linking
      to it, confirming the same combined-PDF design works through this
      second entry point too.

  **THIS COMPLETES ITEM 3.10, AND WITH IT PHASES 1-3 OF THE PLAN IN
  FULL.** All of Section 4.4's exit criteria are jointly met: a tested
  core library (Phase 1); a working end-to-end CLI ingesting an LMD
  fiducial file + one instrument file + a required intended-fiducial
  file and emitting a validly-structured LMD output file (Phase 2); and
  a QC layer (Phase 3) that blocks or prominently warns on failure,
  always producing a human-readable Markdown report with a combined
  multi-page QC plots PDF and a quantified accuracy estimate -- verified
  both by the full automated test suite (236/236) and by two independent
  manual end-to-end runs of the real installed console scripts.
- **2026-12-03 -- first end-to-end `lmd-register` runs on real data; mirrored
  slides were being blocked by a bogus shear failure; rotation/shear/flip QC
  redesigned (plan: `plans/rotation_shear_flip_check_plan.md`, which holds the
  full design discussion, probe tables and results). Full suite: 261/261
  passing (236 before); `black` run on every touched file.**

  **How it surfaced.** Item 2 of a session that also parked item 1 (QC
  threshold calibration, until lab tests settle cross-vs-circle and
  objectives): `scripts/run_register_e2e.py` (new; driver script, not part of
  the package) ran the FULL `run_registration` pipeline -- not just
  `run_preview_qc` -- on six real generated files (slidepos2 and slidepos3,
  cross/circle 40X, plus the slidepos3 circle 63X variants A and B) against
  the matching slidepos1 reference. The `--intended-fiducials` input was the
  SAME slidepos1 reference (a stand-in), so the measured-vs-intended check
  passed trivially and was NOT validated. First result: 2 completed, 4 blocked
  -- all four slidepos3 runs with "shear (180 deg) is outside the configured
  range [-45, 45] deg -- likely non-orthogonal axes", although the fits were
  good (cross 40X: full-fit RMS 0.38 um).

  **Empirical findings (scikit-image 0.26.0; three throwaway /tmp probes, none
  committed -- the first explanation attempts in the discussion were guesses
  and were rejected by the user: "don't guess how skimage works, test it").**
  - ANY reflection (det < 0) is reported with shear ~ +/-180 deg (the mirror
    itself, not a slant); the reflection is split between `rotation` and
    `shear` differently depending on the input (y-flip alone: rotation 0,
    shear +180; x-flip alone: rotation -180, shear +180; x-flip + rotation r
    reads rotation ~180 - r, y-flip + r reads ~ -r). A real slant s on a
    mirrored fit shows up as 180 -/+ s.
  - Unflipped pure rotations are clean at every angle tried (0, 1, 45, 90,
    120, 150, 170, 175, 179, 179.9 and negatives: shear 0), EXCEPT exactly
    180.000 deg, which reports rotation +180, shear -360 (wrap-around
    artifact).
  - The fitted matrix (what actually moves targets) is correct in all cases;
    only the reported summary numbers are convention-dependent.
  - Slidepos3's real fits read rotation -0.02..-0.07 deg, shear +179.9..+180.0,
    `flip_detected=True`, matching the y-flip rows above.

  **Design decisions (all from the user, after several explanation rounds
  that the agent handled badly: repeated questions instead of explanations, a
  wrong mirror analogy, and an initially wrong claim that two descriptions of
  a mirror were equivalent -- the correct identity is "left-right flip = up-
  down flip + 180 deg turn").**
  1. An unexpected flip is ALWAYS a problem; an expected flip never is. The
     per-imager YAML `expected_flip` sets the expectation. `check_flip_
     expectation` changed from severity "warn" to **"fail"**, mismatch in BOTH
     directions. (The agent had first wrongly proposed that a flip + ~180 deg
     rotation should always be surfaced; the user corrected this.)
  2. Rotation never hurts the affine fit (the fit absorbs any rotation), so an
     unexpected rotation is only a WARNING -- a stop-and-investigate heads-up
     (wrong slide/files, mounting mistake), not a block. "Expected" is a per-
     imager LIST (`expected_rotations`, default [0, 180]; add 90/270 for an
     imager that mounts slides sideways) with `rotation_tolerance`, judged by
     circular distance. The old single-interval `rotation_range` (placeholder
     [-180, 180], which could never fire) cannot express "near 0 or near 180
     but not between" and was removed.
  3. Shear stays a hard "fail" for a real slant, but is compared modulo 180
     deg for ALL fits (`_wrap_shear_degrees`), which removes both the
     mirror's +/-180 and the exact-180 rotation's -360. Fixing the exact-180
     artifact was done even though real data will not land on exactly
     180.000 deg ("why leave a bug even if unlikely?" -- user).

  **Implemented (TDD throughout; each red confirmed before the change).**
  qc.py: `check_flip_expectation` -> "fail" (docstrings updated, including the
  stale "warn" cross-references); `_wrap_shear_degrees`;
  `check_transform_sanity` now scale + shear only (raw shear kept in
  `details["shear_deg_reported"]`); NEW `check_rotation_expectation`
  (severity "warn") + `_circular_distance_degrees`; wired into
  `run_qc_checks`. config/qc_thresholds.example.yaml: `rotation_range`
  replaced by `expected_rotations` + `rotation_tolerance`, comments on shear
  (modulo 180) and on the both-directions flip rule. Tests: test_qc.py (25
  net new/changed behavior tests incl. regression for the observed bug, the
  exact-180 artifact, genuine slants on mirrored fits under both flip
  conventions, circular rotation distance, tolerance boundaries, radians-to-
  degrees, `run_qc_checks` blocking on a flip mismatch and NOT blocking on an
  unexpected rotation), test_cli.py (3 inline YAML configs), test_config.py
  (numeric-type regression test; asserts `rotation_range` is gone).

  **Re-run results.** Shipped example config (`expected_flip: false`):
  slidepos2 cross/circle COMPLETE; all four slidepos3 runs blocked, now only
  for real reasons (flip check for all four; variants A/B additionally the
  1.0 um RMS placeholder, 3.431 / 2.642 um). With `expected_flip: true` in a
  throwaway config: slidepos3 cross/circle 40X COMPLETE with every check
  passing; slidepos2 now FAILS on the flip check in the opposite direction
  (confirming the both-directions rule); variants A/B still fail only on the
  RMS placeholder. The driver gained `--expected-flip` and `--label`. A first
  attempt at the override silently did nothing because it edited only
  `defaults:` while the `instruments: palmrobo:` block (which overrides
  `defaults` in `resolve_instrument_config`) still said false; the driver now
  edits both and fails loudly if either line is missing.

  **Known limits, deliberately left as notes (in the plan file):** which real
  imagers mount slides sideways (default [0, 180] everywhere for now);
  `rotation_tolerance` and all other thresholds uncalibrated; on a mirrored
  imager the sign of a real slant inverts (no longer relevant: `max_shear`
  limits only the size of the slant -- see the follow-up below).
  RESOLVED LATER THE SAME DAY: the 14 older analysis scripts under scripts/
  that `black --check .` flagged were reformatted in a separate formatting-
  only commit (AST-identical), so the whole repo now passes `black --check .`.
  `save_transform`/`load_transform` (core.py, plan item 1.9) are NOT called by
  `lmd-register` or `lmd-preview-qc` -- only by their own round-trip tests --
  so no transform files are ever written and no stored rotation/shear numbers
  are consumed; the feature was deliberately kept (user decision) and the
  earlier worry about "old saved files" was dropped as a non-issue (the saved
  matrix is the full transform; the stored scale/rotation/shear are only a
  readable summary of it).
- **2026-12-03 (item 6a) -- PALMRobo file encoding: the writer now refuses text
  it cannot safely write. Full suite: 338/338 passing (264 before).**
  Checked every real PALMRobo file in the repo (the original sample and the four
  re-exports): all plain ASCII (CRLF line endings), no non-ASCII byte anywhere,
  so UTF-8 and cp1252 are identical for them. This does not prove the LMD can
  never emit a non-ASCII character, so the question of what encoding the LMD
  expects on import stays open for the lab. Decision (user): add a pre-write
  guard rather than trust the guess.
  `writer.py` gained `_check_text_fields_are_safe_to_write`, run at the top of
  `write_palmrobo` BEFORE anything is written (a failure leaves no partial file).
  It checks every text the writer copies from its inputs -- each point's name
  (the Comment column) and the passed-through Type, Color, Thickness, Laser
  function, CutShot, Area, Well, Objective columns -- and refuses, with a message
  naming the 1-based row, the point's name, the column, the offending value and
  character: (1) a value that is not a string; (2) a tab, line feed or carriage
  return (the file is tab-separated, one line per row, so these would add a
  bogus column or split a row); (3) any non-ASCII character, regardless of the
  `encoding` argument (a micro sign is valid cp1252 but may not be what the LMD
  expects). None triggers on real data: all six end-to-end runs behave as
  before and no run mentions "Refusing to write".
  **Process note (adversarial testing).** The first version checked only for
  non-ASCII. The user asked "did you try an adversarial test?" -- it had not.
  A throwaway probe (/tmp, not committed) of ~45 hostile inputs showed the
  non-ASCII check itself held (look-alike and invisible characters, DEL vs
  chr(128), a bad value in row 50 of 50, any encoding argument), but exposed
  two real gaps: non-string values crashed with an unhelpful TypeError, and a
  tab/newline/CR inside a name or copied column was written silently, corrupting
  the layout. The agent then argued both were over-engineering (the parsers
  always yield strings; a name read from a real PALMRobo file cannot contain a
  tab or newline because the parser splits on them; only a non-LMD CSV could);
  the user chose to add both anyway. Re-running the probe afterwards confirmed
  every case is now rejected with a clear message. 78 new tests (non-ASCII in
  the name and in each of the 8 metadata columns, non-string values for 4 bad
  types across all columns, each of the 3 layout characters across all
  columns, row identification, nothing written on failure, and regression
  guards that ordinary spaces/slashes/commas/dots/hyphens/parentheses and the
  real Objective text are untouched). Deliberately NOT guarded: an explicit
  wide `encoding` such as utf-16 (a caller's choice; the check is on the
  text, which is ASCII).
- **2026-12-04 -- DESIGN ONLY (no code): how the tool identifies which instrument
  rows are fiducials; replaces the "first N rows" rule and resolves the "phantom
  extra fiducial" limitation (plan Section 5 item 8).** Full design is in the
  development plan, Section 1.2.4 (with matching PLANNED REVISION notes in
  Sections 1.2, 2.7, 2.9 and a resolution note under Section 5). **Nothing is
  implemented yet; the shipped tool still uses the positional split.**

  **How it came up.** A README refresh was followed by an interactive discussion
  of the phantom-fiducial limitation. The user widened it to the underlying
  question: there is no generic, reliable way to know which rows of an arbitrary
  instrument file are fiducials. The LMD team controls the LMD side, but the
  slide goes to another lab, which images it and returns the file, so the LMD
  team cannot verify any positional rule ("how would they know for sure?").

  **Decisions (all from the user, one question at a time):**
  1. The "first N rows" rule is REMOVED, including any operator prompt of the
     form "are the first K rows fiducials?" (the LMD operator cannot know).
  2. Route 1 (primary): a `fiducial` column in the instrument file, added by the
     imaging lab by hand if needed. Accepted values, case-insensitive: `true`/`1`
     = fiducial; `false`/`0`/blank = not a fiducial; anything else is a hard
     fail naming the row (typos caught immediately).
  3. Route 2 (fallback): a fiducial designation file (`--fiducial-designation`,
     name suggested) read by ONE generic reader (CSV with `x`/`y` columns, or
     plain `x,y` lines). Fiducials identified by coordinates only (names/row
     numbers are not universal). Match to the main file within ~1e-6: all found =
     remove them from the targets; none found = main file is targets only;
     partial = hard fail (mismatched files). Neither route present = hard fail
     naming both.
  4. Count rule over K (instrument fiducials), I (intended), M (LMD measured):
     `K == I` proceeds; `K == I - 1` proceeds if the Section 2.6 rescue already
     identified the missing fiducial; `K == I - 1` with `M == I` is allowed only if
     the margin test decisively identifies the unmatched LMD fiducial and the
     operator confirms; any other `K` hard-fails. It does not catch a lab marking
     the wrong rows as fiducials; the correspondence/residual QC remains the
     backstop for that.
  5. Ordering unchanged: pairing is resolved by the correspondence search, and
     the operator is asked only when it differs from the file's row order.
  6. `--barcode <text>`: every covered filename (`--lmd-fiducials`,
     `--instrument`, and the designation file when given; NOT
     `--intended-fiducials`, a generic reusable pattern) must contain it as a
     case-sensitive substring of the filename. Required in `lmd-register`;
     optional in `lmd-preview-qc`.

  **Process notes.** The agent's early questions were badly phrased: an
  "ordering" question was asked three times without explaining what the ordering
  behavior was (the user had to say "explain it first"), and a question about the
  designation file's reader was asked twice before being made concrete. Two user
  replies arrived out of order and were applied when noticed. A separate plan file
  (`plans/fiducial_identification_plan.md`) was created first, then the user said
  not to create a separate planning doc; its content was folded into Section
  1.2.4 of the development plan and that file is to be removed.

  **Open points (decide at implementation):** both a column and a designation file
  given (hard fail suggested); the argument's exact name; a designated coordinate
  matching more than one row (hard fail suggested); header handling when the
  generic CSV parser gains the optional `fiducial` column; where the instrument-
  side missing-fiducial logic lives (thin wrapper over `identify_missing_fiducial`
  preferred). Existing fixtures, tests and scripts that rely on the positional
  split (including the calibration-study files and `scripts/run_register_e2e.py`)
  must be migrated deliberately.
- **2026-12-05 -- 40x vs 63x measuring-objective study on a second real data set
  (analysis only; no change to the shipped tool, its tests or any threshold).**
  New files `test_input_files/refiducialcoordinates_2/` (slide position 1 measured
  at both 40x and 63x; slide position 3 rotated, 40x only). Split by the
  `Objective` column into `test_input_files/generated_2/` by
  `scripts/generate_test_subsets_2.py`. Tests A (slidepos1 40x vs slidepos3 40x) and
  B (slidepos1 63x vs slidepos3 40x) via `scripts/analyze_objective_tests_AB.py` and
  `scripts/plot_objective_tests_AB.py`; mark-type precision via
  `scripts/analyze_mark_type_precision.py`. Full write-up, with caveats:
  `test_input_files/generated_2/README.md`.
  Findings (one slide, four ROIs, one slidepos3 file -- small-sample observations):
  fiducial full-fit RMS 0.29-0.32 um; `circle_center` ROI residuals 2.7 um (A) and
  1.3 um (B), higher than the fiducial leave-one-out error (0.4-1.2 um) even with
  matched objectives, so objective mismatch is NOT supported as the main cause of
  the ROI-vs-fiducial gap (the Hypothesis 3 in `test_input_files/generated/README.md`).
  A consistent dx of about -1 to -2.5 um on the circle ROIs needs replication.
  Slidepos3 `square_LL` is displaced by hundreds of um in a way proportional to each
  ROI's circle-to-corner vector; consistent with a wrong corner only if the ROI
  squares differ in size (about 240/120/80/34 um) -- OPEN QUESTION for the
  technician. No valid circle-vs-corner precision test is possible with the
  slidepos3 `square_LL` points; slidepos2 (old data) leans slightly toward corners,
  the slide-one repeat slightly the other way, both within sampling uncertainty.
  Test C (40x fiducials / 63x ROIs, one file as ground truth) was parked; its
  design was not settled.
- **2026-12-07 -- why are the `circle_center` ROI residuals larger than the fiducial
  residuals? (analysis only; no change to the shipped tool, its tests or any
  threshold).** Scripts `scripts/analyze_slidepos1_self_transform.py` and
  `scripts/analyze_roi_gap_raw_vectors_and_noise.py`; full write-up in
  `test_input_files/generated_2/README.md`. Findings (one slide, two mountings, four
  ROIs, five fiducials; Tests A and B share the same slidepos3 points): fitting slide
  one's fiducials onto themselves moves every ROI by exactly 0 (sanity check only).
  A Monte Carlo shows fiducial picking noise alone predicts about 0.2 um of ROI error
  against 1.3-2.7 um observed, so it is ruled out. Independent per-ROI picking noise
  large enough to match (0.75-1.5 um per coordinate) would make the four ROIs disagree
  among themselves by 0.7-1.3 um, but a 4-circle self-fit leaves only 0.28-0.37 um, so
  it does not explain both. Raw pairwise vectors (no fit): crosses and circles
  disagree between slides by about the same amount (1.1-2.0 um RMS); even the same
  mounting measured at 40x and 63x disagrees by about 1 um RMS, driven by one point in
  each set (ROI_0, M1); remounting adds about 1 um for both mark types. The low
  fiducial full-fit RMS was optimistic because the 5-point fit absorbs part of the
  disagreement. A shared offset of the ROI cluster relative to the fiducials is NOT
  addressed (pairwise vectors cancel it) and is the open question. A repeat-measurement
  experiment is proposed in the README, not run.
- **2026-12-14 -- third real data set: repeat picks of the same fiducials, 10 spread-out
  ROIs, and an overall conclusion across all three data sets (analysis only; no change
  to the shipped tool, its tests or any threshold).** New files
  `test_input_files/refiducialcoordinates_3/` (2026-12-11, all 40x, one mounting, slide
  never removed from the stage, one operator): `fiducial_measurement1/2/3.txt` (the same
  five cross fiducials picked at 14:11, 14:16, 14:33; rows in scrambled order, matched by
  name) and `ROI_marks.txt` (10 ROIs at 15:15 plus a fiducial pick identical to
  measurement3, counted once). Row No. 64 of the ROI file has the Comment `.` (assumed
  ROI_6; kept as `ROI_6?`; confirm with the technician). Full write-up with tables and
  caveats: `test_input_files/refiducialcoordinates_3/README.md`. Three new scripts,
  all verified by an independent plain-numpy recomputation:
  `scripts/analyze_repeat_pick_noise.py` (raw, fit-free repeat-pick noise),
  `scripts/analyze_repeat_pick_affine.py` (affine fits between picks: raw vs shift-removed
  vs full fit vs leave-one-out) and `scripts/analyze_roi_fiducial_choice_sensitivity.py`
  (ROIs registered with each fiducial pick; writes
  `test_input_files/generated_qc_runs/roi_fiducial_choice_sensitivity.png`, gitignored).
  Findings (five marks, three picks, ten ROIs, one slide, one operator, so small-sample
  numbers): (1) single-pick sigma about 0.5 um per coordinate once each pick's common
  shift is removed (0.73 um with it); pairwise vectors between marks differ by 1.2-1.5 um
  RMS between picks, the same as the 40x-vs-63x (1.06) and remount-and-rotate (1.4-1.7)
  comparisons of the second data set, so for the fiducials pick noise alone nearly
  accounts for the earlier remount disagreement and the earlier "remount adds about
  1 um" reading is not supported. (2) The later picks sit east of the first by 1.2-1.5 um
  at all five marks (dx positive at 5 of 5); the marks' directions agree (length of the
  mean unit vector 0.92-0.93 for the two pairs with meas1) but the size varies
  0.4-2.5 um by mark, most of the shift occurred between 14:11 and 14:16, and the affine
  fits between picks show no rotation or scale change (rotation 0.002-0.01 degrees,
  scale within 0.0001 of 1). The slide stayed on the stage, so the differences are a
  mix of operator pick variability and any stage or slide drift; this data cannot
  separate them and the pick order within a pass is unknown. (3) What the transform
  adds: leave-one-out RMS between picks 1.1-1.3 um (mean 1.22) against a raw 1.4 um
  and a full-fit RMS of 0.53 um (optimistic), so for points not used in the fit the
  transform adds little. (4) Registering the ROIs with each fiducial pick moves them
  0.57-1.57 um mean (0.46-0.68 um RMS for the mean-of-three and median-of-three frames),
  mostly one common vector; no growth with distance from the fiducial centroid (n = 10,
  correlations -0.22 to +0.52 with inconsistent signs); the fiducials move by the same
  amount as the ROIs, so the transform does not amplify the pick differences. (5) Mean
  vs median: medians are 0.1-0.2 um lower than means and change no conclusion.
  **Overall conclusion across the three data sets**: under the idealized conditions
  (one slide, one operator, LMD-class equipment, same-objective picks of centred marks,
  ROIs inside the fiducial footprint) registered ROIs land typically within about
  1-3 um of the intended position, most often 1-2 um (10-20% of the default 15 um target
  radius); ground-truth comparisons (data sets 1 and 2: 1.3-2.7 um) and the input
  variability floor (data set 3) agree in size, so most of this error is plausibly
  picking and stage noise rather than something the affine transform adds. Caveats: data
  set 3 does not measure ROI accuracy (the ROIs were measured once); only data sets 1
  and 2 compare ROIs with ground truth and they used four clustered ROIs; everything is
  the best case (no other instrument or operator, no objective mismatch between
  fiducials and ROIs); a 6.6 um systematic 10x-vs-63x ROI offset (data set 1, one
  session, not replicated) is not removed by the transform; `square_LL` at slidepos3 is
  off by tens to hundreds of um from an orientation-dependent labelling problem and is
  excluded; the roughly 2.7 um ROI residual of data set 2 Test A and the shared ROI
  offset candidate remain open. No QC threshold was changed or calibrated from these
  numbers. Suggested follow-ups (not done): randomised-order repeat picks of fiducials
  and ROIs, at least one remount, a second operator or instrument, and ROIs near and
  beyond the fiducial footprint.
- **2026-12-15 -- removed the "non-positional fiducial order" y/n prompt; framed all
  remaining prompts and the QC report in the terminal; replaced QUICKSTART.md with
  QUICKSTART.txt.** (1) User direction: the order of the fiducials in the input files
  is not important and the tool is designed to work regardless of it, so asking the
  operator to confirm a best correspondence that differs from file row order was just
  noise (it fired on real data set 3, `(3, 2, 1, 0, 4)` vs `(0, 1, 2, 3, 4)`, margin
  233 vs threshold 117). `resolve_fiducial_correspondence` now proceeds silently
  whenever the decisiveness margin passes, reordering the candidates to match the
  reference; an ambiguous margin is still a hard fail. `prompt_fn` is still accepted
  (so existing callers and the analysis scripts keep working) but is unused there. The
  other two interactive gates (missing fiducial, out-of-bounds targets) are unchanged.
  Plan Sections 1.2 and 1.5 and the README were updated; the three prompt tests in
  `tests/test_core.py` were replaced with two reordered-input tests (silent, and works
  with `prompt_fn=None`). (2) Terminal readability: every question is now framed with
  blank lines, `=` rule lines, a "QUESTION" heading and a `>>> Your answer (y/n):`
  marker (`_format_prompt` in `cli.py`), a blank line follows the answer, and the
  printed QC report is bracketed by "QC REPORT" / "END OF QC REPORT" rules. (3)
  `lmd-register` now creates the `--output` folder if missing (it crashed with
  FileNotFoundError writing the plots PDF). (4) One quickstart only, plain text, no
  markdown: `QUICKSTART.txt` (explains that `lmd-register`/`lmd-preview-qc` exist only
  inside the activated conda env and must not be prefixed with `python`; conda only,
  no mamba). Full suite: 340 passed.
