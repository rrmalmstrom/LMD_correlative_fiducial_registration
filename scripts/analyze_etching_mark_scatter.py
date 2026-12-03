"""Measure how far apart the separately-etched 10X/40X/63X sub-marks are
from each other, at each fiducial, for each pattern (cross_center /
circle_center), across all three slide positions.

Background / why this script exists (see PROGRESS.md and the discussion
that produced it): at each physical fiducial location (M0-M4), the
technician etched THREE separate physical dots per pattern -- one made
using the 10X objective, one using 40X, one using 63X (encoded in each
mark's own Comment/name, e.g. "M0_circle_center_10X") -- not one mark
imaged three different ways. These three dots sit near each other but are
NOT at the exact same physical point. An earlier analysis pass in this
project mischaracterized the resulting residual (from comparing, e.g., a
"_10X"-named file against a "_40X"-named reference) as "measuring-objective
noise" -- that was WRONG. It is actually the physical distance between
these three separately-etched dots -- i.e. etching-objective-LABEL
scatter, a real physical property of how precisely/consistently the
technician could re-locate the same nominal fiducial position across three
different etching sessions (or objectives), not a measurement-repeatability
quantity. (The dataset's actual measuring-objective comparison is the
separate ROI roi10x/roi63x axis, built by a different script.)

This script computes, directly from the three RAW source files (not the
generated subsets), the pairwise Euclidean distances between the 10X,
40X, and 63X dots at each fiducial, for each pattern, at each of the
three slide positions. Per the user's own physical reasoning: since all
three slide positions are the SAME physical slide (just remounted/
rotated/inverted between positions), these distances should be
approximately CONSISTENT across slide positions -- translation, rotation,
and even the slidepos3 mirror-inversion are all isometries that preserve
pairwise distances between points on the same rigid slide. A slide
position whose etching-scatter distances look wildly different from the
other two would be a real anomaly worth investigating, not an artifact of
which position we happened to look at.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_etching_mark_scatter.py
"""

from __future__ import annotations

import csv
import math
import re
from pathlib import Path

from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = REPO_ROOT / "test_input_files" / "refiducialcoordinates"
OUTPUT_CSV = (
    REPO_ROOT / "test_input_files" / "generated_qc_runs" / "etching_mark_scatter.csv"
)

SOURCE_FILES = {
    "slidepos1": SOURCE_DIR
    / "20261120_slidepos1_fiducial_coordinates_reexport261201.txt",
    "slidepos2": SOURCE_DIR
    / "20261120_slidepos2_fiducial_coordinates_reexport_261201.txt",
    "slidepos3": SOURCE_DIR
    / "20261120_slidepos3_inverted_rotated180_fiducial_coordinates_reexport_261201.txt",
}

FIDUCIAL_NAMES = ["M0", "M1", "M2", "M3", "M4"]
PATTERNS = ["cross_center", "circle_center"]
OBJECTIVES = ["10X", "40X", "63X"]

_NAME_RE = re.compile(r"^(M\d)_(cross_center|circle_center)_(10X|40X|63X)\.?$")


def _load_points_by_name(path: Path) -> dict[str, tuple[float, float]]:
    """Parse a raw source file and return {name: (x, y)} for every row,
    stripping a trailing-period typo if present (same correction as
    scripts/generate_test_subsets.py's _fix_slidepos3_typo, applied here
    independently since this script reads the raw source directly rather
    than the already-corrected generated subsets).
    """
    points = parse_palmrobo(path)
    result: dict[str, tuple[float, float]] = {}
    for p in points:
        name = p.name.rstrip(".")
        result[name] = (p.x, p.y)
    return result


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def main() -> None:
    rows: list[dict] = []

    for slidepos, path in SOURCE_FILES.items():
        if not path.exists():
            raise RuntimeError(f"Source file not found: {path}")
        points_by_name = _load_points_by_name(path)

        for marker in FIDUCIAL_NAMES:
            for pattern in PATTERNS:
                coords: dict[str, tuple[float, float]] = {}
                for objective in OBJECTIVES:
                    name = f"{marker}_{pattern}_{objective}"
                    if name in points_by_name:
                        coords[objective] = points_by_name[name]

                if len(coords) < 2:
                    # Not enough of the three etching-objective marks
                    # present at this fiducial/pattern/slide-position to
                    # compute any pairwise distance (e.g. slide position 2
                    # only ever has the 40X mark -- see the generated
                    # README's own coverage notes).
                    continue

                pair_labels = [
                    ("10X", "40X"),
                    ("10X", "63X"),
                    ("40X", "63X"),
                ]
                for obj_a, obj_b in pair_labels:
                    if obj_a in coords and obj_b in coords:
                        dist = _distance(coords[obj_a], coords[obj_b])
                        rows.append(
                            {
                                "slide_position": slidepos,
                                "fiducial": marker,
                                "pattern": pattern,
                                "pair": f"{obj_a}_vs_{obj_b}",
                                "distance_um": dist,
                            }
                        )

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["slide_position", "fiducial", "pattern", "pair", "distance_um"],
        )
        writer.writeheader()
        writer.writerows(rows)

    # Print a compact, human-readable summary grouped by pattern + pair,
    # showing the distance at every slide position side by side -- this is
    # the direct view needed to judge "is this distance consistent across
    # slide positions," per the user's own stated expectation.
    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}\n")

    by_key: dict[tuple[str, str, str], dict[str, float]] = {}
    for row in rows:
        key = (row["pattern"], row["fiducial"], row["pair"])
        by_key.setdefault(key, {})[row["slide_position"]] = row["distance_um"]

    print(
        f"{'pattern':<14} {'fiducial':<8} {'pair':<12} "
        f"{'slidepos1':>12} {'slidepos2':>12} {'slidepos3':>12}"
    )
    for pattern in PATTERNS:
        for fiducial in FIDUCIAL_NAMES:
            for pair in ["10X_vs_40X", "10X_vs_63X", "40X_vs_63X"]:
                key = (pattern, fiducial, pair)
                if key not in by_key:
                    continue
                vals = by_key[key]
                print(
                    f"{pattern:<14} {fiducial:<8} {pair:<12} "
                    f"{vals.get('slidepos1', float('nan')):>12.3f} "
                    f"{vals.get('slidepos2', float('nan')):>12.3f} "
                    f"{vals.get('slidepos3', float('nan')):>12.3f}"
                )

    # Summary stats per pattern+pair across all 5 fiducials x however many
    # slide positions have data, for a quick top-line comparison.
    print("\nSummary (mean +/- stdev across all fiducials/slide-positions present):")
    by_pattern_pair: dict[tuple[str, str], list[float]] = {}
    for row in rows:
        by_pattern_pair.setdefault((row["pattern"], row["pair"]), []).append(
            row["distance_um"]
        )
    for (pattern, pair), vals in sorted(by_pattern_pair.items()):
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        stdev = math.sqrt(var)
        print(
            f"  {pattern:<14} {pair:<12} n={len(vals):>3}  "
            f"mean={mean:7.3f} um  stdev={stdev:6.3f} um"
        )


if __name__ == "__main__":
    main()
