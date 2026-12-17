"""Instrument-format parsers: the only layer that changes as new instrument
formats are learned. Each parser converts its native file format into the
format-independent Point representation defined in core.py.

Includes the INSTRUMENT_REGISTRY mapping instrument_type strings to
(parser, detector) pairs, and select_parser() for registry-driven dispatch
with auto-detect verification.

See plans/LMD_fiducial_matching_development_plan.md Sections 1.2.2, 2.2-2.4.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Callable, NamedTuple

from lmd_fiducial_matching.core import Point

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 2.3 PALMRobo parser
# ---------------------------------------------------------------------------
#
# Format spec (plan Section 1.5, the CORRECTED/authoritative sample --
# simplified_PALM_import_export_format.txt):
#   - Tab-separated (\t), not comma/semicolon.
#   - Header block (lines 1-7): literal "PALMRobo Elements", a "Version:"
#     line, a "Date, Time :" line, a blank line, "MICROMETER", an
#     "Elements :" line, a blank line.
#   - One column-header row (tab-separated).
#   - Each element is exactly two physical lines, elements separated by a
#     blank line:
#       1. main data row: Type, Color, Thickness, No, Laser function,
#          CutShot, Area, Z, Well, Objective, Comment (= the name), then a
#          trailing empty Coordinates column.
#       2. coordinate row: "." + tab + "x,y" (comma-separated floats).
#   - No footer.

_PALMROBO_FIRST_LINE = "PALMRobo Elements"
_COMMENT_COLUMN_INDEX = 10  # 0-indexed: Type,Color,Thickness,No,Laser
# function,CutShot,Area,Z,Well,Objective,Comment -> Comment is the 11th
# column, index 10.
_Z_COLUMN_INDEX = 7  # 0-indexed: Type,Color,Thickness,No,Laser
# function,CutShot,Area,Z -> Z is the 8th column, index 7.


def _read_text_with_encoding_fallback(path: str | Path) -> str:
    """Read a text file attempting UTF-8 first, falling back to cp1252 on
    UnicodeDecodeError.

    Plan Section 2.5: the real PALMRobo export's encoding is not yet
    confirmed; this is a documented placeholder-safe default, not a final
    answer (see plan Section 5, item 4).

    FileNotFoundError propagates as-is (already clear/specific).
    """
    path = Path(path)
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def parse_palmrobo(path: str | Path) -> list[Point]:
    """Parse a PALMRobo import/export file into a list of Point, following
    the corrected format spec exactly (plan Section 1.5 / item 2.3).

    Name extraction: Point.name = the Comment field (11th column,
    0-indexed 10) of an element's main data row.
    Coordinate extraction: Point.x, Point.y = the two comma-separated
    floats on the following "."-prefixed line.

    `is_fiducial` is always set to True here -- this parser has no
    knowledge of which rows are fiducials vs. targets; that split is a
    positional decision made later by core.split_fiducials_and_targets,
    using the LMD reference file's own fiducial count. Every Point
    returned by this function is provisionally fiducial-flagged, mirroring
    its potential dual use (this same parser is also used -- always
    directly, never via the instrument registry -- for the LMD reference
    file and the optional intended/etched file, where every row genuinely
    IS a fiducial; plan Section 1.1's provenance note).

    Raises FileNotFoundError if the file doesn't exist (propagated as-is).
    Raises ValueError with a clear message if the file is malformed/
    truncated (e.g. a main-data line with no matching coordinate line).
    """
    text = _read_text_with_encoding_fallback(path)
    lines = text.split("\n")
    # Strip a single trailing \r from each line (tolerate CRLF files)
    # without otherwise altering whitespace that's part of the format
    # (e.g. the trailing tab after Coordinates on main-data lines).
    lines = [line[:-1] if line.endswith("\r") else line for line in lines]

    # Find the column-header row (the line starting with "Type\t") to
    # locate where the header block ends and element data begins, rather
    # than assuming a fixed line count -- slightly more robust to minor
    # header variations while still requiring the documented structure.
    header_row_index = None
    for i, line in enumerate(lines):
        if line.startswith("Type\t"):
            header_row_index = i
            break

    if header_row_index is None:
        raise ValueError(
            f"PALMRobo file '{path}' does not contain the expected column "
            "header row (a line starting with 'Type\\t'). This file may "
            "not be in the PALMRobo format, or the header block is "
            "malformed."
        )

    body_lines = lines[header_row_index + 1 :]

    points: list[Point] = []
    i = 0
    n = len(body_lines)
    while i < n:
        line = body_lines[i]
        if line.strip() == "":
            i += 1
            continue

        # This is a main-data line. The next non-consumed line MUST be its
        # coordinate line -- the format has no other valid content between
        # a main-data line and its coordinate line.
        fields = line.split("\t")
        if len(fields) <= _COMMENT_COLUMN_INDEX:
            raise ValueError(
                f"PALMRobo file '{path}': main-data line {header_row_index + i + 2} "
                f"has only {len(fields)} tab-separated field(s), but at "
                f"least {_COMMENT_COLUMN_INDEX + 1} are required to reach "
                f"the Comment (name) column. Line contents: {line!r}"
            )
        name = fields[_COMMENT_COLUMN_INDEX]

        if i + 1 >= n:
            raise ValueError(
                f"PALMRobo file '{path}' is truncated/incomplete: "
                f"main-data line {header_row_index + i + 2} (element "
                f"'{name}') has no following coordinate line -- the file "
                "ends immediately after it."
            )

        coord_line = body_lines[i + 1]
        if not coord_line.startswith(".\t"):
            raise ValueError(
                f"PALMRobo file '{path}' is truncated/incomplete: expected "
                f"a coordinate line ('.\\t<x>,<y>') immediately after "
                f"main-data line {header_row_index + i + 2} (element "
                f"'{name}'), but found: {coord_line!r}"
            )

        coord_fields = coord_line.split("\t")
        if len(coord_fields) < 2 or "," not in coord_fields[1]:
            raise ValueError(
                f"PALMRobo file '{path}': coordinate line "
                f"{header_row_index + i + 3} for element '{name}' is "
                f"malformed -- expected '.\\t<x>,<y>', got: {coord_line!r}"
            )

        x_str, y_str = coord_fields[1].split(",", 1)
        try:
            x, y = float(x_str), float(y_str)
        except ValueError as exc:
            raise ValueError(
                f"PALMRobo file '{path}': coordinate line "
                f"{header_row_index + i + 3} for element '{name}' has "
                f"non-numeric coordinate(s): {coord_fields[1]!r}"
            ) from exc

        points.append(Point(name=name, x=x, y=y, is_fiducial=True))
        i += 2

    return points


def detect_palmrobo(path: str | Path) -> bool:
    """Sniff whether `path` looks like a PALMRobo file: its first line is
    the literal string "PALMRobo Elements" (plan Section 2.2).

    Never raises on a malformed/empty/unreadable-as-text file -- a
    detector's job is a best-effort sniff, not a strict parse; returns
    False in all such cases.
    """
    try:
        text = _read_text_with_encoding_fallback(path)
    except (FileNotFoundError, OSError, UnicodeDecodeError):
        return False

    first_line = text.split("\n", 1)[0].rstrip("\r")
    return first_line == _PALMROBO_FIRST_LINE


def extract_z_values(path: str | Path) -> list[float]:
    """Extract the Z column (8th column, 0-indexed 7) from every
    main-data row of a PALMRobo file, in row order.

    This exists specifically to support the writer's Z-column logic
    (plan Section 2.5, REVISED -- see PROGRESS.md for the full design
    discussion): the LMD fiducial reference file's own Z values are REAL
    measured data (unlike the non-LMD instrument file, which never
    carries any usable Z information for this pipeline), and the output
    file's fiducial rows must carry through each fiducial's own real Z
    value, while target/ROI rows use the AVERAGE of these Z values (see
    average_z_values below) as the best available estimate.

    This is intentionally a SEPARATE function from parse_palmrobo rather
    than an extra field on Point -- Point is deliberately 2D-only (no `z`
    field), since none of the core 2D affine-fitting/correspondence math
    in core.py needs it; Z is purely a writer/output-format concern,
    confined to parsers.py and writer.py.

    Raises FileNotFoundError if the file doesn't exist (propagated as-is).
    Raises ValueError with a clear message if the file is malformed (no
    column header row found, a main-data row has too few columns to reach
    Z, or a Z value is non-numeric) or truncated (mirrors parse_palmrobo's
    error-handling exactly, since both functions walk the same body
    structure).
    """
    text = _read_text_with_encoding_fallback(path)
    lines = text.split("\n")
    lines = [line[:-1] if line.endswith("\r") else line for line in lines]

    header_row_index = None
    for i, line in enumerate(lines):
        if line.startswith("Type\t"):
            header_row_index = i
            break

    if header_row_index is None:
        raise ValueError(
            f"PALMRobo file '{path}' does not contain the expected column "
            "header row (a line starting with 'Type\\t'). This file may "
            "not be in the PALMRobo format, or the header block is "
            "malformed."
        )

    body_lines = lines[header_row_index + 1 :]

    z_values: list[float] = []
    i = 0
    n = len(body_lines)
    while i < n:
        line = body_lines[i]
        if line.strip() == "":
            i += 1
            continue

        fields = line.split("\t")
        if len(fields) <= _Z_COLUMN_INDEX:
            raise ValueError(
                f"PALMRobo file '{path}': main-data line {header_row_index + i + 2} "
                f"has only {len(fields)} tab-separated field(s), but at "
                f"least {_Z_COLUMN_INDEX + 1} are required to reach the Z "
                f"column. Line contents: {line!r}"
            )

        z_str = fields[_Z_COLUMN_INDEX]
        try:
            z = float(z_str)
        except ValueError as exc:
            raise ValueError(
                f"PALMRobo file '{path}': main-data line "
                f"{header_row_index + i + 2} has a non-numeric Z value: "
                f"{z_str!r}"
            ) from exc

        z_values.append(z)
        i += 2  # skip the following coordinate line

    return z_values


def average_z_values(z_values: list[float]) -> float:
    """Compute the simple arithmetic mean of `z_values`.

    Used to derive a single representative Z value for target/ROI rows in
    the writer's output (plan Section 2.5, REVISED), since no non-LMD
    instrument provides real per-target Z data -- the average of the LMD
    fiducial file's own real Z values is the best available estimate.

    Raises ValueError on an empty list -- averaging zero values is
    meaningless; a clear error here is preferable to a confusing
    ZeroDivisionError or a silently-returned NaN.
    """
    if not z_values:
        raise ValueError(
            "average_z_values received an empty list -- cannot compute an "
            "average of zero Z values."
        )
    return sum(z_values) / len(z_values)


class PalmroboRowMetadata(NamedTuple):
    """All non-coordinate, non-Comment columns of a single PALMRobo
    main-data row (plan Section 2.5, SECOND revision -- see PROGRESS.md
    for the full design discussion).

    This exists to support the writer's full per-row pass-through design,
    per explicit user direction: output fiducial rows must carry through
    EVERY one of these columns verbatim from that same fiducial's row in
    the LMD fiducial reference file (matched by identity/order) -- only
    X,Y (handled separately via the fitted transform) and Comment (the
    name, handled separately via Point.name) are not part of this
    NamedTuple. Output target/ROI rows copy every field here from the LMD
    fiducial file's FIRST row specifically (see build_target_metadata_rows
    below), except `z` (replaced with the average of all fiducial Z
    values) and `no` (continues incrementing past the last fiducial's).

    Deliberately a SEPARATE type from Point (which stays 2D-only) -- none
    of this metadata is used by the core 2D affine-fitting/correspondence
    math in core.py; it is purely a writer/output-format pass-through
    concern, confined to parsers.py/writer.py.
    """

    type: str
    color: str
    thickness: str
    no: int
    laser_function: str
    cutshot: str
    area: str
    z: float
    well: str
    objective: str


def extract_row_metadata(path: str | Path) -> list[PalmroboRowMetadata]:
    """Extract ALL non-coordinate, non-Comment columns (Type, Color,
    Thickness, No, Laser function, CutShot, Area, Z, Well, Objective) from
    every main-data row of a PALMRobo file, in row order, as a list of
    PalmroboRowMetadata.

    This is the generalization of extract_z_values to the FULL row,
    needed to support the writer's complete per-row pass-through design
    (plan Section 2.5, SECOND revision): output fiducial rows carry
    through every one of these columns verbatim from the LMD fiducial
    reference file's matching row.

    Raises FileNotFoundError if the file doesn't exist (propagated as-is).
    Raises ValueError with a clear message if the file is malformed (no
    column header row found, a main-data row has too few columns, or `No`
    or `Z` are non-numeric) or truncated -- mirrors parse_palmrobo's/
    extract_z_values's error-handling exactly, since all three functions
    walk the same body structure.
    """
    text = _read_text_with_encoding_fallback(path)
    lines = text.split("\n")
    lines = [line[:-1] if line.endswith("\r") else line for line in lines]

    header_row_index = None
    for i, line in enumerate(lines):
        if line.startswith("Type\t"):
            header_row_index = i
            break

    if header_row_index is None:
        raise ValueError(
            f"PALMRobo file '{path}' does not contain the expected column "
            "header row (a line starting with 'Type\\t'). This file may "
            "not be in the PALMRobo format, or the header block is "
            "malformed."
        )

    body_lines = lines[header_row_index + 1 :]

    rows: list[PalmroboRowMetadata] = []
    i = 0
    n = len(body_lines)
    while i < n:
        line = body_lines[i]
        if line.strip() == "":
            i += 1
            continue

        fields = line.split("\t")
        if len(fields) <= _COMMENT_COLUMN_INDEX:
            raise ValueError(
                f"PALMRobo file '{path}': main-data line {header_row_index + i + 2} "
                f"has only {len(fields)} tab-separated field(s), but at "
                f"least {_COMMENT_COLUMN_INDEX + 1} are required to reach "
                f"the Comment column. Line contents: {line!r}"
            )

        try:
            no = int(fields[3])
        except ValueError as exc:
            raise ValueError(
                f"PALMRobo file '{path}': main-data line "
                f"{header_row_index + i + 2} has a non-numeric No value: "
                f"{fields[3]!r}"
            ) from exc

        try:
            z = float(fields[_Z_COLUMN_INDEX])
        except ValueError as exc:
            raise ValueError(
                f"PALMRobo file '{path}': main-data line "
                f"{header_row_index + i + 2} has a non-numeric Z value: "
                f"{fields[_Z_COLUMN_INDEX]!r}"
            ) from exc

        rows.append(
            PalmroboRowMetadata(
                type=fields[0],
                color=fields[1],
                thickness=fields[2],
                no=no,
                laser_function=fields[4],
                cutshot=fields[5],
                area=fields[6],
                z=z,
                well=fields[8],
                objective=fields[9],
            )
        )
        i += 2  # skip the following coordinate line

    return rows


def build_target_metadata_rows(
    first_fiducial_row: PalmroboRowMetadata,
    count: int,
    average_z: float,
    starting_no: int,
) -> list[PalmroboRowMetadata]:
    """Build `count` PalmroboRowMetadata entries for target/ROI output
    rows, per the user's explicit design (plan Section 2.5, SECOND
    revision): every field is copied verbatim from `first_fiducial_row`
    (the LMD fiducial file's FIRST row, positionally -- not matched by
    name) EXCEPT:
      - `z`: replaced with `average_z` on every entry (the average of all
        LMD fiducial Z values -- no non-LMD instrument provides real
        per-target Z data).
      - `no`: continues incrementing from `starting_no` (typically the
        last fiducial's `no` + 1), one higher per entry.

    `name` and the X,Y coordinates are NOT part of PalmroboRowMetadata --
    those come from the other-instrument file's Point.name and the fitted
    transform, respectively, handled separately by the writer's caller.
    """
    return [
        first_fiducial_row._replace(no=starting_no + i, z=average_z)
        for i in range(count)
    ]


# ---------------------------------------------------------------------------
# 2.4 Generic CSV instrument parser (template)
# ---------------------------------------------------------------------------
#
# Template for onboarding a new instrument (plan Section 1.2.2's three-part
# checklist): a plain "name,x,y" header CSV, with no instrument-specific
# quirks. When writing a new real-instrument parser, copy this function and
# adapt the column layout/delimiter/encoding to that instrument's actual
# export format.

_GENERIC_CSV_EXPECTED_HEADER = ["name", "x", "y"]


class InstrumentFileProblem(ValueError):
    """The instrument file does not fit the chosen instrument type. Its message
    is one plain sentence for the operator; the run ends with that sentence
    (see session.stop_message), never with a Python error name. A ValueError
    subclass, so existing callers that catch ValueError keep working."""


def parse_generic_csv(path: str | Path) -> list[Point]:
    """Parse a plain `name,x,y` header CSV into a list of Point (plan
    Section 2.4). This is the TEMPLATE to copy/adapt when onboarding a new
    instrument -- see the three-part onboarding checklist in plan Section
    1.2.2: (1) write a parser + detector like this one, (2) add an
    `instruments:` block to the YAML config, (3) build a real-example-file
    fixture once available.

    `is_fiducial` is always set to True (see parse_palmrobo's docstring
    for why -- the fiducial/target split is a positional decision made
    later, not something any parser determines).

    Raises FileNotFoundError if the file doesn't exist (propagated as-is).
    """
    path = Path(path)
    # utf-8-sig: read as UTF-8 and silently drop a leading byte-order mark if
    # present (Excel adds one), so the first header cell is "name", not
    # "\ufeffname". Also makes the encoding explicit instead of depending on
    # the operating system's default code page.
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        if not header:
            raise InstrumentFileProblem(
                f"The instrument file '{path.name}' is empty (no header line). "
                "Check that the right file was chosen."
            )
        missing = [
            column for column in _GENERIC_CSV_EXPECTED_HEADER if column not in header
        ]
        if missing:
            raise InstrumentFileProblem(
                f"The instrument file '{path.name}' cannot be read as type "
                f"'generic_csv': it has no "
                + " or ".join(f"'{column}'" for column in missing)
                + " column (it needs the columns name,x,y). "
                "Check that Instrument type matches the file."
            )
        points = []
        for row in reader:
            # reader.line_num is the file line this row ended on (header = 1).
            line = reader.line_num
            values = {
                column: row.get(column) for column in _GENERIC_CSV_EXPECTED_HEADER
            }
            blank = [column for column, value in values.items() if value in (None, "")]
            if blank:
                raise InstrumentFileProblem(
                    f"The instrument file '{path.name}', line {line}: the value for "
                    + " and ".join(f"'{column}'" for column in blank)
                    + " is missing."
                )
            coordinates = {}
            for column in ("x", "y"):
                try:
                    coordinates[column] = float(values[column])
                except ValueError:
                    raise InstrumentFileProblem(
                        f"The instrument file '{path.name}', line {line}: "
                        f"'{column}' must be a number, but it is '{values[column]}'."
                    ) from None
            points.append(
                Point(
                    name=values["name"],
                    x=coordinates["x"],
                    y=coordinates["y"],
                    is_fiducial=True,
                )
            )
    return points


def detect_generic_csv(path: str | Path) -> bool:
    """Sniff whether `path` looks like a generic `name,x,y` CSV: its header
    row (first line, comma-split, case-insensitive, whitespace-trimmed)
    matches exactly ["name", "x", "y"] (plan Section 2.2).

    Never raises on a malformed/empty/unreadable file -- returns False.
    """
    try:
        # utf-8-sig for the same reason as parse_generic_csv: tolerate a BOM.
        with open(path, newline="", encoding="utf-8-sig") as f:
            first_line = f.readline()
    except (FileNotFoundError, OSError, UnicodeDecodeError):
        return False

    header = [field.strip().lower() for field in first_line.strip().split(",")]
    return header == _GENERIC_CSV_EXPECTED_HEADER


# ---------------------------------------------------------------------------
# 2.2 Instrument registry + select_parser()
# ---------------------------------------------------------------------------


class InstrumentSpec(NamedTuple):
    """A registered instrument format: its parser and detector functions
    (plan Section 1.2.2 / item 2.2).

    `parser_fn(path) -> list[Point]` converts a file in this instrument's
    native format into Points. `detect_fn(path) -> bool` sniffs whether a
    given file's content/header matches this format, used by
    select_parser's auto-detect verification safety net -- never for
    primary dispatch (the operator's explicit --instrument-type flag
    always drives that).
    """

    parser_fn: Callable[[str | Path], list[Point]]
    detect_fn: Callable[[str | Path], bool]


INSTRUMENT_REGISTRY: dict[str, InstrumentSpec] = {
    "palmrobo": InstrumentSpec(parser_fn=parse_palmrobo, detect_fn=detect_palmrobo),
    "generic_csv": InstrumentSpec(
        parser_fn=parse_generic_csv, detect_fn=detect_generic_csv
    ),
}


def select_parser(
    instrument_type: str,
    path: str | Path,
    registry: dict[str, InstrumentSpec] | None = None,
) -> list[Point]:
    """Dispatch to the registered parser for `instrument_type` and parse
    `path`, with an auto-detect verification safety net (plan Section
    1.2.2 / item 2.2).

    `registry` defaults to the module-level INSTRUMENT_REGISTRY; an
    explicit registry can be injected for testing the dispatch/warning
    logic in isolation (see tests/test_parsers.py).

    Dispatch:
      - If `instrument_type` is not a key in `registry`, raises ValueError
        immediately, listing the unrecognized value and all currently
        registered valid options -- never a generic KeyError.
      - Otherwise, looks up the InstrumentSpec and calls its parser_fn on
        `path`.

    Auto-detect verification (runs AFTER successful parsing, as a
    non-blocking safety net -- the operator's explicit flag always wins):
      - Every registered detector (including instrument_type's own) is
        run against `path`.
      - If exactly one *other* detector matches (and instrument_type's own
        does not), logs a loud warning naming both the specified type and
        the type that actually matched.
      - Else if NO detector matches at all (including instrument_type's
        own), logs a softer warning that the file doesn't clearly match
        any known registered format.
      - Else (instrument_type's own detector matches, regardless of what
        any other detector says), proceeds silently -- no warning.

    This never blocks or raises based on detector results -- only the
    unrecognized-instrument_type case raises.
    """
    if registry is None:
        registry = INSTRUMENT_REGISTRY

    if instrument_type not in registry:
        valid_options = ", ".join(sorted(registry.keys()))
        raise ValueError(
            f"Unknown instrument type: '{instrument_type}'. Valid options: "
            f"{valid_options}"
        )

    spec = registry[instrument_type]
    points = spec.parser_fn(path)

    own_detector_matches = spec.detect_fn(path)
    other_matches = [
        name
        for name, other_spec in registry.items()
        if name != instrument_type and other_spec.detect_fn(path)
    ]

    if not own_detector_matches and len(other_matches) == 1:
        logger.warning(
            "File '%s' was parsed as instrument type '%s', but its content "
            "looks like it actually matches type '%s' instead. Double-"
            "check --instrument-type is correct for this file.",
            path,
            instrument_type,
            other_matches[0],
        )
    elif not own_detector_matches and not other_matches:
        logger.warning(
            "File '%s' was parsed as instrument type '%s', but it doesn't "
            "clearly match any known registered format (including '%s' "
            "itself). Proceeding anyway since --instrument-type was "
            "explicitly specified, but double-check this is really a "
            "'%s'-format file.",
            path,
            instrument_type,
            instrument_type,
            instrument_type,
        )
    # else: own detector matches (regardless of other_matches), or own
    # detector doesn't match but more than one other also matches (an
    # inherently ambiguous sniffing result not worth a specific warning
    # message) -- proceed silently in both cases.

    return points
