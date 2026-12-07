"""Offline logic test: drives Engine.step() against a fake sheet. Never touches a real sheet.

    python tests/test_logic.py      (or: python setup.py test)
"""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import engine

tmp = tempfile.mkdtemp()
engine.STATE_F = os.path.join(tmp, "s.json"); engine.LOG_F = os.path.join(tmp, "l.jsonl")
engine.DEFAULT_SETTINGS.update({"cooldown_min": 30, "cooldown_max": 60, "fresh_minutes": 5.0,
                                "required_status": "Ready for review", "dry_run": False})

T = [1_000_000_000_000]
engine.now_ms = lambda: T[0]
MIN = 60000


class FakeSheet:
    """Newest row first, like the bridge returns. Mirrors the bridge's server-side checks."""
    def __init__(s): s.rows = []; s.ticks = []
    def add(s, jid, age_min, status="Ready for review", approved=False):
        s.rows.insert(0, {"id": jid, "postedAt": T[0] - int(age_min * MIN), "status": status, "approved": approved,
                          "title": "Row " + jid, "score": "8", "feed": "f", "bid": "$1", "url": "u"})
    def call(s, **p):
        rows = [dict(r, row=i + 2) for i, r in enumerate(s.rows)]
        if p["action"] == "peek":
            return {"ok": True, "now": T[0], "rows": rows, "meta": {"tab": "t", "newest": "top", "approvedColumn": "Y"}}
        hit = next((r for r in rows if r["id"] == p["id"]), None)
        if not hit: return {"ok": False, "error": "row not found among the newest rows"}
        if p.get("requireNewest") and rows[0]["id"] != hit["id"]: return {"ok": False, "error": "no longer newest"}
        if hit["approved"]: return {"ok": False, "error": "already ticked"}
        if p.get("requireStatus") and hit["status"] != p["requireStatus"]: return {"ok": False, "error": "status"}
        next(r for r in s.rows if r["id"] == p["id"])["approved"] = True; s.ticks.append(p["id"])
        return {"ok": True, "row": hit["row"], "verified": True}


F = FakeSheet(); e = engine.Engine(); e.call = F.call; e.notify = lambda *a: None
def step(): e.step(); return e.phase
fails = 0
def check(name, cond):
    global fails; print(("PASS " if cond else "FAIL ") + name); fails += (not cond)

F.add("A", 1); step(); check("startup: approves a fresh ready row", F.ticks == ["A"] and e.cooldown_until > T[0])
cd = (e.cooldown_until - T[0]) / MIN; check(f"rest is within 30-60 min ({cd:.1f})", 30 <= cd <= 60)
T[0] += 5 * MIN; F.add("B", 1); step(); check("no approval while resting", F.ticks == ["A"] and e.phase == "cooldown")
T[0] = e.cooldown_until + 1000; step(); check("row that aged out during rest is skipped", F.ticks == ["A"] and "B" in e.handled and e.phase == "watching")
step(); check("skipped row is not re-evaluated", F.ticks == ["A"])
T[0] += MIN; F.add("C", 2, status="Drafting"); step(); check("fresh but not ready -> waits", F.ticks == ["A"] and e.phase == "drafting")
T[0] += MIN; F.rows[0]["status"] = "Ready for review"; step(); check("approves the moment it becomes ready", F.ticks == ["A", "C"])
T[0] = e.cooldown_until + 1000; F.add("D", 4, status="Drafting"); step(); check("fresh not-ready -> waiting", e.phase == "drafting")
T[0] += 2 * MIN; step(); check("not ready before window closed -> skipped", "D" in e.handled and F.ticks == ["A", "C"])
T[0] += MIN; F.add("E", 1, status="Drafting"); step()
F.rows[0]["approved"] = True; step(); check("hand tick detected -> rest starts", e.phase == "cooldown" and "E" in e.handled and e.last_tick["by"] == "hand")
T[0] = e.cooldown_until + 1000; F.add("G", 1, approved=True); step(); check("already-ticked newest row skipped", F.ticks == ["A", "C"] and "G" in e.handled)
T[0] += MIN; F.add("H", 1); F.add("I", 0.5); step(); check("only the newest row is approved", F.ticks == ["A", "C", "I"])
T[0] = e.cooldown_until + 1000; e.paused = True; F.add("J", 1); step(); check("paused -> no approval", F.ticks[-1] == "I" and e.phase == "paused")
e.paused = False; step(); check("resume -> approves", F.ticks[-1] == "J")
T[0] = e.cooldown_until + 1000; e.settings["dry_run"] = True; F.add("K", 1); step(); check("dry run never writes", F.ticks[-1] == "J" and "K" in e.handled)
e.settings["dry_run"] = False
e.save(); e2 = engine.Engine(); check("rest period + memory survive a restart", e2.cooldown_until == e.cooldown_until and "K" in e2.handled)
T[0] = e.cooldown_until + 1000; F.add("L", 5.1); step(); check("5.1 min old -> skipped", F.ticks[-1] == "J")
T[0] += 1000; F.add("M", 4.9); step(); check("4.9 min old -> approved", F.ticks[-1] == "M")
T[0] = e.cooldown_until + 1000; e.settings["required_status"] = ""; F.add("N", 1, status="anything"); step(); check("blank required status accepts any", F.ticks[-1] == "N")
print("\nALL PASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
