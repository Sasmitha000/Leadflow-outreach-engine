import httpx
from datetime import datetime
from app.database import get_db_connection
from app.timezone_engine import get_lead_time_info
from app.script_engine import generate_smart_modular_script, render_template

TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}"

def get_telegram_creds():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT key, value FROM settings WHERE key IN ('telegram_bot_token', 'telegram_chat_id')")
    rows = cursor.fetchall()
    conn.close()
    creds = {row["key"]: row["value"] for row in rows}
    token = creds.get("telegram_bot_token", "").strip()
    chat_id = creds.get("telegram_chat_id", "").strip()
    return token, chat_id

async def send_lead_card(lead_id: int, token: str = None, chat_id: str = None) -> bool:
    """Sends an interactive lead card to the user's Telegram."""
    if not token or not chat_id:
        token, chat_id = get_telegram_creds()
    if not token or not chat_id:
        return False

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
    lead = cursor.fetchone()
    if not lead:
        conn.close()
        return False
    lead = dict(lead)

    # Get script
    cursor.execute("SELECT * FROM scripts WHERE is_default = 1 LIMIT 1")
    default_script = cursor.fetchone()
    conn.close()

    if default_script:
        message_script = render_template(default_script["content"], lead)
    else:
        message_script = generate_smart_modular_script(lead)

    # Time info
    time_info = get_lead_time_info(lead.get("timezone", "America/New_York"))

    # Escape HTML special chars for safe formatting
    b_name = lead.get('business_name', 'Business').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    city = (lead.get('city') or '').replace('&', '&amp;')
    country = (lead.get('country') or '').replace('&', '&amp;')
    niche = (lead.get('niche') or '').replace('&', '&amp;')
    issue = (lead.get('audit_issue') or '').replace('&', '&amp;')
    script_escaped = message_script.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

    text = (
        f"🎯 <b>Lead #{lead['id']}: {b_name}</b>\n"
        f"📍 <b>Location:</b> {city}, {country}\n"
        f"⏰ <b>Local Time:</b> {time_info['local_time']} ({time_info['badge_text']})\n"
        f"🏷 <b>Niche:</b> {niche}\n"
        f"🔍 <b>Audit Issue:</b> {issue}\n\n"
        f"📝 <b>Script (Tap code below to 1-click copy):</b>\n"
        f"<code>{script_escaped}</code>\n"
    )

    ig_handle = (lead.get("ig_handle") or "").lstrip("@").strip()
    direct_dm_url = f"https://ig.me/m/{ig_handle}" if ig_handle else ""

    inline_keyboard = []
    first_row = []
    if direct_dm_url:
        first_row.append({"text": "🚀 Open Instagram DM", "url": direct_dm_url})
    if lead.get("fb_page_url"):
        first_row.append({"text": "💬 FB Chat", "url": lead["fb_page_url"]})
    if lead.get("whatsapp_phone"):
        first_row.append({"text": "📞 WhatsApp", "url": f"https://wa.me/{lead['whatsapp_phone']}"})

    if first_row:
        inline_keyboard.append(first_row)

    # Action buttons for database sync
    action_row = [
        {"text": "✅ Sent", "callback_data": f"sent_{lead_id}"},
        {"text": "⏭ Skip", "callback_data": f"skip_{lead_id}"},
        {"text": "🔄 Follow", "callback_data": f"follow_{lead_id}"},
        {"text": "🗑 Delete", "callback_data": f"del_{lead_id}"}
    ]
    inline_keyboard.append(action_row)

    url = f"{TELEGRAM_API_BASE.format(token=token)}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": {"inline_keyboard": inline_keyboard}
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload)
            return resp.status_code == 200
    except Exception:
        return False

async def handle_telegram_callback(callback_query: dict, token: str) -> None:
    """Processes callback buttons when user taps Sent / Skip / Follow-up in Telegram."""
    data = callback_query.get("data", "")
    callback_id = callback_query.get("id")
    chat_id = callback_query.get("message", {}).get("chat", {}).get("id")

    parts = data.split("_")
    if len(parts) != 2:
        return

    action, lead_id_str = parts[0], parts[1]
    try:
        lead_id = int(lead_id_str)
    except ValueError:
        return

    conn = get_db_connection()
    cursor = conn.cursor()

    ack_text = ""
    if action == "sent":
        cursor.execute("""
            UPDATE leads 
            SET status = 'sent', last_contacted_at = datetime('now', 'localtime'), updated_at = datetime('now', 'localtime')
            WHERE id = ?
        """, (lead_id,))
        cursor.execute("INSERT INTO activity_logs (lead_id, action) VALUES (?, 'sent')", (lead_id,))
        # Update default script count
        cursor.execute("UPDATE scripts SET sent_count = sent_count + 1 WHERE is_default = 1")
        ack_text = "Marked as Sent! Loading next lead..."
    elif action == "skip":
        cursor.execute("""
            UPDATE leads 
            SET status = 'skipped', updated_at = datetime('now', 'localtime')
            WHERE id = ?
        """, (lead_id,))
        ack_text = "Skipped. Loading next lead..."
    elif action == "follow":
        cursor.execute("""
            UPDATE leads 
            SET status = 'follow_up', updated_at = datetime('now', 'localtime')
            WHERE id = ?
        """, (lead_id,))
        ack_text = "Flagged for follow-up! Loading next lead..."
    elif action in ("del", "delete"):
        cursor.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
        cursor.execute("DELETE FROM activity_logs WHERE lead_id = ?", (lead_id,))
        ack_text = "Lead permanently deleted. Loading next lead..."

    conn.commit()

    # Answer the callback query on Telegram
    async with httpx.AsyncClient(timeout=8.0) as client:
        await client.post(
            f"{TELEGRAM_API_BASE.format(token=token)}/answerCallbackQuery",
            json={"callback_query_id": callback_id, "text": ack_text}
        )

    # Automatically fetch and send the next active lead
    cursor.execute("""
        SELECT id FROM leads 
        WHERE status = 'new' OR status = 'queued'
        ORDER BY id ASC LIMIT 1
    """)
    next_lead = cursor.fetchone()
    conn.close()

    if next_lead:
        await send_lead_card(next_lead["id"], token=token, chat_id=str(chat_id))
    else:
        # Queue complete
        async with httpx.AsyncClient(timeout=8.0) as client:
            await client.post(
                f"{TELEGRAM_API_BASE.format(token=token)}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": "🎉 <b>Outstanding!</b> You've completed all queued leads for today. Great job!",
                    "parse_mode": "HTML"
                }
            )

async def test_telegram_connection(token: str, chat_id: str) -> dict:
    """Verifies bot token and sends a test ping."""
    url = f"{TELEGRAM_API_BASE.format(token=token)}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": "🚀 <b>Telegram Integration Connected Successfully!</b>\nYour local Lead Gen engine is ready to send mobile outreach cards.",
        "parse_mode": "HTML"
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                return {"success": True, "message": "Connection verified! Check your Telegram for the confirmation message."}
            else:
                return {"success": False, "message": f"Telegram API error: {resp.text}"}
    except Exception as e:
        return {"success": False, "message": f"Connection failed: {str(e)}"}
