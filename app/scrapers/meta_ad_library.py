import re
import urllib.parse
from app.auditor import audit_url
from app.timezone_engine import resolve_timezone

def build_meta_ad_library_url(keyword: str, country: str = "US") -> str:
    """Generates the direct search URL for Meta Ad Library."""
    base = "https://www.facebook.com/ads/library/"
    params = {
        "active_status": "active",
        "ad_type": "all",
        "country": country.upper(),
        "q": keyword,
        "search_type": "keyword_unordered",
        "media_type": "all"
    }
    return f"{base}?{urllib.parse.urlencode(params)}"

def parse_ad_library_snapshot(raw_text: str, default_country: str = "US", default_niche: str = "General") -> list:
    """
    Parses pasted text or scraped lines from Meta Ad Library / IG profiles:
    Extracts business names, handles, URLs, and phones.
    """
    leads_found = []
    lines = raw_text.splitlines()

    for line in lines:
        line = line.strip()
        if not line or len(line) < 3:
            continue

        # Look for IG handle
        ig_match = re.search(r"@([A-Za-z0-9_.]+)", line)
        ig_handle = ig_match.group(1) if ig_match else ""

        # Look for Website URL
        url_match = re.search(r"(https?://[^\s,]+|[a-zA-Z0-9-]+\.(?:com|org|net|co|io|store|beauty|clinic|co\.uk|lk)[^\s,]*)", line)
        website_url = url_match.group(0) if url_match else ""

        # Extract business name
        # If line contains comma or tab, split
        parts = re.split(r"[\t,\|]", line)
        if len(parts) >= 2:
            business_name = parts[0].strip()
            # If parts[1] is url or handle
            if not ig_handle and "@" in parts[1]:
                ig_handle = parts[1].replace("@", "").strip()
            if not website_url and ("http" in parts[1] or "." in parts[1]):
                website_url = parts[1].strip()
        else:
            if ig_handle:
                business_name = ig_handle.replace("_", " ").replace(".", " ").title()
            else:
                business_name = line[:40].strip()

        if business_name:
            leads_found.append({
                "business_name": business_name,
                "ig_handle": ig_handle,
                "website_url": website_url,
                "country": default_country,
                "niche": default_niche
            })

    return leads_found
