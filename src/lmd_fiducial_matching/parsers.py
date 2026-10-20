"""Instrument-format parsers: the only layer that changes as new instrument
formats are learned. Each parser converts its native file format into the
format-independent Point representation defined in core.py.

Includes the INSTRUMENT_REGISTRY mapping instrument_type strings to
(parser, detector) pairs, and select_parser() for registry-driven dispatch
with auto-detect verification.

See plans/LMD_fiducial_matching_development_plan.md Sections 1.2.2, 2.2-2.4.
"""
