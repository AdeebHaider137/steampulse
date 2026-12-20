"""FastAPI layer. NOT executed in the planning sandbox (FastAPI not installed, no network).
Run: pip install fastapi uvicorn ; STEAMPULSE_DB=steampulse.sqlite3 uvicorn steampulse.api:app"""
import os
from typing import Optional

from fastapi import FastAPI, HTTPException, Query

from . import db

app = FastAPI(title="SteamPulse API", version="0.1.0")
_DB = os.environ.get("STEAMPULSE_DB", "steampulse.sqlite3")


def _conn():
    return db.connect(_DB)


@app.get("/v1/health")
def health():
    c = _conn()
    run = c.execute("SELECT * FROM collector_run ORDER BY run_id DESC LIMIT 1").fetchone()
    return {"status": "ok", "last_collector_run": dict(run) if run else None}


@app.get("/v1/games")
def games():
    c = _conn()
    return [dict(r) for r in c.execute("SELECT app_id,name,note,tracked FROM app ORDER BY app_id")]


@app.get("/v1/games/{app_id}/players/current")
def current(app_id: int):
    r = db.latest_reading(_conn(), app_id)
    if r is None:
        raise HTTPException(404, "no readings stored for this app")
    d = dict(r); d.pop("raw_payload", None)
    return d   # status may be non-OK, in which case player_count is null (never 0)


@app.get("/v1/games/{app_id}/players/history")
def hist(app_id: int, since: Optional[str] = None, until: Optional[str] = None,
         resolution: str = Query("raw", pattern="^(raw|hour)$")):
    return db.history(_conn(), app_id, since, until, resolution)


@app.get("/v1/games/{app_id}/players/peaks")
def peaks(app_id: int):
    p = db.observed_peak(_conn(), app_id)
    if p is None:
        raise HTTPException(404, "no OK readings stored for this app")
    return p


@app.get("/v1/games/{app_id}/players/coverage")
def cov(app_id: int):
    return db.coverage(_conn(), app_id)


@app.get("/v1/charts/top")
def top(limit: int = 25):
    c = _conn()
    f = c.execute("SELECT * FROM ranking_fetch WHERE status='OK' ORDER BY fetch_id DESC LIMIT 1").fetchone()
    if f is None:
        raise HTTPException(404, "no successful ranking fetch stored yet")
    rows = c.execute("SELECT rank,app_id,peak_in_game FROM ranking_entry WHERE fetch_id=? ORDER BY rank LIMIT ?",
                     (f["fetch_id"], limit)).fetchall()
    return {"fetched_at": f["fetched_at"], "provider": f["provider_id"], "provenance": f["provenance"],
            "entries": [dict(r) for r in rows]}
