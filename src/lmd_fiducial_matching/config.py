"""YAML configuration loading: QC thresholds with defaults/instruments
structure, per-instrument override merging, and CLI-override precedence.

See plans/LMD_fiducial_matching_development_plan.md Section 2.1.

DESIGN NOTE (post-implementation correction -- see PROGRESS.md for the
full discussion): this module originally allowed `load_config(path=None)`
to silently return a built-in default config, and allowed
`resolve_instrument_config` to silently fall back to shared `defaults` for
any `instrument_type` lacking its own explicit block under `instruments:`.
Both were found to violate the project's own "fail loudly, never
silently" philosophy (plan Section 2.4): an operator omitting --config, or
using an instrument_type nobody has explicitly configured yet, would get
a fully-functional run using thresholds they never saw or approved. There
are now NO built-in defaults anywhere in this module -- `load_config`
requires an explicit path, and `resolve_instrument_config` requires every
instrument_type it's asked about to have its own explicit block (even an
empty `{}` block is fine -- that's a deliberate, visible opt-in to "just
use defaults for this one," which is different from the instrument never
having been mentioned in the config file at all).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# Every threshold the engine reads from the resolved settings. Kept here, next
# to the loader, so a test can prove the shipped file defines all of them.
REQUIRED_DEFAULT_KEYS = (
    "residual_rms_threshold",
    "tolerance_fraction",
    "scale_range",
    "max_shear",
    "expected_rotations",
    "rotation_tolerance",
    "margin_fraction",
    "bounds_expansion_factor",
    "expected_flip",
    "max_condition_number",
    "rigid_residual_threshold",
)


def shipped_config_path() -> Path:
    """Path of the premade QC settings file that ships inside the package.

    Used ONLY when the operator leaves `--config` out. Operators then never
    have to find, choose or edit a settings file. The administrator can still
    pass `--config` to use a different file. The shipped values are
    uncalibrated placeholders (the file says so), which is why every report
    names the settings file it was produced with.
    """
    return Path(__file__).resolve().parent / "data" / "qc_thresholds.yaml"


def describe_config_source(config_path: str | Path | None) -> str:
    """One line for the QC report saying which settings file produced it.

    A mistyped `--config` never falls back to the shipped file (that would be
    a silent default); only leaving `--config` out selects it.
    """
    if config_path is None:
        return (
            f"{shipped_config_path().name} (the shipped settings file; its "
            "values are uncalibrated placeholders)"
        )
    return str(config_path)


def load_config(path: str | Path) -> dict[str, Any]:
    """Load the QC threshold configuration from the YAML file at `path`.

    `path` is REQUIRED -- there is no built-in default config and no
    "omit path to use defaults" call path (see module docstring for why).
    Every run must point at an explicit, operator-reviewed YAML file.

    The file must be a mapping with (at minimum) a top-level 'defaults'
    key; a missing 'defaults' key raises a clear ValueError rather than
    letting a later KeyError surface confusingly deep in
    resolve_instrument_config. A missing 'instruments' key is tolerated
    and treated as an empty dict (though resolve_instrument_config will
    then raise for ANY instrument_type, since none can have a block in an
    empty/missing 'instruments' section -- this is intentional, not a
    silent pass-through).

    Raises FileNotFoundError (the standard, already-clear built-in
    exception) if `path` does not exist -- not swallowed/wrapped, since
    Python's own message ("No such file or directory: ...") is already
    specific and actionable.
    """
    path = Path(path)
    # Explicit UTF-8: operators edit this file in a text editor and may type
    # a non-ASCII character (e.g. a micro sign) in a comment. Never depend on
    # the operating system's default code page.
    with open(path, encoding="utf-8") as f:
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
    in config['instruments'] -> cli_overrides (if any).

    Plan Section 2.1: "Values are further overridable via CLI flags (CLI
    value takes precedence over instrument config value takes precedence
    over defaults)."

    `instrument_type` MUST have its own explicit block under
    config['instruments'] -- raises ValueError (naming the missing
    instrument_type and listing which instruments ARE configured) if it
    does not. There is no silent "defaults-only" fallback for an
    unconfigured instrument: every instrument_type the tool will be run
    against must be a deliberate, visible entry in the config file (even
    an empty `{}` block is a valid, intentional way to say "just use
    defaults for this one" -- that is different from the instrument never
    being mentioned at all, which is treated as a configuration error).

    Pure function: never mutates `config` or `cli_overrides`. Returns a
    new dict.
    """
    instruments = config.get("instruments", {})
    if instrument_type not in instruments:
        configured = ", ".join(sorted(instruments.keys())) or "(none)"
        raise ValueError(
            f"No config block found for instrument_type '{instrument_type}' "
            f"under 'instruments:'. Every instrument type must have an "
            "explicit block in the config file (it may be empty, `{}`, to "
            "deliberately use only the defaults). Currently configured "
            f"instrument(s): {configured}."
        )

    resolved: dict[str, Any] = dict(config.get("defaults", {}))
    resolved.update(instruments[instrument_type])

    if cli_overrides:
        resolved.update(cli_overrides)

    return resolved
