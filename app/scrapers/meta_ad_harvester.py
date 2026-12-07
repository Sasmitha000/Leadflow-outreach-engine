"""Lead sourcing from real, attributable sources only.

Every lead records where it came from (custom_notes starts with "Source: ..."), and no field is
guessed: if a source does not give an Instagram handle, phone or website, the lead has none.

Sources
1. Meta Ad Library API (official, needs an access token).
   Meta's API only returns ads about social issues, elections or politics, plus ads delivered in
   the EU/UK. Ordinary commercial ads in Sri Lanka, the US, UAE, Australia and similar markets are
   NOT returned. For those markets, search the Ad Library website by hand and paste the results
   into the importer (app/scrapers/meta_ad_library.py).
2. OpenStreetMap: Nominatim finds the city's bounding box (one request), then the Overpass API
   lists businesses of the matching type in it (dentists, jewellers, salons...). Website, phone and
   Instagram are filled in only when OSM contributors have added them. One search = one Nominatim
   request + one Overpass request, with an identifying User-Agent, as both usage policies ask.
"""
import asyncio
import json
import os
import re
import urllib.parse

import httpx

from app.services.lead_service import create_lead

META_GRAPH_VERSION = os.environ.get("META_GRAPH_VERSION", "v26.0")
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "LeadFlow/3.0 (contact@degitaldevs.com)"

# Countries whose commercial ads Meta's Ad Library API can return (EU + UK, ISO codes).
API_COMMERCIAL_ADS_COUNTRIES = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT",
    "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "GB",
}

DEFAULT_CITIES = {"LK": "Colombo", "US": "Miami", "GB": "London", "AU": "Sydney", "CA": "Toronto", "AE": "Dubai"}

_IG_URL = re.compile(r"instagram\.com/([A-Za-z0-9_.]{1,30})/?", re.I)
_IG_HANDLE = re.compile(r"^@?([A-Za-z0-9_.]{1,30})$")


def instagram_handle_from_tags(tags: dict) -> str:
    """Only a handle that OpenStreetMap actually lists. Never derived from the business name."""
    raw = (tags.get("contact:instagram") or tags.get("instagram") or "").strip()
    if not raw:
        return ""
    m = _IG_URL.search(raw) or _IG_HANDLE.match(raw)
    return m.group(1) if m else ""


def phone_from_tags(tags: dict) -> str:
    raw = tags.get("contact:whatsapp") or tags.get("phone") or tags.get("contact:phone") or ""
    first = re.split(r"[;,]", raw)[0]
    digits = re.sub(r"[^\d]", "", first)
    return digits if 9 <= len(digits) <= 15 else ""


# Niche words -> OpenStreetMap tags (https://wiki.openstreetmap.org/wiki/Map_features).
NICHE_TAGS = [
    (("dentist", "dental", "teeth", "veneer", "orthodont"), [("amenity", "dentist")]),
    (("medspa", "aesthetic", "botox", "laser", "skin", "clinic", "derma", "cosmetic"),
     [("amenity", "clinic"), ("healthcare", "clinic"), ("shop", "beauty"), ("leisure", "spa")]),
    (("spa", "massage", "wellness"), [("leisure", "spa"), ("shop", "massage")]),
    (("salon", "beauty", "lash", "brow", "nail", "makeup"), [("shop", "beauty"), ("shop", "hairdresser")]),
    (("hair", "barber"), [("shop", "hairdresser")]),
    (("jewel", "gold", "gem", "diamond", "sapphire"), [("shop", "jewelry")]),
    (("cloth", "fashion", "boutique", "apparel", "dress"), [("shop", "clothes"), ("shop", "boutique")]),
    (("shoe", "footwear"), [("shop", "shoes")]),
    (("restaurant", "food", "dining"), [("amenity", "restaurant")]),
    (("cafe", "coffee", "bakery", "cake"), [("amenity", "cafe"), ("shop", "bakery"), ("shop", "pastry")]),
    (("hotel", "resort", "villa", "guest"), [("tourism", "hotel"), ("tourism", "guest_house")]),
    (("gym", "fitness", "yoga", "pilates"), [("leisure", "fitness_centre"), ("leisure", "sports_centre")]),
    (("furniture", "interior", "decor"), [("shop", "furniture"), ("shop", "interior_decoration")]),
    (("real estate", "property", "estate agent"), [("office", "estate_agent")]),
    (("roof",), [("craft", "roofer")]),
    (("solar",), [("craft", "solar_installer"), ("shop", "solar")]),
    (("plumb",), [("craft", "plumber")]),
    (("hvac", "air con", "aircon"), [("craft", "hvac")]),
    (("electric",), [("craft", "electrician")]),
    (("construct", "builder", "contractor", "renovat"), [("craft", "builder"), ("office", "construction_company")]),
    (("car", "auto", "garage", "vehicle"), [("shop", "car_repair"), ("shop", "car")]),
    (("pharma", "chemist"), [("amenity", "pharmacy")]),
    (("vet", "pet"), [("amenity", "veterinary"), ("shop", "pet")]),
    (("photograph", "studio"), [("shop", "photo"), ("craft", "photographer")]),
]
BUSINESS_KEYS = ("shop", "amenity", "office", "craft", "leisure", "tourism", "healthcare", "company")
NAME_SEARCH_KEYS = ("shop", "office", "craft", "company", "amenity")   # keeps the query light
WIDEN_STEPS = (0.0, 0.15, 0.35)   # degrees added around the city box when results are thin (~15 km, ~35 km)
# Public Overpass servers (volunteer-run; any of them can be down). Override with
# OVERPASS_URLS="https://a/api/interpreter,https://b/api/interpreter" in the environment.
OVERPASS_URLS = [u.strip() for u in os.environ.get("OVERPASS_URLS", "").split(",") if u.strip()] or [
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
# Errors that mean "this server is broken right now", not "busy": don't retry it this search.
BROKEN_SERVER = re.compile(r"No such file|open64|HTTP 50[23]|HTTP 404|ConnectError", re.I)
OVERPASS_ROUNDS = 2          # try every server, wait, then try them all once more
OVERPASS_RETRY_WAIT_S = 3


def tags_for_keyword(keyword: str) -> list:
    k = keyword.lower()
    tags = []
    for words, osm_tags in NICHE_TAGS:
        if any(w in k for w in words):
            tags += [t for t in osm_tags if t not in tags]
    return tags


def split_city(keyword: str, default_city: str) -> tuple:
    """'jewellery in Kandy' -> ('jewellery', 'Kandy')."""
    m = re.match(r"^(.*?)\s+(?:in|near|at)\s+(.+)$", keyword.strip(), re.I)
    return (m.group(1).strip(), m.group(2).strip()) if m else (keyword.strip(), default_city)


STEM_SUFFIXES = ("ing", "ers", "er", "ists", "ist", "ery", "ry", "s")
STOP_WORDS = {"and", "the", "shop", "shops", "store", "services", "service", "company", "best", "local"}


def name_stems(keyword: str) -> list:
    """'roofing contractors' -> ['roof', 'contractor']: words to look for in business names."""
    stems = []
    for word in re.findall(r"[a-z]{3,}", keyword.lower()):
        if word in STOP_WORDS:
            continue
        for suf in STEM_SUFFIXES:
            if word.endswith(suf) and len(word) - len(suf) >= 4:
                word = word[: -len(suf)]
                break
        if word not in stems:
            stems.append(word)
    return stems[:3]


def expand_bbox(bbox: tuple, degrees: float) -> tuple:
    s, n, w, e = bbox
    return (s - degrees, n + degrees, w - degrees, e + degrees)


def build_overpass_query(tags: list, keyword: str, bbox: tuple, limit: int) -> str:
    """Businesses of the mapped type, PLUS any business whose name contains the keyword
    (many roofers, contractors and agencies are only mapped as a generic company)."""
    s, n, w, e = bbox
    box = f"({s},{w},{n},{e})"
    parts = [f'nwr["{k}"="{v}"]["name"]{box};' for k, v in tags]
    stems = name_stems(keyword)
    if stems:
        pattern = "|".join(stems)
        parts += [f'nwr["{k}"]["name"~"{pattern}",i]{box};' for k in NAME_SEARCH_KEYS]
    if not parts:
        parts = [f'nwr["shop"]["name"]{box};']
    return f"[out:json][timeout:40];({''.join(parts)});out center tags {max(limit * 4, 40)};"


def overpass_element_to_lead(el: dict, keyword: str, country: str, city: str) -> dict | None:
    tags = el.get("tags") or {}
    name = (tags.get("name:en") or tags.get("name") or "").strip()
    if len(name) < 2:
        return None
    lat = el.get("lat") or (el.get("center") or {}).get("lat")
    lon = el.get("lon") or (el.get("center") or {}).get("lon")
    osm_url = f"https://www.openstreetmap.org/{el.get('type', 'node')}/{el.get('id', '')}"
    return {
        "business_name": name,
        "ig_handle": instagram_handle_from_tags(tags),
        "whatsapp_phone": phone_from_tags(tags),
        "website_url": (tags.get("website") or tags.get("contact:website") or "").strip(),
        "fb_page_url": (tags.get("contact:facebook") or tags.get("facebook") or "").strip(),
        "google_maps_url": f"https://www.google.com/maps/search/?api=1&query={lat},{lon}" if lat and lon else "",
        "has_active_ads": False,
        "country": country,
        "city": tags.get("addr:city") or city,
        "niche": keyword.title(),
        "custom_notes": f"Source: OpenStreetMap {osm_url} (search: {keyword} in {city})",
        "_is_chain": bool(tags.get("brand") or tags.get("brand:wikidata")),
    }


def rank_leads(leads: list) -> list:
    """Independent businesses with a way to contact them first; chains last."""
    def score(l):
        contact = bool(l["ig_handle"]) * 3 + bool(l["whatsapp_phone"]) * 2 + bool(l["website_url"]) + bool(l["fb_page_url"])
        return (not l["_is_chain"], contact)
    return sorted(leads, key=score, reverse=True)


def parse_overpass_response(status: int, text: str):
    """Overpass sometimes answers 200 with an HTML/XML error page or a JSON 'remark' (timeout,
    too many requests). Return (data, None) for usable results, (None, reason) otherwise."""
    if status != 200:
        return None, f"HTTP {status}"
    try:
        data = json.loads(text)
    except ValueError:
        plain = re.sub(r"<[^>]+>|\s+", " ", text)
        m = re.search(r"(Error\s*:.{0,160})", plain, re.I)
        reason = m.group(1).strip() if m else (plain[:120].strip() or "empty reply")
        return None, f"server error page: {reason}"
    if not isinstance(data, dict):
        return None, "unexpected reply"
    remark = data.get("remark") or ""
    if not data.get("elements") and re.search(r"timed out|too many|rate|runtime error|out of memory", remark, re.I):
        return None, remark[:120]
    return data, None


async def _run_overpass(client, query: str):
    last_error, broken = "", set()
    for round_no in range(OVERPASS_ROUNDS):
        live = [u for u in OVERPASS_URLS if u not in broken]
        if not live:
            break
        if round_no:
            await asyncio.sleep(OVERPASS_RETRY_WAIT_S)
        for url in live:
            try:
                r = await client.post(url, data={"data": query})
                data, err = parse_overpass_response(r.status_code, r.text)
                if data is not None:
                    return data, ""
                last_error = err
            except httpx.HTTPError as exc:
                last_error = type(exc).__name__
            if BROKEN_SERVER.search(last_error):
                broken.add(url)
            print(f"[harvester] Overpass {url.split('/')[2]}: {last_error}", flush=True)
    return None, last_error


async def nominatim_fallback(niche: str, city: str, country: str, limit: int, client) -> list:
    """Backup when every Overpass server is down: Nominatim's own search, which matches business
    names ('roofing Miami' -> 'Sunshine Roofing') and category phrases ('roofer in Miami').
    At most 3 requests, 1.1 s apart, as Nominatim's usage policy asks."""
    phrases = [f"{niche} {city}"]                                  # 'roofing Miami' matches '... Roofing'
    for _, value in tags_for_keyword(niche)[:1]:
        phrases.append(f"{value.replace('_', ' ')}s in {city}")        # 'roofers in Miami' (category phrase)
    leads, seen = [], set()
    print(f"[harvester] Overpass unavailable; trying Nominatim: {phrases}", flush=True)
    for i, q in enumerate(phrases[:3]):
        if i:
            await asyncio.sleep(1.1)
        try:
            r = await client.get(NOMINATIM_URL, params={"q": q, "countrycodes": country.lower(), "format": "jsonv2",
                                                       "extratags": 1, "addressdetails": 1, "limit": 40})
            items = r.json() if r.status_code == 200 else []
        except (httpx.HTTPError, ValueError):
            items = []
        print(f"[harvester] Nominatim '{q}': {len(items)} results", flush=True)
        for it in items:
            if it.get("category") in ("boundary", "place", "highway", "landuse", "natural", "waterway", "railway"):
                continue
            el = {"type": it.get("osm_type", "node"), "id": it.get("osm_id"), "lat": it.get("lat"), "lon": it.get("lon"),
                  "tags": {**(it.get("extratags") or {}), "name": it.get("name") or ""}}
            addr = it.get("address") or {}
            lead = overpass_element_to_lead(el, niche, country, addr.get("city") or addr.get("town") or city)
            if lead and lead["business_name"].lower() not in seen:
                seen.add(lead["business_name"].lower())
                leads.append(lead)
    return rank_leads(leads)[:limit]


async def city_bbox(city: str, country: str, client) -> tuple | None:
    resp = await client.get(NOMINATIM_URL, params={"q": city, "countrycodes": country.lower(),
                                                   "format": "jsonv2", "limit": 1})
    try:
        found = resp.json() if resp.status_code == 200 else None
    except ValueError:
        found = None
    if not found:
        return None
    b = found[0].get("boundingbox")       # [south, north, west, east] as strings
    return tuple(float(x) for x in b) if b and len(b) == 4 else None


async def query_openstreetmap(keyword: str, country: str, limit: int = 10, city: str = "", client=None) -> tuple:
    """Returns (leads, note). The note explains an empty result instead of failing silently."""
    niche, city = split_city(keyword, city or DEFAULT_CITIES.get(country, ""))
    if not city:
        return [], f"Add a city, e.g. '{niche} in Colombo'."
    own = client is None
    client = client or httpx.AsyncClient(timeout=40.0, headers={"User-Agent": USER_AGENT})
    try:
        bbox = await city_bbox(city, country, client)
        if not bbox:
            return [], f"Could not find the city '{city}' in {country} on OpenStreetMap."
        tags = tags_for_keyword(niche)
        leads, widened, area = [], False, city
        for step in WIDEN_STEPS:                 # city first, then the surrounding area if too few
            query = build_overpass_query(tags, niche, expand_bbox(bbox, step), limit)
            data, last_error = await _run_overpass(client, query)
            if data is None:
                if leads:
                    break                        # keep what the smaller area already found
                backup = await nominatim_fallback(niche, city, country, limit, client)
                if backup:
                    return backup, "Business-search servers are busy, so a simpler name search was used (fewer results)."
                return [], f"OpenStreetMap search is busy ({last_error}). Try again in a few minutes."
            found = [overpass_element_to_lead(el, niche, country, city) for el in data.get("elements", [])]
            leads = rank_leads([l for l in found if l])
            widened = step > 0
            if len(leads) >= limit:
                break
        if not leads:
            return [], (f"No '{niche}' businesses are mapped in or around {city} on OpenStreetMap. "
                        "Try a nearby bigger city, or a related word (e.g. 'construction').")
        note = f"Few results in {city}, so the search included the surrounding area." if widened else ""
        return leads[:limit], note
    except httpx.HTTPError as exc:
        return [], f"Network error reaching OpenStreetMap ({type(exc).__name__})."
    finally:
        if own:
            await client.aclose()


async def query_meta_ad_library(keyword: str, country: str, access_token: str, limit: int = 25, client=None) -> list:
    """Official API. Returns [] for countries where Meta does not expose commercial ads."""
    if not access_token or country not in API_COMMERCIAL_ADS_COUNTRIES:
        return []
    params = {"access_token": access_token, "search_terms": keyword, "ad_reached_countries": f'["{country}"]',
              "ad_type": "ALL", "ad_active_status": "ACTIVE", "limit": max(1, min(limit, 100)),
              "fields": "id,page_id,page_name,ad_snapshot_url"}
    own = client is None
    client = client or httpx.AsyncClient(timeout=15.0)
    try:
        resp = await client.get(f"https://graph.facebook.com/{META_GRAPH_VERSION}/ads_archive", params=params)
        if resp.status_code != 200:
            return []
        leads, seen = [], set()
        for ad in resp.json().get("data", []):
            name, page_id = ad.get("page_name"), ad.get("page_id")
            if not name or page_id in seen:
                continue
            seen.add(page_id)
            leads.append({
                "business_name": name,
                "ig_handle": "",                                  # the API does not give one
                "fb_page_url": f"https://www.facebook.com/{page_id}" if page_id else "",
                "ad_link": ad.get("ad_snapshot_url", ""),
                "has_active_ads": True,
                "country": country,
                "city": "",
                "niche": keyword.title(),
                "custom_notes": f"Source: Meta Ad Library API, ad {ad.get('id')} (search: {keyword})",
            })
        return leads
    except httpx.HTTPError:
        return []
    finally:
        if own:
            await client.aclose()


def _already_saved(name: str, city: str) -> bool:
    from app.database import get_db_connection
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT 1 FROM leads WHERE lower(business_name)=lower(?) AND lower(coalesce(city,''))=lower(?)",
                           (name, city or "")).fetchone()
        return row is not None
    finally:
        conn.close()


async def harvest_leads(keyword: str, country: str = "US", target_count: int = 25,
                        meta_access_token: str = None, save=create_lead, exists=_already_saved) -> tuple:
    """Find real leads, skip ones already in the database, save the rest. Returns (leads, note)."""
    country = (country or "US").upper()
    found = await query_meta_ad_library(keyword, country, meta_access_token, target_count)
    note = ""
    if len(found) < target_count:
        osm, note = await query_openstreetmap(keyword, country, target_count * 2)
        found += osm
    saved, seen, skipped = [], set(), 0
    for lead in found:
        key = lead["business_name"].lower()
        if key in seen:
            continue
        seen.add(key)
        if exists(lead["business_name"], lead.get("city", "")):
            skipped += 1
            continue
        lead.pop("_is_chain", None)
        lead["id"] = await save(lead)
        saved.append(lead)
        if len(saved) >= target_count:
            break
    if skipped and not saved:
        note = f"All {skipped} businesses found are already in your leads. Try another niche or city."
    elif skipped:
        note = (note + f" Skipped {skipped} already in your leads.").strip()
    return saved, note


async def harvest_meta_ads(keyword: str, country: str = "US", target_count: int = 25,
                           filter_type: str = "", meta_access_token: str = None, save=create_lead) -> list:
    """Old name kept for compatibility."""
    leads, _ = await harvest_leads(keyword, country, target_count, meta_access_token, save)
    return leads
