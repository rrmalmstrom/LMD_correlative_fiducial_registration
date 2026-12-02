"""Generate sub-sampled PALMRobo input files for the fiducial-marking-
pattern / objective calibration study.

This is a data-prep utility, NOT part of the shipped package. It reads the
real re-exported LMD fiducial/ROI files under
test_input_files/refiducialcoordinates/ and produces many smaller,
single-pattern/single-objective PALMRobo files under
test_input_files/generated/, so each combination of (fiducial mark
pattern x objective used to make the mark) can be run through the tool
independently and compared.

Background (see PROGRESS.md / conversation log for the full context):
the real slide was imaged at slide positions 1, 2, and 3 (slide 3
additionally inverted and rotated 180 degrees). At each fiducial (M0-M4),
several different physical sub-marks were etched/measured as part of this
same study: a "cross_center" mark, a "circle_center" mark, and (only for
some fiducials, not used by this script) various "line_*" alignment
marks. Each sub-mark's Comment column follows the convention
"{marker}_{mark_type}_{objective_used_to_make_the_mark}" (e.g.
"M0_cross_center_40X"); the Objective column separately records which
objective was used to MEASURE (image) that element during this particular
re-export session, which is not necessarily the same objective as the
one embedded in the Comment.

Two kinds of output files are produced:

1. LMD-fiducials reference files -- built ONLY from slide position 1
   (the "clean" baseline mounting), fiducials only, one file per
   (mark_pattern, made_with_objective) combination. These stand in for
   the freshly re-measured LMD fiducial file at the start of a real LMD
   session.

2. "Other-instrument" files -- fiducials (one file per slide position x
   mark_pattern x made_with_objective, subject to what's actually present
   in that slide's data) PLUS ROI/target rows appended, standing in for a
   non-LMD instrument's export that needs registering back to the LMD
   frame. Slide position 1 gets its ROI rows from the dedicated
   "..._ROI_two objective_markers.txt" file (which has the same four
   physical ROIs measured at BOTH 10x and 63x), producing two ROI-
   objective variants per fiducial combination. Slide positions 2 and 3
   contribute their own single-objective ROI rows as-is (slide 2 has one
   real data-entry fix applied first -- see _fix_slidepos2_roi_mislabel
   below).

Known real-data irregularities this script deliberately corrects or
works around (NOT silent -- each is called out here and left as a clear,
auditable transformation, consistent with this project's "fail loudly,
document every correction" philosophy):

- Slide position 2's ROI rows (file
  20261120_slidepos2_fiducial_coordinates_reexport_261201.txt) contain a
  duplicate-labeled pair: row No.176 and row No.178 are BOTH named
  "ROI_1_square_LL" with different coordinates, while "ROI_0_square_LL"
  is entirely missing (even though "ROI_0_circle_center", No.177, IS
  present). Per explicit user direction, this is interpreted as: No.176
  was actually meant to be "ROI_0_square_LL" (pairing it with No.177's
  "ROI_0_circle_center"), and No.178 is the real "ROI_1_square_LL".
  _fix_slidepos2_roi_mislabel() implements exactly this relabeling.

- Slide position 3 (file
  20261120_slidepos3_inverted_rotated180_fiducial_coordinates_reexport_261201.txt)
  has NO "M3_circle_center_63X" row at all. Instead, rows No.101 and
  No.102 are BOTH labeled "M3_line_1_63X" with different coordinates --
  the technician who generated this data flagged that one of these two
  duplicate "line_1" rows likely IS the missing circle-center reading,
  mislabeled. Per explicit user direction, two separate circle_63X
  "other-instrument" files are generated for slide position 3: variant A
  uses No.101's coordinates (relabeled "M3_circle_center_63X"), variant B
  uses No.102's coordinates (relabeled "M3_circle_center_63X") -- both
  are otherwise-clean 5-fiducial files, just disagreeing about which of
  the two candidate rows is the real circle-center mark.

Usage:
    conda run -n lmd-fiducial-matching python scripts/generate_test_subsets.py

Idempotent: re-running regenerates every file from scratch (the output
directory is not cleared first, but every file this script writes is
deterministically overwritten).
"""

from __future__ import annotations

import re
from pathlib import Path

from lmd_fiducial_matching.core import Point
from lmd_fiducial_matching.parsers import (
    PalmroboRowMetadata,
    extract_row_metadata,
    parse_palmrobo,
)
from lmd_fiducial_matching.writer import write_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = REPO_ROOT / "test_input_files" / "refiducialcoordinates"
OUTPUT_DIR = REPO_ROOT / "test_input_files" / "generated"

SLIDEPOS1_FID_FILE = (
    SOURCE_DIR / "20261120_slidepos1_fiducial_coordinates_reexport261201.txt"
)
SLIDEPOS1_ROI_FILE = SOURCE_DIR / "20261120_slidepos1_ROI_two objective_markers.txt"
SLIDEPOS2_FID_FILE = (
    SOURCE_DIR / "20261120_slidepos2_fiducial_coordinates_reexport_261201.txt"
)
SLIDEPOS3_FID_FILE = (
    SOURCE_DIR
    / "20261120_slidepos3_inverted_rotated180_fiducial_coordinates_reexport_261201.txt"
)

OBJECTIVES = ["10X", "40X", "63X"]
PATTERNS = ["cross_center", "circle_center"]
FIDUCIAL_NAMES = ["M0", "M1", "M2", "M3", "M4"]


class Row:
    """A (Point, PalmroboRowMetadata) pair loaded from a source file,
    keeping the point and its full writer metadata together so subsets
    can be re-written with write_palmrobo without losing any real
    per-row data (plan Section 2.5's full-metadata-pass-through design).
    """

    __slots__ = ("point", "metadata")

    def __init__(self, point: Point, metadata: PalmroboRowMetadata):
        self.point = point
        self.metadata = metadata


def _load_rows(path: Path) -> list[Row]:
    """Load every row of a PALMRobo file as parallel (Point, metadata)
    pairs, reusing the already-tested parse_palmrobo/extract_row_metadata
    functions directly (no re-implementation of PALMRobo parsing here).
    """
    points = parse_palmrobo(path)
    metadata = extract_row_metadata(path)
    assert len(points) == len(metadata)
    return [Row(p, m) for p, m in zip(points, metadata)]


def _fix_slidepos2_roi_mislabel(rows: list[Row]) -> list[Row]:
    """Correct a real data-entry mislabeling in slide position 2's ROI
    rows (see module docstring for the full explanation): No.176 and
    No.178 are both named "ROI_1_square_LL"; No.176 is relabeled to
    "ROI_0_square_LL" (pairing it with No.177's "ROI_0_circle_center"),
    leaving No.178 as the genuine "ROI_1_square_LL".

    Returns a NEW list (does not mutate the input), per this project's
    "no mutation of inputs" functional-style convention.
    """
    fixed: list[Row] = []
    seen_square_ll_176_candidate = False
    for row in rows:
        if (
            row.point.name == "ROI_1_square_LL"
            and row.metadata.no == 176
            and not seen_square_ll_176_candidate
        ):
            seen_square_ll_176_candidate = True
            fixed.append(
                Row(row.point._replace(name="ROI_0_square_LL"), row.metadata)
            )
        else:
            fixed.append(row)
    return fixed


def _fix_slidepos3_typo(rows: list[Row]) -> list[Row]:
    """Correct a real data-entry typo in slide position 3: row No.115's
    Comment is "M4_cross_center_63X." (a trailing period) instead of the
    intended "M4_cross_center_63X" -- clearly a typo, not a deliberate
    naming variant (confirmed by explicit user direction). Without this
    fix, pattern selection would silently drop M4 from the
    cross_center/63X combination (leaving only 4 of 5 fiducials).

    Returns a NEW list; does not mutate the input.
    """
    fixed: list[Row] = []
    for row in rows:
        if row.point.name == "M4_cross_center_63X.":
            fixed.append(Row(row.point._replace(name="M4_cross_center_63X"), row.metadata))
        else:
            fixed.append(row)
    return fixed


def _relabel_m3_circle_63x(rows: list[Row], source_no: int) -> list[Row]:
    """Build a corrected view of slide position 3's fiducial rows in
    which the row with the given `No` (101 or 102, both originally
    mislabeled "M3_line_1_63X" -- see module docstring) is relabeled to
    "M3_circle_center_63X", and the OTHER duplicate "M3_line_1_63X" row
    is dropped entirely (it's a duplicate label for a different physical
    mark, not a second real line-1 reading).

    Returns a NEW list; does not mutate the input.
    """
    result: list[Row] = []
    for row in rows:
        if row.point.name == "M3_line_1_63X":
            if row.metadata.no == source_no:
                result.append(
                    Row(row.point._replace(name="M3_circle_center_63X"), row.metadata)
                )
            # else: the OTHER duplicate "M3_line_1_63X" row -- dropped.
        else:
            result.append(row)
    return result


def _select_fiducial_pattern(
    rows: list[Row], pattern: str, objective: str
) -> list[Row]:
    """Select exactly the fiducial rows matching Comment names of the
    form "{marker}_{pattern}_{objective}" (e.g. "M2_cross_center_40X"),
    for every marker that has one, in a fixed M0..M4 order.

    Returns an empty-for-missing-marker result silently omitted (callers
    are responsible for checking how many fiducials came back) -- this
    function does not itself enforce a particular count, since some
    slide/pattern/objective combinations are known to be incomplete
    (e.g. slide position 2 only has "_40X" fiducial data at all).
    """
    by_name = {row.point.name: row for row in rows}
    selected = []
    for marker in FIDUCIAL_NAMES:
        name = f"{marker}_{pattern}_{objective}"
        if name in by_name:
            selected.append(by_name[name])
    return selected


_ROI_NAME_RE = re.compile(r"^(R\d+|ROI_\d+)_(square_LL|circle_center)$")


def _select_roi_rows(rows: list[Row]) -> list[Row]:
    """Select every row whose Comment matches the ROI/target naming
    convention ("R{n}_square_LL"/"R{n}_circle_center" or
    "ROI_{n}_square_LL"/"ROI_{n}_circle_center"), in file order.

    Per explicit user direction, BOTH sub-marks (square_LL AND
    circle_center) are kept as separate target points -- no reduction to
    a single representative point per ROI, unlike the fiducial pattern
    selection above.
    """
    return [row for row in rows if _ROI_NAME_RE.match(row.point.name)]


def _write_rows(rows: list[Row], path: Path) -> None:
    """Write a list of Row (Point + metadata pairs) to a PALMRobo file at
    `path`, reusing the already-tested write_palmrobo function directly.
    Creates parent directories as needed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    points = [row.point for row in rows]
    metadata = [row.metadata for row in rows]
    write_palmrobo(points, metadata, path)


def generate_lmd_fiducial_reference_files() -> list[Path]:
    """Generate the 6 LMD-fiducials reference files (slide position 1
    only: 2 patterns x 3 objectives), fiducials only, no ROI rows.
    """
    written: list[Path] = []
    slidepos1_rows = _load_rows(SLIDEPOS1_FID_FILE)

    for pattern in PATTERNS:
        for objective in OBJECTIVES:
            selected = _select_fiducial_pattern(slidepos1_rows, pattern, objective)
            if len(selected) != 5:
                raise RuntimeError(
                    f"Expected 5 fiducials for slidepos1 pattern={pattern} "
                    f"objective={objective}, got {len(selected)} -- "
                    "slide position 1 is supposed to have complete "
                    "10X/40X/63X coverage for both patterns. Investigate "
                    "before proceeding."
                )
            out_path = (
                OUTPUT_DIR
                / f"lmd_fiducials_slidepos1_{pattern}_{objective}.txt"
            )
            _write_rows(selected, out_path)
            written.append(out_path)

    return written


def _build_other_instrument_file(
    fiducial_rows: list[Row],
    roi_rows: list[Row],
    out_path: Path,
) -> Path:
    _write_rows(fiducial_rows + roi_rows, out_path)
    return out_path


def generate_slidepos1_other_instrument_files() -> list[Path]:
    """Generate the 12 slide-position-1 "other-instrument" files: 2
    patterns x 3 objectives x 2 ROI-measuring-objective variants (10x,
    63x), using the dedicated two-objective ROI file for the ROI rows.
    """
    written: list[Path] = []
    slidepos1_fid_rows = _load_rows(SLIDEPOS1_FID_FILE)
    slidepos1_roi_rows_all = _load_rows(SLIDEPOS1_ROI_FILE)

    roi_variants = {
        "roi10x": [
            row
            for row in _select_roi_rows(slidepos1_roi_rows_all)
            if row.metadata.objective.lower().startswith("10x")
        ],
        "roi63x": [
            row
            for row in _select_roi_rows(slidepos1_roi_rows_all)
            if row.metadata.objective.lower().startswith("63x")
        ],
    }
    for variant_name, roi_rows in roi_variants.items():
        if len(roi_rows) != 8:
            raise RuntimeError(
                f"Expected 8 ROI rows (4 targets x 2 sub-marks) for "
                f"slidepos1 ROI variant '{variant_name}', got "
                f"{len(roi_rows)}. Investigate before proceeding."
            )

    for pattern in PATTERNS:
        for objective in OBJECTIVES:
            fiducial_rows = _select_fiducial_pattern(
                slidepos1_fid_rows, pattern, objective
            )
            if len(fiducial_rows) != 5:
                raise RuntimeError(
                    f"Expected 5 fiducials for slidepos1 pattern={pattern} "
                    f"objective={objective}, got {len(fiducial_rows)}."
                )
            for variant_name, roi_rows in roi_variants.items():
                out_path = (
                    OUTPUT_DIR
                    / f"other_instrument_slidepos1_{pattern}_{objective}_{variant_name}.txt"
                )
                written.append(
                    _build_other_instrument_file(fiducial_rows, roi_rows, out_path)
                )

    return written


def generate_slidepos2_other_instrument_files() -> list[Path]:
    """Generate the 2 slide-position-2 "other-instrument" files (cross
    and circle, both at the only objective slide position 2 has data
    for: 40X), using slide position 2's own single-objective ROI rows
    (after correcting the real ROI_1/ROI_0 square_LL mislabeling --
    see module docstring).
    """
    written: list[Path] = []
    slidepos2_rows = _load_rows(SLIDEPOS2_FID_FILE)
    slidepos2_rows = _fix_slidepos2_roi_mislabel(slidepos2_rows)
    roi_rows = _select_roi_rows(slidepos2_rows)
    if len(roi_rows) != 8:
        raise RuntimeError(
            f"Expected 8 ROI rows (4 targets x 2 sub-marks) for "
            f"slidepos2, got {len(roi_rows)}. Investigate before "
            "proceeding."
        )

    objective = "40X"
    for pattern in PATTERNS:
        fiducial_rows = _select_fiducial_pattern(slidepos2_rows, pattern, objective)
        if len(fiducial_rows) != 5:
            raise RuntimeError(
                f"Expected 5 fiducials for slidepos2 pattern={pattern} "
                f"objective={objective}, got {len(fiducial_rows)}. Slide "
                "position 2 is supposed to have complete 40X-only "
                "coverage for both patterns."
            )
        out_path = OUTPUT_DIR / f"other_instrument_slidepos2_{pattern}_{objective}.txt"
        written.append(
            _build_other_instrument_file(fiducial_rows, roi_rows, out_path)
        )

    return written


def generate_slidepos3_other_instrument_files() -> list[Path]:
    """Generate the 7 slide-position-3 "other-instrument" files:
      - cross_center at 10X, 40X, 63X (3 files, all clean/complete).
      - circle_center at 10X, 40X (2 files, clean/complete).
      - circle_center at 63X: 2 variants (A: row No.101, B: row No.102),
        since slide position 3 has NO real "M3_circle_center_63X" row --
        see module docstring for the full explanation of this
        mislabeled-row scenario.
    All use slide position 3's own single-objective (63x) ROI rows as-is.
    """
    written: list[Path] = []
    slidepos3_rows = _load_rows(SLIDEPOS3_FID_FILE)
    slidepos3_rows = _fix_slidepos3_typo(slidepos3_rows)
    roi_rows = _select_roi_rows(slidepos3_rows)
    if len(roi_rows) != 8:
        raise RuntimeError(
            f"Expected 8 ROI rows (4 targets x 2 sub-marks) for "
            f"slidepos3, got {len(roi_rows)}. Investigate before "
            "proceeding."
        )

    # Clean cross_center combinations (all 3 objectives present).
    for objective in OBJECTIVES:
        fiducial_rows = _select_fiducial_pattern(
            slidepos3_rows, "cross_center", objective
        )
        if len(fiducial_rows) != 5:
            raise RuntimeError(
                f"Expected 5 fiducials for slidepos3 pattern=cross_center "
                f"objective={objective}, got {len(fiducial_rows)}."
            )
        out_path = (
            OUTPUT_DIR / f"other_instrument_slidepos3_cross_center_{objective}.txt"
        )
        written.append(
            _build_other_instrument_file(fiducial_rows, roi_rows, out_path)
        )

    # Clean circle_center combinations (10X, 40X present).
    for objective in ["10X", "40X"]:
        fiducial_rows = _select_fiducial_pattern(
            slidepos3_rows, "circle_center", objective
        )
        if len(fiducial_rows) != 5:
            raise RuntimeError(
                f"Expected 5 fiducials for slidepos3 pattern=circle_center "
                f"objective={objective}, got {len(fiducial_rows)}."
            )
        out_path = (
            OUTPUT_DIR / f"other_instrument_slidepos3_circle_center_{objective}.txt"
        )
        written.append(
            _build_other_instrument_file(fiducial_rows, roi_rows, out_path)
        )

    # circle_center at 63X: two mislabeled-row variants (see module
    # docstring). Each variant relabels ONE of the two duplicate
    # "M3_line_1_63X" rows (No.101 or No.102) to "M3_circle_center_63X"
    # and drops the other.
    for variant_label, source_no in [("variantA", 101), ("variantB", 102)]:
        relabeled_rows = _relabel_m3_circle_63x(slidepos3_rows, source_no)
        fiducial_rows = _select_fiducial_pattern(
            relabeled_rows, "circle_center", "63X"
        )
        if len(fiducial_rows) != 5:
            raise RuntimeError(
                f"Expected 5 fiducials for slidepos3 pattern=circle_center "
                f"objective=63X {variant_label}, got "
                f"{len(fiducial_rows)}."
            )
        out_path = (
            OUTPUT_DIR
            / f"other_instrument_slidepos3_circle_center_63X_{variant_label}.txt"
        )
        written.append(
            _build_other_instrument_file(fiducial_rows, roi_rows, out_path)
        )

    return written


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    all_written: list[Path] = []
    all_written += generate_lmd_fiducial_reference_files()
    all_written += generate_slidepos1_other_instrument_files()
    all_written += generate_slidepos2_other_instrument_files()
    all_written += generate_slidepos3_other_instrument_files()

    print(f"Wrote {len(all_written)} files to {OUTPUT_DIR}:")
    for path in sorted(all_written):
        print(f"  {path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
