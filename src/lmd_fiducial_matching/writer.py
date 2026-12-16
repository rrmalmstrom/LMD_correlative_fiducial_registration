"""LMD-format (PALMRobo) output writer.

Converts transformed target coordinates into the exact PALMRobo import
format so the LMD instrument can ingest the file and navigate to the
intended locations.

See plans/LMD_fiducial_matching_development_plan.md Section 2.5, and the
authoritative real sample file
`simplified_PALM_import_export_format.txt` (Section 1.5's format spec),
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


# Characters that would corrupt the file's layout if they appeared inside a
# copied text field: the file is tab-separated, one physical line per row.
_LAYOUT_BREAKING_CHARACTERS = {
    "\t": "TAB",
    "\n": "LINE FEED",
    "\r": "CARRIAGE RETURN",
}


def _check_text_fields_are_safe_to_write(
    points: Sequence[Point], metadata: Sequence[PalmroboRowMetadata]
) -> None:
    """Raise ValueError, BEFORE anything is written, if any text this writer
    copies from its inputs could produce a wrong or misread file.

    This writer copies text from its inputs into the output: each point's
    name (the `Comment` column) and the passed-through metadata columns (Type,
    Color, Thickness, Laser function, CutShot, Area, Well, Objective), which
    come verbatim from the LMD's own export. Three things are refused, each
    with an error that names the 1-based row, the point's name, the column and
    the offending value so the operator can find it. Numeric fields (No, Z,
    X, Y) and the fixed header words are always plain text the writer itself
    formats and are not checked. Every real PALMRobo file seen so far passes
    all three, so none triggers on real data; they guard against a future or
    non-LMD input that does not.

    1. **Not a string.** A non-str value would otherwise crash with an
       unhelpful "TypeError: 'int' object is not iterable". The parsers always
       produce strings, so this is a programming error rather than bad data,
       but the writer's contract is a specific, loud error.
    2. **Tab, line feed or carriage return.** The file is tab-separated with
       one physical line per row, so any of these inside a field would
       silently add a bogus column or split a row, and the LMD (or our own
       parser) would misread the file. A name read from a real PALMRobo file
       can never contain one (the parser splits on them); a generic CSV
       instrument file could.
    3. **A non-ASCII character.** The real PALMRobo export's encoding is
       unconfirmed (plan Section 2.5's open question) and every real file
       seen so far is plain ASCII. A non-ASCII character would be written in
       whatever encoding is in use and might be misread by the LMD, so rather
       than guess, the writer refuses -- the project's "fail loudly, no silent
       guessing" philosophy. The check looks at the TEXT, independent of the
       `encoding` argument: a character like a micro sign encodes without error
       in cp1252, but it is still a character whose encoding the LMD may not
       share.

    A failure leaves no partial or misleading output file.
    """
    for index, (point, row) in enumerate(zip(points, metadata), start=1):
        text_fields = (
            ("Type", row.type),
            ("Color", row.color),
            ("Thickness", row.thickness),
            ("Laser function", row.laser_function),
            ("CutShot", row.cutshot),
            ("Area", row.area),
            ("Well", row.well),
            ("Objective", row.objective),
            ("Comment", point.name),
        )
        where = f"in the {{column}} column of row {index} (point {point.name!r})"
        for column, value in text_fields:
            location = where.format(column=column)

            if not isinstance(value, str):
                raise ValueError(
                    f"Refusing to write: the {column} column of row {index} "
                    f"(point {point.name!r}) must be a string, but got "
                    f"{type(value).__name__} ({value!r}). The writer only "
                    "copies text fields verbatim; this is a bug in whatever "
                    "built the metadata."
                )

            for ch in value:
                if ch in _LAYOUT_BREAKING_CHARACTERS:
                    raise ValueError(
                        f"Refusing to write: a "
                        f"{_LAYOUT_BREAKING_CHARACTERS[ch]} character "
                        f"(U+{ord(ch):04X}) {location}, value {value!r}. The "
                        "file is tab-separated with one line per row, so this "
                        "would add a bogus column or split a row and the LMD "
                        "would misread the file. Fix the text in the input "
                        "file."
                    )

            offending = next((ch for ch in value if ord(ch) > 127), None)
            if offending is not None:
                raise ValueError(
                    f"Refusing to write: non-ASCII character {offending!r} "
                    f"(U+{ord(offending):04X}) {location}, value {value!r}. "
                    "The real PALMRobo file encoding is unconfirmed and every "
                    "real export seen so far is plain ASCII, so writing "
                    "non-ASCII text risks the LMD misreading it. Fix the "
                    "text in the input file (or confirm the LMD's import "
                    "encoding first)."
                )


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

    Raises ValueError, BEFORE writing anything, if any text copied from the
    inputs (point names and the passed-through metadata columns) is not a
    string, contains a tab / line feed / carriage return, or contains a
    non-ASCII character -- see `_check_text_fields_are_safe_to_write` for why.
    Every real PALMRobo file seen so far passes all three checks, so none
    triggers on real data; they only guard against a future or non-LMD input
    that does not.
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

    _check_text_fields_are_safe_to_write(points, metadata)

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
