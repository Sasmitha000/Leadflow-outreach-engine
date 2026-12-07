import sqlite3
import os
from pathlib import Path
from datetime import datetime

DB_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DB_DIR / "leads.db"

def get_db_connection():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = get_db_connection()
    cursor = conn.cursor()

    # Leads table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        business_name TEXT NOT NULL,
        ig_handle TEXT,
        fb_page_url TEXT,
        whatsapp_phone TEXT,
        website_url TEXT,
        google_maps_url TEXT,
        linkedin_url TEXT,
        ad_link TEXT,
        has_active_ads INTEGER DEFAULT 1,
        country TEXT DEFAULT 'US',
        city TEXT,
        timezone TEXT DEFAULT 'America/New_York',
        niche TEXT DEFAULT 'MedSpa / Aesthetics',
        audit_issue TEXT DEFAULT 'Ad links to Linktree/WhatsApp instead of dedicated funnel',
        detected_cms TEXT DEFAULT 'None',
        status TEXT DEFAULT 'new',
        current_stage TEXT DEFAULT 'New Lead',
        final_outcome TEXT DEFAULT 'In Pipeline',
        preferred_channel TEXT DEFAULT 'instagram',
        deal_value REAL DEFAULT 0.0,
        script_used_id INTEGER,
        custom_notes TEXT,
        last_contacted_at TEXT,
        created_at TEXT DEFAULT (datetime('now', 'localtime')),
        updated_at TEXT DEFAULT (datetime('now', 'localtime'))
    );
    """)

    # Safe column migrations for existing databases
    cursor.execute("PRAGMA table_info(leads)")
    existing_cols = [col["name"] for col in cursor.fetchall()]
    if "current_stage" not in existing_cols:
        cursor.execute("ALTER TABLE leads ADD COLUMN current_stage TEXT DEFAULT 'New Lead'")
    if "final_outcome" not in existing_cols:
        cursor.execute("ALTER TABLE leads ADD COLUMN final_outcome TEXT DEFAULT 'In Pipeline'")
    if "preferred_channel" not in existing_cols:
        cursor.execute("ALTER TABLE leads ADD COLUMN preferred_channel TEXT DEFAULT 'instagram'")

    # Scripts table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS scripts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT DEFAULT 'General',
        content TEXT NOT NULL,
        is_default INTEGER DEFAULT 0,
        sent_count INTEGER DEFAULT 0,
        reply_count INTEGER DEFAULT 0,
        won_count INTEGER DEFAULT 0,
        revenue_generated REAL DEFAULT 0.0,
        created_at TEXT DEFAULT (datetime('now', 'localtime'))
    );
    """)

    # Settings table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    );
    """)

    # Activity log table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS activity_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER,
        script_id INTEGER,
        action TEXT NOT NULL,
        channel TEXT DEFAULT 'instagram',
        notes TEXT,
        created_at TEXT DEFAULT (datetime('now', 'localtime')),
        FOREIGN KEY (lead_id) REFERENCES leads (id) ON DELETE CASCADE,
        FOREIGN KEY (script_id) REFERENCES scripts (id) ON DELETE SET NULL
    );
    """)

    # Seed default settings if empty
    default_settings = [
        ("telegram_bot_token", ""),
        ("telegram_chat_id", ""),
        ("gemini_api_key", ""),
        ("daily_dm_target", "50"),
        ("my_agency_name", "Web Development & Funnel Systems"),
        ("auto_push_telegram", "false")
    ]
    for key, val in default_settings:
        cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, val))

    # Seed default high-converting scripts if scripts table is empty
    cursor.execute("SELECT COUNT(*) FROM scripts")
    if cursor.fetchone()[0] == 0:
        default_scripts = [
            (
                "Wasted Ad Spend (Linktree/WhatsApp)",
                "MedSpa & Aesthetics",
                "Hey {{business_name}} team! Saw your active Instagram ad for your {{ad_service}}. The creative looks great, but noticed the ad links to a Linktree/WhatsApp instead of a dedicated booking funnel. You're likely losing 30-40% of the paid clicks you're already funding. Put together a quick 30s video showing what a direct mobile booking page would look like for your offer—mind if I send it over?",
                1
            ),
            (
                "Retail & Boutique (DM-to-Order Friction)",
                "Retail & Boutiques",
                "Hey {{business_name}}! Love your new collection reel ads. Noticed customers have to DM back and forth for sizes and orders. With your current ad reach, a clean 1-click mobile checkout store would easily double your sales from those ads. Put together a quick mockup of how your shop would look on mobile—open to seeing it?",
                0
            ),
            (
                "Home Services Instant Quote Funnel",
                "High-Ticket Home Services",
                "Hey {{business_name}} team! Saw your sponsored ad in {{city}}. Checked out your mobile site—noticed there's no instant quote calculator or fast booking form, so customers are bouncing to competitors. Put together a quick 30s preview of a high-converting emergency quote page for {{business_name}}—mind if I share it?",
                0
            ),
            (
                "No Website in Bio / Ads",
                "General",
                "Hey {{business_name}} team! Came across your page and active ads. Noticed you don't have a dedicated website linked for clients to explore your pricing, work portfolio, and instant bookings. Built a quick demo concept for {{business_name}} to help turn profile visitors into booked clients—would you like to check it out?",
                0
            ),
            (
                "Follow-Up #1 (2 Days Later)",
                "Follow-up",
                "Hey {{business_name}}! Just following up on this in case it got buried under client DMs. Would you be open to that 30-second video demo?",
                0
            )
        ]
        cursor.executemany(
            "INSERT INTO scripts (name, category, content, is_default) VALUES (?, ?, ?, ?)",
            default_scripts
        )

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at", DB_PATH)
