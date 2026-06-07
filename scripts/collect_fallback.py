#!/usr/bin/env python3
"""
Fallback travel data collector for one-click-travel.

When meituan-travel and rednote-skill are unavailable, the agent
can use this script to normalize web-search results into the
one-click-travel JSON schema.

Usage by agent:
  1. web_search for destination attractions, hotels, transit
  2. web_extract on top results for details
  3. Feed extracted markdown here via --input-md for normalization
  4. Pipe output into collect_*.py normalizers

Example:
  cat search-results.md | python scripts/collect_fallback.py \\
    --destination 成都 --mode attractions --output raw.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def extract_prices(text: str) -> list[str]:
    """Extract price-like strings from text."""
    prices = re.findall(r"[约大约]?[¥￥]?\d+[\-\~]\d+[元¥]?|\d+[元¥]|\d+\.?\d*元起", text)
    return [p.strip() for p in prices[:3]] if prices else []


def extract_ratings(text: str) -> list[str]:
    """Extract rating-like strings."""
    ratings = re.findall(r"\d\.\d分?|[★☆]+\s*\d\.\d?|[评评]分[：:]\d\.\d", text)
    return [r.strip() for r in ratings[:2]] if ratings else []


def extract_addresses(text: str) -> list[str]:
    """Extract address-like lines."""
    addresses = re.findall(r"(?:地址|位置|位于)[：:]\s*([^\n。，,;；]{5,60})", text)
    return addresses if addresses else []


def parse_attractions_from_markdown(
    text: str, destination: str
) -> list[dict[str, Any]]:
    """Parse web-extracted markdown for attraction data."""
    attractions: list[dict[str, Any]] = []
    lines = text.split("\n")
    current = {}
    in_list = False

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Heading-level attraction names (e.g., "## 故宫博物院" or "### 宽窄巷子")
        heading_match = re.match(r"^#{2,4}\s+(.+)$", line)
        if heading_match:
            if current.get("name"):
                attractions.append(current)
            current = {"name": heading_match.group(1).strip(), "city": destination, "confidence": "medium", "tags": []}
            continue

        # Bullet list items under a heading
        bullet_match = re.match(r"^[\-\*•]\s+(.+)$", line)
        if bullet_match:
            content = bullet_match.group(1)
            prices = extract_prices(content)
            if prices:
                current["price"] = prices[0]
            ratings = extract_ratings(content)
            if ratings:
                current["rating"] = ratings[0]
            addresses = extract_addresses(content)
            if addresses:
                current["address"] = addresses[0]
            # Tag extraction
            for tag_keyword in ["推荐", "必去", "热门", "打卡", "经典", "夜景", "地标", "公园", "古迹", "博物馆", "寺庙", "自然"]:
                if tag_keyword in content and tag_keyword not in current.setdefault("tags", []):
                    current.setdefault("tags", []).append(tag_keyword)
            # Summary is the rest of the content
            if not current.get("summary") or len(current.get("summary", "")) < len(content):
                current["summary"] = content[:200]
            in_list = True
            continue

        # Regular paragraph text - might be description
        if not in_list and current.get("name"):
            if not current.get("summary"):
                current["summary"] = line[:200]
            # Check for price in paragraph
            prices = extract_prices(line)
            if prices and not current.get("price"):
                current["price"] = prices[0]

        if in_list and not re.match(r"^[\-\*•\s]", line):
            in_list = False

    # Don't forget the last one
    if current.get("name"):
        attractions.append(current)

    # Deduplicate by name
    seen = set()
    deduped = []
    for a in attractions:
        name = a.get("name", "").strip()
        if name and name not in seen:
            seen.add(name)
            deduped.append(a)
        elif not name:
            deduped.append(a)

    return deduped


def parse_hotels_from_markdown(text: str, destination: str, budget: str = "300元左右") -> list[dict[str, Any]]:
    """Parse web-extracted markdown for hotel data."""
    hotels: list[dict[str, Any]] = []
    lines = text.split("\n")
    current = {}

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Hotel names - usually bold or heading level
        heading_match = re.match(r"^#{2,4}\s+(.+)(?:酒店|宾馆|旅馆|民宿|公寓)", line)
        if heading_match:
            if current.get("name"):
                hotels.append(current)
            current = {"name": heading_match.group(0).strip(), "city": destination, "price": budget, "confidence": "low", "tags": []}
            continue

        # Also catch bold patterns
        bold_match = re.match(r"\*\*(.+?)\*\*", line)
        if bold_match and not current.get("name"):
            name = bold_match.group(1)
            if any(kw in name for kw in ["酒店", "宾馆", "旅馆", "民宿", "公寓"]):
                current = {"name": name, "city": destination, "price": budget, "confidence": "low", "tags": []}

        # Extract data from current context
        if current.get("name"):
            prices = extract_prices(line)
            if prices:
                current["price"] = prices[0]
                current["confidence"] = "medium"
            ratings = extract_ratings(line)
            if ratings:
                current["rating"] = ratings[0]
            addresses = extract_addresses(line)
            if addresses:
                current["address"] = addresses[0]

            for tag_keyword in ["近地铁", "连锁", "近口岸", "亲子", "高性价比", "市中心", "舒适"]:
                if tag_keyword in line:
                    current.setdefault("tags", []).append(tag_keyword)

    if current.get("name"):
        hotels.append(current)

    return hotels


def parse_transit_from_markdown(text: str, departure: str, destination: str) -> list[dict[str, Any]]:
    """Parse transit/port data for cross-city trips."""
    transit: list[dict[str, Any]] = []
    lines = text.split("\n")
    current = {}

    port_keywords = ["口岸", "车站", "机场", "港口", "关口", "通关"]

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Check if line mentions a port/transit point
        for kw in port_keywords:
            if kw in line:
                # Try to extract name
                name_match = re.search(r"([^\s，,。.]+(?:口岸|站|机场|港口|关口))", line)
                if name_match:
                    name = name_match.group(1)
                    if current.get("name"):
                        transit.append(current)
                    current = {
                        "name": name,
                        "type": "port",
                        "summary": line[:200],
                        "confidence": "medium",
                    }
                break

    if current.get("name"):
        transit.append(current)

    return transit


def main() -> None:
    parser = argparse.ArgumentParser(description="Fallback travel data collector")
    parser.add_argument("--destination", required=True, help="Destination city")
    parser.add_argument("--departure", default="", help="Departure city (for cross-city)")
    parser.add_argument("--mode", required=True, choices=["attractions", "hotels", "transit"])
    parser.add_argument("--input-md", nargs="?", type=argparse.FileType("r"), default=sys.stdin,
                        help="Read web-extracted markdown from file or stdin")
    parser.add_argument("--budget", default="300元左右")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--output", required=True, help="Output JSON path")
    args = parser.parse_args()

    text = args.input_md.read()

    if args.mode == "attractions":
        items = parse_attractions_from_markdown(text, args.destination)
    elif args.mode == "hotels":
        items = parse_hotels_from_markdown(text, args.destination, args.budget)
    elif args.mode == "transit":
        items = parse_transit_from_markdown(text, args.departure, args.destination)
    else:
        items = []

    items = items[: args.limit]
    Path(args.output).write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Also print summary to stderr
    print(f"[fallback] {args.mode}: extracted {len(items)} items for {args.destination}", file=sys.stderr)


if __name__ == "__main__":
    main()
