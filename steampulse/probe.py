"""Endpoint verification probe. Run on a machine with internet:
    python -m steampulse.probe --out docs/verification
Statuses in the report are computed from what actually came back; nothing is hand-written."""
import argparse
import json
import os
import time
from datetime import datetime, timezone

from . import config, steam_client as sc


def _headers_of_interest(h):
    keep = {}
    for k, v in (h or {}).items():
        if k.lower().startswith(("x-ratelimit", "retry-after", "cache-control", "date", "server", "content-type", "age", "expires")):
            keep[k] = v
    return keep


def run_probe(api_base=None, store_base=None, burst=20, burst_spacing=0.5, repeat_reads=3, repeat_spacing=2.0,
              sleep=time.sleep):
    out = {"started_at": sc.utc_now_iso(), "api_base": api_base or config.STEAM_API_BASE,
           "store_base": store_base or config.STEAM_STORE_BASE, "apps": [], "checks": {}}
    # 1. App ID identity + 2. live counts
    for app in config.TRACKED_APPS:
        aid = app["app_id"]
        name, nstatus, nres = sc.fetch_app_name(aid, store_base)
        match = bool(name) and app["expected_name_contains"].lower() in name.lower()
        reads = []
        for i in range(repeat_reads):
            if i:
                sleep(repeat_spacing)
            rd = sc.fetch_current_players(aid, "LIVE_FETCH", api_base)
            reads.append({"observed_at": rd.observed_at, "status": rd.status, "player_count": rd.player_count,
                          "latency_ms": rd.latency_ms, "http_status": rd.http_status, "raw": rd.raw_payload})
        out["apps"].append({
            "app_id": aid, "expected_name_contains": app["expected_name_contains"], "note": app["note"],
            "store_status": nstatus, "store_http": nres.http_status, "store_name": name, "name_matches": match,
            "store_headers": _headers_of_interest(nres.headers), "readings": reads})
        sleep(1.0)
    # 3. invalid App ID
    bad = sc.fetch_current_players(999999999, "LIVE_FETCH", api_base)
    out["invalid_app"] = {"app_id": 999999999, "status": bad.status, "http_status": bad.http_status,
                          "player_count": bad.player_count, "raw": bad.raw_payload}
    # 4. cadence / throttling test on one app, stops at first non-OK
    aid = config.TRACKED_APPS[0]["app_id"]
    seq, stop_reason = [], None
    for i in range(burst):
        rd = sc.fetch_current_players(aid, "LIVE_FETCH", api_base)
        seq.append({"i": i, "status": rd.status, "http_status": rd.http_status, "latency_ms": rd.latency_ms})
        if rd.status != "OK":
            stop_reason = f"stopped at request {i+1}: {rd.status} (http {rd.http_status}, retry_after={rd.retry_after_s})"
            break
        sleep(burst_spacing)
    out["cadence_test"] = {"app_id": aid, "requested": burst, "spacing_s": burst_spacing,
                           "completed": len(seq), "stop_reason": stop_reason, "sequence": seq}
    # 5. ranking
    status, entries, rres = sc.fetch_most_played(api_base)
    out["ranking"] = {"status": status, "http_status": rres.http_status, "entries": len(entries),
                      "top5": entries[:5], "raw_head": (rres.body or "")[:2000],
                      "headers": _headers_of_interest(rres.headers)}
    # Mechanical verdicts
    def verdict(ok): return "VERIFIED" if ok else "NOT VERIFIED"
    out["checks"] = {
        "players_endpoint_no_key": verdict(all(r["status"] == "OK" for a in out["apps"] for r in a["readings"][:1])
                                             and all(a["readings"][0]["http_status"] == 200 for a in out["apps"])),
        "app_ids_match_store_names": verdict(all(a["name_matches"] for a in out["apps"])),
        "invalid_app_not_ok": verdict(out["invalid_app"]["status"] != "OK"),
        "cadence_test_clean": verdict(out["cadence_test"]["stop_reason"] is None),
        "ranking_endpoint_parsed": verdict(status == "OK"),
    }
    out["finished_at"] = sc.utc_now_iso()
    return out


def to_markdown(r):
    L = [f"# Verification run {r['started_at']}", "",
         f"API base: `{r['api_base']}`  Store base: `{r['store_base']}`", "", "## Verdicts (computed)", ""]
    for k, v in r["checks"].items():
        L.append(f"- {k}: **{v}**")
    L += ["", "## Apps", "", "| App ID | Store name | Name matches | Readings (status/count/latency ms) |", "|---|---|---|---|"]
    for a in r["apps"]:
        rd = "; ".join(f"{x['status']}/{x['player_count']}/{x['latency_ms']}" for x in a["readings"])
        L.append(f"| {a['app_id']} | {a['store_name']} | {a['name_matches']} | {rd} |")
    L += ["", "## Invalid App ID", "", f"`{json.dumps(r['invalid_app'])}`", "", "## Cadence test", "",
          f"completed {r['cadence_test']['completed']} of {r['cadence_test']['requested']} at "
          f"{r['cadence_test']['spacing_s']}s spacing. stop_reason: {r['cadence_test']['stop_reason']}", "",
          "## Ranking probe", "", f"status {r['ranking']['status']}, http {r['ranking']['http_status']}, "
          f"entries {r['ranking']['entries']}, top5 {r['ranking']['top5']}", ""]
    return "\n".join(L)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="docs/verification")
    p.add_argument("--burst", type=int, default=20)
    p.add_argument("--burst-spacing", type=float, default=0.5)
    a = p.parse_args(argv)
    res = run_probe(burst=a.burst, burst_spacing=a.burst_spacing)
    os.makedirs(a.out, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    with open(os.path.join(a.out, f"probe-{stamp}.json"), "w") as f:
        json.dump(res, f, indent=2)
    with open(os.path.join(a.out, f"probe-{stamp}.md"), "w") as f:
        f.write(to_markdown(res))
    print(to_markdown(res))


if __name__ == "__main__":
    main()
