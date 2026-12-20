"""LOCAL TEST SERVER. Synthetic responses with obviously fake numbers (111, 222...).
Used only to exercise our error handling over real HTTP. Never a data source."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer


class State:
    mode = "ok"            # ok | 429 | 500 | slow | badjson | notfound | missingfield | neg
    counts = {1465360: 111, 1091500: 222, 271590: 333, 3240220: 444}
    names = {1465360: "SnowRunner", 1091500: "Cyberpunk 2077", 271590: "Grand Theft Auto V Legacy",
             3240220: "Grand Theft Auto V Enhanced"}
    hits = 0
    ranking_mode = "ok"    # ok | unexpected | forbidden


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, headers=None):
        b = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        try:
            self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        State.hits += 1
        from urllib.parse import urlparse, parse_qs
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path.endswith("GetNumberOfCurrentPlayers/v1/"):
            m = State.mode
            if m == "429":
                return self._send(429, "{}", {"Retry-After": "7"})
            if m == "500":
                return self._send(500, "oops")
            if m == "slow":
                time.sleep(2.0)
            if m == "badjson":
                return self._send(200, "<html>not json")
            if m == "missingfield":
                return self._send(200, json.dumps({"response": {"result": 1}}))
            if m == "neg":
                return self._send(200, json.dumps({"response": {"result": 1, "player_count": -5}}))
            aid = int(q["appid"][0])
            if m == "notfound" or aid not in State.counts:
                return self._send(200, json.dumps({"response": {"result": 42}}))
            return self._send(200, json.dumps({"response": {"player_count": State.counts[aid], "result": 1}}))
        if u.path == "/api/appdetails":
            aid = int(q["appids"][0])
            if aid in State.names:
                return self._send(200, json.dumps({str(aid): {"success": True, "data": {"name": State.names[aid]}}}))
            return self._send(200, json.dumps({str(aid): {"success": False}}))
        if u.path.endswith("GetMostPlayedGames/v1/"):
            if State.ranking_mode == "forbidden":
                return self._send(403, "{}")
            if State.ranking_mode == "unexpected":
                return self._send(200, json.dumps({"response": {"games": []}}))
            return self._send(200, json.dumps({"response": {"ranks": [
                {"rank": 1, "appid": 1465360, "peak_in_game": 999},
                {"rank": 2, "appid": 1091500}]}}))
        self._send(404, "{}")


def start():
    srv = HTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://127.0.0.1:{srv.server_port}"
