"""LMD-format (PALMRobo) output writer.

Converts transformed target coordinates into the exact PALMRobo import
format so the LMD instrument can ingest the file and navigate to the
intended locations.

See plans/LMD_fiducial_matching_development_plan.md Section 2.5, and the
authoritative real sample file
`simplifed_PALM_import:export_format.txt` (Section 1.5's format spec),
which this writer reproduces structurally exactly: the same header block,
the same tab-separated column header row, the same two-physical-line
element layout (main data row + "."-prefixed coordinate row) separated by
blank lines, and NO footer section.

DESIGN NOTE -- full per-row metadata pass-through (SECOND revision, see
PROGRESS.md for the full design discussion): per explicit user direction,
EVERY non-coordinate, non-Comment column is now real, passed-through
data -- there are no tool-invented dummy placeholders left. The intended
semantics (built by this module's caller, the CLI orchestration, plan
Section 2.7):
  - fiducial rows: EVERY column (Type, Color, Thickness, No, Laser
    function, CutShot, Area, Z, Well, Objective) copied VERBATIM from
    that same fiducial's own row in the LMD fiducial reference file
    (matched by fiducial identity/order) -- only X,Y (from the fitted
    transform) and Comment (the name, from Point.name) are not part of
    this pass-through.
  - target/ROI rows: every column copied from the LMD fiducial file's
    FIRST row specifically (positionally first, not matched by name),
    EXCEPT `z` (replaced with the average of all fiducial Z values, since
    no non-LMD instrument provides real per-target Z data) and `no`
    (continues incrementing past the last fiducial's `no`). See
    parsers.build_target_metadata_rows, which builds exactly this.
`Point` itself stays 2D-only (no `z` field, no metadata fields) -- none
of this metadata is used by the core 2D affine-fitting/correspondence
math in core.py; it is purely a writer/output-format pass-through
concern, confined to parsers.py/writer.py. This module has no opinion on
how the `metadata` list was built -- it just writes whatever
PalmroboRowMetadata it's given for each point, in the same order.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from lmd_fiducial_matching.core import Point
from lmd_fiducial_matching.parsers import PalmroboRowMetadata

_COLUMN_HEADER_ROW = (
    "Type\tColor\tThickness\tNo\tLaser function\tCutShot\tArea\tZ\tWell\t"
    "Objective\tComment\tCoordinates\t"
)


def _format_z(z: float) -> str:
    """Format a Z value as a plain integer string, matching the real
    sample file's own Z-column convention exactly (e.g. '6612', never
    '6612.0' or a decimal) -- per explicit user correction. Rounds to the
    nearest integer rather than truncating, since an averaged Z value
    (parsers.average_z_values) is not guaranteed to already be a whole
    number.
    """
    return str(round(z))


def _format_coordinate(value: float) -> str:
    """Format an X or Y coordinate with exactly one decimal place,
    matching the real sample file's own coordinate convention exactly
    (e.g. '132289.3', never '132289.30000001' or a bare integer
    '132289') -- per explicit user correction. Affine-transform math can
    produce long floating-point tails; this always rounds to one decimal
    place for the written representation.
    """
    return f"{value:.1f}"


def _format_main_data_row(name: str, metadata: PalmroboRowMetadata) -> str:
    """Build a main-data row: every column taken verbatim from `metadata`
    (see module docstring for how callers should determine this per-row
    -- real per-fiducial pass-through vs. first-fiducial-row-based target
    construction), except `Z` (formatted as a plain integer) and
    `Comment` (the point's real `name`, not part of PalmroboRowMetadata),
    with a trailing EMPTY `Coordinates` column (plan Section 1.5 -- the
    actual coordinate value lives on the following line, not this one).
    """
    fields = [
        metadata.type,
        metadata.color,
        metadata.thickness,
        str(metadata.no),
        metadata.laser_function,
        metadata.cutshot,
        metadata.area,
        _format_z(metadata.z),
        metadata.well,
        metadata.objective,
        name,
        "",  # trailing empty Coordinates column
    ]
    return "\t".join(fields)


def _format_coordinate_row(x: float, y: float) -> str:
    """Build the coordinate row: a literal '.' + tab + 'x,y' (plan Section
    1.5, e.g. '.\t132289.3,45294.7'), with x and y each formatted to
    exactly one decimal place, matching the real sample file's own
    coordinate convention.
    """
    return f".\t{_format_coordinate(x)},{_format_coordinate(y)}"


def write_palmrobo(
    points: Sequence[Point],
    metadata: Sequence[PalmroboRowMetadata],
    path: str | Path,
    encoding: str = "utf-8",
) -> None:
    """Write `points` to `path` in the exact PALMRobo import/export format
    (plan Section 1.5 / item 2.5), structurally matching the authoritative
    real sample file exactly: the same header block, column header row,
    two-physical-line element layout, and no footer.

    `metadata` must be the SAME LENGTH as `points` (one PalmroboRowMetadata
    per point, in the same order) -- this is a required, parallel argument
    with no default, consistent with this project's "fail loudly, no
    silent defaults" philosophy (plan Section 2.4): a mismatch is a
    caller bug and raises ValueError immediately rather than silently
    truncating, padding, or guessing. See the module docstring for the
    intended semantics of how each point's metadata should be determined
    (real per-fiducial pass-through vs. first-fiducial-row-based target
    construction) -- this function itself is agnostic to that and just
    writes whatever it's given.

    Each point becomes one element: a main-data row (every column taken
    verbatim from the point's corresponding `metadata` entry, except
    `Comment`, set to the point's real `name`) followed by a coordinate
    row using the point's real `x, y`. Consecutive elements (and the
    first element after the column header row) are separated by a single
    blank line, mirroring the real sample's structure exactly.

    `encoding` defaults to "utf-8" but can be overridden (e.g. "cp1252")
    -- the real PALMRobo export's encoding is not yet confirmed (plan
    Section 2.5's open question); this writer does not hardcode an
    assumption either way.
    """
    if len(points) != len(metadata):
        raise ValueError(
            "write_palmrobo requires metadata to be the same length as "
            f"points; got {len(points)} points but {len(metadata)} "
            "metadata entries. metadata must be a PARALLEL list (one "
            "PalmroboRowMetadata per point, in the same order) -- see "
            "the module docstring for the intended semantics (real "
            "per-fiducial pass-through vs. first-fiducial-row-based "
            "target construction)."
        )

    lines: list[str] = [
        "PALMRobo Elements",
        "Version:\tV 4.9.0.0",
        "Date, Time :\t01.01.2000\t00:00:00",
        "",
        "MICROMETER",
        "Elements :",
        "",
        _COLUMN_HEADER_ROW,
    ]

    for point, row_metadata in zip(points, metadata):
        lines.append("")  # blank separator before each element
        lines.append(_format_main_data_row(point.name, row_metadata))
        lines.append(_format_coordinate_row(point.x, point.y))

    # Trailing blank lines, mirroring the real sample file's tail.
    lines.append("")
    lines.append("")

    text = "\n".join(lines)

    path = Path(path)
    with open(path, "w", encoding=encoding, newline="") as f:
        f.write(text)
