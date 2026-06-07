---
name: one-click-travel
description: Generate a travel guide HTML page from a user's destination, including attractions, hotel recommendations, map markers, app/web deep links, optional EdgeOne or Cloudflare Pages deployment, and fallback mode using web search when specialist skills are unavailable. Use when the user asks to create or plan a city travel guide, single-city itinerary, cross-city trip such as Shenzhen to Hong Kong, attraction list, hotel shortlist, or shareable HTML travel page. Best results with meituan-travel and rednote-skill; works in fallback mode with web search when those are unavailable.
---

# One Click Travel

Generate a self-contained, polished Chinese travel guide HTML page for a destination or cross-city trip.

**Two modes:**
- **Full mode** — uses `meituan-travel` and `rednote-skill` for live prices, ratings, and UGC.
- **Fallback mode** — uses `web_search` + `web_extract` when specialist skills are unavailable. Produces a lightweight but functional guide.

## Bundled Resources

- `references/data-schema.md`: canonical JSON schema for collected data and generated page input.
- `references/station-data.json`: 10-city subway station knowledge base (北京/上海/广州/深圳/成都/西安/杭州/重庆/香港). Replaces the original hardcoded Beijing-only data.
- `references/edgeone-cli-deploy.md`: EdgeOne CLI setup, login, deployment, and troubleshooting.
- `references/cloudflare-deploy.md`: Cloudflare Pages deployment as an alternative to EdgeOne.
- `optional-skills/meituan-travel/SKILL.md`: adapter docs for Meituan integration.
- `optional-skills/rednote-skill/SKILL.md`: adapter docs for Xiaohongshu integration.
- `scripts/collect_attractions.py`: normalize attraction data from specialist skill output, web research, or user-provided JSON.
- `scripts/collect_hotels.py`: normalize hotel data from specialist skill output, web research, or user-provided JSON.
- `scripts/collect_routes.py`: build day-by-day route data with **coordinate clustering** (K-means-like greedy grouping, balance-aware day assignment). Improved over the original simple chunking.
- `scripts/collect_fallback.py`: **New** — parse web_search/web_extract results into the schema when specialist skills are unavailable.
- `scripts/collect_images.py`: **New** — generate image search queries, parse result markdown, attach images to trip data.
- `scripts/geocode_amap.py`: fill coordinates using AMap geocoding when a key is available.
- `scripts/generate_html.py`: render the final HTML page from normalized JSON and `assets/html-template/template.html`. Station lookup now loaded from `references/station-data.json` — supports 10 cities, not just Beijing.
- `scripts/deploy_edgeone.py`: deploy to EdgeOne Pages.
- `scripts/deploy_cloudflare.py`: **New** — deploy to Cloudflare Pages as an alternative.

## Inputs

Extract from the user request:

- `destination`: required destination city or region.
- `departure`: optional origin city for cross-city trips.
- `hotel_city`: lodging city; for cross-city trips infer from the request, otherwise ask only when lodging choice affects the result.
- `budget`: hotel budget; default to "300元左右" when not specified.
- `hotel_checkin_date`: default to tomorrow in the user's timezone.
- `hotel_checkout_date`: default to the day after `hotel_checkin_date` for a 1-night stay unless the user specifies nights/dates.
- `hotel_count`: default 4.
- `attraction_count`: default 10.
- `route_count` / `trip_days`: optional; default to 2-3 days based on available attractions.
- `route_style`: optional; infer conservatively from the request when present, otherwise default to a first-visit practical route.
- `amap_key` and optional `amap_security_js_code`: required by default for the live map experience. Ask the user for these before HTML generation unless they explicitly choose to skip the live map.
- Deployment preference: return the local HTML file by default, then ask whether to publish it. Offer a choice between EdgeOne Pages and Cloudflare Pages.

Ask the user only for missing information that blocks the intended result.

For ordinary travel-guide requests, treat the map as part of the intended result. If AMap credentials are missing, pause after extracting the destination and ask:

```text
要生成带实时高德地图的攻略页，请提供高德 Web JS API Key；如果你的应用开启了安全密钥，也请一起提供 securityJsCode。
如果还没有 Key，可以在高德开放平台创建应用并添加 Web端(JS API) Key：
https://console.amap.com/dev/key/app
准备说明：
https://lbs.amap.com/api/javascript-api-v2/guide/abc/prepare
也可以回复“跳过地图”，我会先生成静态坐标版。
```

Continue without credentials only when the user says to skip, says they do not have a key, or explicitly asks for a draft/static version.

## Dependency Policy

### Mode Selection

Inspect available skills/tools from current context at the start:

1. Both `meituan-travel` and `rednote-skill` available + configured → **full mode**.
2. Neither/one missing or not configured → **fallback mode** (web search).

Do not ask the user to install meituan-travel or rednote-skill in fallback mode. Silently use the fallback path.

### Full Mode

1. `meituan-travel` must be available and configured. Use it for attractions, hotels, prices, ratings, and purchase links.
2. `rednote-skill` must be available and logged in. Use it for Xiaohongshu notes, user-generated highlights, images, note URLs, route popularity, and attraction ordering.
3. Read the matching file under `optional-skills/` for query shapes and field mapping.

If a required dependency is missing or not configured in full mode, pause:

- Missing `meituan-travel`: tell the user the Meituan travel skill is required and ask them to install/enable it before continuing, OR offer to switch to fallback mode.
- Missing Meituan Token or authentication failure: ask for a Meituan Travel API Token and provide `https://developer.meituan.com/zh/v2/dev/token`; do not continue with public hotel sources as a substitute in full mode.
- Missing `rednote-skill`: tell the user the Rednote/Xiaohongshu skill is required and ask them to install/enable it before continuing, OR offer to switch to fallback mode.
- Missing or expired Xiaohongshu login: validate login through the rednote skill, run its manual login flow, and ask the user to complete browser login; do not continue with public snippets as a substitute in full mode.

### Fallback Mode

When the user chooses fallback mode or specialist skills are unavailable:

1. Use `web_search` to gather:
   - `{destination} 必去景点 TOP推荐`
   - `{destination} 旅游攻略 景点门票`
   - `{destination} 酒店推荐 价格`
   - For cross-city: `{departure}到{destination} 交通 口岸`

2. Use `web_extract` on top search results to get detailed markdown.

3. Feed results into `scripts/collect_fallback.py`:

   ```bash
   # Attractions
   cat search-results.md | python scripts/collect_fallback.py \
     --destination 成都 --mode attractions --output raw-attractions.json

   # Hotels
   cat hotel-results.md | python scripts/collect_fallback.py \
     --destination 成都 --mode hotels --budget "300元左右" --output raw-hotels.json
   ```

4. Normalize via existing normalizers:

   ```bash
   python scripts/collect_attractions.py --input raw-attractions.json --output attractions.json --city 成都
   python scripts/collect_hotels.py --input raw-hotels.json --output hotels.json --city 成都 --budget "300元左右"
   ```

5. Collect images (optional, improves visual quality):

   ```bash
   python scripts/collect_images.py --mode query-list --input trip-data.json --output image-queries.json
   # For each query: web_search → web_extract → pipe to:
   python scripts/collect_images.py --mode parse-results \
     --input-md search-results.md --attraction-name "宽窄巷子" \
     --output images/宽窄巷子.json
   python scripts/collect_images.py --mode attach \
     --input trip-data.json --images-dir ./images --output trip-with-images.json
   ```

6. Apply geocoding and route building as usual.

7. Note in the generated page footer: "部分数据来源于公开网络搜索，价格和评分以平台实时信息为准。建议使用美团/小红书获取更准确的实时数据。"

### General Fallback Rules

- Missing exact coordinates: geocode through AMap if possible; otherwise use city-level coordinates and mark items as "待定位".
- Missing images: use CSS placeholders or the collected fallback images; don't block generation.
- Missing prices/ratings: show "以平台实时信息为准"; don't invent numbers.
- Sources from web search should be labeled with "confidence": "low" or "medium" depending on reliability.

## Data Collection

Use `references/data-schema.md` as the target shape. Prefer structured JSON between steps:

### Full Mode

1. Gather raw candidate data with the required `meituan-travel` and `rednote-skill` integrations, then verify factual details with web research or user-provided links where needed.
2. Save or pass candidate JSON into `scripts/collect_attractions.py` and `scripts/collect_hotels.py`.
3. If `amap_key` is missing and the user has not explicitly skipped the live map, ask for it before rendering.
4. Run `scripts/geocode_amap.py` if coordinates are missing and an AMap key is available.
5. Build route data by default using `scripts/collect_routes.py` (with coordinate clustering).
6. Optionally collect images with `scripts/collect_images.py`.
7. Run `scripts/generate_html.py` with the normalized trip JSON.
8. After the HTML is generated and validated, ask whether to publish it. Offer EdgeOne or Cloudflare Pages.

### Fallback Mode

Follow the steps in "Fallback Mode" under Dependency Policy above, then continue from step 3 (AMap) onward.

Collect attractions:

- Name, area/address, coordinates if available.
- Rating/popularity when available.
- Price or "免费/以现场为准".
- Short reason to visit.
- Image URL when reliable.
- Source URL.
- Confidence: `high`, `medium`, or `low`.

Collect hotels:

- Name, area/address, coordinates if available.
- Price information.
- Tags such as "近地铁", "连锁", "近口岸", "亲子", "高性价比".
- Booking/source URL.
- Confidence.

For cross-city trips, also collect transit/port context when relevant, such as口岸、车站、机场、通关提示、首末班车 or estimated travel time.

Collect routes:

- Route planning is enabled by default; do not require the user to ask for it explicitly.
- Uses **coordinate clustering** (greedy nearest-neighbor grouping) to group nearby attractions into the same day.
- Far attractions (distance > 0.25 coordinate units from hotel) get their own dedicated day.
- Day count calculated as `min(3, max(1, ceil(N/4)))` where N is the number of attractions with coordinates.
- Store routes as structured data in `routes`, not only as rendered HTML or prose.
- Use route points shaped as `{ name, position, day, transport, type, time, stay_duration, transport_detail, transport_duration, nearest_station, tip }`.
- Station lookup uses `references/station-data.json` covering 10 major Chinese cities, falling back to item-provided station data.

## Station Knowledge Base

The file `references/station-data.json` contains subway station data for major Chinese cities:

- **Covered cities**: 北京, 上海, 广州, 深圳, 成都, 西安, 杭州, 重庆, 香港
- **Match logic**: exact name match → keyword substring match → city name fuzzy match → empty fallback
- **Contributing**: Add new city entries or additional landmarks to extend coverage. Each entry maps a landmark name to its nearest station description.

## Image Collection

Use `scripts/collect_images.py` to add images to the generated guide (optional, improves visual quality):

1. `--mode query-list`: Generate web search queries for each attraction.
2. `--mode parse-results`: Extract image URLs from web_extract markdown.
3. `--mode attach`: Attach best image URL to each attraction in trip data.

Images improve the page appearance significantly but are not required for generation. CSS placeholders will be used when images are unavailable.

## Source Rules

- Keep a small source list in the generated page footer or metadata.
- Do not invent ratings, prices, coordinates, links, or note IDs.
- If sources disagree, prefer recent official/listing sources and mention "价格/开放状态以平台实时信息为准".
- In fallback mode, add a note: "部分数据来源于公开网络搜索，建议使用美团/小红书获取更准确的实时数据。"
- Avoid scraping behind login walls.

## HTML Output

Create one HTML file named:

- `{destination}-travel.html` for single-city trips.
- `{departure}-{destination}-travel.html` for cross-city trips.

The page should include:

- Compact top navigation: 酒店 | 景点 | 路线规划 | 地图/交通贴士 when relevant.
- A default 路线规划 page in the top navigation.
- Route planning section with day-by-day timeline cards, AMap route visualization when enabled, and route markers.
- Hero summary with destination, trip mode, budget, and last updated date.
- Hotel section with selectable cards and links.
- Attraction section with top items, images/placeholders, tags, and source links.
- Map section with live AMap or static coordinate fallback.
- Mobile-friendly deep-link buttons.
- Footer with data sources and "信息以平台实时页面为准".

Render with:

```bash
python scripts/generate_html.py --input trip-data.json --output output.html
```

If and only if the user explicitly skipped the live map:

```bash
python scripts/generate_html.py --input trip-data.json --output output.html --allow-static-map
```

## AMap Guidance

AMap credentials are required for the default live-map page. See the original AMap section in the dependency docs.

## Deployment

After generating the HTML, offer the user a choice of deployment targets:

```text
攻略页已经生成。要发布到线上获取可分享链接吗？支持：
1. EdgeOne Pages（国内访问快，预览链接有时效）
2. Cloudflare Pages（永久预览链接，国内访问需特殊网络）
也可以直接保存本地 HTML 文件。
```

### EdgeOne Pages

```bash
python scripts/deploy_edgeone.py --html output.html --project-name destination-travel
```

See `references/edgeone-cli-deploy.md` for setup and troubleshooting.

### Cloudflare Pages

```bash
python scripts/deploy_cloudflare.py --html output.html --project-name destination-travel
```

See `references/cloudflare-deploy.md` for setup and troubleshooting.

If deployment is not requested or cannot be completed, save the HTML locally and tell the user the absolute path.

## Validation

Before finishing:

- Open or render the HTML when possible.
- Check that navigation, deep-link fallbacks, and map fallback do not throw JavaScript errors.
- Verify the route planning page is present by default.
- Verify route polylines are not attempted for points without coordinates.
- Verify mobile layout does not overlap.
- Confirm every external link either exists in collected data or is omitted.
- In fallback mode, verify that the footer disclaimer about web-search data is present.
