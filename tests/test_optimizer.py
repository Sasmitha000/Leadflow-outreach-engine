import random
from datetime import timezone

import pytest

import app.database as database
from app.services import optimizer


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "leads.db")
    database.init_db()
    conn = database.get_db_connection()
    conn.execute("DELETE FROM scripts")
    conn.execute("INSERT INTO scripts (id, name, category, content, is_default) VALUES (1,'Ad spend','MedSpa','a',1)")
    conn.execute("INSERT INTO scripts (id, name, category, content, is_default) VALUES (2,'DM friction','Retail','b',0)")
    conn.commit()
    yield conn
    conn.close()


def add_lead(conn, niche, country, tz, script_id, sent_at, replied, channel="instagram"):
    cur = conn.execute("INSERT INTO leads (business_name, niche, country, timezone, status) VALUES (?,?,?,?,?)",
                       ("B", niche, country, tz, "replied" if replied else "sent"))
    lid = cur.lastrowid
    conn.execute("INSERT INTO activity_logs (lead_id, script_id, action, channel, created_at) VALUES (?,?,?,?,?)",
                 (lid, script_id, "sent", channel, sent_at))
    if replied:
        conn.execute("INSERT INTO activity_logs (lead_id, script_id, action, channel) VALUES (?,?,?,?)",
                     (lid, script_id, "replied", channel))
    conn.commit()


def test_local_time_slot_converts_to_lead_timezone():
    # 20:00 in Colombo = 18:30 in Dubai (evening) = 14:30 in London (midday) in December
    colombo = optimizer.ZoneInfo("Asia/Colombo")
    assert optimizer.local_time_slot("2026-12-07 20:00:00", "Asia/Dubai", colombo) == "Evening (6-9)"
    assert optimizer.local_time_slot("2026-12-07 20:00:00", "Europe/London", colombo) == "Midday (12-3)"
    assert optimizer.local_time_slot("2026-12-07 20:00:00", "America/New_York", colombo) == "Morning (9-12)"
    assert optimizer.local_time_slot("garbage", "Asia/Dubai") == optimizer.OFF_HOURS


def test_small_samples_are_not_called_best(db):
    add_lead(db, "MedSpa", "AE", "Asia/Dubai", 1, "2026-12-07 15:00:00", True)
    add_lead(db, "MedSpa", "AE", "Asia/Dubai", 1, "2026-12-07 15:00:00", False)
    s = optimizer.summarize(optimizer.load_trials(db, timezone.utc))
    assert s["overall"] == {"sent": 2, "replies": 1, "rate": 50.0}
    assert s["dimensions"]["niche"]["best"] is None
    assert "not enough data" in optimizer.recommendations(s)[1]


def test_learns_best_template_niche_and_time(db):
    for i in range(12):   # template 1: 6/12 replies, Dubai evening
        add_lead(db, "MedSpa", "AE", "Asia/Dubai", 1, "2026-12-07 14:30:00", i % 2 == 0)
    for i in range(12):   # template 2: 1/12 replies, retail UK
        add_lead(db, "Retail", "GB", "Europe/London", 2, "2026-12-07 09:00:00", i == 0, channel="whatsapp")
    s = optimizer.summarize(optimizer.load_trials(db, timezone.utc))
    d = s["dimensions"]
    assert d["script"]["best"]["label"] == "Ad spend"
    assert d["niche"]["best"]["key"] == "MedSpa" and d["country"]["best"]["key"] == "AE"
    assert d["local_time"]["best"]["key"] == "Evening (6-9)"       # 14:30 UTC = 18:30 Dubai
    assert d["channel"]["best"]["key"] == "instagram"
    # smoothing pulls extreme rates towards the overall rate
    assert d["script"]["best"]["score"] < 50.0
    lead = {"niche": "MedSpa", "country": "AE"}
    assert optimizer.priority_boost(lead, s, "Evening (6-9)") > optimizer.priority_boost(lead, s, "Morning (9-12)")
    assert optimizer.priority_boost({"niche": "Retail", "country": "GB"}, s, "Morning (9-12)") < 0


def test_script_choice_warmup_then_thompson(db):
    scripts = [dict(r) for r in db.execute("SELECT id, name, category, is_default FROM scripts")]
    trials = optimizer.load_trials(db, timezone.utc)
    pick = optimizer.choose_script({"niche": "Retail"}, scripts, trials)
    assert pick["script_id"] == 1 and "Learning phase" in pick["reason"]
    for i in range(15):
        add_lead(db, "Other", "AE", "Asia/Dubai", 1, "2026-12-07 14:30:00", i < 8)
        add_lead(db, "Other", "AE", "Asia/Dubai", 2, "2026-12-07 14:30:00", i < 1)
    trials = optimizer.load_trials(db, timezone.utc)
    rng = random.Random(7)
    picks = [optimizer.choose_script({"niche": "Other"}, scripts, trials, rng)["script_id"] for _ in range(200)]
    assert picks.count(1) > 170 and picks.count(2) >= 1       # mostly the winner, still explores


def test_dispatcher_queue_and_pages_use_optimizer(db):
    db.execute("INSERT INTO leads (business_name, niche, country, timezone, status) VALUES ('New','MedSpa','AE','Asia/Dubai','new')")
    db.commit()
    from app.services.lead_service import get_dispatcher_queue
    q = get_dispatcher_queue(limit=5, mode="fresh")
    assert q[0]["optimizer"]["script_id"] == 1 and "boost" in q[0]["optimizer"]
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    data = c.get("/api/optimizer").json()
    assert data["success"] and len(data["recommendations"]) == 5
    assert "What Works" in c.get("/analytics").text
