"""Split the second real data set (test_input_files/refiducialcoordinates_2/)
into per-measuring-objective subsets for the 40X-vs-63X objective study.

This is a data-prep utility, NOT part of the shipped package. Unlike the
first data set (see scripts/generate_test_subsets.py), here the SAME
physical marks were measured twice at slide position 1 -- once with the
40x objective and once with the 63x objective -- so the split key is the
file's `Objective` column (the MEASURING objective), not the objective
embedded in a mark's Comment name. Every fiducial in this data set was
etched with the same objective (the `_40X` suffix in the Comment), so
there is no etching-objective confound here.

Source files:
- 20261204_slidepos1_fiducial_coordinates.txt  (26 rows)
    rows 1-13 : 5 fiducials + 8 ROI points, measured at 40x
    rows 14-26: the same 5 fiducials + 8 ROI points, measured at 63x
- 20261204_slidepos3_rotated_fiducial_coordinates.txt (13 rows, all 40x)
    5 fiducials + 8 ROI points, slide rotated (ROI rows are listed in the
    order ROI_2, ROI_3, ROI_0, ROI_1; row No.6 is absent from the numbering)

Because the same names occur twice at slide position 1, rows are selected
by measuring objective FIRST and by name second. Every output file is
written in a fixed order -- fiducials M0..M4, then ROIs sorted by ROI
number and sub-mark -- so the tool's positional "first N rows are
fiducials" rule and the name-based comparison both line up.

Two kinds of output, mirroring the first study's file roles:
- reference_*  : fiducials only (stands in for the LMD's freshly measured
                 fiducial file)
- instrument_* : fiducials followed by ROIs (stands in for the other
                 instrument's export)
plus ground_truth_*: fiducials followed by ROIs for slide position 1, used
to compare transformed ROI positions against.

Output files (test_input_files/generated_2/):
    slidepos1_obj40_reference.txt        5 fiducials, 40x
    slidepos1_obj63_reference.txt        5 fiducials, 63x
    slidepos1_obj40_ground_truth.txt     5 fiducials + 8 ROIs, 40x
    slidepos1_obj63_ground_truth.txt     5 fiducials + 8 ROIs, 63x
    slidepos3_obj40_instrument.txt       5 fiducials + 8 ROIs, 40x

Usage:
    conda run -n lmd-fiducial-matching python scripts/generate_test_subsets_2.py

Idempotent: every file written is deterministically overwritten.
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
SOURCE_DIR = REPO_ROOT / "test_input_files" / "refiducialcoordinates_2"
OUTPUT_DIR = REPO_ROOT / "test_input_files" / "generated_2"

SLIDEPOS1_FILE = SOURCE_DIR / "20261204_slidepos1_fiducial_coordinates.txt"
SLIDEPOS3_FILE = SOURCE_DIR / "20261204_slidepos3_rotated_fiducial_coordinates.txt"

FIDUCIAL_NAMES = [f"M{i}_cross_center_40X" for i in range(5)]
_ROI_NAME_RE = re.compile(r"^ROI_(\d+)_(circle_center|square_LL)$")
_SUBMARK_ORDER = {"circle_center": 0, "square_LL": 1}


class Row:
    """A (Point, PalmroboRowMetadata) pair, kept together so subsets can be
    re-written with write_palmrobo without losing any per-row data."""

    __slots__ = ("point", "metadata")

    def __init__(self, point: Point, metadata: PalmroboRowMetadata):
        self.point = point
        self.metadata = metadata


def _load_rows(path: Path) -> list[Row]:
    points = parse_palmrobo(path)
    metadata = extract_row_metadata(path)
    assert len(points) == len(metadata)
    return [Row(p, m) for p, m in zip(points, metadata)]


def _rows_for_objective(rows: list[Row], objective_prefix: str) -> list[Row]:
    """Keep rows whose Objective column starts with e.g. '40x' / '63x'."""
    return [
        r for r in rows if r.metadata.objective.lower().startswith(objective_prefix)
    ]


def _ordered_fiducials(rows: list[Row], label: str) -> list[Row]:
    by_name = {r.point.name: r for r in rows}
    missing = [n for n in FIDUCIAL_NAMES if n not in by_name]
    if missing:
        raise RuntimeError(f"{label}: missing fiducial(s) {missing}")
    # Guard against a duplicate name inside ONE objective pass.
    fid_rows = [r for r in rows if r.point.name in FIDUCIAL_NAMES]
    if len(fid_rows) != len(FIDUCIAL_NAMES):
        raise RuntimeError(
            f"{label}: expected {len(FIDUCIAL_NAMES)} fiducial rows, got "
            f"{len(fid_rows)} (duplicate names within one objective pass?)"
        )
    return [by_name[n] for n in FIDUCIAL_NAMES]


def _ordered_rois(rows: list[Row], label: str) -> list[Row]:
    roi_rows = [r for r in rows if _ROI_NAME_RE.match(r.point.name)]
    if len(roi_rows) != 8:
        raise RuntimeError(f"{label}: expected 8 ROI rows, got {len(roi_rows)}")
    names = [r.point.name for r in roi_rows]
    if len(set(names)) != 8:
        raise RuntimeError(f"{label}: duplicate ROI names {names}")

    def key(r: Row) -> tuple[int, int]:
        m = _ROI_NAME_RE.match(r.point.name)
        return int(m.group(1)), _SUBMARK_ORDER[m.group(2)]

    return sorted(roi_rows, key=key)


def _write_rows(rows: list[Row], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_palmrobo([r.point for r in rows], [r.metadata for r in rows], path)
    return path


def main() -> None:
    written: list[Path] = []

    s1 = _load_rows(SLIDEPOS1_FILE)
    s3 = _load_rows(SLIDEPOS3_FILE)

    for obj in ("40", "63"):
        label = f"slidepos1 {obj}x"
        subset = _rows_for_objective(s1, f"{obj}x")
        fids = _ordered_fiducials(subset, label)
        rois = _ordered_rois(subset, label)
        written.append(
            _write_rows(fids, OUTPUT_DIR / f"slidepos1_obj{obj}_reference.txt")
        )
        written.append(
            _write_rows(
                fids + rois, OUTPUT_DIR / f"slidepos1_obj{obj}_ground_truth.txt"
            )
        )

    s3_40 = _rows_for_objective(s3, "40x")
    if len(s3_40) != len(s3):
        raise RuntimeError("slidepos3 was expected to be entirely 40x")
    fids3 = _ordered_fiducials(s3_40, "slidepos3 40x")
    rois3 = _ordered_rois(s3_40, "slidepos3 40x")
    written.append(
        _write_rows(fids3 + rois3, OUTPUT_DIR / "slidepos3_obj40_instrument.txt")
    )

    print(f"Wrote {len(written)} files to {OUTPUT_DIR}:")
    for p in written:
        print(f"  {p.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
