import asyncio
import os
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Request, Form, UploadFile, File, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.database import get_db_connection, init_db
from app.timezone_engine import get_lead_time_info, resolve_timezone
from app.auditor import audit_url
from app.script_engine import (
    render_template,
    generate_smart_modular_script,
    generate_ai_hook
)
from app.services.lead_service import (
    create_lead,
    get_leads,
    get_dispatcher_queue,
    update_lead_status,
    update_lead_details,
    get_followup_alerts,
    update_lead_channel
)
from app.services.analytics_service import get_analytics_summary
from app.telegram_service import (
    send_lead_card,
    test_telegram_connection,
    get_telegram_creds,
    handle_telegram_callback,
    TELEGRAM_API_BASE
)
from app.scrapers.meta_ad_library import build_meta_ad_library_url, parse_ad_library_snapshot
from app.scrapers.meta_ad_harvester import harvest_leads
import httpx

BASE_DIR = Path(__file__).resolve().parent.parent

app = FastAPI(title="Lead Generation & High-Speed Multi-Channel Outreach Engine")

# Static files & Jinja templates
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Initialize DB on startup
@app.on_event("startup")
async def startup_event():
    init_db()
    # Launch background Telegram polling task if token is set
    asyncio.create_task(telegram_poll_loop())

telegram_polling_active = True

async def telegram_poll_loop():
    """Lightweight local polling loop for Telegram Bot so it works on localhost with 0 webhook config."""
    last_update_id = 0
    while telegram_polling_active:
        token, chat_id = get_telegram_creds()
        if not token:
            await asyncio.sleep(5)
            continue
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                url = f"{TELEGRAM_API_BASE.format(token=token)}/getUpdates?offset={last_update_id + 1}&timeout=5"
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    for update in data.get("result", []):
                        last_update_id = update["update_id"]
                        if "callback_query" in update:
                            await handle_telegram_callback(update["callback_query"], token)
                        elif "message" in update and "text" in update["message"]:
                            msg = update["message"]
                            text = msg["text"].strip().lower()
                            c_id = msg["chat"]["id"]
                            if text in ("/start", "/today", "/next"):
                                conn = get_db_connection()
                                cursor = conn.cursor()
                                cursor.execute("SELECT id FROM leads WHERE status IN ('new', 'queued') ORDER BY id ASC LIMIT 1")
                                row = cursor.fetchone()
                                conn.close()
                                if row:
                                    await send_lead_card(row["id"], token=token, chat_id=str(c_id))
                                else:
                                    await client.post(
                                        f"{TELEGRAM_API_BASE.format(token=token)}/sendMessage",
                                        json={"chat_id": c_id, "text": "🎯 No new leads in the queue right now. Great job!"}
                                    )
        except Exception:
            pass
        await asyncio.sleep(2)


# ==================== WEB PAGES ====================

@app.get("/", response_class=HTMLResponse)
async def dispatcher_page(request: Request, mode: str = "all"):
    """The Speed Outreach Dispatcher (Power DM mode). Supports 'all', 'fresh', 'followup' queues."""
    leads = get_dispatcher_queue(limit=50, mode=mode)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM scripts ORDER BY is_default DESC, id ASC")
    scripts = [dict(s) for s in cursor.fetchall()]
    
    cursor.execute("SELECT value FROM settings WHERE key = 'daily_dm_target'")
    target_row = cursor.fetchone()
    daily_target = int(target_row["value"]) if target_row else 50
    
    cursor.execute("SELECT COUNT(*) FROM activity_logs WHERE action IN ('sent', 'follow_up') AND date(created_at) = date('now', 'localtime')")
    sent_today = cursor.fetchone()[0]
    conn.close()

    summary = get_analytics_summary()
    alerts = get_followup_alerts()
    pipeline_value_today = sent_today * 120  # ~$120 expected pipeline generated per DM

    return templates.TemplateResponse(
        request=request,
        name="dispatcher.html",
        context={
            "leads": leads,
            "scripts": scripts,
            "daily_target": daily_target,
            "sent_today": sent_today,
            "pipeline_value_today": pipeline_value_today,
            "summary": summary,
            "alerts": alerts,
            "queue_mode": mode,
            "page": "dispatcher"
        }
    )

@app.get("/leads", response_class=HTMLResponse)
async def leads_page(request: Request, status: str = "all", niche: str = "all"):
    """Lead management, filtering, and bulk CSV import."""
    leads = get_leads(status_filter=status, niche_filter=niche, limit=200)
    alerts = get_followup_alerts()
    return templates.TemplateResponse(
        request=request,
        name="leads.html",
        context={
            "leads": leads,
            "current_status": status,
            "current_niche": niche,
            "alerts": alerts,
            "page": "leads"
        }
    )

@app.get("/finder", response_class=HTMLResponse)
async def finder_page(request: Request):
    """Meta Ad Library Lead Discovery tool."""
    alerts = get_followup_alerts()
    return templates.TemplateResponse(
        request=request,
        name="finder.html",
        context={
            "alerts": alerts,
            "page": "finder"
        }
    )

@app.get("/scripts", response_class=HTMLResponse)
async def scripts_page(request: Request):
    """Custom script library and A/B conversion analytics."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM scripts ORDER BY is_default DESC, reply_count DESC")
    scripts = [dict(s) for s in cursor.fetchall()]
    conn.close()

    # Calculate reply rates
    for s in scripts:
        s["reply_rate"] = round((s["reply_count"] / max(s["sent_count"], 1)) * 100, 1)

    alerts = get_followup_alerts()
    return templates.TemplateResponse(
        request=request,
        name="scripts.html",
        context={
            "scripts": scripts,
            "alerts": alerts,
            "page": "scripts"
        }
    )

@app.get("/analytics", response_class=HTMLResponse)
async def analytics_page(request: Request):
    """Deal pipeline and conversion analytics."""
    summary = get_analytics_summary()
    from app.services import optimizer
    learned = optimizer.summarize(optimizer.load_trials())
    alerts = get_followup_alerts()
    return templates.TemplateResponse(
        request=request,
        name="analytics.html",
        context={
            "summary": summary,
            "alerts": alerts,
            "learned": learned,
            "recommendations": optimizer.recommendations(learned),
            "page": "analytics"
        }
    )

@app.get("/api/optimizer")
async def api_optimizer():
    """What the system has learned from your sends and replies."""
    from app.services import optimizer
    summary = optimizer.summarize(optimizer.load_trials())
    return {"success": True, "summary": summary, "recommendations": optimizer.recommendations(summary)}

@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    """System settings (Telegram, Gemini API, target)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT key, value FROM settings")
    rows = cursor.fetchall()
    conn.close()
    settings = {r["key"]: r["value"] for r in rows}
    alerts = get_followup_alerts()

    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={
            "settings": settings,
            "alerts": alerts,
            "page": "settings"
        }
    )


# ==================== API ENDPOINTS ====================

@app.post("/api/leads")
async def api_create_lead(
    business_name: str = Form(...),
    ig_handle: str = Form(""),
    fb_page_url: str = Form(""),
    whatsapp_phone: str = Form(""),
    website_url: str = Form(""),
    ad_link: str = Form(""),
    country: str = Form("US"),
    city: str = Form(""),
    niche: str = Form("MedSpa / Aesthetics"),
    custom_notes: str = Form("")
):
    lead_id = await create_lead({
        "business_name": business_name,
        "ig_handle": ig_handle,
        "fb_page_url": fb_page_url,
        "whatsapp_phone": whatsapp_phone,
        "website_url": website_url,
        "ad_link": ad_link,
        "country": country,
        "city": city,
        "niche": niche,
        "custom_notes": custom_notes
    })
    return {"success": True, "lead_id": lead_id}

@app.post("/api/leads/import")
async def api_import_leads(
    raw_text: str = Form(""),
    default_country: str = Form("US"),
    default_niche: str = Form("MedSpa / Aesthetics")
):
    """Bulk imports leads from pasted lines or handles."""
    parsed = parse_ad_library_snapshot(raw_text, default_country, default_niche)
    imported = 0
    for item in parsed:
        await create_lead(item)
        imported += 1
    return {"success": True, "imported_count": imported}

@app.post("/api/harvester/run")
async def api_run_harvester(
    keyword: str = Form("MedSpa Botox"),
    country: str = Form("US"),
    target_count: int = Form(10),
    filter_type: str = Form("whatsapp_and_linktree"),
    meta_access_token: Optional[str] = Form(None)
):
    """Runs automated ad harvester to find WhatsApp CTA & Linktree advertisers."""
    try:
        leads, note = await harvest_leads(
            keyword=keyword,
            country=country,
            target_count=target_count,
            meta_access_token=meta_access_token
        )
    except Exception as exc:   # never show the user a raw 500
        print(f"[harvester] failed: {type(exc).__name__}: {exc}", flush=True)
        return {"success": True, "harvested_count": 0, "leads": [],
                "note": "Search failed unexpectedly. Try again; if it keeps happening, check the terminal."}
    return {"success": True, "harvested_count": len(leads), "leads": leads, "note": note}

@app.post("/api/leads/{lead_id}/status")
async def api_update_status(
    lead_id: int,
    status: str = Form(...),
    script_id: Optional[int] = Form(None),
    deal_value: Optional[float] = Form(None),
    channel: str = Form("instagram")
):
    update_lead_status(lead_id, status, script_id=script_id, deal_value=deal_value, channel=channel)
    return {"success": True}

@app.post("/api/leads/{lead_id}/channel")
async def api_set_lead_channel(
    lead_id: int,
    channel: str = Form(...)
):
    update_lead_channel(lead_id, channel)
    return {"success": True}

@app.get("/api/leads/{lead_id}")
async def api_get_lead(lead_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return {"success": False, "error": "Lead not found"}
    return {"success": True, "lead": dict(row)}

@app.post("/api/leads/{lead_id}/edit")
async def api_edit_lead(
    lead_id: int,
    business_name: str = Form(...),
    ig_handle: str = Form(""),
    niche: str = Form("General"),
    country: str = Form("US"),
    city: str = Form(""),
    timezone: str = Form(""),
    website_url: str = Form(""),
    fb_page_url: str = Form(""),
    whatsapp_phone: str = Form(""),
    preferred_channel: str = Form("instagram"),
    audit_issue: str = Form(""),
    status: str = Form("new"),
    deal_value: float = Form(0.0),
    custom_notes: str = Form("")
):
    ok = update_lead_details(lead_id, {
        "business_name": business_name,
        "ig_handle": ig_handle,
        "niche": niche,
        "country": country,
        "city": city,
        "timezone": timezone,
        "website_url": website_url,
        "fb_page_url": fb_page_url,
        "whatsapp_phone": whatsapp_phone,
        "preferred_channel": preferred_channel,
        "audit_issue": audit_issue,
        "status": status,
        "deal_value": deal_value,
        "custom_notes": custom_notes
    })
    return {"success": ok}

@app.delete("/api/leads/{lead_id}")
@app.post("/api/leads/{lead_id}/delete")
async def api_delete_lead(lead_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
    cursor.execute("DELETE FROM activity_logs WHERE lead_id = ?", (lead_id,))
    conn.commit()
    conn.close()
    return {"success": True}

@app.post("/api/leads/bulk-delete")
async def api_bulk_delete(lead_ids: str = Form(...)):
    ids = [int(i.strip()) for i in lead_ids.split(",") if i.strip().isdigit()]
    if not ids:
        return {"success": False, "error": "No valid IDs"}
    conn = get_db_connection()
    cursor = conn.cursor()
    placeholders = ",".join("?" for _ in ids)
    cursor.execute(f"DELETE FROM leads WHERE id IN ({placeholders})", ids)
    cursor.execute(f"DELETE FROM activity_logs WHERE lead_id IN ({placeholders})", ids)
    conn.commit()
    conn.close()
    return {"success": True, "deleted_count": len(ids)}

@app.post("/api/scripts")
async def api_save_script(
    name: str = Form(...),
    category: str = Form("General"),
    content: str = Form(...),
    script_id: Optional[int] = Form(None)
):
    conn = get_db_connection()
    cursor = conn.cursor()
    if script_id:
        cursor.execute("UPDATE scripts SET name = ?, category = ?, content = ? WHERE id = ?", (name, category, content, script_id))
    else:
        cursor.execute("INSERT INTO scripts (name, category, content) VALUES (?, ?, ?)", (name, category, content))
    conn.commit()
    conn.close()
    return {"success": True}

@app.get("/api/scripts/{script_id}")
async def api_get_script(script_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM scripts WHERE id = ?", (script_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return {"success": False, "error": "Script not found"}
    return {"success": True, "script": dict(row)}

@app.post("/api/scripts/{script_id}/default")
async def api_set_default_script(script_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE scripts SET is_default = 0")
    cursor.execute("UPDATE scripts SET is_default = 1 WHERE id = ?", (script_id,))
    conn.commit()
    conn.close()
    return {"success": True}

@app.delete("/api/scripts/{script_id}")
async def api_delete_script(script_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM scripts WHERE id = ?", (script_id,))
    conn.commit()
    conn.close()
    return {"success": True}

@app.post("/api/render-script")
async def api_render_script(lead_id: int = Form(...), script_id: Optional[int] = Form(None)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
    lead = cursor.fetchone()
    if not lead:
        conn.close()
        return {"success": False, "error": "Lead not found"}
    lead_dict = dict(lead)

    if script_id:
        cursor.execute("SELECT content FROM scripts WHERE id = ?", (script_id,))
        s_row = cursor.fetchone()
        content = s_row["content"] if s_row else ""
    else:
        cursor.execute("SELECT content FROM scripts WHERE is_default = 1 LIMIT 1")
        s_row = cursor.fetchone()
        content = s_row["content"] if s_row else ""
    conn.close()

    if content:
        rendered = render_template(content, lead_dict)
    else:
        rendered = generate_smart_modular_script(lead_dict)

    return {"success": True, "rendered_script": rendered}

@app.post("/api/ai-polish")
async def api_ai_polish(lead_id: int = Form(...)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
    lead = cursor.fetchone()
    if not lead:
        conn.close()
        return {"success": False, "error": "Lead not found"}
    lead_dict = dict(lead)

    cursor.execute("SELECT value FROM settings WHERE key = 'gemini_api_key'")
    key_row = cursor.fetchone()
    api_key = key_row["value"] if key_row else ""
    conn.close()

    script = await generate_ai_hook(lead_dict, api_key=api_key)
    return {"success": True, "rendered_script": script}

@app.post("/api/settings")
async def api_save_settings(
    telegram_bot_token: str = Form(""),
    telegram_chat_id: str = Form(""),
    gemini_api_key: str = Form(""),
    daily_dm_target: str = Form("50"),
    my_name: str = Form("Sasmitha Kannangara"),
    my_agency_name: str = Form("DEGITALDEVS"),
    my_portfolio_url: str = Form("degitaldevs.com"),
    my_authority_badge: str = Form("Award-Winning Tech Company")
):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('telegram_bot_token', ?)", (telegram_bot_token.strip(),))
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('telegram_chat_id', ?)", (telegram_chat_id.strip(),))
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('gemini_api_key', ?)", (gemini_api_key.strip(),))
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('daily_dm_target', ?)", (daily_dm_target.strip(),))
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('my_name', ?)", (my_name.strip(),))
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('my_agency_name', ?)", (my_agency_name.strip(),))
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('my_portfolio_url', ?)", (my_portfolio_url.strip(),))
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('my_authority_badge', ?)", (my_authority_badge.strip(),))
    conn.commit()
    conn.close()
    return {"success": True}

@app.post("/api/telegram/test")
async def api_test_telegram(
    telegram_bot_token: str = Form(...),
    telegram_chat_id: str = Form(...)
):
    res = await test_telegram_connection(telegram_bot_token, telegram_chat_id)
    return res

@app.post("/api/telegram/push-next")
async def api_telegram_push_next():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM leads WHERE status IN ('new', 'queued') ORDER BY id ASC LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    if not row:
        return {"success": False, "message": "No new leads queued"}
    ok = await send_lead_card(row["id"])
    return {"success": ok, "message": "Lead sent to Telegram!" if ok else "Failed to send to Telegram (check bot token)"}
