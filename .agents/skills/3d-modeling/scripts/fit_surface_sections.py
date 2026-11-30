"""Transfer frontal cross-sections into a protected side envelope (JSON in/out)."""
import argparse
import json
import math
from pathlib import Path


def fit_section(section, width_scale):
    donor = section["donor"]
    current = section["current"]
    blend = section["blend"]
    if len(donor) != len(current) or len(current) < 3:
        raise ValueError("Expected corresponding nondegenerate section loops")
    if not 0 <= blend <= 1 or not math.isfinite(width_scale) or width_scale <= 0:
        raise ValueError("Invalid blend or width scale")
    for point in donor + current:
        if len(point) != 2 or not all(map(math.isfinite, point)):
            raise ValueError("Expected finite lateral and vertical coordinates")
    if blend == 0:
        return current
    low, high = (fn(y for x, y in donor) for fn in (min, max))
    bottom, top = (fn(y for x, y in current) for fn in (min, max))
    if high <= low or top <= bottom:
        raise ValueError("Cannot register a section with zero vertical extent")
    def center(points):
        xs = [x for x, y in points]
        return (min(xs) + max(xs)) / 2
    offset = center(current) - width_scale * center(donor)
    mixed = []
    for (x, y), (cx, cy) in zip(donor, current):
        tx = offset + width_scale * x
        ty = bottom + (y - low) * (top - bottom) / (high - low)
        mixed.append([cx + blend * (tx - cx), cy + blend * (ty - cy)])
    # Blending can move the extremum to a different sample. Re-register
    # the blended loop so the side silhouette holds at intermediate weights.
    a, b = (fn(y for x, y in mixed) for fn in (min, max))
    if b <= a:
        raise ValueError("Blended section collapsed; check loop correspondence")
    return [[x, bottom + (y-a)*(top-bottom)/(b-a)] for x, y in mixed]


def fit(recipe):
    sections = recipe["sections"]
    depths = [row["depth"] for row in sections]
    if not depths or not all(map(math.isfinite, depths)) or any(
            a >= b for a, b in zip(depths, depths[1:])):
        raise ValueError("Expected strictly increasing finite section depths")
    return [{"depth": row["depth"], "points": fit_section(row, recipe["width_scale"])}
            for row in sections]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(fit(json.loads(args.recipe.read_text())),
                                      indent=2, allow_nan=False) + "\n")
