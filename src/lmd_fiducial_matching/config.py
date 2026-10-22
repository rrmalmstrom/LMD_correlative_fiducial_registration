"""YAML configuration loading: QC thresholds with defaults/instruments
structure, per-instrument override merging, and CLI-override precedence.

See plans/LMD_fiducial_matching_development_plan.md Section 2.1.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# ---------------------------------------------------------------------------
# Built-in defaults
# ---------------------------------------------------------------------------
#
# Mirrors config/qc_thresholds.example.yaml exactly -- used when the CLI is
# invoked without an explicit --config path (plan Section 2.1: "loading
# built-in defaults when no path given"). Keeping this in sync with the
# example YAML file is a documentation/maintenance convention, not an
# enforced invariant; the example file exists primarily as a documented,
# human-editable starting point for operators, while this in-code copy is
# the tool's own zero-setup fallback.

_BUILTIN_DEFAULTS: dict[str, Any] = {
    "residual_rms_threshold": 1.0,
    "tolerance_fraction": 1.0,
    "scale_range": [0.001, 1000.0],
    "rotation_range": [-180.0, 180.0],
    "shear_range": [-45.0, 45.0],
    "margin_fraction": 0.5,
    "bounds_expansion_factor": 1.25,
    "expected_flip": False,
    "max_condition_number": 1.0e6,
    "rigid_residual_threshold": 1.0,
}

_BUILTIN_INSTRUMENTS: dict[str, dict[str, Any]] = {
    "palmrobo": {"expected_flip": False},
    "generic_csv": {"expected_flip": False},
}


def _builtin_config() -> dict[str, Any]:
    """Return a fresh copy of the built-in default config (no file I/O).

    Returns a deep-enough copy (new dicts/lists at every level actually
    mutated elsewhere) so callers can never accidentally mutate the
    module-level constants above.
    """
    return {
        "defaults": {
            k: (list(v) if isinstance(v, list) else v)
            for k, v in _BUILTIN_DEFAULTS.items()
        },
        "instruments": {
            name: dict(block) for name, block in _BUILTIN_INSTRUMENTS.items()
        },
    }


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load the QC threshold configuration.

    If `path` is None, returns the tool's built-in default config (same
    structure/values as config/qc_thresholds.example.yaml) without reading
    any file from disk -- supports zero-setup usage.

    If `path` is given, loads and parses that YAML file. It must be a
    mapping with (at minimum) a top-level 'defaults' key; a missing
    'defaults' key raises a clear ValueError rather than letting a later
    KeyError surface confusingly deep in resolve_instrument_config. A
    missing 'instruments' key is tolerated and treated as an empty dict
    (an operator may not have onboarded any instrument-specific overrides
    yet).

    Raises FileNotFoundError (the standard, already-clear built-in
    exception) if `path` does not exist -- not swallowed/wrapped, since
    Python's own message ("No such file or directory: ...") is already
    specific and actionable.
    """
    if path is None:
        return _builtin_config()

    path = Path(path)
    with open(path) as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict) or "defaults" not in data:
        raise ValueError(
            f"Config file '{path}' is missing the required top-level "
            "'defaults' key. Every QC threshold config must define a "
            "'defaults:' block (see config/qc_thresholds.example.yaml)."
        )

    data.setdefault("instruments", {})
    return data


def resolve_instrument_config(
    config: dict[str, Any],
    instrument_type: str,
    cli_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve the effective settings for `instrument_type` by merging, in
    increasing precedence: config['defaults'] -> that instrument's block
    in config['instruments'] (if any) -> cli_overrides (if any).

    Plan Section 2.1: "Values are further overridable via CLI flags (CLI
    value takes precedence over instrument config value takes precedence
    over defaults)."

    If `instrument_type` has no block under config['instruments'], the
    defaults are used unchanged for that instrument (does not raise --
    supports onboarding a brand-new instrument before its config block has
    been written, per Section 1.2.2's onboarding checklist).

    Pure function: never mutates `config` or `cli_overrides`. Returns a
    new dict.
    """
    resolved: dict[str, Any] = dict(config.get("defaults", {}))

    instrument_block = config.get("instruments", {}).get(instrument_type, {})
    resolved.update(instrument_block)

    if cli_overrides:
        resolved.update(cli_overrides)

    return resolved
