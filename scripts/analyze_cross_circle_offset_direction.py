"""Compute the actual (dx, dy) offset vector from each cross_center mark
to its same-fiducial, same-etching-objective circle_center mark, at slide
position 1 -- a direct numeric check of a visual pattern the user
proposed after reviewing scripts/plot_etching_mark_positions.py's output
(that the circle mark sits in a consistent compass direction -- e.g.
"always above," "always below," "always left/right" -- relative to the
cross mark, FOR A GIVEN fiducial, across all three etching objectives).

For each fiducial (M0-M4) and each etching objective (10X/40X/63X),
computes:
    offset = circle_center_position - cross_center_position
and reports both the raw (dx, dy) in micrometers and the compass-ish
direction of that vector, so the user's proposed pattern can be checked
against real numbers rather than visual impression alone.

Usage:
    conda run -n lmd-fiducial-matching python scripts/analyze_cross_circle_offset_direction.py
"""

from __future__ import annotations

import math
from pathlib import Path

from lmd_fiducial_matching.parsers import parse_palmrobo

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_FILE = (
    REPO_ROOT
    / "test_input_files"
    / "refiducialcoordinates"
    / "20261120_slidepos1_fiducial_coordinates_reexport261201.txt"
)

FIDUCIAL_NAMES = ["M0", "M1", "M2", "M3", "M4"]
OBJECTIVES = ["10X", "40X", "63X"]


def _compass(dx: float, dy: float) -> str:
    """Coarse 8-way compass label for a (dx, dy) vector, using standard
    math convention (+x = right/East, +y = up/North) -- matches how the
    PNG plot's axes are oriented (plain x/y, not image/screen row-major).
    """
    angle = math.degrees(math.atan2(dy, dx)) % 360
    directions = [
        "East (+x)",
        "Northeast",
        "North (+y)",
        "Northwest",
        "West (-x)",
        "Southwest",
        "South (-y)",
        "Southeast",
    ]
    index = round(angle / 45) % 8
    return directions[index]


def main() -> None:
    points = parse_palmrobo(SOURCE_FILE)
    by_name = {p.name.rstrip("."): (p.x, p.y) for p in points}

    print(
        f"{'fiducial':<8} {'objective':<10} {'dx (um)':>10} {'dy (um)':>10} {'|d| (um)':>10}  direction"
    )
    for marker in FIDUCIAL_NAMES:
        for objective in OBJECTIVES:
            cross_name = f"{marker}_cross_center_{objective}"
            circle_name = f"{marker}_circle_center_{objective}"
            if cross_name not in by_name or circle_name not in by_name:
                continue
            cx, cy = by_name[cross_name]
            kx, ky = by_name[circle_name]
            dx = kx - cx
            dy = ky - cy
            mag = math.hypot(dx, dy)
            print(
                f"{marker:<8} {objective:<10} {dx:>10.2f} {dy:>10.2f} {mag:>10.2f}  "
                f"{_compass(dx, dy)}"
            )
        print()


if __name__ == "__main__":
    main()
