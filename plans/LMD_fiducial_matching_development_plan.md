# LMD Fiducial Matching Tool — Development Plan

## Status
Draft — covering Phases 1–3 (core library, parsers/writer/orchestration, automated QC). Phases 4 (validation) and 5 (documentation/rollout) from the original background document are deferred to a later planning pass.

## Source material
- [`LMD_fiducial_matching_background.txt`](../LMD_fiducial_matching_background.txt:1) — original design conversation and phased implementation plan.
- [`simplifed_PALM_import:export_format.txt`](../simplifed_PALM_import:export_format.txt:1) — **authoritative** real sample of the PALMRobo (LMD) import/export format. This is the **LMD import/writer format**: the exact file structure the tool's writer must produce, and which the LMD reads to find fiducials/ROIs. An input fiducial-measurement file has the identical structure but contains only the fiducial rows (no targets). See Section 1.5 for the detailed format specification.
- [`simplified_LMD_element_list_file.csv`](../simplified_LMD_element_list_file.csv:1) — **superseded/obsolete for format purposes.** An earlier sample that used a different (incorrect) single-row, semicolon-delimited structure with a Summary/Totals footer. Retained only as a historical artifact; the PALMRobo parser/writer must follow the `.txt` sample above, not this file.

---

## 1. Design decisions (locked in during design session)

### 1.1 Physical / scientific design (from background doc, confirmed)
- **Transform type**: affine, fit by least squares from matched fiducial pairs. Absorbs units, scale, anisotropic scale, shear, and axis flips automatically between instruments.
- **Fiducial constellation**: rough rectangle (4 corners) + 1 center point, deliberately asymmetric/chiral (no rotational or mirror symmetry) so exactly one correspondence fits well.
- **Registration model**: each instrument registers directly and independently to the LMD frame; never chained through another instrument.
- **Session model**: fiducials are re-measured at the start of an uninterrupted LMD session; the tool registers to the slide-as-it-currently-sits. The intended/etched fiducial positions are an **optional** redundancy check, not the primary registration reference — the freshly measured LMD fiducials are always the primary reference for the instrument-to-LMD affine fit. (Note: when the intended/etched file *is* provided, the measured-vs-intended comparison, Section 2.6, is no longer merely "passive" — it actively hard-fails and blocks output on detecting a likely wrong/damaged slide or scrambled correspondence. "Optional" describes whether the file is supplied at all; it does not mean the check is advisory-only once supplied.)
- **Intended/etched fiducial file provenance**: this file is exported directly from the LMD software itself (by the LMD operator, at the time of etching) — it is **always** in the PALMRobo format (Section 1.5), the same as the freshly-measured LMD fiducial file. Both use `parse_palmrobo` / `instrument_type="palmrobo"`; there is no separate parser or format needed for this file. This also means the intended/etched file is available immediately after etching, well before the sample is ever imaged on a non-LMD instrument — making it usable as the reference frame for the early preview checkpoint (Section 2.9).

### 1.2 Fiducial identity & correspondence (clarified during this session)
- Fiducials are expected to be labeled/ordered consistently, **but the tool must never blindly trust that**.
- Fiducial count `N` is **not hardcoded**. It is determined at runtime from the number of rows in the LMD fiducial reference file (`N = len(lmd_fiducial_points)`), supporting N ≥ 4 generically (current physical design uses N = 5: 4 corners + center).
  - If `N < 4`, the tool raises a clear, early, descriptive error (not a deep numpy/LOO-CV crash), since a meaningful affine fit + leave-one-out cross-validation both require at least 4 points.
- In any instrument file, the **first N rows are taken as fiducial candidates by position**; all subsequent rows are targets/objects of interest. (We do not need to search for fiducials among a mixed, unordered set — only verify that the first N rows are correct.)
- **Verification flow** (applied to the first-N-rows candidate set against the LMD reference fiducials):
  1. **Correspondence search** (hard gate): always run a brute-force permutation search (all `N!` orderings — trivial for realistic N, e.g. 120 for N=5) to find the assignment of candidate fiducials to LMD reference fiducials that minimizes affine-fit residual. Compute the best and second-best residuals and a **decisiveness margin** between them (see Section 1.2.3 for exactly how this margin and its pass/fail threshold are computed).
     - If the margin fails the threshold → **hard fail** (correspondence is genuinely ambiguous; refuse to proceed).
  2. If the best correspondence **passes** the margin threshold but **disagrees** with the naive positional order → **warn and require confirmation**:
     - Interactive terminal run: prompt the operator with a y/n confirmation before proceeding with the inferred (non-positional) correspondence.
     - Non-interactive/scripted run (`--assume-yes` / `--force` flag): auto-proceed, but log a **loud warning** in the QC report instead of blocking.
  3. If the best correspondence passes the margin threshold **and** agrees with positional order → proceed silently.
  - **(Superseded) An earlier step 1 here was a separate "geometric shape check"** (soft warning, comparing pairwise-distance ratios in naive positional order). It was implemented in Phase 1 (item 1.3) and then **removed** after design review: it was found to be strictly redundant with the correspondence search above, since that search already evaluates the naive positional assignment (via a full affine fit) as one of its `N!` candidates, and makes a more rigorous, geometry-grounded decisiveness judgment (the margin vs. `R_worst_case`) than a crude pairwise-ratio comparison could. It added a second, uncalibrated tolerance threshold to configure/maintain without covering any failure mode the correspondence search didn't already catch (e.g. it produced spurious warnings for a legitimately anisotropic-scaling instrument that the correspondence search correctly and decisively resolved anyway). See `PROGRESS.md` for the full discussion.
- There is **no separate fiducial-geometry template file**. The LMD fiducial reference file provided at runtime **is** the ground-truth constellation shape for the correspondence search — no config duplication needed.
- Full geometric correspondence inference (the "unlabeled fiducials" fallback described at length in the background doc) is **not required** as the primary path, since fiducials are expected to be labeled/ordered; it is used only as the verification/rescue mechanism described above, not as a blind classification step across a mixed fiducial+target point cloud.

### 1.2.1 Mirrored / flipped instrument views
Some instruments may image the slide from the opposite side relative to the LMD (e.g., imaging from above vs. below the slide), producing a **mirror-image** fiducial constellation rather than merely a rotated/scaled one. This is handled correctly by the existing design, with no special-casing required, for three reasons:
1. **The affine fit already models reflections.** A mirror image is mathematically a valid affine transform with a negative-determinant linear part (`flip_detected=True`). Section 1.1's requirement that affine absorb "axis flips" already covers this — `fit_affine_transform` (1.6) will simply recover a flipped transform with small residuals; no branch logic needed.
2. **The correspondence search (1.4) is unaffected**, because it fits a full (reflection-capable) affine transform for every candidate permutation. Provided the fiducial constellation is genuinely chiral and asymmetric (no mirror symmetry — already a hard design requirement from the background doc, Section 1.1), the mirror image of the correct correspondence remains geometrically distinct from all 119 (at N=5) incorrect permutations. The decisiveness margin should remain large even under reflection. *If the constellation were accidentally mirror-symmetric, a flipped instrument view could become genuinely ambiguous with some wrong permutation — this is one more concrete reason the chirality requirement is mandatory, not optional.*
3. **The geometric shape check (1.3) is flip-invariant for free**, since it compares pairwise distances, and reflections (like rotations) preserve all pairwise distances. A legitimately mirrored constellation will still pass the shape check.
- **Operational consequence**: the only thing that needs explicit handling is QC *reporting*, not the math. An instrument that legitimately always images with a flip would otherwise trigger a spurious "unexpected flip" warning on every single run. See the `expected_flip` config setting in Sections 2.1 and 3.3.

### 1.2.2 Instrument registry (onboarding new instruments)
Adding a new non-LMD imaging instrument requires three distinct kinds of information, which are stored in two different places:

1. **Format knowledge** (becomes **code**): column layout, delimiter, header/footer structure, text encoding. This becomes a new parser function in `parsers.py` (see Section 1.4's scope and the `parse_generic_csv` template, item 2.3).
2. **Instrument *behavior* settings** (becomes **config data**): most importantly `expected_flip` (Section 1.2.1) — whether this instrument's fiducial constellation is expected to appear mirrored relative to the LMD frame — plus optional per-instrument overrides of QC thresholds (e.g. a lower-precision instrument may legitimately need a looser residual RMS threshold). These live in the YAML config, keyed by instrument type (see Section 2.1's revised config structure).
3. **Example/fixture data** (used only for **testing**, not runtime): a real example export file from the instrument, used to validate the new parser against real-world edge cases, per the background doc's Phase 2 guidance.

**Mechanism — instrument registry + explicit flag + auto-detect verification:**
- A central **instrument registry** (a plain dict in `parsers.py`, e.g. `INSTRUMENT_REGISTRY: dict[str, InstrumentSpec]`) maps an `instrument_type` string key (e.g. `"palmrobo"`, `"generic_csv"`) to an `InstrumentSpec` NamedTuple holding: the parser function, and a **detector function** (`detect_fn(path) -> bool`) that sniffs the file's content/header to guess whether a given file matches that format.
- The CLI requires an explicit `--instrument-type <name>` flag (operator always states which instrument/parser to use — no guessing required for correctness).
- **Auto-detect verification** then runs underneath as a safety net: every registered detector function is run against the instrument file. If exactly one detector matches and it disagrees with the operator-specified type → **warn loudly** ("file looks like format X, but you specified Y"). If no detector matches → warn that the file doesn't clearly match any known format, but still trust the explicit flag. If the specified type's own detector matches → proceed silently.
- This design is deliberately forward-compatible with eventually making `--instrument-type` **optional**, at which point the same detector functions alone could select the parser (requiring an unambiguous single match). No architecture change is needed to make that future switch — only a CLI-logic change, since the registry and detectors already exist from day one.
- The `instrument_type` key is also used to look up that instrument's config block (`expected_flip`, threshold overrides) from the YAML config — one flag drives both parsing and QC behavior consistently.

### 1.2.3 Correspondence decisiveness margin — a noise-free, auto-computed threshold
The correspondence search (1.2 step 2) needs a principled way to decide "is the best match decisively better than the runner-up, or is this genuinely ambiguous?" Working through this during design revealed that **this threshold requires no instrument noise data at all** — it can be computed automatically, deterministically, and cheaply, directly from the LMD reference file alone.

**Why instrument noise doesn't matter here.** The correspondence search distinguishes a *categorically* different kind of error than measurement noise: a wrong point-to-point assignment forces mismatched points into a single affine transform, producing residual error on the scale of the constellation's own physical size (tens–hundreds of µm) — not the instrument's measurement jitter, which is expected to be small relative to the constellation's physical size (**the exact real-world magnitude of that jitter is not yet known/measured for any real instrument — see Section 5, item 1 — this section's argument only relies on it being small relative to constellation size, not on any specific numeric value**). These differ by orders of magnitude by design, precisely because the constellation is deliberately chiral/asymmetric (Section 1.1). If a well-designed constellation ever makes a wrong correspondence competitive with the right one, no amount of noise-floor knowledge rescues that — it indicates a genuine constellation-design flaw, not a measurement-precision problem. So noise is irrelevant to this particular check; it's a pure geometry question about the fiducial layout itself. (Contrast this with the per-fiducial **residual RMS threshold**, Section 3.1 — that check genuinely does need real instrument noise data, since it's judging "is this specific achieved fit-quality normal or alarming," which is inherently relative to what the instrument can physically achieve. The correspondence margin and the residual RMS threshold are different checks solving different problems — only the latter needs instrument characterization data.)

**The computation — `R_worst_case`, a deterministic, instrument-agnostic design-quality score:**
1. Take the LMD reference file's own `N` fiducial points (no instrument data involved).
2. For every one of the `N!` permutations of these points (excluding the identity), fit an affine transform mapping the permuted points back onto the original points, and record the residual. (The identity permutation trivially gives residual 0 and is excluded.)
3. `R_worst_case` = the smallest residual among all non-identity permutations — i.e., the hardest wrong-permutation case to distinguish from "correct."

This is computed **automatically every run**, directly from whatever LMD reference file is supplied — cheap (≤120 fits at N=5; grows as `N!` but stays trivial for realistic fiducial counts), exact, and requiring zero noise/instrument data. It is also, as a side effect, a useful **constellation design-quality indicator**: if `R_worst_case` ever comes out small on a real etched slide, that's an early warning the physical fiducial layout itself is too close to symmetric and should be redesigned, independent of which instrument is being analyzed.

**The threshold:**
```
threshold = margin_fraction × R_worst_case

PASS if: (second_best_residual − best_residual) > threshold
```
`margin_fraction` (e.g. a placeholder default of 0.5) is the only tunable knob — a dimensionless fraction of the constellation's own theoretical worst-case separation, with no dependency on instrument noise or any external measurement. It lives in the YAML config (Section 2.1) like other placeholder thresholds.

### 1.3 Units
- No explicit units tracking or conversion logic anywhere in the pipeline. The affine fit mathematically absorbs any scale difference between instruments (that's the whole point of recovering a `scale` parameter).
- A units mismatch (e.g., an instrument accidentally reporting nanometers instead of micrometers) is **detected indirectly** by the transform-parameter sanity check (recovered scale falls far outside a physically plausible range) — this check doubles as the units-mismatch detector described in the background doc, with no need for a separate units system.

### 1.5 PALMRobo file format specification (corrected, authoritative)
The PALMRobo import/export format was initially mis-specified in an earlier sample file; [`simplifed_PALM_import:export_format.txt`](../simplifed_PALM_import:export_format.txt:1) is the corrected, authoritative sample. Key structural facts, all parser/writer work (Section 2.3/2.5) must follow this spec exactly:

- **Delimiter**: tab-separated (`\t`), not comma/semicolon-separated.
- **Header block** (lines 1–7): literal first line `PALMRobo Elements`, a `Version:` line, a `Date, Time :` line, a blank line, a `MICROMETER` units line, an `Elements :` line, and a blank line.
- **Column header row** (one line): `Type\tColor\tThickness\tNo\tLaser function\tCutShot\tArea\tZ\tWell\tObjective\tComment\tCoordinates\t` — note there is **no dedicated "Name" column**; the fiducial/target name lives in the **`Comment`** column.
- **Each element is exactly two physical lines**, with a blank line separating consecutive elements:
  1. The **main data row**: tab-separated values for `Type, Color, Thickness, No, Laser function, CutShot, Area, Z, Well, Objective, Comment` (the element's name), with a trailing empty `Coordinates` column (the coordinate value itself is on the *next* line, not this one).
  2. The **coordinate row**: a literal `.` followed by a tab, then the `x,y` coordinate pair as a single comma-separated token (e.g., `.\t132289.3,45294.7`).
- **No footer.** Unlike the earlier (incorrect) sample, this format has **no** `Summary for Colors :` / `Totals :` section — the file simply ends after the last element's coordinate line (with a couple of trailing blank lines in the sample).
- **Name extraction**: `Point.name` = the `Comment` field value from an element's main data row (e.g. `m0_40X_cross_center`, `ROI_0_center circle_40x`).
- **Coordinate extraction**: `Point.x, Point.y` = the two comma-separated floats on the following `.`-prefixed line.

### 1.4 Scope boundaries for this plan (Phases 1–3 only)
- **In scope**: format-independent core (Phase 1), PALMRobo parser/writer + one generic synthetic-CSV parser template + orchestration/CLI (Phase 2), full automated QC layer with Markdown report + plots (Phase 3).
- **Deferred to a later plan**: controlled-slide validation, physical closed-loop LMD validation, operator protocol documentation, onboarding-new-instruments documentation (Phases 4–5 of the background doc).
- **Deferred within QC**: cross-instrument consistency check (comparing the same object imaged on two different instruments) is out of scope for this phase, since each CLI invocation processes exactly one instrument file; it requires multi-run comparison logic that will be designed separately later.
- **Deferred**: CI (GitHub Actions or similar) — local `pytest` runs are sufficient for now; can be added later with low effort if the repo becomes shared/collaborative.

---

## 2. Development environment & tooling

### 2.1 Language & environment
- **Python**: 3.10+
- **Environment manager**: conda/mamba (common in scientific imaging labs). Environment defined in `environment.yml` at the repo root.
- **Package management within the env**: the project itself is installed in editable mode (`pip install -e .`) inside the conda env, so `import lmd_fiducial_matching` works from anywhere and the CLI entry point is on `PATH`.

### 2.2 Core dependencies
| Package | Purpose | Notes |
|---|---|---|
| `numpy` | Numerical arrays, linear algebra | |
| `scikit-image` | `skimage.transform.estimate_transform('affine', ...)` for the affine fit | Pin an exact version; verify whether the installed version uses the older `.estimate()` method-based API or the newer `AffineTransform.from_estimate(src, dst)` classmethod API (these differ between scikit-image releases — confirm via Context7 or the installed version's docs before writing Phase 1.6, and pin accordingly in `environment.yml`). |
| `pyyaml` | Reading/writing YAML config, transform persistence, and QC threshold files | |
| `matplotlib` | Fiducial constellation / residual plots for the QC report | |
| `pytest` | Test runner (TDD workflow) | |
| `black` | Code formatting | |

No RANSAC / OpenCV dependency — outlier detection is handled by the project's own residual and leave-one-out QC checks (see Section 1 and Phase 3 below), not by the fitting library.

### 2.3 Testing & workflow conventions
- **TDD workflow**: for every unit of functionality in the todo list below, write the failing test(s) first, then implement the minimal code to pass, then refactor. Each todo item in Section 4 is scoped to be a reasonable single TDD cycle (or small cluster of cycles).
- **Test runner**: `pytest`, invoked as `pytest` from the repo root (auto-discovers `tests/`).
- **Formatting**: `black .` run before committing; no enforced linter beyond formatting for this phase (can add `ruff` or `flake8` later if desired).
- **No CI** for this phase — tests are run locally. This can be revisited later if the repo becomes shared/collaborative (a basic GitHub Actions workflow running `pytest` on push would be a low-effort addition at that point).

### 2.4 Coding style: functional over object-oriented
- **Data containers**: `typing.NamedTuple` subclasses with **no methods** (e.g. `Point`, `TransformResult`, `QCResult`, `CorrespondenceResult`). These provide field-name type-checking and self-documentation (catching typos like `point.naem` immediately) without introducing object-oriented behavior — they are purely structured data, consistent with the project's "fail loudly" philosophy.
- **Behavior**: implemented exclusively as free (module-level) functions that take data in and return new data out. No mutation of inputs, no classes with methods, no inheritance hierarchies.
- **Validation**: enforced via free functions (e.g. `make_point_set(points) -> list[Point]` that validates name uniqueness and raises `ValueError` with a clear message on duplicates), not via constructors/`__post_init__` on a class.
- **Error handling**: raise built-in exceptions (`ValueError`, `RuntimeError`) with clear, specific messages for hard failures (per the "fail loudly" principle in the background doc). Use a dedicated lightweight `Warning`-like NamedTuple or logging call for soft/non-blocking warnings that get aggregated into the QC report, rather than Python's `warnings` module, so warnings are structured data the QC reporter can render — not just console noise.

### 2.5 Encoding note (PALMRobo format quirk)
- The **superseded** sample ([`simplified_LMD_element_list_file.csv`](../simplified_LMD_element_list_file.csv:1)) exhibited mangled µm² characters (`�m�`) when read as UTF-8, consistent with Windows-1252 (cp1252) encoding. The **corrected, authoritative** sample ([`simplifed_PALM_import:export_format.txt`](../simplifed_PALM_import:export_format.txt:1), Section 1.5) uses the plain-ASCII word `MICROMETER` instead of a µm² symbol, so it shows no direct evidence of encoding either way in this excerpt. **Open question**: confirm whether the real PALMRobo export is cp1252, UTF-8, or plain ASCII before hardcoding an encoding in Section 2.3's parser — default to attempting UTF-8 first with a documented cp1252 fallback (try/except on `UnicodeDecodeError`) until this is confirmed, rather than assuming cp1252 unconditionally.

## 3. Repository & code structure

```
LMD_fiducial_matching/
├── environment.yml                  # conda env spec (python, numpy, scikit-image, pyyaml, matplotlib, pytest, black)
├── pyproject.toml                   # package metadata + editable install config
├── README.md                        # setup + usage instructions
├── .gitignore
├── plans/
│   └── LMD_fiducial_matching_development_plan.md   # this document
├── config/
│   └── qc_thresholds.example.yaml   # example/default QC threshold config (placeholder values)
├── src/
│   └── lmd_fiducial_matching/
│       ├── __init__.py
│       ├── core.py          # Point, TransformResult, QCResult NamedTuples; matching, fitting,
│       │                     # residuals, LOO-CV, correspondence search, transform persistence
│       ├── parsers.py        # INSTRUMENT_REGISTRY, select_parser(), parse_palmrobo(), detect_palmrobo(),
│       │                     # parse_generic_csv(), detect_generic_csv()
│       ├── writer.py         # write_palmrobo()
│       ├── qc.py             # individual QC check functions + run_qc_checks() aggregator
│       ├── plotting.py       # plot_fiducial_constellation()
│       ├── reporting.py      # generate_qc_report() (Markdown + terminal summary)
│       ├── config.py         # load_config() for YAML thresholds
│       └── cli.py            # argument parsing + orchestration entry point
└── tests/
    ├── fixtures/
    │   ├── palmrobo_fiducials_only.txt      # synthetic, mirrors simplifed_PALM_import:export_format.txt structure
    │   ├── palmrobo_fiducials_and_targets.txt
    │   └── generic_instrument.csv           # synthetic name,x,y fixture
    ├── test_core.py
    ├── test_parsers.py
    ├── test_writer.py
    ├── test_qc.py
    ├── test_reporting.py
    ├── test_config.py
    └── test_cli.py            # end-to-end integration tests
```

**Module responsibility summary:**
- `core.py` — the format-independent heart of the tool (background doc's "Layer 2"). Never depends on any specific instrument format.
- `parsers.py` — the only part that changes as new instrument formats are learned (background doc's "Layer 1"). Each parser is isolated so a format change touches only its own function.
- `writer.py` — the LMD-format writer (background doc's "Layer 3").
- `qc.py` — all automated quality-control checks (Phase 3), consuming `core.py` outputs.
- `plotting.py` / `reporting.py` — human-facing output: diagrams and the Markdown QC report.
- `config.py` — loads the YAML threshold config, applies defaults, allows CLI overrides.
- `cli.py` — thin orchestration layer gluing parse → verify → fit → transform → QC → write → report together; the only place that knows about file paths and argument parsing.

## 4. Phased task list

### 4.1 Phase 0 — Scaffolding

**0.1 Project scaffolding**
Create the src-layout package (`src/lmd_fiducial_matching/` with empty `core.py`, `parsers.py`, `writer.py`, `qc.py`, `plotting.py`, `reporting.py`, `config.py`, `cli.py`), mirrored `tests/` directory, `pyproject.toml` (editable install via `pip install -e .`), `environment.yml` (python>=3.10, numpy, scikit-image, pyyaml, matplotlib, pytest, black), and `.gitignore`.
*Acceptance*: `mamba env create -f environment.yml && pip install -e .` succeeds; `import lmd_fiducial_matching` works; `pytest` runs (with zero tests) without error.

**0.2 README stub**
Document conda env setup, editable install, and `pytest` invocation in `README.md`.
*Acceptance*: a new contributor can follow the README alone to get a working dev environment.

---

### 4.2 Phase 1 — Core library (format-independent)

**1.1 Core data types**
Define `Point` (name: str, x: float, y: float, is_fiducial: bool) and `TransformResult` (matrix, scale, rotation, shear, flip_detected) as `typing.NamedTuple`s in `core.py`, with no methods. Write tests first for a `make_point_set(points) -> list[Point]` free function that validates (a) name uniqueness, raising `ValueError` with a clear message listing the duplicate name(s), and (b) name non-emptiness, raising `ValueError` identifying which point(s) by position/index have an empty/whitespace-only name — both are hard failures, consistent with the fail-loudly philosophy, since names flow into diagnostic messages and the final LMD output file where ambiguous or missing labels are a real operational hazard once the sample is back on the LMD.
*Acceptance*: tests cover unique-names-pass, duplicate-names-raise, empty-name-raise, and whitespace-only-name-raise cases.

**1.2 Fiducial count & extraction**
Implement `determine_fiducial_count(lmd_points) -> int` returning `len(lmd_points)`, raising a clear `ValueError` if the count is `< 4` (explicitly naming this as insufficient for a meaningful affine fit + LOO-CV, not a generic error). Implement `split_fiducials_and_targets(points, n) -> (fiducial_candidates, targets)` taking the first `n` rows as fiducial candidates and the rest as targets, by position; raise a clear error if `len(points) < n`.
*Acceptance*: tests for exact boundary cases (`n=4` passes, `n=3` raises; instrument file with fewer than `n` total rows raises).

**1.3 (REMOVED — superseded by 1.4) Geometric shape check**
A `check_constellation_shape()` soft-warning check (pairwise-distance ratios, naive positional order) was implemented here and then **removed** after design review. It was found to be strictly redundant with the correspondence search (1.4): that search already evaluates the naive positional assignment, via a full affine fit, as one of its `N!` candidates, and makes a more rigorous, geometry-grounded decisiveness judgment (the margin vs. `R_worst_case`) than a crude pairwise-ratio comparison could. It also produced spurious warnings for legitimately anisotropic-scaling instruments that 1.4 correctly and decisively resolves anyway, with no corresponding safety benefit — see PROGRESS.md for the full discussion. No replacement function is needed; 1.4 covers this role.

**1.4 Correspondence search (hard gate)**
Implement a brute-force permutation search over all `N!` orderings of `candidate_points` against `reference_points`, fitting an affine transform for each candidate assignment and recording its residual. Return a `CorrespondenceResult` (NamedTuple: `best_assignment`, `best_residual`, `second_best_residual`, `margin`). Use `itertools.permutations`. Additionally implement `compute_r_worst_case(reference_points) -> float` per Section 1.2.3: permute `reference_points` against themselves over all non-identity `N!` orderings, fit an affine transform for each, and return the smallest resulting residual — this is a pure function of the LMD reference geometry alone, requiring no instrument data.
*Acceptance*: tests at N=4 and N=5 confirming the correct assignment is found for a known-correct scrambled input; a deliberately symmetric/ambiguous fiducial layout test confirms `R_worst_case` is small (near zero), demonstrating the decisiveness check would correctly flag it; a **mirrored-instrument-view test** (apply a reflection, e.g. negate the x-coordinate, to a chiral/asymmetric synthetic constellation before fitting) confirms the correspondence search still finds the correct assignment with a large, decisive margin — validating the flip-handling behavior described in Section 1.2.1; a test confirming `compute_r_worst_case` returns the same value regardless of any instrument data (pure function of `reference_points` only).

**1.5 Correspondence enforcement flow**
Implement the orchestrating decision function (e.g. `resolve_fiducial_correspondence(candidates, reference, margin_fraction, assume_yes, prompt_fn) -> ResolvedCorrespondence`) wiring together: correspondence search → compute `r_worst_case = compute_r_worst_case(reference)` and `threshold = margin_fraction * r_worst_case` (per Section 1.2.3 — no instrument noise data involved) → hard-fail (raise) if `margin <= threshold` → if best assignment differs from naive positional order but passes the threshold, invoke `prompt_fn` (injectable for testability) for a y/n confirmation unless `assume_yes=True`, in which case auto-proceed with a logged warning → otherwise proceed silently. (Note: an earlier design included a shape-check-warning sub-step here; removed, see 1.3.)
*Acceptance*: tests covering all branches — hard-fail-on-ambiguous-margin, prompt-called-and-confirmed, prompt-called-and-declined (raises/aborts), assume-yes-skips-prompt-but-warns, and the fully-agreeing-silent-pass case. Stdin/prompt is mocked/injected, not read from real stdin in tests.

**1.6 Affine fit & residuals**
Implement `fit_affine_transform(src_points, dst_points) -> TransformResult` using `skimage.transform.estimate_transform('affine', src, dst)` (confirm via Context7 whether the installed scikit-image version exposes `.estimate()` vs. the newer `AffineTransform.from_estimate()` classmethod, and pin the dependency version accordingly before writing this code). Expose `.params` (matrix), `.scale`, `.rotation`, `.shear`, and the determinant sign of the linear part (flip detection) as the `TransformResult` fields. Implement `compute_residuals(transform, src, dst) -> (per_point_residuals: list[float], rms: float)`.
*Acceptance*: tests fitting a known affine transform from synthetic matched points recover the exact (noise-free) parameters within floating-point tolerance, and residuals are ~0; a known-noisy case recovers parameters within a documented tolerance band.

**1.7 Transform application**
Implement `apply_transform(transform, target_points) -> list[Point]` as a pure function returning new transformed `Point`s (names preserved, `is_fiducial=False`), without mutating input.
*Acceptance*: test applying a known transform to known points yields known expected outputs.

**1.8 Leave-one-out cross-validation**
Implement `leave_one_out_cv(fiducials) -> LooCvResult` (NamedTuple: `per_point_errors: dict[name, float]`, `center_point_name: str`, `center_point_error: float`) generalized for `N >= 4`. Identify the "center"/interior point via a centroid-distance heuristic (the fiducial closest to the centroid of all fiducials) — document this assumption clearly in the docstring, since it's a heuristic rather than metadata-driven.
*Acceptance*: tests with a synthetic 5-point constellation (4 corners + 1 true center) confirm the heuristic correctly identifies the center point and that LOO error is near-zero for noise-free synthetic data.

**1.9 Transform persistence**
Implement `save_transform(transform: TransformResult, metadata: dict, path)` and `load_transform(path) -> (TransformResult, metadata)` serializing to/from YAML, including the matrix, scale, rotation, shear, flip flag, and metadata (timestamp, input filenames, fiducial names used).
*Acceptance*: round-trip test — save then load, confirm the loaded `TransformResult` and metadata exactly match the original.

**1.10 Phase 1 synthetic test suite**
Build a shared test-fixture generator: produce a known affine transform, apply it to synthetic N-point constellations (test at N=4, 5, 6 for generality), add calibrated Gaussian noise, and confirm the core recovers the transform within a documented tolerance across repeated trials. Add explicit failure-path tests: fewer than 4 shared fiducials, non-unique names, collinear fiducials (via condition-number inspection — see note below), and the ambiguous-correspondence case from 1.4.
*Note*: the collinearity/condition-number check itself is formally a Phase 3 QC feature (3.4), but a basic numerical sanity test belongs here in Phase 1 to confirm `fit_affine_transform` doesn't silently produce garbage (e.g., raises or returns a flagged/NaN result) on a degenerate input, even before the dedicated QC check exists.
*Acceptance*: full synthetic + failure-path suite passes.

**1.11 Phase 1 exit check**
Run the full `pytest` suite scoped to `core.py` and its tests. All synthetic recovery tests and all failure-path tests pass.
*Acceptance*: `pytest tests/test_core.py` is green; this is the gate before starting Phase 2.

### 4.3 Phase 2 — Parsers, writer, and orchestration

**2.1 YAML config module (REVISED — no built-in defaults, no silent fallbacks)**
*Design correction, post-implementation review (see PROGRESS.md for full discussion):* the original design below allowed `load_config(path=None)` to silently return a built-in default config, and allowed `resolve_instrument_config` to silently fall back to shared `defaults` for any `instrument_type` lacking its own explicit block under `instruments:`. Both were found to violate the project's own "fail loudly, never silently" philosophy (Section 2.4): an operator omitting `--config`, or using an instrument_type nobody has explicitly configured yet, would get a fully-functional run using thresholds they never saw or approved — the exact kind of unverified unknown-unknown this tool exists to prevent elsewhere (e.g. the correspondence-ambiguity hard gate, the measured-vs-intended hard gate). **Revised design**: `load_config(path) -> dict` takes a **required** `path` argument (no default, no `None` case, no built-in fallback config baked into the code) — every run must point at an explicit, operator-reviewed YAML file. `resolve_instrument_config(config, instrument_type, cli_overrides=None) -> dict` now **raises `ValueError`** (clearly naming the missing `instrument_type` and listing which instruments *are* configured) if `instrument_type` has no block under `config["instruments"]`, instead of silently merging defaults-only. This means **every instrument_type the tool will ever be run against must have an explicit block in the config file** (even if that block is empty, `{}`, to deliberately opt in to "just use defaults for this one") — onboarding a new instrument now requires a one-line, visible, intentional config edit rather than working "by accident" via silent fallback. The example file `config/qc_thresholds.example.yaml` remains as a **documented starting template** the operator copies and edits — it is no longer read by any code path as a hidden default.
Implement `config.py` with `load_config(path) -> dict` loading a single YAML file structured as:
```yaml
defaults:
  residual_rms_threshold: <placeholder>   # needs real instrument noise/repeatability data to tune (see Section 1.2.3 note)
  tolerance_fraction: 1.0                  # LOO-CV accuracy threshold = tolerance_fraction * --target-radius (per-run operator
                                            # input, not a config value — see Section 2.7/2.9); 1.0 = warn if estimated
                                            # interior error exceeds the full target radius.
  scale_range: [<min>, <max>]
  rotation_range: [<min>, <max>]
  shear_range: [<min>, <max>]
  margin_fraction: <placeholder, e.g. 0.5>   # correspondence decisiveness threshold = margin_fraction * R_worst_case;
                                              # see Section 1.2.3 — this is a pure geometry fraction, NOT an instrument
                                              # noise parameter, so it does not need per-instrument noise calibration.
  bounds_expansion_factor: <placeholder, e.g. 1.25>   # output-domain bounds check (Section 3.5, REDESIGNED):
                                              # targets must fall within [the convex hull of the fitted LMD
                                              # fiducial positions] expanded by this dimensionless factor around
                                              # its centroid. Replaces the old fixed lmd_working_area_bounds
                                              # absolute box -- self-calibrates per run/per slide instead of a
                                              # separately-maintained absolute coordinate box.
  expected_flip: false
  rigid_residual_threshold: <placeholder>   # measured-vs-intended check (Section 2.6): max acceptable residual of the
                                              # best-fit rotation+translation (no reflection) alignment between measured
                                              # and intended fiducials, AFTER correspondence resolution; not a raw
                                              # coordinate-offset threshold, since a different mount slot can legitimately
                                              # produce a large offset — only post-alignment shape-mismatch matters here.
instruments:
  palmrobo:
    expected_flip: false
  generic_csv:
    expected_flip: false
    # any key here overrides the corresponding "defaults" value for this instrument only
```
Resolve effective settings for a given `instrument_type` by merging `defaults` with that instrument's block (instrument-specific values override defaults; unspecified keys within a *configured* instrument's block fall back to `defaults`). **`instrument_type` MUST have its own explicit block under `instruments:`** — `resolve_instrument_config` raises `ValueError` (naming the missing `instrument_type` and listing which instruments are configured) if it does not; there is no silent "defaults-only" fallback for an unconfigured instrument (see the design-correction note above this item). Ship a documented example file (`config/qc_thresholds.example.yaml`) as a **copy-and-edit starting template** (not a runtime fallback) with clearly-commented placeholder values. Values are further overridable via CLI flags (CLI value takes precedence over instrument config value takes precedence over defaults).
*Acceptance*: tests for loading a custom YAML file; `load_config` with no `path` argument is a `TypeError` (required argument), not a supported "use built-in defaults" call path; `load_config` raises a clear `ValueError` if the file is missing the required `defaults:` key; per-instrument override merging (an instrument block overriding one default key while inheriting the rest); an unconfigured-`instrument_type` test confirms `resolve_instrument_config` raises `ValueError` naming the missing type and listing configured instruments (not a silent defaults-only fallback); CLI-override precedence.

**2.2 Instrument registry**
Implement an `INSTRUMENT_REGISTRY: dict[str, InstrumentSpec]` in `parsers.py`, where `InstrumentSpec` is a `typing.NamedTuple` with fields `parser_fn` and `detect_fn`. Register `"palmrobo"` and `"generic_csv"` entries (parser functions from 2.3/2.4 below; detector functions per instrument, e.g. `detect_palmrobo(path)` sniffing for the literal first line `"PALMRobo Elements"`, and `detect_generic_csv(path)` sniffing for a `name,x,y` header). Implement `select_parser(instrument_type, path) -> list[Point]` that: first, if `instrument_type not in INSTRUMENT_REGISTRY`, raises a clear `ValueError` immediately listing the unrecognized value and all currently registered valid options (e.g. `"Unknown instrument type: 'palmrbo'. Valid options: palmrobo, generic_csv"`) — never a generic `KeyError`; otherwise looks up the registry, runs the chosen parser, and additionally runs **all** registered detectors against `path` for the auto-detect verification check described in Section 1.2.2: if exactly one *other* detector matches and disagrees with `instrument_type`, return/log a warning; if no detector matches, log a softer warning; otherwise proceed silently.
*Acceptance*: tests for correct parser dispatch by `instrument_type`; an unrecognized-`instrument_type` test confirms a clear `ValueError` listing all valid registered options (not a `KeyError`); a mismatched-type scenario (file content matches a different registered detector) triggers the expected warning; an unrecognized-format scenario (no detector matches) triggers the softer warning without blocking.

**2.3 PALMRobo parser**
Implement `parse_palmrobo(path) -> list[Point]` in `parsers.py` following the corrected format spec (Section 1.5) exactly: open the file attempting UTF-8 first, falling back to `cp1252` on `UnicodeDecodeError` (per the Section 2.5 encoding note — real encoding not yet confirmed); skip the header block (`PALMRobo Elements`, `Version:`, `Date, Time :`, blank line, `MICROMETER`, `Elements :`, blank line) and the tab-separated column header row; then parse the body as repeating two-line element blocks separated by blank lines — for each block, split the first (main data) line on tabs and extract the `Comment` field (11th column, 0-indexed 10) as `Point.name`, then split the second (`.`-prefixed) line on tabs, take the second tab-field, split that on `,` into two floats for `Point.x, Point.y`. Implement `detect_palmrobo(path) -> bool` sniffing for the literal first line `"PALMRobo Elements"`. Build a synthetic fixture file mirroring [`simplifed_PALM_import:export_format.txt`](../simplifed_PALM_import:export_format.txt:1)'s exact structure (tab-delimited, two-line elements, no footer) for both a fiducials-only variant (5 elements) and a fiducials+targets variant (the full sample-like file).
*Acceptance*: parser correctly extracts names (from `Comment`) and (x, y) coordinates (from the following `.`-prefixed line) from both fixture variants; a malformed/truncated fixture (e.g. a main-data line with no matching coordinate line) raises a clear error rather than silently returning partial data; `detect_palmrobo` correctly returns `True`/`False` on matching/non-matching fixtures; a test confirms correct behavior for both UTF-8 and cp1252-encoded fixture variants.

**2.4 Generic CSV instrument parser (template)**
Implement `parse_generic_csv(path) -> list[Point]` for a plain `name,x,y` header CSV, with no instrument-specific quirks, plus `detect_generic_csv(path) -> bool` sniffing for a `name,x,y`-style header row. Document this function's docstring explicitly as the template to copy/adapt when onboarding a new instrument (per Section 1.2.2's three-part onboarding checklist: write the parser + detector, add an `instruments:` block to the YAML config, and build a real-example-file fixture once available).
*Acceptance*: test with a synthetic `name,x,y` fixture file confirms correct parsing and detection.

**2.5 PALMRobo writer**
Implement `write_palmrobo(points, path, encoding="utf-8")` in `writer.py` reproducing the exact PALMRobo file structure (Section 1.5) exactly in form: the same header block (`PALMRobo Elements`, `Version:`, `Date, Time :` with a current/dummy timestamp, blank line, `MICROMETER`, `Elements :`, blank line), the tab-separated column header row (`Type\tColor\tThickness\tNo\tLaser function\tCutShot\tArea\tZ\tWell\tObjective\tComment\tCoordinates\t`), then for each point: a main data row with dummy/placeholder values in every column except `Comment` (set to the point's real `name`), followed by a blank-separated `.\t{x},{y}` coordinate line using the point's real transformed `x, y`. No footer section is written (per Section 1.5 — the real format has none).
*Acceptance*: round-trip test — write a known point set, re-parse it with `parse_palmrobo`, and confirm names and positions match exactly; a structural comparison test confirms the header/column-row/two-line-element layout matches the corrected sample file's structure exactly (including absence of any footer).

**2.6 Optional intended/etched fiducial file + measured-vs-intended check**
Implement optional loading of a third input file representing the intended/etched fiducial layout, always parsed with `parse_palmrobo` directly (not via `select_parser`/`--instrument-type`, since this file is always exported from the LMD software itself — per Section 1.1's provenance note — never from a non-LMD instrument, so no instrument-type selection is needed here).

**Design note — why this is not a simple "small deviation" check.** The LMD stage may support multiple physical mounting positions/slots (e.g. 3 slots); a slide etched in one slot and re-measured in a different slot produces a **large, legitimate** rigid shift between the intended and measured coordinates — not a small remounting wobble. The check must therefore **not** assume the deviation is small. Instead, it fits the *best possible* rotation+translation alignment between the two point sets (no magnitude assumption, akin to a Kabsch/Procrustes alignment) and judges pass/fail on the **residual of that best-fit alignment** (i.e., "once optimally aligned, how well do the shapes actually match?"), not on the raw coordinate offset. **Reflection is explicitly excluded** from this fit (unlike the instrument-to-LMD affine fit in Section 1.2.1, where a flip can be a legitimate, expected property of a given instrument's imaging geometry) — here, both point sets are LMD-frame measurements of the same physical slide, so a flip would itself indicate something seriously wrong (e.g. slide physically flipped upside down, or a software bug), not a benign geometric fact to accommodate.

**Correspondence is not assumed either.** Per the same "never blindly trust positional order" principle established in Section 1.2 for instrument-to-LMD registration, this check reuses the **same correspondence-search machinery** from Section 1.4 (brute-force permutation search + `R_worst_case`/`margin_fraction`-based decisiveness gate from Section 1.2.3) to resolve which measured fiducial corresponds to which intended fiducial, rather than assuming row-order alignment — guarding against the LMD's own re-measurement step somehow associating points with the wrong intended-fiducial labels (Scenario 4 below). The rotation+translation fit (previous paragraph) is then applied to the *resolved* correspondence, not a naive positional pairing.

**Fiducial count mismatch — interactive rescue flow for the fewer-measured-than-intended case.** If `len(measured) < len(intended)` (e.g. one fiducial was damaged/undetectable at the LMD session, so only 4 of 5 intended fiducials were re-measured), the tool does not assume this is unrecoverable. Implement `identify_missing_fiducial(measured, intended, margin_fraction) -> MissingFiducialResult` (NamedTuple: `identified: bool`, `excluded_intended_index`, `margin: float`): for each of the `len(intended)` candidate exclusions (removing one intended fiducial at a time to match `len(measured)`), run the Section 1.4 correspondence search between `measured` and that reduced intended set, recording its best residual; the exclusion yielding a decisively better residual than every other candidate exclusion (judged via the same `margin_fraction`-based decisiveness gate as Section 1.2.3 — reusing the identical logic, now applied across *which fiducial to exclude* rather than *which permutation to use*) identifies the missing fiducial. If no exclusion is decisive, `identified=False` and the scenario is treated as an unrecoverable ambiguous mismatch (hard fail, no rescue). If a fiducial is identified, the tool **prompts the operator interactively** (`y`/`n`, consistent with Section 1.5's prompt pattern): "Fiducial '{name}' appears to be missing from the measured set (best match found by excluding it). Continue using only the remaining {N-1} fiducials? [y/N]". On `n` (or under `--assume-yes`/non-interactive without explicit confirmation — this rescue path requires an *explicit* interactive "yes", it is never auto-confirmed, since the expected default outcome is to abandon the slide), the tool hard-fails. On `y`, the check (and the entire rest of the pipeline — Section 2.7's orchestration — for this run) proceeds using exactly the same logic as the normal N-fiducial case, just with `N' = N - 1` throughout (reusing Section 1.2's existing `N >= 4` floor check, so this rescue path itself hard-fails cleanly if the reduction would drop below 4).

**If `len(measured) > len(intended)`** (the opposite direction — more measured fiducials than intended), this is treated as a different, more suspicious scenario (e.g. a parsing bug, duplicate detection, or a measured file that isn't really a fiducials-only export) with **no rescue flow** — the tool hard-fails immediately with a clear count-mismatch error, since there is no plausible benign explanation for *extra* fiducials materializing at measurement time (unlike one being lost).

**Severity — hard fail by default.** Implement `compare_measured_vs_intended(measured, intended, margin_fraction, rigid_residual_threshold, prompt_fn) -> ComparisonResult` (NamedTuple: `passed: bool`, `resolved_correspondence`, `rigid_residual: float`, `message: str`) that: (0) if `len(measured) != len(intended)`, runs the count-mismatch handling above first (rescue flow if fewer-measured, hard fail if more-measured); (1) resolves correspondence per the above (using whatever N applies after any rescue), hard-failing immediately if correspondence is ambiguous (reusing Section 1.4/1.5's margin-based gate — this is a sub-step within the check, not an interactive-confirmation path, since there is no "naive positional order" to fall back on or confirm against here); (2) fits the rotation+translation-only alignment on the resolved correspondence; (3) compares the resulting residual against `rigid_residual_threshold` (a new config placeholder, Section 2.1). If the file is not provided, this entire check is skipped and reported as "not run" rather than failed. If provided and any sub-step fails (unrecoverable count mismatch, ambiguous correspondence, or resolved-but-excessive rigid-fit residual), the check **hard-fails by default** — consistent with Section 3.6's enforcement model and the severity of what it's designed to catch (wrong slide, damaged slide, or scrambled correspondence at the LMD-measurement step itself) — blocking the final LMD output file unless `--force` is explicitly passed.
*Acceptance*: tests for provided-and-passing (including a large-but-legitimate rotation+translation simulating a different mount slot — confirms the check is *not* fooled by slot-to-slot offset alone), provided-and-failing on excessive rigid-fit residual after correct correspondence resolution (simulating a damaged/wrong slide), provided-and-failing on ambiguous correspondence (simulating a scrambled re-measurement), a reflection-is-rejected test (a mirrored measured set should not pass even with a small residual under an allowed-reflection fit), fewer-measured-than-intended rescue tests (clean single-missing-fiducial identification with operator-confirms-yes proceeds correctly at N-1, operator-confirms-no hard-fails, ambiguous-missing-fiducial case hard-fails without prompting, and rescue-would-drop-below-4 hard-fails), a more-measured-than-intended test confirming immediate hard fail with no rescue attempt, and not-provided-skips-cleanly. A test confirms this check hard-fails output by default and is overridable with `--force`.

**2.7 CLI entry point**
Implement `cli.py` using `argparse`, accepting: three required arguments (`--lmd-fiducials <path>`, `--instrument <path>`, `--config <path>` — per the 2.1 design correction, the YAML thresholds config is **required, with no built-in default**), the required `--instrument-type <name>` flag — **applying only to `--instrument`**, per Section 1.2.2 (selects the parser/detector pair from `INSTRUMENT_REGISTRY` and the matching `instruments:` config block — note `resolve_instrument_config` itself raises if this instrument_type has no explicit block in the supplied config file, per 2.1); `--lmd-fiducials` and the optional `--intended-fiducials <path>` are **always** parsed with `parse_palmrobo` directly (no `--instrument-type` needed for either, since both are always exported from the LMD itself — Section 1.1's provenance note), `--output <path>`, `--target-radius <value>` (optional, **default 15** — the characteristic physical radius of the dissection targets in LMD units, e.g. µm; drives the LOO-CV accuracy check per Section 3.2; **must be a positive number** — zero or negative values are rejected immediately with a clear error at argument-parsing time, before any other processing; no upper-bound/implausibility check is attempted, since this is a generic tool meant to support widely varying target sizes), and `--assume-yes` / `--force` (boolean flag for non-interactive correspondence confirmation per 1.5). Wire to a top-level orchestration function (e.g. `run_registration(...)`) that calls, in order: `parse_palmrobo(lmd_fiducials_path)` and `select_parser(instrument_type, instrument_path)` (logging any auto-detect-mismatch warning from 2.2) → **`make_point_set(instrument_points)`** (per 1.1 — hard-fails immediately on any duplicate or empty/whitespace-only name across the *entire* instrument file, fiducials and targets alike, before any further processing) → `determine_fiducial_count` → `split_fiducials_and_targets` → `resolve_fiducial_correspondence` (interactive prompt via real `input()` unless `--assume-yes`) → `fit_affine_transform` on the resolved fiducial pairs → `apply_transform` on the targets → (optional) `parse_palmrobo(intended_fiducials_path)` + `compare_measured_vs_intended` → `write_palmrobo`.
*Acceptance*: running the CLI against the Phase 2.3/2.4 fixture files from a terminal produces a valid LMD output file; `--help` output clearly documents all arguments including `--instrument-type` and `--target-radius` (noting its default of 15); a test confirms `--target-radius 0` and a negative value both raise a clear error immediately; a test confirms omitting `--target-radius` entirely falls back to the default of 15 without prompting; a test confirms a deliberately duplicated or empty target name in the instrument file causes an immediate, clear hard failure before any fitting/transform work begins.

**2.8 Phase 2 integration tests**
End-to-end test (via direct function call to the orchestration function, not subprocess) using the synthetic PALMRobo fiducials-only fixture plus the synthetic generic-CSV instrument fixture (containing matching fiducials in correct position plus a few target points), confirming the final output file is produced, is parseable by `parse_palmrobo`, and that target positions match expected transformed coordinates within floating-point tolerance.
*Acceptance*: `pytest tests/test_cli.py` passes; this is the gate before starting Phase 3.

**2.9 Early preview QC entry point (pre-remount checkpoint)**
Implement a second, lightweight CLI entry point (e.g. `lmd-preview-qc`, in `cli.py`) intended to be run **while the sample is still on the non-LMD instrument**, before the slide is remounted on the LMD and fiducials re-measured — closing the operational gap where a bad-accuracy finding at the very last step would otherwise be too late to act on. It accepts `--intended-fiducials <path>` (required — the only fiducial reference available at this stage, per Section 1.1's note; always parsed directly with `parse_palmrobo`, no `--instrument-type` needed, since it's always exported from the LMD itself), `--instrument <path>`, `--instrument-type <name>` (**applying only to `--instrument`**, consistent with Section 2.7), `--config <path>` (**required**, per the 2.1 design correction — no built-in default, same as the main `lmd-register` entry point), and `--target-radius <value>` (optional, default 15, must be positive — same validation as Section 2.7), and reuses the **exact same Phase 1 core functions** (`select_parser`, `make_point_set`, `determine_fiducial_count`, `split_fiducials_and_targets`, `resolve_fiducial_correspondence`, `fit_affine_transform`, `compute_residuals`, `leave_one_out_cv`) with the intended/etched fiducial positions substituted in place of the not-yet-available freshly re-measured LMD positions. Immediately after parsing the instrument file, it runs `make_point_set(instrument_points)` (per 1.1) to hard-fail on any duplicate or empty/whitespace-only target or fiducial name — this is the **earliest** point in the whole operational workflow (Section "walkthrough") such a problem can be caught, while the sample is still mounted and easy to re-check/re-label, rather than discovering it only at the final LMD step. Only after this name validation passes does it run the diagnostics in this order, reporting via the same Markdown/terminal format as the main QC report (3.8), but producing **no LMD output file** (there is nothing to cut yet):
  1. **Per-fiducial residual outlier check first** (reuses 3.1's outlier-identification logic) — if one fiducial's residual stands out, report it by name as the immediate, actionable fix: "re-measure fiducial X now, while the sample is still mounted," before considering overall accuracy. If a bad fiducial is found and fixed this way, that alone commonly resolves an elevated LOO-CV error too, since a single bad measurement inflates both.
  2. **LOO-CV center-point check second** (reuses 1.8/3.2) — compares the estimated interior accuracy against `--target-radius`. **If no residual outlier was found in step 1** (every fiducial's individual residual looks clean) **but LOO-CV error still exceeds the target radius**, the tool reports this fact plainly without claiming to diagnose its cause: there is no fiducial to blame or remeasure in this scenario. It explicitly does **not** speculate whether this reflects an unlucky-but-otherwise-fine sample versus a persistent, instrument-specific nonlinear distortion that no amount of remeasuring on this same instrument would fix — a single run cannot distinguish between these two possibilities (see Section 5 for why resolving this ambiguity is out of scope for this plan and left to Phase 4's repeated-trial validation).
Document a caveat explicitly in this preview's report output: this is an *estimate* based on the intended/etched fiducial positions, not the final measured-at-LMD-session positions, and its validity depends on the measured-vs-intended deviation staying small and near-rigid (per Section 2.6) — a large deviation later would invalidate this preview's conclusions. (Note: this caveat matters primarily for the residual-outlier-driven, "remeasure a fiducial" case; a clean-residuals-but-high-LOO-CV finding, if it reflects genuine instrument-level nonlinear distortion, is a property of the instrument's optics and would be expected to persist regardless of which reference frame — intended or later-measured — is used for comparison. The name-uniqueness check, by contrast, has no such caveat — it's a purely syntactic property of the instrument file itself, equally valid whether checked now or later.)
*Acceptance*: tests confirm the preview entry point runs the residual-outlier-first, then-LOO-CV-vs-target-radius flow correctly on synthetic data, correctly identifies a deliberately injected bad fiducial by name, correctly warns when LOO-CV error exceeds a synthetic target radius, and correctly reports the no-outlier-found-but-still-over-tolerance case without asserting a cause; a test confirms a deliberately duplicated or empty target/fiducial name causes an immediate hard failure before any fitting/diagnostic work begins; confirm no LMD output file is produced by this entry point.

### 4.4 Phase 3 — Automated quality control layer

**3.1 Residual QC checks**
Implement `check_residuals(per_point_residuals, rms, config) -> CheckResult` (NamedTuple: `passed: bool`, `severity: "warn"|"fail"`, `message: str`, `details: dict`) in `qc.py`: compare `rms` against `config.residual_rms_threshold` (fail if exceeded); separately identify any single fiducial whose residual is a statistical outlier relative to the others, and if found, refit the transform excluding that fiducial and report the RMS improvement — this distinguishes "one bad fiducial" from "generally bad fit" per the background doc.
*Acceptance*: tests for all-good-pass, one-outlier-detected-and-reported, and generally-bad-fit (no single outlier, high RMS across the board) cases.

**3.1.1 Zero-target warning**
Implement `check_zero_targets(targets) -> CheckResult` in `qc.py`: if `len(targets) == 0` (an instrument file containing only fiducial rows, no target/ROI rows — e.g. a calibration-only run or an operator forgetting to click any ROIs), return a `severity="warn"` result (not a hard fail — a calibration-only run is a legitimate, intentional use case) with a message prompting the operator to confirm this was intentional. Include this check's result in `run_qc_checks` (3.6) alongside the others; it does not block output on its own.
*Acceptance*: tests confirm a zero-target point list triggers the warning, and a non-empty target list does not.

**3.2 LOO-CV QC reporting**
Wire `leave_one_out_cv` (from 1.8) results into `check_loo_cv(loo_result, target_radius, tolerance_fraction) -> CheckResult`, comparing the center-point LOO error against `tolerance_fraction × target_radius` (per the operator-supplied `--target-radius`, Section 2.7 — the characteristic physical size of the dissection targets — rather than a fixed config threshold; `tolerance_fraction` is a small configurable placeholder, e.g. 1.0 by default, meaning "warn if estimated error exceeds the full target radius"). Report this comparison as the run's headline "quantified accuracy estimate." Explicitly document in the check's message/docstring and in the QC report wording (3.8) that the LOO-CV estimate is a **deliberately conservative (pessimistic) estimate, not a precise prediction** of real-world accuracy — because each leave-one-out fit uses one fewer fiducial than the production fit (4 points vs. 5 at N=5), it has less redundancy to average out noise, which inflates the estimated error relative to what the actual full-fit transform will achieve in practice. This conservative bias is treated as a feature consistent with the tool's fail-loudly philosophy, not a flaw to correct.
*Acceptance*: tests for pass/fail threshold boundary cases relative to a synthetic target radius; a test/docstring check confirming the conservative-bias caveat text is present in the check's reported message.

**3.3 Transform-parameter sanity checks**
Implement `check_transform_sanity(transform: TransformResult, config) -> CheckResult` asserting recovered `scale` falls within `config.scale_range`, `rotation` within `config.rotation_range`, and `shear` within `config.shear_range`; absurd scale is flagged as "likely units mismatch or parsing bug" (per Section 1.3's units-detection strategy), large shear as "non-orthogonal axes." Report `flip_detected` (determinant sign) as informational always, escalating to a warning only if it doesn't match `config.expected_flip` (see Sections 1.2.1 and 2.1 — e.g. an instrument that legitimately images from the opposite side of the slide should set `expected_flip: true` so its routine mirrored constellation doesn't produce a spurious warning on every run).
*Acceptance*: tests include a deliberate units-mismatch scenario (e.g., simulate an instrument reporting nanometers where micrometers expected, producing a ~1000x scale) and confirm it's correctly flagged; also test normal-range pass, excessive-shear-fail, flip-matches-expected-flip-silent, and flip-does-not-match-expected-flip-warns cases.

**3.4 Degeneracy/collinearity check**
Implement `check_geometry_degeneracy(fiducials, config) -> CheckResult` computing the condition number of the fit's design matrix (or equivalent collinearity measure) before fitting, flagging fragile/near-collinear or clustered configurations against `config.max_condition_number`.
*Acceptance*: test with a deliberately collinear synthetic fiducial set (all points on a line) confirms detection; a well-spread constellation passes.

**3.5 Output-domain bounds check (REDESIGNED — relative to fitted fiducials, not an absolute LMD-stage box)**
The original design compared transformed targets against a fixed, absolute `lmd_working_area_bounds` box (min/max x, y) from config. **Superseded**: since the 5 fitted LMD fiducial positions are already known for every run, and real targets are always expected to lie near that physical constellation (not anywhere on the entire LMD stage), an absolute stage-wide box is both less precise (a target could be "in bounds" for the whole stage yet nonsensically far from the actual fiducial constellation, indicating a bad fit) and requires a separate, undifferentiated config value with no per-slide/per-constellation awareness.
Replace with a check relative to the **fitted LMD-frame fiducial positions themselves**: implement `check_bounds(transformed_targets, lmd_fiducials, expansion_factor, config) -> CheckResult` that (1) computes a region from the LMD fiducial points (e.g. their convex hull — the fiducials do not form a perfect rectangle/box, so a bounding box is not assumed), (2) expands that region by `expansion_factor` (a config placeholder, e.g. a default of 1.25 = 25% beyond the fiducials' own footprint) around its centroid, and (3) flags any transformed target point falling outside the expanded region, by name. This makes the check self-calibrating per run/per slide (automatically scales with whatever constellation size is actually in use) instead of relying on a separate, manually-maintained absolute coordinate box. `expansion_factor` replaces `lmd_working_area_bounds` in the config schema (Section 2.1) as a single dimensionless multiplier placeholder rather than four absolute coordinate values.
*Acceptance*: tests for all-targets-within-expanded-hull-pass, a target just outside the expanded region fails (named correctly), and a test confirming the check correctly uses the ACTUAL fitted fiducial positions for a given run (not a fixed config box) by using two different synthetic constellations and confirming the same target coordinates pass for one and fail for the other.

**3.6 QC aggregation & enforcement**
Implement `run_qc_checks(transform, residuals, loo_result, transformed_targets, correspondence_warnings, measured_vs_intended_result, config) -> QCResult` (NamedTuple: `overall_passed: bool`, `checks: list[CheckResult]`, `accuracy_estimate: float`) running all checks from 3.1–3.5 plus surfacing: (a) any warnings carried over from the Phase 1 correspondence-resolution flow (1.5), and (b) the optional measured-vs-intended check's result (Section 2.6) as a full `CheckResult` with `severity="fail"` when it fails (not merely a warning — per Section 2.6's design, this check's failure modes are serious enough to hard-fail by default, same as 3.1–3.5), or reported as "not run" when the intended-fiducials file wasn't provided. Any `severity="fail"` check sets `overall_passed=False`; the CLI orchestration (2.7) must refuse to write the final output file (or require an explicit `--force` override) when `overall_passed=False`, consistent with the "fail loudly" principle.
*Acceptance*: tests confirm a QCResult with any failing check (including a failing measured-vs-intended check) blocks file writing by default in the orchestration layer, and that `--force` permits writing anyway while still reporting the failure prominently.

**3.7 Matplotlib QC plot**
Implement `plot_fiducial_constellation(lmd_fiducials, transformed_instrument_fiducials, residuals, output_path)` in `plotting.py`: scatter-plot the LMD-frame expected fiducial positions and the instrument-frame fiducials after applying the fitted transform, draw labeled residual vectors (arrows) connecting expected→predicted for each fiducial, label each point by its fiducial index/name, and save as a PNG. Always generate this plot for every run (not only on failure), but the Markdown report should feature/emphasize it prominently when QC fails.
*Acceptance*: test confirms the function runs without error and produces a non-empty PNG file for a synthetic transform/residual set (pixel-level content is not tested, just successful generation and basic structure like non-zero file size).

**3.8 Markdown QC report generator**
Implement `generate_qc_report(qc_result: QCResult, plot_path, run_metadata) -> str` in `reporting.py` producing a Markdown document: overall PASS/FAIL banner, the quantified accuracy estimate, a per-check breakdown (name, severity, pass/fail, message), an embedded/linked reference to the constellation plot image, and a warnings log (including any Phase 1 correspondence warnings). Write this to a `.md` file alongside the CLI's output CSV (e.g. `<output_basename>_qc_report.md`), and print an equivalent plain-text summary to the terminal.
*Acceptance*: test confirms the generated Markdown contains all expected sections/values for both an all-pass QCResult and a QCResult with mixed pass/fail/warning checks.

**3.9 Phase 3 integration tests**
Extend the Phase 2.7-style end-to-end test with deliberately corrupted synthetic inputs, confirming each is caught and correctly reported by the QC layer: mismatched/wrong fiducial count, simulated units error (huge scale), collinear fiducials, out-of-bounds transformed targets, and an ambiguous-correspondence scenario (reusing the Phase 1.4 ambiguous fixture). Each corrupted scenario should result in `overall_passed=False` and a report clearly naming which check(s) failed.
*Acceptance*: `pytest tests/test_qc.py` and the extended integration tests in `tests/test_cli.py` all pass.

**3.10 Final consolidation**
Run the full `pytest` suite across the entire package and a `black .` formatting pass. Confirm the Phase 1–3 exit criteria are jointly met: a tested core library; a working end-to-end CLI that ingests an LMD fiducial file + one instrument file (+ optional intended-fiducial file) and emits a validly-structured LMD output file; and a QC layer that blocks or prominently warns on failure, always producing a human-readable Markdown report with a plot and a quantified accuracy estimate.
*Acceptance*: `pytest` (full suite) is green; `black --check .` reports no changes needed; manually running the CLI end-to-end against the Phase 2 fixtures produces an output CSV, a QC Markdown report, and a constellation PNG.

## 5. Open questions / items still needing real-world data

These items are explicitly placeholder/best-effort in this plan and will need revisiting once real data or hardware access is available:

1. **QC threshold values** — most numeric thresholds (residual RMS, LOO-CV accuracy, scale/rotation/shear sanity ranges, LMD working-area bounds) start as documented placeholders in `config/qc_thresholds.example.yaml` and need real-world tuning once actual instrument repeatability and LMD working-area specs are known. **Exception**: the correspondence decisiveness margin (`margin_fraction`, Section 1.2.3) is *not* in this category — it's a pure fraction of the automatically-computed, noise-free `R_worst_case` geometric quantity, and does not require any instrument noise/repeatability data to set meaningfully; only `residual_rms_threshold` (Section 3.1) genuinely needs real instrument noise data.
2. **Real fiducial constellation geometry** — the actual etched constellation's exact coordinates/asymmetry are not yet defined; Phase 1 tests use a synthetic placeholder asymmetric constellation. No code changes should be needed when the real geometry is finalized, since (per Section 1.2) the LMD reference file itself is the runtime source of truth — only the physical etching design and example fixture files need updating.
3. **Real instrument parser(s)** — only the PALMRobo parser (real format, from the provided sample file) and one generic CSV template parser are built in this phase. Each additional real instrument will need its own parser written against real example files, following the pattern established by `parse_generic_csv`.
4. **PALMRobo file encoding** — not yet confirmed whether real PALMRobo exports are UTF-8, cp1252, or plain ASCII. The parser (Section 2.3) attempts UTF-8 first with a cp1252 fallback as a placeholder-safe default; confirm the actual encoding and simplify if a single encoding is confirmed, once real LMD export access is available (Phase 4 scope). (Superseded note: the earlier concern about writer footer accuracy no longer applies — the corrected format spec, Section 1.5, confirms the real PALMRobo format has no footer section at all.)
5. **Cross-instrument consistency check** — deferred; will need its own design pass once the multi-run workflow (comparing shared objects imaged on two different instruments) is scoped out.
6. **Measured-vs-intended redundancy check threshold** — `rigid_residual_threshold` (Section 2.1/2.6) is a placeholder; needs real session-to-session repeatability data (how much residual remains after optimal rotation+translation alignment, across repeated normal remounts, possibly across different mount slots) to tune meaningfully. Note this is **not** a raw coordinate-offset threshold (that can legitimately be large if the slide is mounted in a different stage slot than during etching) but a post-alignment shape-residual threshold — see Section 2.6's design note.
7. **Instrument-specific nonlinear distortion correction** — explicitly deferred, not designed speculatively. If a future run shows clean per-fiducial residuals (no outlier to remeasure) but persistently high LOO-CV error, this *could* indicate genuine nonlinear optical distortion in that instrument that an affine model cannot capture (per the background doc's Phase 4.4 note) — but a single run cannot distinguish this from an unlucky-but-otherwise-fine sample, and remeasuring fiducials on the same instrument would not resolve a true distortion issue (it is a property of the instrument's optics, not a one-time measurement error). Building any nonlinear-correction strategy now, without confirmed multi-session evidence that a specific instrument exhibits this pattern consistently, would mean designing a fix for an unconfirmed, possibly-nonexistent problem. This is explicitly left for Phase 4's repeated-trial validation to confirm or rule out per-instrument, informing whether a future phase needs a nonlinear model (e.g. more fiducials, local corrections) for that specific instrument only — not a general feature of this tool.

## 6. Next steps after this plan

Once Phases 1–3 (this plan) are implemented and passing:
- **Phase 4 (Validation)** — synthetic validation (already substantially covered by this plan's test suite), controlled-slide validation with real ground-truth data, and physical closed-loop LMD validation. Needs a separate planning pass once real instrument/LMD access is available.
- **Phase 5 (Documentation & rollout)** — operator protocol document, per-instrument format documentation, and the new-instrument-onboarding guide. Needs a separate planning pass, likely informed by lessons learned during Phase 4.
