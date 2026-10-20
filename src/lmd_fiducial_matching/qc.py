"""Automated quality-control checks.

Individual check functions (residuals, LOO-CV, transform sanity,
degeneracy, bounds, zero-target warning) plus run_qc_checks() which
aggregates them into an overall pass/fail QCResult.

See plans/LMD_fiducial_matching_development_plan.md Section 4.4 (Phase 3).
"""
