"""Command-line entry points.

- main(): the primary `lmd-register` tool (Section 2.7) — parses the LMD
  fiducial file + instrument file, resolves correspondence, fits the
  affine transform, runs the full QC suite, and writes the LMD output
  file (blocked on QC failure unless --force).
- preview_main(): the `lmd-preview-qc` early-checkpoint tool (Section 2.9)
  — run while the sample is still on the non-LMD instrument, using the
  intended/etched fiducial file as a stand-in reference. Produces no LMD
  output file, only a QC report.

See plans/LMD_fiducial_matching_development_plan.md Sections 2.7 and 2.9.
"""
