"""HTTP access to Steam. Never fabricates a value: failures become typed statuses."""
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Optional, Tuple

from . import config, models
from .models import Reading


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class HttpResult:
    def __init__(self, http_status, body, latency_ms, error_kind, headers, retry_after_s):
        self.http_status = http_status
        self.body = body
        self.latency_ms = latency_ms
        self.error_kind = error_kind        # None | "timeout" | "network"
        self.headers = headers or {}
        self.retry_after_s = retry_after_s


def http_get(url: str, timeout: float = config.HTTP_TIMEOUT_S) -> HttpResult:
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"})
    t0 = time.monotonic()

    def ms():
        return int((time.monotonic() - t0) * 1000)

    def retry_after(h):
        v = h.get("Retry-After") if h else None
        try:
            return float(v) if v is not None else None
        except ValueError:
            return None

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            h = dict(resp.headers.items())
            return HttpResult(resp.status, body, ms(), None, h, retry_after(h))
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", errors="replace")
        except Exception:
            body = None
        h = dict(e.headers.items()) if e.headers else {}
        return HttpResult(e.code, body, ms(), None, h, retry_after(h))
    except (socket.timeout, TimeoutError):
        return HttpResult(None, None, ms(), "timeout", {}, None)
    except urllib.error.URLError as e:
        kind = "timeout" if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)) else "network"
        return HttpResult(None, str(e.reason), ms(), kind, {}, None)
    except Exception as e:  # last resort, still typed
        return HttpResult(None, repr(e), ms(), "network", {}, None)


def players_url(app_id: int, base: Optional[str] = None) -> str:
    base = base or config.STEAM_API_BASE
    return f"{base}/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid={int(app_id)}"


def parse_player_response(body: str) -> Tuple[str, Optional[int]]:
    """Return (status, count). Only result==1 with an integer player_count is OK."""
    try:
        data = json.loads(body)
        resp = data["response"]
    except (ValueError, KeyError, TypeError):
        return models.MALFORMED, None
    result = resp.get("result") if isinstance(resp, dict) else None
    if result != 1:
        return (models.NOT_FOUND, None) if result is not None else (models.MALFORMED, None)
    pc = resp.get("player_count")
    if isinstance(pc, bool) or not isinstance(pc, int) or pc < 0:
        return models.MALFORMED, None
    return models.OK, pc


def fetch_current_players(app_id: int, provenance: str = models.OWN_COLLECTED,
                          base: Optional[str] = None,
                          timeout: float = config.HTTP_TIMEOUT_S) -> Reading:
    observed_at = utc_now_iso()
    r = http_get(players_url(app_id, base), timeout)
    common = dict(app_id=app_id, observed_at=observed_at, provider_id=config.PROVIDER_PLAYERS,
                  provenance=provenance, latency_ms=r.latency_ms, http_status=r.http_status,
                  raw_payload=r.body, retry_after_s=r.retry_after_s)
    if r.error_kind == "timeout":
        return Reading(status=models.TIMEOUT, **common)
    if r.error_kind:
        return Reading(status=models.ERROR, **common)
    if r.http_status == 429:
        return Reading(status=models.RATE_LIMITED, **common)
    if r.http_status != 200:
        return Reading(status=models.ERROR, **common)
    status, count = parse_player_response(r.body or "")
    return Reading(status=status, player_count=count, **common)


def appdetails_url(app_id: int, cc: str = "in", base: Optional[str] = None) -> str:
    base = base or config.STEAM_STORE_BASE
    q = urllib.parse.urlencode({"appids": int(app_id), "cc": cc, "l": "english"})
    return f"{base}/api/appdetails?{q}"


def fetch_app_name(app_id: int, base: Optional[str] = None,
                   timeout: float = config.HTTP_TIMEOUT_S):
    """Return (name|None, status, HttpResult). Name only when Steam says success:true."""
    r = http_get(appdetails_url(app_id, base=base), timeout)
    if r.error_kind or r.http_status != 200:
        return None, ("TIMEOUT" if r.error_kind == "timeout" else
                      "RATE_LIMITED" if r.http_status == 429 else "ERROR"), r
    try:
        entry = json.loads(r.body)[str(app_id)]
        if entry.get("success") and isinstance(entry.get("data"), dict):
            return entry["data"].get("name"), "OK", r
        return None, "NOT_FOUND", r
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, "MALFORMED", r


def ranking_url(base: Optional[str] = None) -> str:
    base = base or config.STEAM_API_BASE
    return f"{base}/ISteamChartsService/GetMostPlayedGames/v1/"


def fetch_most_played(base: Optional[str] = None, timeout: float = config.HTTP_TIMEOUT_S):
    """Return (status, entries, HttpResult). Parsing is defensive; unknown shapes => MALFORMED.
    entries: list of dicts {rank, app_id, peak_in_game|None}."""
    r = http_get(ranking_url(base), timeout)
    if r.error_kind:
        return ("TIMEOUT" if r.error_kind == "timeout" else "ERROR"), [], r
    if r.http_status == 429:
        return "RATE_LIMITED", [], r
    if r.http_status != 200:
        return "ERROR", [], r
    try:
        ranks = json.loads(r.body)["response"]["ranks"]
        out = []
        for e in ranks:
            out.append({"rank": int(e["rank"]), "app_id": int(e["appid"]),
                        "peak_in_game": int(e["peak_in_game"]) if e.get("peak_in_game") is not None else None})
        if not out:
            return "MALFORMED", [], r
        return "OK", out, r
    except (ValueError, KeyError, TypeError):
        return "MALFORMED", [], r
