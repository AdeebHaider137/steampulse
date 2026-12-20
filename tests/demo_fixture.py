"""End-to-end pipeline demo against the LOCAL FIXTURE (synthetic counts 111/222/333/444). NOT real Steam data."""
import json, os, tempfile
from steampulse import collector, config, db
from tests import fake_steam as fs
srv, base = fs.start()
path = os.path.join(tempfile.mkdtemp(), "fixture_demo.sqlite3")
conn = db.connect(path)
for i in range(3):
    collector.poll_once(conn, config.TRACKED_APPS, base, spacing_s=0, sleep=lambda s: None)
fs.State.mode = "500"; collector.poll_once(conn, config.TRACKED_APPS[:1], base, sleep=lambda s: None); fs.State.mode = "ok"
collector.poll_ranking(conn, base)
print("FIXTURE DATA - synthetic, not Steam. app 1465360 raw history:")
for r in db.history(conn, 1465360): print(" ", r)
print("coverage:", db.coverage(conn, 1465360))
print("observed peak:", json.dumps(db.observed_peak(conn, 1465360)))
print("hourly:", db.history(conn, 1465360, resolution="hour"))
print("collector_run rows:", [tuple(r) for r in conn.execute("SELECT apps_attempted,apps_ok,apps_failed,notes FROM collector_run")])
srv.shutdown()
