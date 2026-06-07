#!/usr/bin/env python3
"""Render a one-click-travel HTML page from normalized trip JSON."""

from __future__ import annotations

import argparse
import html
import json
import math
from datetime import date
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEMPLATE = ROOT / "assets" / "html-template" / "template.html"
STATION_DATA_PATH = ROOT / "references" / "station-data.json"


def _load_station_data() -> dict[str, dict[str, str]]:
    """Load city station knowledge base from external JSON."""
    try:
        return json.loads(STATION_DATA_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


_STATION_DATA: dict[str, dict[str, str]] = {}


def _get_city_stations(city: str) -> dict[str, str]:
    """Get station map for a city, loading on demand."""
    global _STATION_DATA
    if not _STATION_DATA:
        _STATION_DATA = _load_station_data()
    # Try full name, then first any match
    if city in _STATION_DATA:
        return _STATION_DATA[city]
    for known_city, stations in _STATION_DATA.items():
        if known_city in city or city in known_city:
            return stations
    return {}


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def tags_html(tags: list[str], class_name: str = "feature-tag") -> str:
    return "".join(f"<span class=\"{class_name}\">{esc(tag)}</span>" for tag in tags)


def link_button(url: str, label: str, class_name: str = "button") -> str:
    if not url:
        return ""
    return f"<a class=\"{class_name}\" href=\"{esc(url)}\" target=\"_blank\" rel=\"noopener\">{esc(label)}</a>"


DAY_COLORS = ["#667eea", "#f59e0b", "#10b981"]


def has_coords(item: dict[str, Any]) -> bool:
    return item.get("lng") not in (None, "") and item.get("lat") not in (None, "")


def nearest_station(item: dict[str, Any], city: str = "") -> str:
    """Look up nearest station from station-data.json, falling back to item field."""
    if item.get("nearest_station"):
        return str(item["nearest_station"])
    name = str(item.get("name", ""))
    stations = _get_city_stations(city)
    if not name or not stations:
        return ""
    # Exact match first, then substring match
    if name in stations:
        return stations[name]
    for keyword, station in stations.items():
        if keyword in name or name in keyword:
            return station
    return ""


def transport_detail(item: dict[str, Any], transport: str | None, is_far: bool = False, city: str = "") -> str:
    station = nearest_station(item, city)
    if transport == "train":
        return f"建议从市区乘市郊铁路/高铁到 {station or '景区附近站点'}，再接驳景区交通；具体班次以实时平台为准。"
    if transport == "metro":
        return f"建议地铁优先，坐到{station}后步行或短途打车；具体线路以实时导航为准。" if station else "建议地铁优先，按实时导航选择最近站点后步行。"
    if transport == "walk":
        return "相邻点位距离较近，建议步行或骑行串联，雨天可改短途打车。"
    if transport == "taxi":
        return "返程建议打车或按实时导航选择地铁，晚高峰预留更长时间。"
    return "按实时导航选择合适交通方式。"


def transport_duration(transport: str | None, is_far: bool = False) -> str:
    if transport == "train" or is_far:
        return "约1.5-2.5小时"
    if transport == "metro":
        return "约30-60分钟"
    if transport == "walk":
        return "约10-25分钟"
    if transport == "taxi":
        return "约20-45分钟"
    return ""


def route_tip(item: dict[str, Any], point_type: str, is_far: bool = False) -> str:
    name = str(item.get("name", ""))
    if point_type == "start":
        return "出发前确认预约、身份证件和当天交通状态。"
    if point_type == "end":
        return "返程前确认末班车或打车排队情况。"
    if is_far:
        return "远郊点建议单独安排半天到一天，提前订票并预留返程时间。"
    if "故宫" in name or "博物馆" in name or "天安门" in name:
        return "热门预约点建议提前确认预约、安检和入场时间。"
    return "现场开放、票价和排队情况以实时平台为准。"


def route_description(item: dict[str, Any], point_type: str) -> str:
    if point_type == "start":
        return "从酒店出发，先确认当天预约、证件和交通状态。"
    if point_type == "end":
        return "结束当天行程后返回酒店休息。"
    return str(item.get("summary") or "按路线顺序游览，现场开放状态以实时平台为准。")


def time_window(index: int, is_far: bool = False) -> str:
    if is_far:
        return "09:00-15:30"
    windows = ["09:00-11:00", "11:00-12:00", "13:00-15:00", "15:00-17:00", "17:00-18:30"]
    return windows[index] if index < len(windows) else "傍晚"


def stay_duration_text(item: dict[str, Any], point_type: str, is_far: bool = False) -> str:
    if point_type in ("start", "end"):
        return ""
    name = str(item.get("name", ""))
    if is_far:
        return "游玩约3.5-5小时"
    if "故宫" in name or "颐和园" in name or "博物馆" in name:
        return "游玩约2-3小时"
    if "广场" in name or "公园" in name or "胡同" in name or "巷" in name:
        return "游玩约1-2小时"
    return "游玩约1.5-2小时"


def route_point(
    item: dict[str, Any],
    day: int,
    point_type: str,
    transport: str | None = None,
    index: int = 0,
    is_far: bool = False,
    city: str = "",
) -> dict[str, Any]:
    return {
        "name": item.get("name", ""),
        "position": [item.get("lng"), item.get("lat")],
        "day": day,
        "transport": transport,
        "transport_detail": transport_detail(item, transport, is_far, city),
        "transport_duration": transport_duration(transport, is_far),
        "time": "08:30-09:00" if point_type == "start" else "返程" if point_type == "end" else time_window(index, is_far),
        "stay_duration": stay_duration_text(item, point_type, is_far),
        "description": route_description(item, point_type),
        "ticket_price": "" if point_type in ("start", "end") else str(item.get("price") or ""),
        "tip": route_tip(item, point_type, is_far),
        "nearest_station": nearest_station(item, city),
        "type": point_type,
    }


def chunk_items(items: list[dict[str, Any]], day_count: int) -> list[list[dict[str, Any]]]:
    if not items:
        return [[] for _ in range(day_count)]
    chunk_size = math.ceil(len(items) / day_count)
    chunks = [items[index : index + chunk_size] for index in range(0, len(items), chunk_size)]
    while len(chunks) < day_count:
        chunks.append([])
    return chunks[:day_count]


def coord_distance(a: dict[str, Any], b: dict[str, Any]) -> float:
    try:
        lng1, lat1 = float(a.get("lng")), float(a.get("lat"))
        lng2, lat2 = float(b.get("lng")), float(b.get("lat"))
    except (TypeError, ValueError):
        return 0.0
    return math.sqrt((lng1 - lng2) ** 2 + (lat1 - lat2) ** 2)


def default_route_title(destination: str, day: int) -> str:
    titles = [
        f"{destination}经典首日路线",
        f"{destination}深度漫游路线",
        f"{destination}轻松补充路线",
    ]
    return titles[day - 1] if day <= len(titles) else f"第 {day} 天路线"


def default_route_summary(points: list[dict[str, Any]]) -> str:
    stop_count = len([point for point in points if point.get("type") == "attraction"])
    if stop_count <= 2:
        return "低强度安排，适合把预约、交通和用餐时间留得更宽松。"
    if stop_count == 3:
        return "半日到一日节奏，适合首次到访和常规城市游。"
    return "点位较充实，建议提前预约热门景点并预留休息时间。"


def build_default_routes(data: dict[str, Any]) -> list[dict[str, Any]]:
    trip = data.get("trip", {})
    destination = trip.get("destination", "目的地")
    city = destination  # Use destination city for station lookup
    hotels = [item for item in data.get("hotels", []) if has_coords(item)]
    attractions = [item for item in data.get("attractions", []) if has_coords(item)]
    if not attractions:
        return []
    hotel = hotels[0] if hotels else None

    far_attractions: list[dict[str, Any]] = []
    city_attractions = attractions
    if hotel:
        far_attractions = [item for item in attractions if coord_distance(hotel, item) > 0.25]
        city_attractions = [item for item in attractions if item not in far_attractions]

    day_count = min(3, max(1, math.ceil(len(attractions) / 4)))
    if far_attractions and day_count > 1:
        chunks = chunk_items(city_attractions, day_count - 1)
        chunks.append(far_attractions)
    else:
        chunks = chunk_items(city_attractions, day_count)
    routes = []
    for day, stops in enumerate(chunks, start=1):
        points: list[dict[str, Any]] = []
        if hotel:
            points.append(route_point(hotel, day, "start", None, 0, city=city))
        for index, stop in enumerate(stops):
            is_far_stop = hotel is not None and coord_distance(hotel, stop) > 0.25
            transport = "train" if index == 0 and is_far_stop else "metro" if index == 0 else "walk"
            points.append(route_point(stop, day, "attraction", transport, index, is_far_stop, city=city))
        if hotel and stops:
            points.append(route_point(hotel, day, "end", "taxi", len(stops) + 1, city=city))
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


def normalized_routes(data: dict[str, Any]) -> list[dict[str, Any]]:
    routes = data.get("routes") or data.get("itinerary") or []
    if routes:
        return routes
    return build_default_routes(data)


def transport_label(value: Any) -> str:
    labels = {
        "metro": "地铁",
        "walk": "步行",
        "ferry": "轮渡",
        "tram": "电车",
        "bus": "公交",
        "taxi": "打车",
        "train": "铁路",
    }
    return labels.get(str(value or ""), "")


def point_type_label(value: Any) -> str:
    labels = {
        "start": "出发",
        "end": "返回",
        "transit": "换乘",
        "attraction": "游览",
    }
    return labels.get(str(value or ""), "停靠")


def routes_timeline_html(routes: list[dict[str, Any]]) -> str:
    if not routes:
        return "<div class=\"route-empty\">暂无可视化路线。补充酒店和景点坐标后会自动生成。</div>"
    blocks = []
    for route in routes:
        day = int(route.get("day") or len(blocks) + 1)
        points = route.get("points") or []
        items = []
        for index, point in enumerate(points, start=1):
            transport = transport_label(point.get("transport"))
            transport_html = (
                f"""
                <div class="timeline-transport">
                  <div class="transport-label">出行方式</div>
                  <div class="transport-detail"><strong>{esc(transport)}</strong>{esc(' · ' + point.get('transport_duration') if point.get('transport_duration') else '')}</div>
                  <div class="transport-note">{esc(point.get('transport_detail') or '')}</div>
                </div>
                """
                if transport
                else ""
            )
            station = point.get("nearest_station")
            station_html = f"<span>邻近站点：{esc(station)}</span>" if station else ""
            stay = point.get("stay_duration")
            stay_html = f"<span>{esc(stay)}</span>" if stay else ""
            price = point.get("ticket_price")
            price_text = price or point.get("tip")
            price_html = (
                f"""
                <div class="timeline-price">
                  <span class="timeline-price-icon">💡</span>
                  <span>{esc(price_text)}</span>
                </div>
                """
                if price_text and point.get("type") == "attraction"
                else ""
            )
            tip = point.get("tip")
            tip_html = f"<div class=\"timeline-tip\">{esc(tip)}</div>" if tip and point.get("type") != "attraction" else ""
            items.append(
                f"""
                <div class="timeline-item {esc(point.get('type') or 'attraction')}">
                  <div class="timeline-marker">{index}</div>
                  <div class="timeline-card">
                    <div class="timeline-time">⏰ {esc(point.get('time') or f'第 {index} 站')}</div>
                    <h3 class="timeline-title">{esc(point.get('name'))}</h3>
                    <p class="timeline-description">{esc(point.get('description') or '')}</p>
                    <div class="timeline-meta">{stay_html}{station_html}</div>
                    {transport_html}
                    {tip_html}
                    {price_html}
                  </div>
                </div>
                """
            )
        blocks.append(
            f"""
            <section class="route-day-section day{day}">
              <div class="route-day-title">Day {day}：{esc(route.get('title') or f'Day {day}')}</div>
              <div class="route-day-summary">{esc(route.get('summary') or '')}</div>
              <div class="route-timeline">{"".join(items)}</div>
            </section>
            """
        )
    return "\n".join(blocks)


def routes_data(data: dict[str, Any]) -> str:
    return json.dumps(normalized_routes(data), ensure_ascii=False)


def attraction_card(item: dict[str, Any], index: int) -> str:
    image = item.get("image_url")
    image_html = (
        f"<img src=\"{esc(image)}\" alt=\"{esc(item.get('name'))}\" class=\"attraction-image\">"
        if image
        else f"<div class=\"attraction-image attraction-placeholder\">{esc(item.get('name') or '景点')}</div>"
    )
    note = ""
    if item.get("rednote_note_id"):
        note = f"<button class=\"attraction-link\" onclick=\"return openWithFallback('xiaohongshu://explore/{esc(item['rednote_note_id'])}', '{esc(item.get('rednote_url') or item.get('source_url'))}')\">查看小红书攻略</button>"
    elif item.get("rednote_url"):
        note = link_button(item["rednote_url"], "查看小红书攻略", "attraction-link")
    return f"""
    <article class="attraction-card">
      {image_html}
      <div class="attraction-content">
        <div class="attraction-header">
          <span class="attraction-rank">{index}</span>
          <h3 class="attraction-name">{esc(item.get('name'))}</h3>
          <span class="attraction-rating">{esc(item.get('rating') or '暂无评分')}</span>
        </div>
        <div class="attraction-location">{esc(item.get('address'))}</div>
        <div class="attraction-description">{esc(item.get('summary'))}</div>
        <div class="attraction-features">{tags_html(item.get('tags') or [], 'attraction-tag')}</div>
        <div class="attraction-price">价格：{esc(item.get('price') or '以平台实时信息为准')}</div>
        <div class="actions">{link_button(item.get('source_url', ''), '查看来源', 'source-link')}{note}</div>
      </div>
    </article>
    """


def hotel_card(item: dict[str, Any]) -> str:
    meituan = ""
    if item.get("meituan_url"):
        meituan = f"<button class=\"hotel-detail-btn\" onclick=\"return openWithFallback('imeituan://www.meituan.com', '{esc(item['meituan_url'])}')\">打开美团</button>"
    return f"""
    <article class="hotel-card">
      <h3 class="hotel-name">{esc(item.get('name'))}</h3>
      <p class="hotel-address">{esc(item.get('address'))}</p>
      <p class="hotel-summary">{esc(item.get('summary'))}</p>
      <div class="hotel-info">
        <span class="hotel-rating">{esc(item.get('rating') or '美团评分暂无')}</span>
        <span class="hotel-price">{esc(item.get('price') or '以平台实时信息为准')}</span>
      </div>
      <div class="hotel-features">{tags_html(item.get('tags') or [], 'feature-tag')}</div>
      <div class="actions">{meituan}{link_button(item.get('source_url', ''), '查看网页', 'hotel-detail-btn secondary')}</div>
    </article>
    """


def map_data(data: dict[str, Any]) -> str:
    points = []
    for kind, items in (("景点", data.get("attractions", [])), ("酒店", data.get("hotels", [])), ("交通", data.get("transit", []))):
        for item in items:
            if item.get("lng") not in (None, "") and item.get("lat") not in (None, ""):
                points.append({"type": kind, "name": item.get("name"), "lng": item.get("lng"), "lat": item.get("lat"), "address": item.get("address", "")})
    return json.dumps(points, ensure_ascii=False)


def trip_notes_html(notes: list[str]) -> str:
    return "".join(f"<li>{esc(note)}</li>" for note in notes)


def render(data: dict[str, Any], template: str) -> str:
    trip = data.get("trip", {})
    destination = trip.get("destination", "目的地")
    departure = trip.get("departure", "")
    title = f"{departure}去{destination}旅行攻略" if departure else f"{destination}旅行攻略"
    updated_at = trip.get("updated_at") or date.today().isoformat()
    sources = data.get("sources", [])
    source_items = "".join(
        f"<li><a href=\"{esc(src.get('url'))}\" target=\"_blank\" rel=\"noopener\">{esc(src.get('name'))}</a> <span>{esc(src.get('used_for'))}</span></li>"
        for src in sources
        if src.get("url")
    )
    map_cfg = data.get("map", {})
    amap_key = map_cfg.get("amap_key", "")
    amap_security = map_cfg.get("amap_security_js_code", "")
    routes = normalized_routes(data)
    return (
        template.replace("{{TITLE}}", esc(title))
        .replace("{{DESTINATION}}", esc(destination))
        .replace("{{DEPARTURE}}", esc(departure))
        .replace("{{BUDGET}}", esc(trip.get("budget", "")))
        .replace("{{CHECKIN_DATE}}", esc(trip.get("hotel_checkin_date", "")))
        .replace("{{CHECKOUT_DATE}}", esc(trip.get("hotel_checkout_date", "")))
        .replace("{{UPDATED_AT}}", esc(updated_at))
        .replace("{{TRIP_NOTES}}", trip_notes_html(trip.get("notes") or []))
        .replace("{{ROUTE_TIMELINE}}", routes_timeline_html(routes))
        .replace("{{ROUTES_JSON}}", html.escape(json.dumps(routes, ensure_ascii=False), quote=False))
        .replace("{{ATTRACTIONS}}", "\n".join(attraction_card(item, index) for index, item in enumerate(data.get("attractions", []), start=1)))
        .replace("{{HOTELS}}", "\n".join(hotel_card(item) for item in data.get("hotels", [])))
        .replace("{{SOURCES}}", source_items or "<li>未记录外部来源，页面内容需人工核验。</li>")
        .replace("{{MAP_POINTS_JSON}}", html.escape(map_data(data), quote=False))
        .replace("{{AMAP_KEY}}", esc(amap_key))
        .replace("{{AMAP_SECURITY_JS_CODE}}", esc(amap_security))
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--template", default=str(DEFAULT_TEMPLATE))
    parser.add_argument(
        "--allow-static-map",
        action="store_true",
        help="Allow rendering without an AMap key after the user explicitly skips the live map.",
    )
    args = parser.parse_args()

    data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    if not args.allow_static_map and not data.get("map", {}).get("amap_key"):
        raise SystemExit(
            "AMap key is required for the default live-map page. Ask the user for a 高德 Web JS API Key, "
            "or rerun with --allow-static-map only after the user explicitly skips the live map. "
            "Key creation: https://console.amap.com/dev/key/app ; "
            "prepare guide: https://lbs.amap.com/api/javascript-api-v2/guide/abc/prepare"
        )
    template = Path(args.template).read_text(encoding="utf-8")
    Path(args.output).write_text(render(data, template), encoding="utf-8")


if __name__ == "__main__":
    main()
