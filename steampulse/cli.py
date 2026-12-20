"""python -m steampulse.cli collect --once | --loop ; history APP_ID ; peak APP_ID ; coverage APP_ID"""
import argparse
import json
import os

from . import collector, config, db


def main(argv=None):
    p = argparse.ArgumentParser(prog="steampulse")
    p.add_argument("--db", default=os.environ.get("STEAMPULSE_DB", "steampulse.sqlite3"))
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--once", action="store_true")
    c.add_argument("--loop", action="store_true")
    c.add_argument("--ranking", action="store_true", help="also fetch the most-played ranking once")
    h = sub.add_parser("history"); h.add_argument("app_id", type=int)
    h.add_argument("--resolution", default="raw", choices=["raw", "hour"]); h.add_argument("--since"); h.add_argument("--until")
    pk = sub.add_parser("peak"); pk.add_argument("app_id", type=int)
    cv = sub.add_parser("coverage"); cv.add_argument("app_id", type=int)
    a = p.parse_args(argv)
    conn = db.connect(a.db)
    if a.cmd == "collect":
        if a.ranking:
            print(json.dumps(collector.poll_ranking(conn)))
        if a.once or not a.loop:
            print(json.dumps(collector.poll_once(conn, config.TRACKED_APPS)))
        else:
            collector.run_forever(conn, config.TRACKED_APPS)
    elif a.cmd == "history":
        print(json.dumps(db.history(conn, a.app_id, a.since, a.until, a.resolution), indent=2))
    elif a.cmd == "peak":
        print(json.dumps(db.observed_peak(conn, a.app_id), indent=2))
    elif a.cmd == "coverage":
        print(json.dumps(db.coverage(conn, a.app_id), indent=2))


if __name__ == "__main__":
    main()
