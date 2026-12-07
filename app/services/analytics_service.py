from datetime import date
from app.database import get_db_connection

def get_analytics_summary() -> dict:
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get target
    cursor.execute("SELECT value FROM settings WHERE key = 'daily_dm_target'")
    target_row = cursor.fetchone()
    daily_target = int(target_row["value"]) if target_row else 50

    # Total leads count
    cursor.execute("SELECT COUNT(*) FROM leads")
    total_leads = cursor.fetchone()[0]

    # Status counts
    cursor.execute("""
        SELECT status, COUNT(*) as count 
        FROM leads 
        GROUP BY status
    """)
    status_rows = cursor.fetchall()
    status_counts = {r["status"]: r["count"] for r in status_rows}

    new_count = status_counts.get("new", 0) + status_counts.get("queued", 0)
    sent_count = status_counts.get("sent", 0)
    replied_count = status_counts.get("replied", 0)
    call_booked_count = status_counts.get("call_booked", 0)
    proposal_sent_count = status_counts.get("proposal_sent", 0)
    closed_won_count = status_counts.get("closed_won", 0)
    skipped_count = status_counts.get("skipped", 0)

    # Sent today
    cursor.execute("""
        SELECT COUNT(*) FROM activity_logs 
        WHERE action = 'sent' AND date(created_at) = date('now', 'localtime')
    """)
    sent_today = cursor.fetchone()[0]

    # Revenue won
    cursor.execute("SELECT SUM(deal_value) FROM leads WHERE status = 'closed_won'")
    rev_row = cursor.fetchone()[0]
    total_revenue = float(rev_row) if rev_row else 0.0

    # Rates
    total_contacted = sent_count + replied_count + call_booked_count + proposal_sent_count + closed_won_count
    reply_rate = round((replied_count + call_booked_count + proposal_sent_count + closed_won_count) / max(total_contacted, 1) * 100, 1)
    call_rate = round((call_booked_count + proposal_sent_count + closed_won_count) / max(total_contacted, 1) * 100, 1)
    close_rate = round(closed_won_count / max(total_contacted, 1) * 100, 1)

    # Niche performance
    cursor.execute("""
        SELECT 
            niche,
            COUNT(*) as total,
            SUM(CASE WHEN status IN ('replied', 'call_booked', 'proposal_sent', 'closed_won') THEN 1 ELSE 0 END) as replies,
            SUM(CASE WHEN status = 'closed_won' THEN 1 ELSE 0 END) as won,
            SUM(CASE WHEN status = 'closed_won' THEN deal_value ELSE 0 END) as revenue
        FROM leads
        GROUP BY niche
        ORDER BY total DESC
    """)
    niche_rows = cursor.fetchall()
    niche_stats = []
    for r in niche_rows:
        tot = r["total"]
        rep = r["replies"]
        won = r["won"]
        rev = float(r["revenue"]) if r["revenue"] else 0.0
        niche_stats.append({
            "niche": r["niche"] or "General",
            "total": tot,
            "replies": rep,
            "won": won,
            "reply_rate": round((rep / max(tot, 1)) * 100, 1),
            "revenue": rev
        })

    # Country performance
    cursor.execute("""
        SELECT 
            country,
            COUNT(*) as total,
            SUM(CASE WHEN status IN ('replied', 'call_booked', 'proposal_sent', 'closed_won') THEN 1 ELSE 0 END) as replies,
            SUM(CASE WHEN status = 'closed_won' THEN 1 ELSE 0 END) as won,
            SUM(CASE WHEN status = 'closed_won' THEN deal_value ELSE 0 END) as revenue
        FROM leads
        GROUP BY country
        ORDER BY total DESC
    """)
    country_rows = cursor.fetchall()
    country_stats = []
    for r in country_rows:
        country_stats.append({
            "country": r["country"] or "Unknown",
            "total": r["total"],
            "replies": r["replies"],
            "won": r["won"],
            "revenue": float(r["revenue"]) if r["revenue"] else 0.0
        })

    # Scripts Leaderboard
    cursor.execute("""
        SELECT id, name, category, sent_count, reply_count, won_count, revenue_generated
        FROM scripts
        ORDER BY reply_count DESC, sent_count DESC
    """)
    script_rows = cursor.fetchall()
    scripts_stats = []
    for s in script_rows:
        s_sent = s["sent_count"]
        s_rep = s["reply_count"]
        rate = round((s_rep / max(s_sent, 1)) * 100, 1)
        scripts_stats.append({
            "id": s["id"],
            "name": s["name"],
            "category": s["category"],
            "sent_count": s_sent,
            "reply_count": s_rep,
            "won_count": s["won_count"],
            "reply_rate": rate,
            "revenue": float(s["revenue_generated"])
        })

    conn.close()

    return {
        "daily_target": daily_target,
        "sent_today": sent_today,
        "today_progress_pct": min(round((sent_today / max(daily_target, 1)) * 100, 1), 100),
        "total_leads": total_leads,
        "new_count": new_count,
        "sent_count": sent_count,
        "replied_count": replied_count,
        "call_booked_count": call_booked_count,
        "closed_won_count": closed_won_count,
        "skipped_count": skipped_count,
        "total_revenue": total_revenue,
        "reply_rate": reply_rate,
        "call_rate": call_rate,
        "close_rate": close_rate,
        "niche_stats": niche_stats,
        "country_stats": country_stats,
        "scripts_stats": scripts_stats
    }
