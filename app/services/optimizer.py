"""Outreach optimizer: learns from your own send/reply history which message template, niche,
country, channel and local send time work best, and feeds that back into the dispatcher.

How it decides
- Every lead with a "sent" activity is one trial; it counts as a reply if the lead later reached
  replied / call_booked / proposal_sent / closed_won.
- Rates are smoothed towards your overall reply rate (a Beta prior worth PRIOR_STRENGTH sends), so
  one lucky reply out of two sends does not look like a 50% winner.
- A group is only called "best" once it has at least MIN_SENDS sends; below that the dashboard says
  "not enough data" instead of pretending.
- Template choice uses Thompson sampling: mostly the template that is winning, sometimes another
  one, so new templates still get tested. Until WARMUP_SENDS tracked sends exist, your default
  template is used.
"""
import random
from datetime import datetime
from zoneinfo import ZoneInfo

from app.database import get_db_connection

POSITIVE = ("replied", "call_booked", "proposal_sent", "closed_won")
MIN_SENDS = 10
PRIOR_STRENGTH = 5
WARMUP_SENDS = 20
TIME_SLOTS = [(9, 12, "Morning (9-12)"), (12, 15, "Midday (12-3)"), (15, 18, "Afternoon (3-6)"),
              (18, 21, "Evening (6-9)")]
OFF_HOURS = "Off-hours"
DIMENSIONS = ("script", "niche", "country", "channel", "local_time")


def local_time_slot(sent_at: str, lead_tz: str, sender_tz=None) -> str:
    """activity_logs stores the sender's local time; convert it to the lead's local time slot."""
    try:
        sent = datetime.fromisoformat(sent_at)
        sender_tz = sender_tz or datetime.now().astimezone().tzinfo
        local = sent.replace(tzinfo=sender_tz).astimezone(ZoneInfo(lead_tz or "UTC"))
    except (ValueError, TypeError, KeyError):
        return OFF_HOURS
    for start, end, label in TIME_SLOTS:
        if start <= local.hour < end:
            return label
    return OFF_HOURS


def load_trials(conn=None, sender_tz=None) -> list:
    own = conn is None
    conn = conn or get_db_connection()
    rows = conn.execute("""
        SELECT l.id, l.niche, l.country, l.timezone, l.status,
               s.created_at AS sent_at, s.script_id, s.channel, sc.name AS script_name
        FROM leads l
        JOIN activity_logs s ON s.id = (SELECT MIN(id) FROM activity_logs
                                        WHERE lead_id = l.id AND action = 'sent')
        LEFT JOIN scripts sc ON sc.id = s.script_id
    """).fetchall()
    replied_ids = {r[0] for r in conn.execute(
        f"SELECT DISTINCT lead_id FROM activity_logs WHERE action IN ({','.join('?' * len(POSITIVE))})",
        POSITIVE).fetchall()}
    if own:
        conn.close()
    trials = []
    for r in rows:
        r = dict(r)
        trials.append({
            "lead_id": r["id"],
            "replied": r["id"] in replied_ids or r["status"] in POSITIVE,
            "script": f"{r['script_id']}|{r['script_name']}" if r["script_id"] else "none|Smart modular (untracked)",
            "niche": r["niche"] or "Unknown",
            "country": r["country"] or "Unknown",
            "channel": r["channel"] or "instagram",
            "local_time": local_time_slot(r["sent_at"], r["timezone"], sender_tz),
        })
    return trials


def summarize(trials: list) -> dict:
    sent = len(trials)
    replies = sum(t["replied"] for t in trials)
    overall = replies / sent if sent else 0.0
    out = {"overall": {"sent": sent, "replies": replies, "rate": round(overall * 100, 1)},
           "min_sends": MIN_SENDS, "dimensions": {}}
    for dim in DIMENSIONS:
        groups = {}
        for t in trials:
            g = groups.setdefault(t[dim], [0, 0])
            g[0] += 1
            g[1] += t["replied"]
        rows = []
        for key, (n, k) in groups.items():
            smoothed = (k + PRIOR_STRENGTH * overall) / (n + PRIOR_STRENGTH) if (n + PRIOR_STRENGTH) else 0
            label = key.split("|", 1)[1] if dim == "script" else key
            rows.append({"key": key, "label": label, "sent": n, "replies": k,
                         "rate": round(100 * k / n, 1) if n else 0.0,
                         "score": round(100 * smoothed, 1), "enough_data": n >= MIN_SENDS})
        rows.sort(key=lambda r: (r["enough_data"], r["score"], r["sent"]), reverse=True)
        best = next((r for r in rows if r["enough_data"]), None)
        out["dimensions"][dim] = {"rows": rows, "best": best}
    return out


def recommendations(summary: dict) -> list:
    names = {"script": "Message template", "niche": "Niche", "country": "Country", "channel": "Channel",
             "local_time": "Send time (lead's local time)"}
    recs = []
    for dim, data in summary["dimensions"].items():
        best = data["best"]
        if best:
            recs.append(f"{names[dim]}: {best['label']} ({best['replies']}/{best['sent']} replied, "
                        f"score {best['score']}%)")
        else:
            most = max((r["sent"] for r in data["rows"]), default=0)
            recs.append(f"{names[dim]}: not enough data yet ({most}/{MIN_SENDS} sends in the largest group)")
    return recs


def choose_script(lead: dict, scripts: list, trials: list, rng=None) -> dict:
    """Thompson sampling over message templates, preferring templates for the lead's niche."""
    rng = rng or random.Random()
    if not scripts:
        return {"script_id": None, "reason": "No templates saved; using the smart modular script."}
    tracked = [t for t in trials if not t["script"].startswith("none|")]
    default = next((s for s in scripts if s.get("is_default")), scripts[0])
    if len(tracked) < WARMUP_SENDS:
        return {"script_id": default["id"],
                "reason": f"Learning phase ({len(tracked)}/{WARMUP_SENDS} tracked sends): using your default template."}
    niche = (lead.get("niche") or "").lower()
    pool = [s for s in scripts if niche and niche.split()[0] in (s.get("category") or "").lower()] or scripts
    stats = {}
    for t in tracked:
        sid = int(t["script"].split("|", 1)[0])
        n, k = stats.get(sid, (0, 0))
        stats[sid] = (n + 1, k + t["replied"])
    draws = []
    for s in pool:
        n, k = stats.get(s["id"], (0, 0))
        draws.append((rng.betavariate(1 + k, 1 + n - k), s, n, k))
    _, pick, n, k = max(draws, key=lambda d: d[0])
    return {"script_id": pick["id"],
            "reason": f"Optimizer pick: '{pick['name']}' ({k}/{n} replied so far). Mostly the winner, sometimes a test."}


def priority_boost(lead: dict, summary: dict, now_slot: str) -> float:
    """0-30 extra priority: leads in niches/countries that reply more, contacted at their best local time."""
    overall = summary["overall"]["rate"] or 0.0
    boost = 0.0
    for dim, weight in (("niche", 10), ("country", 10)):
        row = next((r for r in summary["dimensions"][dim]["rows"] if r["key"] == (lead.get(dim) or "Unknown")), None)
        if row and row["enough_data"] and overall:
            boost += max(-weight, min(weight, weight * (row["score"] - overall) / overall))
    best_time = summary["dimensions"]["local_time"]["best"]
    if best_time and best_time["key"] == now_slot:
        boost += 10
    return round(boost, 1)


def current_slot_for(lead_tz: str) -> str:
    return local_time_slot(datetime.now().isoformat(timespec="seconds"), lead_tz)
