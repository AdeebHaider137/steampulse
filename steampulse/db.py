"""SQLite store (dev). Schema mirrors DATABASE_DESIGN.md; PostgreSQL port is mechanical."""
import sqlite3
from typing import Optional

from . import models
from .models import Reading

SCHEMA = """
CREATE TABLE IF NOT EXISTS app (
  app_id INTEGER PRIMARY KEY, name TEXT, name_checked_at TEXT, tracked INTEGER NOT NULL DEFAULT 0, note TEXT);
CREATE TABLE IF NOT EXISTS player_reading (
  app_id INTEGER NOT NULL REFERENCES app(app_id),
  observed_at TEXT NOT NULL,
  player_count INTEGER,
  status TEXT NOT NULL CHECK (status IN ('OK','NOT_FOUND','RATE_LIMITED','ERROR','TIMEOUT','MALFORMED')),
  provider_id TEXT NOT NULL,
  provenance TEXT NOT NULL CHECK (provenance IN ('OWN_COLLECTED','LIVE_FETCH','PROVIDER_HISTORICAL','DERIVED')),
  latency_ms INTEGER, http_status INTEGER, raw_payload TEXT,
  PRIMARY KEY (app_id, observed_at, provider_id),
  CHECK ((status = 'OK') = (player_count IS NOT NULL)),
  CHECK (player_count IS NULL OR player_count >= 0));
CREATE INDEX IF NOT EXISTS idx_reading_app_time ON player_reading(app_id, observed_at DESC);
CREATE TABLE IF NOT EXISTS collector_run (
  run_id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL, finished_at TEXT,
  apps_attempted INTEGER, apps_ok INTEGER, apps_failed INTEGER, notes TEXT);
CREATE TABLE IF NOT EXISTS ranking_fetch (
  fetch_id INTEGER PRIMARY KEY AUTOINCREMENT, fetched_at TEXT NOT NULL, status TEXT NOT NULL,
  provider_id TEXT NOT NULL, provenance TEXT NOT NULL, http_status INTEGER, raw_payload TEXT);
CREATE TABLE IF NOT EXISTS ranking_entry (
  fetch_id INTEGER NOT NULL REFERENCES ranking_fetch(fetch_id), rank INTEGER NOT NULL,
  app_id INTEGER NOT NULL, peak_in_game INTEGER, PRIMARY KEY (fetch_id, rank));
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    if path != ":memory:":
        conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def upsert_app(conn, app_id: int, name: Optional[str] = None, checked_at: Optional[str] = None,
               tracked: bool = False, note: Optional[str] = None):
    conn.execute(
        "INSERT INTO app(app_id,name,name_checked_at,tracked,note) VALUES(?,?,?,?,?) "
        "ON CONFLICT(app_id) DO UPDATE SET name=COALESCE(excluded.name,name), "
        "name_checked_at=COALESCE(excluded.name_checked_at,name_checked_at), "
        "tracked=MAX(tracked,excluded.tracked), note=COALESCE(excluded.note,note)",
        (app_id, name, checked_at, int(tracked), note))
    conn.commit()


def insert_reading(conn, r: Reading):
    conn.execute(
        "INSERT INTO player_reading(app_id,observed_at,player_count,status,provider_id,provenance,"
        "latency_ms,http_status,raw_payload) VALUES(?,?,?,?,?,?,?,?,?)",
        (r.app_id, r.observed_at, r.player_count, r.status, r.provider_id, r.provenance,
         r.latency_ms, r.http_status, r.raw_payload))
    conn.commit()


def latest_reading(conn, app_id: int):
    return conn.execute("SELECT * FROM player_reading WHERE app_id=? ORDER BY observed_at DESC LIMIT 1",
                        (app_id,)).fetchone()


def history(conn, app_id: int, since: Optional[str] = None, until: Optional[str] = None,
            resolution: str = "raw"):
    """raw: every stored attempt (failures included, count NULL). hour: OK readings only, DERIVED."""
    since = since or "0000"
    until = until or "9999"
    if resolution == "raw":
        rows = conn.execute(
            "SELECT observed_at, player_count, status, provider_id, provenance FROM player_reading "
            "WHERE app_id=? AND observed_at>=? AND observed_at<=? ORDER BY observed_at", (app_id, since, until))
        return [dict(r) for r in rows]
    if resolution == "hour":
        rows = conn.execute(
            "SELECT substr(observed_at,1,13)||':00:00Z' AS bucket_start, "
            "ROUND(AVG(player_count),2) AS avg_players, MAX(player_count) AS peak_players, "
            "MIN(player_count) AS min_players, COUNT(*) AS ok_samples "
            "FROM player_reading WHERE app_id=? AND status='OK' AND observed_at>=? AND observed_at<=? "
            "GROUP BY bucket_start ORDER BY bucket_start", (app_id, since, until))
        return [dict(r, provenance=models.DERIVED) for r in rows]
    raise ValueError("resolution must be 'raw' or 'hour'")


def observed_peak(conn, app_id: int):
    """Highest OK reading WE observed. Not the true all-time peak; caller must label it."""
    row = conn.execute(
        "SELECT MAX(player_count) AS peak, COUNT(*) AS ok_samples, MIN(observed_at) AS first_ok_at "
        "FROM player_reading WHERE app_id=? AND status='OK'", (app_id,)).fetchone()
    if not row or row["ok_samples"] == 0:
        return None
    at = conn.execute("SELECT observed_at FROM player_reading WHERE app_id=? AND status='OK' "
                      "AND player_count=? ORDER BY observed_at LIMIT 1", (app_id, row["peak"])).fetchone()
    return {"peak_players": row["peak"], "peak_observed_at": at["observed_at"],
            "ok_samples": row["ok_samples"], "observed_since": row["first_ok_at"],
            "label": "Highest value observed by SteamPulse since collection began; not an all-time record.",
            "provenance": models.DERIVED}


def coverage(conn, app_id: int):
    rows = conn.execute("SELECT status, COUNT(*) AS n FROM player_reading WHERE app_id=? GROUP BY status",
                        (app_id,)).fetchall()
    return {r["status"]: r["n"] for r in rows}


def record_ranking(conn, fetched_at, status, provider_id, http_status, raw, entries):
    cur = conn.execute(
        "INSERT INTO ranking_fetch(fetched_at,status,provider_id,provenance,http_status,raw_payload) "
        "VALUES(?,?,?,?,?,?)", (fetched_at, status, provider_id, models.OWN_COLLECTED, http_status, raw))
    fid = cur.lastrowid
    for e in entries:
        # ranking may reference apps we have not seen; keep the integer id, no FK to app
        conn.execute("INSERT INTO ranking_entry(fetch_id,rank,app_id,peak_in_game) VALUES(?,?,?,?)",
                     (fid, e["rank"], e["app_id"], e["peak_in_game"]))
    conn.commit()
    return fid
