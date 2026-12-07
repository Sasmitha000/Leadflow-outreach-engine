from datetime import datetime
import re
import pytz

COUNTRY_TIMEZONE_MAP = {
    "US": "America/New_York",
    "USA": "America/New_York",
    "UNITED STATES": "America/New_York",
    "GB": "Europe/London",
    "UK": "Europe/London",
    "UNITED KINGDOM": "Europe/London",
    "AU": "Australia/Sydney",
    "AUSTRALIA": "Australia/Sydney",
    "CA": "America/Toronto",
    "CANADA": "America/Toronto",
    "LK": "Asia/Colombo",
    "SRI LANKA": "Asia/Colombo",
    "AE": "Asia/Dubai",
    "UAE": "Asia/Dubai",
    "DUBAI": "Asia/Dubai",
    "IN": "Asia/Kolkata",
    "INDIA": "Asia/Kolkata",
    "SG": "Asia/Singapore",
    "SINGAPORE": "Asia/Singapore",
    "NZ": "Pacific/Auckland",
    "NEW ZEALAND": "Pacific/Auckland"
}

CITY_TIMEZONE_MAP = {
    # US
    "new york": "America/New_York",
    "miami": "America/New_York",
    "atlanta": "America/New_York",
    "boston": "America/New_York",
    "orlando": "America/New_York",
    "chicago": "America/Chicago",
    "dallas": "America/Chicago",
    "houston": "America/Chicago",
    "austin": "America/Chicago",
    "denver": "America/Denver",
    "phoenix": "America/Phoenix",
    "los angeles": "America/Los_Angeles",
    "san francisco": "America/Los_Angeles",
    "seattle": "America/Los_Angeles",
    "las vegas": "America/Los_Angeles",
    "san diego": "America/Los_Angeles",
    
    # UK
    "london": "Europe/London",
    "manchester": "Europe/London",
    "birmingham": "Europe/London",
    "edinburgh": "Europe/London",
    "leeds": "Europe/London",
    "glasgow": "Europe/London",
    
    # Australia
    "sydney": "Australia/Sydney",
    "melbourne": "Australia/Melbourne",
    "brisbane": "Australia/Brisbane",
    "perth": "Australia/Perth",
    "adelaide": "Australia/Adelaide",
    
    # Sri Lanka
    "colombo": "Asia/Colombo",
    "kandy": "Asia/Colombo",
    "galle": "Asia/Colombo",
    "negombo": "Asia/Colombo",
    "jaffna": "Asia/Colombo",
    "sri lanka": "Asia/Colombo",
    
    # UAE
    "dubai": "Asia/Dubai",
    "abu dhabi": "Asia/Dubai"
}

def resolve_timezone(country: str = "US", city: str = "", business_name: str = "") -> str:
    """
    Intelligently resolves country, city, and business name hints to a valid IANA timezone string.
    """
    # 1. Check explicit city
    if city:
        city_clean = city.strip().lower()
        if city_clean in CITY_TIMEZONE_MAP:
            return CITY_TIMEZONE_MAP[city_clean]
        for c_key, tz in CITY_TIMEZONE_MAP.items():
            if c_key in city_clean:
                return tz

    # 2. Check if business name contains city/country hints
    if business_name:
        b_clean = business_name.strip().lower()
        for c_key, tz in CITY_TIMEZONE_MAP.items():
            # word boundary check
            if re.search(r'\b' + re.escape(c_key) + r'\b', b_clean):
                return tz

    # 3. Resolve by country
    country_clean = (country or "US").strip().upper()
    return COUNTRY_TIMEZONE_MAP.get(country_clean, "America/New_York")

def get_lead_time_info(timezone_str: str) -> dict:
    """Calculates live local time, business hours status, and color code."""
    try:
        tz = pytz.timezone(timezone_str)
    except Exception:
        tz = pytz.timezone("America/New_York")
        timezone_str = "America/New_York"

    now_tz = datetime.now(tz)
    hour = now_tz.hour
    minute = now_tz.minute
    time_str = now_tz.strftime("%I:%M %p").lstrip("0")

    # Business hours logic:
    # 09:00 - 17:30 => Active / Optimal (Green)
    # 17:31 - 21:00 => Evening / Acceptable (Yellow)
    # 21:01 - 08:59 => Sleeping / Do Not Message (Red)
    if 9 <= hour < 17 or (hour == 17 and minute <= 30):
        status = "ACTIVE"
        badge_text = "🟢 Active Hours"
        badge_color = "emerald"
        is_safe_to_dm = True
        priority_weight = 100
    elif 17 < hour < 21 or (hour == 17 and minute > 30):
        status = "EVENING"
        badge_text = "🟡 Evening"
        badge_color = "amber"
        is_safe_to_dm = True
        priority_weight = 60
    else:
        status = "SLEEPING"
        badge_text = "🔴 Sleeping / Off-hours"
        badge_color = "rose"
        is_safe_to_dm = False
        priority_weight = 10

    day_name = now_tz.strftime("%a")

    return {
        "timezone": timezone_str,
        "local_time": time_str,
        "day": day_name,
        "status": status,
        "badge_text": badge_text,
        "badge_color": badge_color,
        "is_safe_to_dm": is_safe_to_dm,
        "priority_weight": priority_weight
    }
