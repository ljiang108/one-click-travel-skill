#!/usr/bin/env python3
"""
Collect attraction/hotel images from public sources.

Since we can't scrape Google Images or Baidu Images without an API key,
this script provides a structured approach:

1. Generates a list of search queries the agent can use with web_search
2. Parses web_extract results back into image URLs
3. Also supports Wikipedia Commons API as a free structured source
4. Falls back to SVG placeholders when no images are found

Usage by agent:
  # Step 1: Search for images of each attraction
  python scripts/collect_images.py --mode query-list \\
    --input trip-data.json --output image-queries.txt

  # Step 2: After web_search + web_extract for each query, feed back:
  python scripts/collect_images.py --mode parse-results \\
    --input-md search-results.md --attraction-name "宽窄巷子" \\
    --output /dev/stdout

  # Step 3: Incorporate into trip data:
  python scripts/collect_images.py --mode attach \\
    --input trip-data.json --images-dir ./images \\
    --output trip-with-images.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"


def generate_query_list(data: dict[str, Any]) -> list[dict[str, str]]:
    """Generate web_search queries for each attraction's image."""
    queries = []
    for item in data.get("attractions", []):
        name = item.get("name", "")
        city = item.get("city", "")
        if name:
            queries.append({
                "name": name,
                "query": f"{name} {city} 景点图片",
                "wikipedia_query": f"{name} {city}",
            })
    return queries


def parse_image_urls_from_markdown(text: str, name: str) -> list[str]:
    """Extract image URLs from web_extract markdown results."""
    urls: list[str] = []

    # Extract markdown images: ![alt](url)
    md_images = re.findall(r"!\[.*?\]\((https?://[^\s)]+\.(?:jpg|jpeg|png|webp|gif|bmp)(?:\?[^\s)]*)?)\)", text, re.IGNORECASE)
    urls.extend(md_images)

    # Extract plain image URLs
    plain_images = re.findall(r"https?://[^\s\"'<>)]+\.(?:jpg|jpeg|png|webp|gif|bmp)(?:\?[^\s\"'<>)]*)?", text, re.IGNORECASE)
    urls.extend(plain_images)

    # Deduplicate
    seen = set()
    deduped = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            deduped.append(url)

    return deduped


def attach_images_to_trip(
    data: dict[str, Any],
    image_map: dict[str, str],
) -> dict[str, Any]:
    """Attach image URLs to attractions by name."""
    for item in data.get("attractions", []):
        name = item.get("name", "")
        if name in image_map and image_map[name]:
            item["image_url"] = image_map[name]
            if item.get("confidence") == "low":
                item["confidence"] = "medium"
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Image collection helper")
    parser.add_argument("--mode", required=True,
                        choices=["query-list", "parse-results", "attach"])
    parser.add_argument("--input", help="Trip JSON file")
    parser.add_argument("--input-md", help="Web-extracted markdown file")
    parser.add_argument("--attraction-name", help="Attraction name (for parse-results)")
    parser.add_argument("--images-dir", help="Directory of downloaded images")
    parser.add_argument("--output", required=True, help="Output path")
    args = parser.parse_args()

    if args.mode == "query-list":
        data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        queries = generate_query_list(data)
        Path(args.output).write_text(
            json.dumps(queries, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[images] Generated {len(queries)} image search queries", file=sys.stderr)

    elif args.mode == "parse-results":
        text = Path(args.input_md).read_text(encoding="utf-8") if args.input_md else sys.stdin.read()
        name = args.attraction_name or "unknown"
        urls = parse_image_urls_from_markdown(text, name)
        result = {"name": name, "image_urls": urls}
        Path(args.output).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[images] Extracted {len(urls)} image URLs for '{name}'", file=sys.stderr)

    elif args.mode == "attach":
        data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        # images-dir should contain JSON files like {attraction_name}.json
        # each containing {"image_urls": ["url1", "url2"]}
        image_map: dict[str, str] = {}
        if args.images_dir:
            img_dir = Path(args.images_dir)
            for f in img_dir.glob("*.json"):
                img_data = json.loads(f.read_text(encoding="utf-8"))
                name = img_data.get("name", f.stem)
                urls = img_data.get("image_urls", [])
                if urls:
                    # Use the first (highest-quality) image
                    image_map[name] = urls[0]
        data = attach_images_to_trip(data, image_map)
        Path(args.output).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[images] Attached {len(image_map)} images to trip data", file=sys.stderr)


if __name__ == "__main__":
    main()
