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
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from lmd_fiducial_matching.core import Point

_COLUMN_HEADER_ROW = (
    "Type\tColor\tThickness\tNo\tLaser function\tCutShot\tArea\tZ\tWell\t"
    "Objective\tComment\tCoordinates\t"
)

# Dummy/placeholder values for every main-data column except Comment (the
# point's real name) and the trailing empty Coordinates column -- the LMD
# only actually consumes Comment + the following coordinate line to place
# each element; these other columns exist structurally in the format but
# their specific values are not meaningful inputs to this tool's pipeline.
_DUMMY_TYPE = "Dot"
_DUMMY_COLOR = "blue"
_DUMMY_THICKNESS = "11"
_DUMMY_LASER_FUNCTION = "LPC"
_DUMMY_CUTSHOT = "0,0"
_DUMMY_AREA = "0.000"
_DUMMY_Z = "0"
_DUMMY_WELL = "manual"
_DUMMY_OBJECTIVE = "40x - LD Plan-Neofluar 40x/0.6 Korr M27"


def _format_main_data_row(no: int, name: str) -> str:
    """Build a main-data row: tab-separated placeholder values for every
    column except `No` (a simple running index, just to give each element
    a distinct value in a column the real sample always populates) and
    `Comment` (the point's real name), with a trailing EMPTY `Coordinates`
    column (plan Section 1.5 -- the actual coordinate value lives on the
    following line, not this one).
    """
    fields = [
        _DUMMY_TYPE,
        _DUMMY_COLOR,
        _DUMMY_THICKNESS,
        str(no),
        _DUMMY_LASER_FUNCTION,
        _DUMMY_CUTSHOT,
        _DUMMY_AREA,
        _DUMMY_Z,
        _DUMMY_WELL,
        _DUMMY_OBJECTIVE,
        name,
        "",  # trailing empty Coordinates column
    ]
    return "\t".join(fields)


def _format_coordinate_row(x: float, y: float) -> str:
    """Build the coordinate row: a literal '.' + tab + 'x,y' (plan Section
    1.5, e.g. '.\t132289.3,45294.7').
    """
    return f".\t{x},{y}"


def write_palmrobo(
    points: Sequence[Point], path: str | Path, encoding: str = "utf-8"
) -> None:
    """Write `points` to `path` in the exact PALMRobo import/export format
    (plan Section 1.5 / item 2.5), structurally matching the authoritative
    real sample file exactly: the same header block, column header row,
    two-physical-line element layout, and no footer.

    Each point becomes one element: a main-data row (dummy values in every
    column except `Comment`, set to the point's real `name`) followed by a
    coordinate row using the point's real `x, y`. Consecutive elements
    (and the first element after the column header row) are separated by
    a single blank line, mirroring the real sample's structure exactly.

    `encoding` defaults to "utf-8" but can be overridden (e.g. "cp1252")
    -- the real PALMRobo export's encoding is not yet confirmed (plan
    Section 2.5's open question); this writer does not hardcode an
    assumption either way.
    """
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

    for i, point in enumerate(points, start=1):
        lines.append("")  # blank separator before each element
        lines.append(_format_main_data_row(i, point.name))
        lines.append(_format_coordinate_row(point.x, point.y))

    # Trailing blank lines, mirroring the real sample file's tail.
    lines.append("")
    lines.append("")

    text = "\n".join(lines)

    path = Path(path)
    with open(path, "w", encoding=encoding, newline="") as f:
        f.write(text)
