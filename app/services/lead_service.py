from datetime import datetime
from app.database import get_db_connection
from app.timezone_engine import resolve_timezone, get_lead_time_info
from app.auditor import audit_url
from app.script_engine import render_template, generate_smart_modular_script

def infer_country_and_city(handle: str, business_name: str, url: str, default_country: str = "US", default_city: str = ""):
    """Intelligently infers country and city from handles, domains, and name hints."""
    combined = f"{handle} {business_name} {url}".lower()
    
    # Sri Lanka hints (.sl, .lk, ceylon, colombo, etc.)
    if any(k in combined for k in [".sl", ".lk", "_sl", "_lk", "sri lanka", "srilanka", "ceylon", "colombo", "kandy", "galle", "negombo"]):
        city = default_city or ("Kandy" if "kandy" in combined else ("Galle" if "galle" in combined else "Colombo"))
        return "LK", city
    
    # UK hints
    if any(k in combined for k in [".co.uk", ".uk", "_uk", "london", "manchester", "birmingham"]):
        city = default_city or ("Manchester" if "manchester" in combined else "London")
        return "GB", city
        
    # Australia hints
    if any(k in combined for k in [".com.au", ".au", "_au", "sydney", "melbourne", "brisbane"]):
        city = default_city or ("Melbourne" if "melbourne" in combined else "Sydney")
        return "AU", city

    # UAE hints
    if any(k in combined for k in [".ae", "_uae", "_dubai", "dubai", "abu dhabi"]):
        return "AE", default_city or "Dubai"

    return default_country or "US", default_city

def detect_niche_from_text(business_name: str, url: str = "", user_niche: str = "") -> str:
    """
    Respects user's explicit niche if selected; otherwise intelligently classifies
    the niche from the business name, keywords, and URL.
    """
    if user_niche and user_niche.strip().lower() not in ("auto", "auto-detect", "", "none", "all"):
        return user_niche.strip()

    combined = f"{business_name} {url}".lower()

    if any(k in combined for k in ["roof", "hvac", "solar", "plumb", "remodel", "construct", "contractor", "paint", "electric", "landscap", "garage"]):
        return "High-Ticket Home Services"
    elif any(k in combined for k in ["medspa", "aesthet", "botox", "filler", "laser", "derma", "skin", "clinic", "dental", "dentist", "smile", "teeth", "cosmetic", "plastic", "beauty", "spa"]):
        return "MedSpa / Aesthetics"
    elif any(k in combined for k in ["boutique", "fashion", "apparel", "cloth", "store", "shop", "wear", "jewelry", "jewel", "gem", "luxury", "luxe", "bag", "shoe", "retail", "life", "style"]):
        return "Retail & Boutiques"
    elif any(k in combined for k in ["cafe", "coffee", "restaurant", "hotel", "villa", "resort", "catering", "bakery", "bar", "dining", "travel", "tour"]):
        return "Hospitality & Tourism"
    elif any(k in combined for k in ["law", "attorney", "legal", "account", "finance", "consult", "coach", "agency", "tech", "marketing"]):
        return "Professional & B2B Services"

    return "General"

async def create_lead(lead_data: dict) -> int:
    """Inserts a new lead into SQLite with automatic audit and timezone resolution."""
    conn = get_db_connection()
    cursor = conn.cursor()

    business_name = lead_data.get("business_name", "Prospective Business").strip()
    raw_country = (lead_data.get("country") or "").strip().upper()
    raw_city = (lead_data.get("city") or "").strip()
    target_url = lead_data.get("website_url") or lead_data.get("ad_link") or ""
    ig_handle = (lead_data.get("ig_handle") or "").lstrip("@").strip()

    # If country is default US or empty, check for country hints in handle/URL (e.g. .sl -> LK)
    if not raw_country or raw_country == "US":
        country, city = infer_country_and_city(ig_handle, business_name, target_url, default_country="US", default_city=raw_city)
    else:
        country, city = raw_country, raw_city

    timezone = lead_data.get("timezone") or resolve_timezone(country, city, business_name)

    # Perform website audit
    audit_res = await audit_url(target_url)

    audit_issue = lead_data.get("audit_issue") or audit_res["audit_issue"]
    detected_cms = audit_res["detected_cms"]

    # Determine niche (user choice takes precedence; otherwise auto-classified)
    niche = detect_niche_from_text(business_name, target_url, lead_data.get("niche", ""))

    cursor.execute("""
        INSERT INTO leads (
            business_name, ig_handle, fb_page_url, whatsapp_phone, website_url,
            google_maps_url, linkedin_url, ad_link, has_active_ads, country,
            city, timezone, niche, audit_issue, detected_cms, status, deal_value,
            custom_notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        business_name,
        ig_handle,
        lead_data.get("fb_page_url", ""),
        lead_data.get("whatsapp_phone", ""),
        audit_res.get("final_url") or target_url,
        lead_data.get("google_maps_url", ""),
        lead_data.get("linkedin_url", ""),
        lead_data.get("ad_link", ""),
        1 if lead_data.get("has_active_ads", False) else 0,
        country,
        city,
        timezone,
        niche,
        audit_issue,
        detected_cms,
        lead_data.get("status", "new"),
        float(lead_data.get("deal_value") or 0.0),
        lead_data.get("custom_notes", "")
    ))

    lead_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return lead_id

def update_lead_details(lead_id: int, updated_data: dict) -> bool:
    """Updates any lead fields (niche, country, city, timezone, status, URLs, notes)."""
    conn = get_db_connection()
    cursor = conn.cursor()

    business_name = (updated_data.get("business_name") or "Prospective Business").strip()
    country = (updated_data.get("country") or "US").strip().upper()
    city = (updated_data.get("city") or "").strip()
    timezone = updated_data.get("timezone") or resolve_timezone(country, city, business_name)
    niche = updated_data.get("niche", "General").strip()

    cursor.execute("""
        UPDATE leads 
        SET business_name = ?,
            ig_handle = ?,
            niche = ?,
            country = ?,
            city = ?,
            timezone = ?,
            website_url = ?,
            fb_page_url = ?,
            whatsapp_phone = ?,
            preferred_channel = ?,
            audit_issue = ?,
            status = ?,
            deal_value = ?,
            custom_notes = ?,
            updated_at = datetime('now', 'localtime')
        WHERE id = ?
    """, (
        business_name,
        (updated_data.get("ig_handle") or "").lstrip("@").strip(),
        niche,
        country,
        city,
        timezone,
        updated_data.get("website_url", ""),
        updated_data.get("fb_page_url", ""),
        updated_data.get("whatsapp_phone", ""),
        updated_data.get("preferred_channel", "instagram"),
        updated_data.get("audit_issue", ""),
        updated_data.get("status", "new"),
        float(updated_data.get("deal_value") or 0.0),
        updated_data.get("custom_notes", ""),
        lead_id
    ))

    conn.commit()
    conn.close()
    return True

def refresh_lead_followup_statuses() -> int:
    """
    Automatically tracks time elapsed since messages were sent:
    - If status == 'sent' AND last_contacted_at >= 48 hours ago (2+ days) without reply:
        -> Automatically updates status to 'follow_up_due'
    - If status == 'follow_up' AND last_contacted_at >= 72 hours ago (3+ days) without reply:
        -> Automatically updates status to 'no_reply'
    Returns total count of automatically aged leads.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. 48h unanswered -> follow_up_due
    cursor.execute("""
        UPDATE leads
        SET status = 'follow_up_due',
            updated_at = datetime('now', 'localtime')
        WHERE status = 'sent'
          AND last_contacted_at IS NOT NULL
          AND (julianday('now', 'localtime') - julianday(last_contacted_at)) >= 2.0
    """)
    due_count = cursor.rowcount

    # 2. 72h unanswered after follow-up -> no_reply
    cursor.execute("""
        UPDATE leads
        SET status = 'no_reply',
            updated_at = datetime('now', 'localtime')
        WHERE status = 'follow_up'
          AND last_contacted_at IS NOT NULL
          AND (julianday('now', 'localtime') - julianday(last_contacted_at)) >= 3.0
    """)
    cold_count = cursor.rowcount

    conn.commit()
    conn.close()
    return due_count + cold_count

def enrich_lead_followup_info(lead: dict) -> dict:
    """Attaches human-friendly follow-up age, current stage, and badges to a lead dict."""
    status = lead.get("status") or "new"
    last_contact = lead.get("last_contacted_at")
    
    lead["is_followup_due"] = False
    lead["followup_badge"] = "Ready"
    lead["followup_color"] = "blue"
    lead["contact_age_text"] = ""

    # Always ensure stage, outcome, and preferred channel are cleanly set
    stage, outcome = get_stage_and_outcome(status)
    lead["current_stage"] = lead.get("current_stage") or stage
    lead["final_outcome"] = lead.get("final_outcome") or outcome
    lead["preferred_channel"] = lead.get("preferred_channel") or "instagram"

    if last_contact:
        try:
            contact_dt = datetime.strptime(last_contact.split(".")[0], "%Y-%m-%d %H:%M:%S")
            now = datetime.now()
            hours_ago = max(0, int((now - contact_dt).total_seconds() // 3600))
            days_ago = hours_ago // 24

            if days_ago > 0:
                lead["contact_age_text"] = f"{days_ago}d ago"
            else:
                lead["contact_age_text"] = f"{hours_ago}h ago"

            if status in ("sent", "follow_up_due"):
                if hours_ago >= 48 or status == "follow_up_due":
                    lead["is_followup_due"] = True
                    lead["followup_badge"] = "⏰ 48h Follow-Up Due"
                    lead["followup_color"] = "amber"
                    lead["current_stage"] = "⏰ 48h Follow-Up Due"
                else:
                    lead["followup_badge"] = f"Sent ({lead['contact_age_text']})"
                    lead["followup_color"] = "emerald"
            elif status == "follow_up":
                lead["followup_badge"] = f"Followed Up ({lead['contact_age_text']})"
                lead["followup_color"] = "purple"
            elif status == "no_reply":
                lead["followup_badge"] = "Unresponsive (3d+)"
                lead["followup_color"] = "slate"
        except Exception:
            pass

    if status in ("new", "queued"):
        lead["followup_badge"] = "Fresh Lead"
        lead["followup_color"] = "blue"
    elif status == "replied":
        lead["followup_badge"] = "💬 Replied"
        lead["followup_color"] = "purple"
    elif status == "call_booked":
        lead["followup_badge"] = "📞 Call Booked"
        lead["followup_color"] = "cyan"
    elif status == "closed_won":
        lead["followup_badge"] = "🏆 Won Deal"
        lead["followup_color"] = "emerald"

    return lead

def get_leads(status_filter: str = None, niche_filter: str = None, limit: int = 100, offset: int = 0) -> list:
    """Fetches leads with enriched live local time and follow-up information."""
    refresh_lead_followup_statuses()

    conn = get_db_connection()
    cursor = conn.cursor()

    query = "SELECT * FROM leads WHERE 1=1"
    params = []

    if status_filter and status_filter != "all":
        query += " AND status = ?"
        params.append(status_filter)
    if niche_filter and niche_filter != "all":
        query += " AND niche = ?"
        params.append(niche_filter)

    query += " ORDER BY id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    leads = []
    for row in rows:
        lead = dict(row)
        lead["time_info"] = get_lead_time_info(lead.get("timezone", "America/New_York"))
        lead = enrich_lead_followup_info(lead)
        leads.append(lead)
    return leads

def get_dispatcher_queue(limit: int = 50, mode: str = "all") -> list:
    """
    Returns prioritized leads for the dispatch session:
    - mode="all": New prospects AND Follow-ups due (prioritizes Follow-ups due first, then active hours)
    - mode="fresh": Only new / queued prospects
    - mode="followup": Only leads with status == 'follow_up_due' or sent >= 48h ago
    """
    refresh_lead_followup_statuses()

    conn = get_db_connection()
    cursor = conn.cursor()

    if mode == "followup":
        cursor.execute("""
            SELECT * FROM leads 
            WHERE status IN ('follow_up_due', 'sent')
            ORDER BY id ASC
        """)
    elif mode == "fresh":
        cursor.execute("""
            SELECT * FROM leads 
            WHERE status IN ('new', 'queued')
            ORDER BY id ASC
        """)
    else: # all ready
        cursor.execute("""
            SELECT * FROM leads 
            WHERE status IN ('new', 'queued', 'follow_up_due')
            ORDER BY id ASC
        """)

    rows = cursor.fetchall()
    scripts = [dict(s) for s in cursor.execute("SELECT id, name, category, is_default FROM scripts").fetchall()]
    conn.close()

    # Learn from past sends: which templates, niches, countries and local times get replies.
    from app.services import optimizer
    trials = optimizer.load_trials()
    summary = optimizer.summarize(trials)

    enriched = []
    for row in rows:
        lead = dict(row)
        t_info = get_lead_time_info(lead.get("timezone", "America/New_York"))
        lead["time_info"] = t_info
        lead = enrich_lead_followup_info(lead)

        # Priority calculation: follow-ups due get highest weight (+100)
        base_priority = t_info["priority_weight"]
        if lead.get("is_followup_due") or lead.get("status") == "follow_up_due":
            base_priority += 100
        boost = optimizer.priority_boost(lead, summary, optimizer.current_slot_for(lead.get("timezone")))
        base_priority += boost
        lead["priority_weight"] = base_priority
        lead["optimizer"] = {"boost": boost, **optimizer.choose_script(lead, scripts, trials)}

        enriched.append(lead)

    # Sort so follow-ups due & active business hours appear first
    enriched.sort(key=lambda x: x["priority_weight"], reverse=True)
    return enriched[:limit]

def get_stage_and_outcome(status: str) -> tuple:
    """Returns (current_stage, final_outcome) for clear status visibility."""
    mapping = {
        "new": ("Uncontacted", "In Pipeline"),
        "queued": ("Queued for Dispatch", "In Pipeline"),
        "sent": ("1st Pitch Dispatched", "In Pipeline"),
        "follow_up_due": ("⏰ 48h Follow-Up Due", "Awaiting Follow-Up"),
        "follow_up": ("Follow-Up Sent", "In Pipeline"),
        "replied": ("Conversation Active", "Prospect Engaged"),
        "call_booked": ("Discovery Scheduled", "Call Booked"),
        "closed_won": ("Deal Closed", "Won Client ($)"),
        "no_reply": ("Unresponsive (3d+)", "Cold / Lost"),
        "skipped": ("Skipped", "Disqualified")
    }
    return mapping.get(status, (status.replace('_', ' ').capitalize(), "In Pipeline"))

def get_followup_alerts() -> dict:
    """Returns live alert metrics for follow-ups and fresh leads."""
    refresh_lead_followup_statuses()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM leads WHERE status IN ('follow_up_due') OR (status = 'sent' AND last_contacted_at IS NOT NULL AND (julianday('now', 'localtime') - julianday(last_contacted_at)) >= 2.0)")
    due_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM leads WHERE status IN ('new', 'queued')")
    fresh_count = cursor.fetchone()[0]
    conn.close()
    return {
        "followup_due_count": due_count,
        "fresh_count": fresh_count
    }

def update_lead_channel(lead_id: int, channel: str) -> bool:
    """Updates the preferred cold messaging channel for a lead."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE leads SET preferred_channel = ?, updated_at = datetime('now', 'localtime') WHERE id = ?", (channel, lead_id))
    conn.commit()
    conn.close()
    return True

def update_lead_status(lead_id: int, new_status: str, script_id: int = None, deal_value: float = None, channel: str = "instagram") -> bool:
    """Updates lead status, current stage, final outcome, and logs activity."""
    stage, outcome = get_stage_and_outcome(new_status)
    conn = get_db_connection()
    cursor = conn.cursor()

    updates = [
        "status = ?",
        "current_stage = ?",
        "final_outcome = ?",
        "preferred_channel = ?",
        "updated_at = datetime('now', 'localtime')"
    ]
    params = [new_status, stage, outcome, channel]

    if new_status in ("sent", "follow_up"):
        updates.append("last_contacted_at = datetime('now', 'localtime')")

    if script_id is not None:
        updates.append("script_used_id = ?")
        params.append(script_id)
        if new_status in ("sent", "follow_up"):
            cursor.execute("UPDATE scripts SET sent_count = sent_count + 1 WHERE id = ?", (script_id,))
        elif new_status == "replied":
            cursor.execute("UPDATE scripts SET reply_count = reply_count + 1 WHERE id = ?", (script_id,))
        elif new_status == "closed_won":
            cursor.execute("UPDATE scripts SET won_count = won_count + 1, revenue_generated = revenue_generated + ? WHERE id = ?", (deal_value or 0.0, script_id))

    if deal_value is not None:
        updates.append("deal_value = ?")
        params.append(deal_value)

    params.append(lead_id)
    query = f"UPDATE leads SET {', '.join(updates)} WHERE id = ?"
    cursor.execute(query, params)

    cursor.execute("INSERT INTO activity_logs (lead_id, script_id, action, channel) VALUES (?, ?, ?, ?)", (lead_id, script_id, new_status, channel))

    conn.commit()
    conn.close()
    return True
