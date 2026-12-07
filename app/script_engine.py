import re
import httpx
from app.database import get_db_connection

def _setting(key: str) -> str:
    try:
        conn = get_db_connection()
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        conn.close()
        return (row["value"] or "").strip() if row else ""
    except Exception:
        return ""


def get_sender_profile() -> dict:
    """Fetches user sender settings (name, agency, portfolio, authority)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM settings WHERE key IN ('my_name', 'my_agency_name', 'my_portfolio_url', 'my_authority_badge')")
        rows = cursor.fetchall()
        conn.close()
        settings = {r["key"]: r["value"] for r in rows}
    except Exception:
        settings = {}

    my_name = settings.get("my_name", "Sasmitha Kannangara")
    first_name = my_name.split()[0] if my_name else "Sasmitha"
    agency_name = settings.get("my_agency_name", "DEGITALDEVS")
    portfolio_url = settings.get("my_portfolio_url", "degitaldevs.com")
    badge = settings.get("my_authority_badge", "Award-Winning Web & Tech Co")

    clean_domain = portfolio_url.replace("https://", "").replace("http://", "").strip("/")
    clickable_portfolio = f"https://{clean_domain}"

    signature = (
        f"\n\nLive Work & Case Studies: {clickable_portfolio}\n"
        f"— {my_name} | {agency_name} ({badge})"
    )

    return {
        "my_name": my_name,
        "first_name": first_name,
        "agency_name": agency_name,
        "portfolio_url": clickable_portfolio,
        "authority_badge": badge,
        "signature": signature
    }

def render_template(template_str: str, lead: dict) -> str:
    """Substitutes placeholders in template_str with lead data and agency info."""
    sender = get_sender_profile()

    business_name = lead.get("business_name") or "there"
    city = lead.get("city") or "your area"
    country = lead.get("country") or ""
    niche = lead.get("niche") or "business"
    detected_issue = lead.get("audit_issue") or "no direct mobile booking page"
    detected_cms = lead.get("detected_cms") or "your site"
    
    # Extract service or default based on niche
    niche_lower = niche.lower()
    if "medspa" in niche_lower or "aesthetic" in niche_lower:
        ad_service = "treatment promotion"
    elif "roof" in niche_lower:
        ad_service = "roof inspection & repair offer"
    elif "hvac" in niche_lower or "plumb" in niche_lower:
        ad_service = "emergency service offer"
    elif "retail" in niche_lower or "boutique" in niche_lower:
        ad_service = "new collection"
    else:
        ad_service = "recent service offer"

    replacements = {
        "{{business_name}}": business_name,
        "{{city}}": city,
        "{{country}}": country,
        "{{niche}}": niche,
        "{{ad_service}}": ad_service,
        "{{detected_issue}}": detected_issue,
        "{{detected_cms}}": detected_cms,
        "{{my_name}}": sender["my_name"],
        "{{first_name}}": sender["first_name"],
        "{{agency_name}}": sender["agency_name"],
        "{{portfolio_url}}": sender["portfolio_url"],
        "{{authority_badge}}": sender["authority_badge"],
        "{{signature}}": sender["signature"]
    }

    result = template_str
    for key, val in replacements.items():
        result = result.replace(key, str(val))
    return result

def generate_smart_modular_script(lead: dict) -> str:
    """
    Generates a dynamic cold outreach script based on audited signals:
    - Ad to Linktree/WhatsApp
    - No website (DM to order)
    - Broken / Unoptimized site
    - General Ad Retargeting
    Appends the strategic authority signature at the bottom.
    """
    sender = get_sender_profile()
    business_name = lead.get("business_name") or "there"
    city = lead.get("city") or ""
    niche = (lead.get("niche") or "").lower()
    issue = (lead.get("audit_issue") or "").lower()

    # Angle 1: Linktree / WhatsApp Bridge
    if "linktree" in issue or "whatsapp" in issue or "bridge" in issue:
        body = (
            f"Hey {business_name} team! Saw your active Instagram ad. The creative and offer look great, "
            f"but noticed the ad links to a Linktree/WhatsApp instead of a dedicated booking funnel. "
            f"You're likely losing 30-40% of the paid clicks you're already funding. "
            f"Put together a quick 30s video showing what a direct mobile booking page would look like for you—mind if I send it over?"
        )

    # Angle 2: Retail & Boutiques (DM to order)
    elif "retail" in niche or "boutique" in niche or "order" in issue:
        body = (
            f"Hey {business_name}! Love your collection and reel ads. Noticed customers currently have to DM back and forth for sizes and orders. "
            f"With your current ad reach, a clean 1-click mobile checkout store would easily double your sales from those ads. "
            f"Put together a quick preview of how your shop would look on mobile—open to seeing it?"
        )

    # Angle 3: High-Ticket Home Services
    elif "roof" in niche or "hvac" in niche or "solar" in niche or "plumb" in niche:
        location_mention = f" in {city}" if city else ""
        body = (
            f"Hey {business_name} team! Saw your sponsored ad{location_mention}. Checked out your page from my phone—noticed there's no instant quote calculator or fast booking form, so interested homeowners are bouncing. "
            f"Put together a quick 30s preview of a high-converting emergency quote page for {business_name}—mind if I share it?"
        )

    # Angle 4: No Website At All
    elif "no website" in issue or not lead.get("website_url"):
        body = (
            f"Hey {business_name} team! Came across your page and active promotions. Noticed you don't have a dedicated website linked for clients to explore your pricing, portfolio, and instant bookings. "
            f"Built a quick demo concept for {business_name} to turn profile visitors into booked clients—would you like to check it out?"
        )

    # Default Angle: Modern Funnel Redesign
    else:
        body = (
            f"Hey {business_name} team! Came across your brand on Instagram. Noticed your current website isn't fully optimized for mobile conversion and booking speed. "
            f"Put together a quick 30s screen recording showing 2 quick adjustments that would boost your client conversion rate—mind if I send it over?"
        )

    return body + sender["signature"]

async def generate_ai_hook(lead: dict, api_key: str = "") -> str:
    """
    Calls Google Gemini API (Free tier) to craft a punchy, hyper-custom 2-sentence opening hook.
    Falls back to smart modular script if no key or on failure.
    """
    if not api_key:
        return generate_smart_modular_script(lead)

    sender = get_sender_profile()
    prompt = (
        f"You are an elite B2B cold outreach specialist for {sender['agency_name']} ({sender['authority_badge']}), founded by {sender['my_name']}. "
        f"Write a short, punchy, conversational Instagram DM (max 60 words, 2-3 sentences) to this business:\n"
        f"Business Name: {lead.get('business_name')}\n"
        f"Niche: {lead.get('niche')}\n"
        f"City/Country: {lead.get('city')}, {lead.get('country')}\n"
        f"Audit Issue: {lead.get('audit_issue')}\n"
        f"Website: {lead.get('website_url')}\n"
        f"Rules: No cheesy fluff, no 'I hope this finds you well', sound like a peer, mention their specific ad issue, end with a low-friction question offering a 30s video demo. Do NOT include signoff in prompt (appended automatically)."
    )

    model = _setting("gemini_model") or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 400}
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            # key in a header, not the URL, so it never ends up in logs
            resp = await client.post(url, json=payload, headers={"x-goog-api-key": api_key})
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                return text + sender["signature"]
            print(f"[ai-hook] Gemini returned HTTP {resp.status_code}; using the smart script instead", flush=True)
    except Exception as exc:
        print(f"[ai-hook] {type(exc).__name__}; using the smart script instead", flush=True)

    return generate_smart_modular_script(lead)
