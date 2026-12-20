import json
import os
import sqlite3
import tempfile
import unittest

from steampulse import collector, config, db, models, probe, steam_client as sc
from tests import fake_steam as fs


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.base = fs.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        fs.State.mode = "ok"; fs.State.ranking_mode = "ok"
        self.tmp = tempfile.mkdtemp()
        self.conn = db.connect(os.path.join(self.tmp, "t.sqlite3"))


class TestParsing(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(sc.parse_player_response('{"response":{"player_count":5,"result":1}}'), ("OK", 5))

    def test_zero_players_is_a_real_ok_value(self):
        self.assertEqual(sc.parse_player_response('{"response":{"player_count":0,"result":1}}'), ("OK", 0))

    def test_bad_shapes_never_ok(self):
        for body in ["", "x", "{}", '{"response":{}}', '{"response":{"result":1}}',
                     '{"response":{"result":1,"player_count":"7"}}',
                     '{"response":{"result":1,"player_count":true}}',
                     '{"response":{"result":1,"player_count":-1}}']:
            s, c = sc.parse_player_response(body)
            self.assertNotEqual(s, "OK", body); self.assertIsNone(c)

    def test_non_one_result_is_not_found(self):
        self.assertEqual(sc.parse_player_response('{"response":{"result":42}}'), ("NOT_FOUND", None))


class TestClient(Base):
    def test_success_over_http(self):
        r = sc.fetch_current_players(1465360, base=self.base)
        self.assertEqual((r.status, r.player_count, r.http_status), ("OK", 111, 200))
        self.assertEqual(r.provenance, "OWN_COLLECTED"); self.assertIsNotNone(r.latency_ms)

    def test_unknown_app(self):
        r = sc.fetch_current_players(5, base=self.base)
        self.assertEqual((r.status, r.player_count), ("NOT_FOUND", None))

    def test_rate_limited_captures_retry_after(self):
        fs.State.mode = "429"
        r = sc.fetch_current_players(1465360, base=self.base)
        self.assertEqual((r.status, r.player_count, r.retry_after_s), ("RATE_LIMITED", None, 7.0))

    def test_server_error(self):
        fs.State.mode = "500"
        r = sc.fetch_current_players(1465360, base=self.base)
        self.assertEqual((r.status, r.player_count), ("ERROR", None))

    def test_timeout(self):
        fs.State.mode = "slow"
        r = sc.fetch_current_players(1465360, base=self.base, timeout=0.5)
        self.assertEqual((r.status, r.player_count), ("TIMEOUT", None))

    def test_malformed_and_missing_field_and_negative(self):
        for m in ("badjson", "missingfield", "neg"):
            fs.State.mode = m
            r = sc.fetch_current_players(1465360, base=self.base)
            self.assertEqual(r.status, "MALFORMED", m); self.assertIsNone(r.player_count)
            self.assertIsNotNone(r.raw_payload)

    def test_network_failure_connection_refused(self):
        r = sc.fetch_current_players(1465360, base="http://127.0.0.1:1", timeout=1)
        self.assertEqual((r.status, r.player_count), ("ERROR", None))

    def test_app_name_lookup(self):
        name, st, _ = sc.fetch_app_name(1091500, base=self.base)
        self.assertEqual((name, st), ("Cyberpunk 2077", "OK"))
        name, st, _ = sc.fetch_app_name(5, base=self.base)
        self.assertEqual((name, st), (None, "NOT_FOUND"))

    def test_ranking_ok_unexpected_forbidden(self):
        st, ent, _ = sc.fetch_most_played(self.base)
        self.assertEqual((st, len(ent), ent[1]["peak_in_game"]), ("OK", 2, None))
        fs.State.ranking_mode = "unexpected"
        self.assertEqual(sc.fetch_most_played(self.base)[0], "MALFORMED")
        fs.State.ranking_mode = "forbidden"
        self.assertEqual(sc.fetch_most_played(self.base)[0], "ERROR")


class TestDatabase(Base):
    def test_check_constraints_block_fabrication(self):
        db.upsert_app(self.conn, 1)
        bad = [("OK", None), ("ERROR", 0), ("ERROR", 5), ("OK", -1)]
        for i, (st, pc) in enumerate(bad):
            with self.assertRaises(sqlite3.IntegrityError, msg=str((st, pc))):
                self.conn.execute("INSERT INTO player_reading(app_id,observed_at,player_count,status,provider_id,provenance)"
                                  " VALUES(1,?,?,?,'p','OWN_COLLECTED')", (f"2026-01-01T00:00:0{i}Z", pc, st))
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO player_reading(app_id,observed_at,player_count,status,provider_id,provenance)"
                              " VALUES(1,'t',1,'OK','p','MADE_UP')")

    def test_history_peak_coverage(self):
        db.upsert_app(self.conn, 7)
        def ins(t, st, pc):
            db.insert_reading(self.conn, models.Reading(7, t, st, "p", "OWN_COLLECTED", pc))
        ins("2026-01-01T10:00:00.000000Z", "OK", 10)
        ins("2026-01-01T10:05:00.000000Z", "ERROR", None)
        ins("2026-01-01T10:10:00.000000Z", "OK", 30)
        ins("2026-01-01T11:00:00.000000Z", "OK", 20)
        raw = db.history(self.conn, 7)
        self.assertEqual([r["player_count"] for r in raw], [10, None, 30, 20])
        hr = db.history(self.conn, 7, resolution="hour")
        self.assertEqual(hr[0]["peak_players"], 30); self.assertEqual(hr[0]["ok_samples"], 2)
        self.assertEqual(hr[0]["provenance"], "DERIVED"); self.assertEqual(len(hr), 2)
        pk = db.observed_peak(self.conn, 7)
        self.assertEqual(pk["peak_players"], 30); self.assertIn("not an all-time", pk["label"])
        self.assertEqual(db.coverage(self.conn, 7), {"OK": 3, "ERROR": 1})
        self.assertIsNone(db.observed_peak(self.conn, 999))
        rng = db.history(self.conn, 7, since="2026-01-01T10:06", until="2026-01-01T10:59")
        self.assertEqual(len(rng), 1)


class TestCollector(Base):
    apps = [a for a in config.TRACKED_APPS]
    nosleep = staticmethod(lambda s: None)

    def test_cycle_stores_all_four_with_provenance(self):
        res = collector.poll_once(self.conn, self.apps, self.base, sleep=self.nosleep)
        self.assertEqual((res["attempted"], res["ok"], res["failed"]), (4, 4, 0))
        for a in self.apps:
            row = db.latest_reading(self.conn, a["app_id"])
            self.assertEqual((row["status"], row["provenance"]), ("OK", "OWN_COLLECTED"))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM collector_run").fetchone()[0], 1)

    def test_history_accumulates_across_cycles(self):
        for _ in range(3):
            collector.poll_once(self.conn, self.apps, self.base, sleep=self.nosleep)
        h = db.history(self.conn, 1465360)
        self.assertEqual(len(h), 3)
        self.assertEqual(len({r["observed_at"] for r in h}), 3)
        self.assertEqual(h, sorted(h, key=lambda r: r["observed_at"]))

    def test_failure_cycle_stores_gaps_not_zeros(self):
        fs.State.mode = "500"
        res = collector.poll_once(self.conn, self.apps, self.base, sleep=self.nosleep)
        self.assertEqual((res["ok"], res["failed"]), (0, 4))
        for r in db.history(self.conn, 1091500):
            self.assertIsNone(r["player_count"]); self.assertEqual(r["status"], "ERROR")
        self.assertIsNone(db.observed_peak(self.conn, 1091500))

    def test_rate_limit_aborts_cycle_and_backs_off(self):
        fs.State.mode = "429"
        res = collector.poll_once(self.conn, self.apps, self.base, sleep=self.nosleep)
        self.assertEqual(res["attempted"], 1); self.assertEqual(res["rate_limit_wait_s"], 7.0)
        self.assertGreaterEqual(collector.next_delay(res, 1), 300)

    def test_recovery_after_outage(self):
        fs.State.mode = "500"
        collector.poll_once(self.conn, self.apps[:1], self.base, sleep=self.nosleep)
        fs.State.mode = "ok"
        collector.poll_once(self.conn, self.apps[:1], self.base, sleep=self.nosleep)
        st = [r["status"] for r in db.history(self.conn, 1465360)]
        self.assertEqual(st, ["ERROR", "OK"])

    def test_backoff_growth_and_cap(self):
        ok = {"rate_limit_wait_s": 0}
        self.assertEqual(collector.next_delay(ok, 1), 600)
        self.assertEqual(collector.next_delay(ok, 5), config.BACKOFF_MAX_S)
        d = collector.next_delay(ok, 0)
        self.assertTrue(270 <= d <= 330)

    def test_ranking_stored(self):
        out = collector.poll_ranking(self.conn, self.base)
        self.assertEqual((out["status"], out["entries"]), ("OK", 2))
        fs.State.ranking_mode = "unexpected"
        out = collector.poll_ranking(self.conn, self.base)
        self.assertEqual((out["status"], out["entries"]), ("MALFORMED", 0))
        raw = self.conn.execute("SELECT raw_payload FROM ranking_fetch WHERE status='MALFORMED'").fetchone()[0]
        self.assertIn("games", raw)   # raw kept for diagnosis


class TestProbe(Base):
    def test_probe_logic_against_local_server(self):
        res = probe.run_probe(self.base, self.base, burst=5, burst_spacing=0, repeat_reads=2,
                              repeat_spacing=0, sleep=lambda s: None)
        self.assertEqual(set(res["checks"].values()), {"VERIFIED"})
        self.assertIn("Verdicts", probe.to_markdown(res))

    def test_probe_reports_failure_honestly(self):
        fs.State.mode = "429"
        res = probe.run_probe(self.base, self.base, burst=5, burst_spacing=0, repeat_reads=1,
                              repeat_spacing=0, sleep=lambda s: None)
        self.assertEqual(res["checks"]["players_endpoint_no_key"], "NOT VERIFIED")
        self.assertEqual(res["checks"]["cadence_test_clean"], "NOT VERIFIED")
        self.assertIn("RATE_LIMITED", res["cadence_test"]["stop_reason"])


if __name__ == "__main__":
    unittest.main()
