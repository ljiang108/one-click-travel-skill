#!/usr/bin/env python3
"""Build default route data from normalized hotel and attraction coordinates.

Compared to the original version, this adds:
- K-means-like coordinate clustering for better day grouping
- Distance-aware attraction assignment
- Balanced day loads
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

# Reuse generate_html's route building (which now uses external station data)
from generate_html import build_default_routes as _build_default_routes


def coord_distance(
    a: dict[str, Any], b: dict[str, Any]
) -> float:
    """Euclidean distance in coordinate space."""
    try:
        lng1, lat1 = float(a.get("lng", 0)), float(a.get("lat", 0))
        lng2, lat2 = float(b.get("lng", 0)), float(b.get("lat", 0))
    except (TypeError, ValueError):
        return float("inf")
    return math.sqrt((lng1 - lng2) ** 2 + (lat1 - lat2) ** 2)


def cluster_attractions(
    attractions: list[dict[str, Any]], day_count: int
) -> list[list[dict[str, Any]]]:
    """Group attractions into days using coordinate proximity.

    Uses a greedy nearest-neighbor approach:
    1. Pick the first unassigned attraction as a day seed
    2. Assign the nearest remaining attractions to the same day
       until the day is balanced
    3. Repeat for remaining days
    """
    if not attractions:
        return [[] for _ in range(day_count)]
    if day_count <= 1:
        return [attractions]

    # Normalize to per-day target count
    per_day = math.ceil(len(attractions) / day_count)
    clusters: list[list[dict[str, Any]]] = []
    unassigned = list(attractions)

    for day_idx in range(day_count):
        if not unassigned:
            clusters.append([])
            continue

        # Pick the seed as the first unassigned or the one farthest from
        # the last cluster's centroid (to encourage geographic spread)
        if day_idx == 0:
            seed_idx = 0
        else:
            # Pick the unassigned item farthest from the previous cluster centroid
            prev = clusters[-1]
            if prev:
                centroid_lng = sum(float(p.get("lng", 0)) for p in prev) / len(prev)
                centroid_lat = sum(float(p.get("lat", 0)) for p in prev) / len(prev)
                seed_idx = max(
                    range(len(unassigned)),
                    key=lambda i: math.sqrt(
                        (float(unassigned[i].get("lng", 0)) - centroid_lng) ** 2
                        + (float(unassigned[i].get("lat", 0)) - centroid_lat) ** 2
                    ),
                )
            else:
                seed_idx = 0

        seed = unassigned.pop(seed_idx)
        day_items = [seed]

        # Fill the day with nearest remaining items
        while len(day_items) < per_day and unassigned:
            seed_lng = float(seed.get("lng", 0))
            seed_lat = float(seed.get("lat", 0))
            nearest_idx = min(
                range(len(unassigned)),
                key=lambda i: math.sqrt(
                    (float(unassigned[i].get("lng", 0)) - seed_lng) ** 2
                    + (float(unassigned[i].get("lat", 0)) - seed_lat) ** 2
                ),
            )
            day_items.append(unassigned.pop(nearest_idx))

        clusters.append(day_items)

    # Add any remaining unassigned to the last day
    if unassigned:
        clusters[-1].extend(unassigned)

    return clusters


def build_default_routes(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Enhanced route builder with coordinate clustering."""
    trip = data.get("trip", {})
    destination = trip.get("destination", "目的地")
    hotels = [item for item in data.get("hotels", []) if _has_coords(item)]
    attractions = [item for item in data.get("attractions", []) if _has_coords(item)]

    if not attractions:
        return []

    hotel = hotels[0] if hotels else None

    # Separate far and city attractions
    far_attractions: list[dict[str, Any]] = []
    city_attractions: list[dict[str, Any]] = attractions
    if hotel:
        far_attractions = [
            item for item in attractions
            if coord_distance(hotel, item) > 0.25
        ]
        city_attractions = [
            item for item in attractions if item not in far_attractions
        ]

    day_count = min(3, max(1, math.ceil(len(attractions) / 4)))

    from generate_html import (
        DAY_COLORS,
        default_route_summary,
        default_route_title,
        route_point,
    )

    routes = []
    if far_attractions and day_count > 1:
        # Give far attractions their own day(s)
        far_day_count = min(len(far_attractions), max(1, day_count // 2))
        city_day_count = day_count - far_day_count
        city_chunks = cluster_attractions(city_attractions, city_day_count)
        far_chunks = cluster_attractions(far_attractions, far_day_count)
        chunks = city_chunks + far_chunks
    else:
        chunks = cluster_attractions(city_attractions, day_count)

    for day, stops in enumerate(chunks, start=1):
        points: list[dict[str, Any]] = []
        if hotel:
            points.append(route_point(hotel, day, "start", None, 0, city=destination))
        for index, stop in enumerate(stops):
            is_far = hotel is not None and coord_distance(hotel, stop) > 0.25
            transport = (
                "train"
                if index == 0 and is_far
                else "metro"
                if index == 0
                else "walk"
            )
            points.append(
                route_point(stop, day, "attraction", transport, index, is_far, city=destination)
            )
        if hotel and stops:
            points.append(
                route_point(hotel, day, "end", "taxi", len(stops) + 1, city=destination)
            )
        if not points:
            continue
        routes.append(
            {
                "day": day,
                "title": default_route_title(destination, day),
                "summary": default_route_summary(points),
                "color": DAY_COLORS[(day - 1) % len(DAY_COLORS)],
                "points": points,
            }
        )
    return routes


def _has_coords(item: dict[str, Any]) -> bool:
    return item.get("lng") not in (None, "") and item.get("lat") not in (None, "")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build route data with coordinate clustering")
    parser.add_argument("--input", required=True, help="Normalized trip JSON.")
    parser.add_argument("--output", required=True, help="Trip JSON with routes added.")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing routes.")
    args = parser.parse_args()

    input_path = Path(args.input)
    data: dict[str, Any] = json.loads(input_path.read_text(encoding="utf-8-sig"))
    if args.overwrite or not data.get("routes"):
        data["routes"] = build_default_routes(data)
    Path(args.output).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
