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

DESIGN NOTE -- the Z column (REVISED, see PROGRESS.md for the full design
discussion): the LMD fiducial reference file's own Z values are REAL
measured data; the non-LMD instrument file never provides usable Z data
for this pipeline at all (and is ignored even if it happens to have some).
Point itself is deliberately kept 2D-only (no `z` field -- see core.py),
since none of the core affine-fitting/correspondence math needs Z; it is
purely a writer/output-format concern. Callers of write_palmrobo (the CLI
orchestration, plan Section 2.7) are therefore responsible for building a
`z_values` list PARALLEL to `points`, with the intended semantics:
  - fiducial rows: each fiducial's OWN real, individual Z value, carried
    through unchanged from the LMD fiducial reference file (matched by
    fiducial identity/order) -- NOT averaged, NOT transformed.
  - target/ROI rows: the AVERAGE of the LMD fiducial file's own Z values
    (via parsers.extract_z_values + parsers.average_z_values), since no
    non-LMD instrument provides real per-target Z data, and this average
    is the best available single estimate.
This module has no opinion on how z_values was built -- it just writes
whatever Z value it's given for each point, in the same order.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from lmd_fiducial_matching.core import Point

_COLUMN_HEADER_ROW = (
    "Type\tColor\tThickness\tNo\tLaser function\tCutShot\tArea\tZ\tWell\t"
    "Objective\tComment\tCoordinates\t"
)

# Dummy/placeholder values for every main-data column except `No` (a
# simple running index), `Z` (a REAL value, passed in per-point -- see
# module docstring), and `Comment` (the point's real name) -- the LMD
# only actually consumes Comment + Z + the following coordinate line to
# place each element; these other columns exist structurally in the
# format but their specific values are not meaningful inputs available to
# this tool's pipeline.
_DUMMY_TYPE = "Dot"
_DUMMY_COLOR = "blue"
_DUMMY_THICKNESS = "11"
_DUMMY_LASER_FUNCTION = "LPC"
_DUMMY_CUTSHOT = "0,0"
_DUMMY_AREA = "0.000"
_DUMMY_WELL = "manual"
_DUMMY_OBJECTIVE = "40x - LD Plan-Neofluar 40x/0.6 Korr M27"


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


def _format_main_data_row(no: int, name: str, z: float) -> str:
    """Build a main-data row: tab-separated placeholder values for every
    column except `No` (a simple running index, just to give each element
    a distinct value in a column the real sample always populates), `Z`
    (the point's REAL Z value, formatted as a plain integer -- see module
    docstring for how callers should determine this per-point), and
    `Comment` (the point's real name), with a trailing EMPTY
    `Coordinates` column (plan Section 1.5 -- the actual coordinate value
    lives on the following line, not this one).
    """
    fields = [
        _DUMMY_TYPE,
        _DUMMY_COLOR,
        _DUMMY_THICKNESS,
        str(no),
        _DUMMY_LASER_FUNCTION,
        _DUMMY_CUTSHOT,
        _DUMMY_AREA,
        _format_z(z),
        _DUMMY_WELL,
        _DUMMY_OBJECTIVE,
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
    z_values: Sequence[float],
    path: str | Path,
    encoding: str = "utf-8",
) -> None:
    """Write `points` to `path` in the exact PALMRobo import/export format
    (plan Section 1.5 / item 2.5), structurally matching the authoritative
    real sample file exactly: the same header block, column header row,
    two-physical-line element layout, and no footer.

    `z_values` must be the SAME LENGTH as `points` (one Z value per
    point, in the same order) -- this is a required, parallel argument
    with no default, consistent with this project's "fail loudly, no
    silent defaults" philosophy (plan Section 2.4): a mismatch is a
    caller bug and raises ValueError immediately rather than silently
    truncating, padding, or guessing. See the module docstring for the
    intended semantics of what Z value each point should carry (real
    per-fiducial Z vs. averaged target Z) -- this function itself is
    agnostic to that and just writes whatever it's given.

    Each point becomes one element: a main-data row (dummy values in
    every column except `Comment`, set to the point's real `name`, and
    `Z`, set to the point's corresponding `z_values` entry) followed by a
    coordinate row using the point's real `x, y`. Consecutive elements
    (and the first element after the column header row) are separated by
    a single blank line, mirroring the real sample's structure exactly.

    `encoding` defaults to "utf-8" but can be overridden (e.g. "cp1252")
    -- the real PALMRobo export's encoding is not yet confirmed (plan
    Section 2.5's open question); this writer does not hardcode an
    assumption either way.
    """
    if len(points) != len(z_values):
        raise ValueError(
            "write_palmrobo requires z_values to be the same length as "
            f"points; got {len(points)} points but {len(z_values)} "
            "z_values. z_values must be a PARALLEL list (one Z value per "
            "point, in the same order) -- see the module docstring for "
            "the intended semantics (real per-fiducial Z vs. averaged "
            "target Z)."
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

    for i, (point, z) in enumerate(zip(points, z_values), start=1):
        lines.append("")  # blank separator before each element
        lines.append(_format_main_data_row(i, point.name, z))
        lines.append(_format_coordinate_row(point.x, point.y))

    # Trailing blank lines, mirroring the real sample file's tail.
    lines.append("")
    lines.append("")

    text = "\n".join(lines)

    path = Path(path)
    with open(path, "w", encoding=encoding, newline="") as f:
        f.write(text)
