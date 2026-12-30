"""Approximate the geometry the bot computes at attack time.

The bot derives drop lines from the red zone it detects on each base, so the
exact points only exist during a real attack. This module reproduces the same
shape with a reference diamond so the editor can preview a script and so a
planner can reason about depth and spacing without the game running.

Coordinates are in the game's 860x732 capture space.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# A typical main village diamond, close to the reference used by
# ConvertInternalExternArea().
DIAMOND = {"left": 70, "right": 790, "top": 60, "bottom": 605}

# Relative side name -> fixed edge, for the default approach side
# (BOTTOM-RIGHT). Mirrors __AttackCSV_ApplyMainSideAliases().
SIDE_TO_EDGE = {
    "FRONT-LEFT": "BOTTOM-RIGHT-DOWN",
    "FRONT-RIGHT": "BOTTOM-RIGHT-UP",
    "RIGHT-FRONT": "TOP-RIGHT-DOWN",
    "RIGHT-BACK": "TOP-RIGHT-UP",
    "LEFT-FRONT": "BOTTOM-LEFT-DOWN",
    "LEFT-BACK": "BOTTOM-LEFT-UP",
    "BACK-LEFT": "TOP-LEFT-DOWN",
    "BACK-RIGHT": "TOP-LEFT-UP",
}

# Sides for each attacked corner, in the order of SIDE_TO_EDGE's keys
# (ParseAttackCSV.au3).
MAIN_SIDES = {
    "BOTTOM-RIGHT": ("BR-D", "BR-U", "TR-D", "TR-U", "BL-D", "BL-U", "TL-D", "TL-U"),
    "BOTTOM-LEFT": ("BL-U", "BL-D", "BR-D", "BR-U", "TL-D", "TL-U", "TR-U", "TR-D"),
    "TOP-LEFT": ("TL-U", "TL-D", "BL-U", "BL-D", "TR-U", "TR-D", "BR-U", "BR-D"),
    "TOP-RIGHT": ("TR-D", "TR-U", "TL-U", "TL-D", "BR-U", "BR-D", "BL-D", "BL-U"),
}
_NAMES = {"BR": "BOTTOM-RIGHT", "BL": "BOTTOM-LEFT", "TR": "TOP-RIGHT", "TL": "TOP-LEFT",
          "U": "UP", "D": "DOWN"}

# MakeDropPoints.au3 walks these right-to-left; all others left-to-right.
_RIGHT_TO_LEFT = {
    ("TOP-LEFT-DOWN", "INT-EXT"), ("TOP-LEFT-UP", "EXT-INT"),
    ("TOP-RIGHT-DOWN", "EXT-INT"), ("TOP-RIGHT-UP", "INT-EXT"),
    ("BOTTOM-LEFT-DOWN", "EXT-INT"), ("BOTTOM-LEFT-UP", "INT-EXT"),
    ("BOTTOM-RIGHT-DOWN", "INT-EXT"), ("BOTTOM-RIGHT-UP", "EXT-INT"),
}

OUTWARD = {"TOP-LEFT": (-1, -1), "TOP-RIGHT": (1, -1),
           "BOTTOM-LEFT": (-1, 1), "BOTTOM-RIGHT": (1, 1)}

PIXELS_PER_TILE = 8


@dataclass
class Point:
    x: float
    y: float


def diamond_corners() -> dict[str, Point]:
    """Default reference redline; the editor lets the user drag it."""
    mid_x = (DIAMOND["left"] + DIAMOND["right"]) / 2
    mid_y = (DIAMOND["top"] + DIAMOND["bottom"]) / 2
    return {"top": Point(mid_x, DIAMOND["top"]), "right": Point(DIAMOND["right"], mid_y),
            "bottom": Point(mid_x, DIAMOND["bottom"]), "left": Point(DIAMOND["left"], mid_y)}


def edge_for(side: str, main_side: str = "BOTTOM-RIGHT") -> str:
    keys = list(SIDE_TO_EDGE)
    side = side.strip().upper()
    code = MAIN_SIDES[main_side][keys.index(side) if side in keys else 0]
    quadrant, half = code.split("-")
    return f"{_NAMES[quadrant]}-{_NAMES[half]}"


def _inside_outer(x: float, y: float) -> bool:
    """isInsideDiamondRedArea(): the bot's outer deploy limit (5 px slack)."""
    dx = max(0.0, abs(x - 430) - 5)
    dy = max(0.0, abs(y - 332.5) - 5)
    return dx / 395 + dy / 295.5 <= 1 and 0 < x <= 859 and 0 <= y <= 626


def drop_points(side: str, count: int, add_tiles: int, versus: str = "INT-EXT",
                main_side: str = "BOTTOM-RIGHT", corners=None) -> list[Point]:
    """Drop points in the same order the bot numbers them."""
    corners = corners or diamond_corners()
    edge = edge_for(side, main_side)
    quadrant, half = edge.rsplit("-", 1)
    vertical, horizontal = (part.lower() for part in quadrant.split("-"))
    a, b = corners[horizontal], corners[vertical]
    middle = Point((a.x + b.x) / 2, (a.y + b.y) / 2)
    # UP is the half ending at the higher of the two vertices.
    higher, lower = sorted((a, b), key=lambda p: p.y)
    end = higher if half == "UP" else lower
    start, stop = sorted((middle, end), key=lambda p: p.x)
    versus = versus.strip().upper()
    if versus == "IGNORE":
        versus = "EXT-INT"
    if (edge, versus) in _RIGHT_TO_LEFT:
        start, stop = stop, start

    ox, oy = OUTWARD[quadrant]
    sign = 1 if add_tiles > 0 else -1
    count = max(1, count)
    points = []
    for step in range(count):
        f = (step + 0.5) / count
        x = start.x + (stop.x - start.x) * f
        y = start.y + (stop.y - start.y) * f
        for u in range(PIXELS_PER_TILE * abs(add_tiles), -1, -1):
            px, py = x + ox * sign * u, y + oy * sign * u
            if _inside_outer(px, py):
                break
        points.append(Point(px, py))
    return points


def nearest_drop(target: Point, main_side: str = "BOTTOM-RIGHT", corners=None):
    """Closest MAKE/DROP combination to a clicked point of the preview.

    Returns (side, add_tiles, index, distance_px). The CSV format has no x/y,
    so this is the best approximation relative to the redline.
    """
    best = None
    for side in SIDE_TO_EDGE:
        for tiles in range(-40, 11):
            points = drop_points(side, 10, tiles, "INT-EXT", main_side, corners)
            for index, point in enumerate(points, start=1):
                # On ties prefer the offset closest to the redline.
                key = (round(math.hypot(point.x - target.x, point.y - target.y), 1), abs(tiles))
                if best is None or key < best[0]:
                    best = (key, side, tiles, index)
    return best[1], best[2], best[3], best[0][0]


def building_anchor(name: str) -> Point:
    """A plausible position for a defence, used only for the preview.

    Real positions come from the bot's image search during the attack. The
    preview places each defence kind on a ring so targeted spells are visible.
    """
    order = [
        "TOWNHALL", "EAGLE", "MONOLITH", "SCATTER", "INFERNO", "XBOW",
        "AIRDEFENSE", "WIZTOWER", "MORTAR", "FIRESPITTER", "REVENGE",
    ]
    center = diamond_corners()["top"]
    mid_y = (DIAMOND["top"] + DIAMOND["bottom"]) / 2
    center = Point(center.x, mid_y)
    slot = order.index(name) if name in order else len(order)
    angle = -math.pi / 2 + slot * (2 * math.pi / (len(order) + 1))
    radius = 70 + (slot % 3) * 45
    return Point(center.x + math.cos(angle) * radius, center.y + math.sin(angle) * radius)
