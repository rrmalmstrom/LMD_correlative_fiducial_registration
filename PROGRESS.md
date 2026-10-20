# Implementation Progress Tracker

This file tracks implementation progress against the plan at
[`plans/LMD_fiducial_matching_development_plan.md`](plans/LMD_fiducial_matching_development_plan.md:1).

**How to resume work**: Find the first `[ ]` (pending) item below. All items
above it marked `[x]` are complete and tested (verify with `pytest`). Read the
corresponding section in the plan document for full implementation details
before continuing.

**Environment**: conda env `lmd-fiducial-matching` created and verified
(scikit-image 0.26.0 confirmed to have `AffineTransform.from_estimate`,
per Context7 lookup — pinned `scikit-image>=0.26` in environment.yml so the
new, non-deprecated API is always used). Activate with
`conda activate lmd-fiducial-matching`, or run commands via
`conda run -n lmd-fiducial-matching <cmd>`. Package installed editable
(`pip install -e .`); `import lmd_fiducial_matching` confirmed working;
`pytest` runs cleanly (exit code 5 = no tests collected yet, expected).

Last updated: 2026-10-20

## Phase 0 — Scaffolding
- [x] 0.1 Project scaffolding (environment.yml, pyproject.toml, .gitignore,
      package dirs with stub modules, tests/ dir — all created; conda env
      created and verified; editable install verified)
- [x] 0.2 README stub

## Phase 1 — Core library (format-independent)
- [ ] 1.1 Core data types: Point, TransformResult NamedTuples + make_point_set()
- [ ] 1.2 determine_fiducial_count() + split_fiducials_and_targets()
- [ ] 1.3 check_constellation_shape() soft-warning geometric shape check
- [ ] 1.4 Correspondence search: brute-force permutation + compute_r_worst_case()
- [ ] 1.5 resolve_fiducial_correspondence() full enforcement flow
- [ ] 1.6 fit_affine_transform() + compute_residuals()
- [ ] 1.7 apply_transform() pure function
- [ ] 1.8 leave_one_out_cv()
- [ ] 1.9 save_transform()/load_transform() YAML persistence
- [ ] 1.10 Phase 1 synthetic test suite
- [ ] 1.11 Phase 1 exit check: full core.py pytest suite green

## Phase 2 — Parsers, writer, orchestration
- [ ] 2.1 YAML config module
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
(Append any implementation-time decisions, deviations from plan, or discovered issues here as they occur.)
