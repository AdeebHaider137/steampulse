"""Polling collector. One reading per tracked app per cycle; failures are stored as gaps."""
import random
import time
from typing import Callable, List, Optional

from . import config, db, models, steam_client
from .steam_client import utc_now_iso


def poll_once(conn, apps: List[dict], base: Optional[str] = None,
              spacing_s: float = config.MIN_SPACING_S,
              sleep: Callable[[float], None] = time.sleep) -> dict:
    started = utc_now_iso()
    attempted = ok = failed = 0
    notes = []
    rate_limit_wait = 0.0
    for i, app in enumerate(apps):
        db.upsert_app(conn, app["app_id"], tracked=True, note=app.get("note"))
        if i > 0:
            sleep(spacing_s)
        r = steam_client.fetch_current_players(app["app_id"], models.OWN_COLLECTED, base)
        db.insert_reading(conn, r)
        attempted += 1
        if r.status == models.OK:
            ok += 1
        else:
            failed += 1
            notes.append(f"{app['app_id']}:{r.status}")
        if r.status == models.RATE_LIMITED:
            rate_limit_wait = r.retry_after_s or 60.0
            notes.append(f"aborted cycle early after RATE_LIMITED; retry_after={rate_limit_wait}s")
            break
    conn.execute("INSERT INTO collector_run(started_at,finished_at,apps_attempted,apps_ok,apps_failed,notes) "
                 "VALUES(?,?,?,?,?,?)", (started, utc_now_iso(), attempted, ok, failed, "; ".join(notes) or None))
    conn.commit()
    return {"attempted": attempted, "ok": ok, "failed": failed, "rate_limit_wait_s": rate_limit_wait,
            "notes": notes}


def next_delay(result: dict, consecutive_bad_cycles: int, interval_s: float = config.POLL_INTERVAL_S) -> float:
    """Normal interval with jitter; exponential backoff when a whole cycle failed or was rate limited."""
    if result["rate_limit_wait_s"]:
        return min(max(result["rate_limit_wait_s"], interval_s), config.BACKOFF_MAX_S)
    if consecutive_bad_cycles:
        return min(interval_s * (2 ** consecutive_bad_cycles), config.BACKOFF_MAX_S)
    jitter = interval_s * config.JITTER_FRACTION
    return interval_s + random.uniform(-jitter, jitter)


def run_forever(conn, apps, base=None, interval_s=config.POLL_INTERVAL_S, max_cycles=None, log=print):
    bad = 0
    cycles = 0
    while True:
        res = poll_once(conn, apps, base)
        log(f"[{utc_now_iso()}] cycle: {res}")
        bad = bad + 1 if res["ok"] == 0 else 0
        cycles += 1
        if max_cycles and cycles >= max_cycles:
            return
        time.sleep(next_delay(res, bad, interval_s))


def poll_ranking(conn, base: Optional[str] = None):
    status, entries, r = steam_client.fetch_most_played(base)
    fid = db.record_ranking(conn, steam_client.utc_now_iso(), status, config.PROVIDER_RANKING,
                            r.http_status, r.body, entries)
    return {"fetch_id": fid, "status": status, "entries": len(entries)}
