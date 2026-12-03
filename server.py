import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

LOCK = threading.Lock()
STATE = {
    "status": "ONLINE",
    "minVersion": 1,
    "seq": 0,
    "players": {},
    "events": []
}


class LobbyHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, code, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/":
            with LOCK:
                now = time.time()
                STATE["players"] = {
                    k: v for k, v in STATE["players"].items()
                    if now - v < 8
                }
                html = f"""
                <html>
                  <head>
                    <meta name="viewport" content="width=device-width, initial-scale=1">
                    <title>Servidor App Blanca</title>
                  </head>
                  <body style="font-family:sans-serif;padding:24px;">
                    <h2>Servidor App Blanca - Online</h2>
                    <p><b>Estado:</b> {STATE['status']}</p>
                    <p><b>Jugadores conectados:</b> {len(STATE['players'])}
                       ({', '.join(STATE['players'].keys())})</p>
                    <p><b>Eventos totales:</b> {STATE['seq']}</p>
                  </body>
                </html>
                """.encode("utf-8")

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if parsed.path == "/sync":
            qs = parse_qs(parsed.query)
            player_id = qs.get("id", ["ANON"])[0]

            try:
                since = int(qs.get("since", ["-1"])[0])
            except (TypeError, ValueError):
                since = -1

            now = time.time()
            with LOCK:
                STATE["players"][player_id] = now
                STATE["players"] = {
                    k: v for k, v in STATE["players"].items()
                    if now - v < 8
                }
                new_events = [
                    e for e in STATE["events"] if e["seq"] > since
                ]
                response = {
                    "status": STATE["status"],
                    "minVersion": STATE["minVersion"],
                    "onlineCount": len(STATE["players"]),
                    "latestSeq": STATE["seq"],
                    "events": new_events
                }

            self._send_json(200, response)
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)

        if parsed.path == "/tap":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16384:
                    self._send_json(400, {"error": "Invalid request size"})
                    return

                raw = self.rfile.read(length).decode("utf-8")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    self._send_json(400, {"error": "JSON object required"})
                    return
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON"})
                return

            with LOCK:
                STATE["seq"] += 1
                ev = {
                    "seq": STATE["seq"],
                    "id": str(data.get("id", "ANON"))[:64],
                    "nx": data.get("nx", 0.5),
                    "ny": data.get("ny", 0.5),
                    "color": data.get("color", -16777216)
                }
                STATE["events"].append(ev)
                STATE["events"] = STATE["events"][-40:]

                try:
                    print(
                        f"[TAP #{ev['seq']}] {ev['id']} -> "
                        f"({float(ev['nx']):.2f}, {float(ev['ny']):.2f})",
                        flush=True
                    )
                except (TypeError, ValueError):
                    print(f"[TAP #{ev['seq']}] {ev['id']}", flush=True)

                seq = STATE["seq"]

            self._send_json(200, {"ok": True, "seq": seq})
            return

        self._send_json(404, {"error": "Not found"})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print("========================================", flush=True)
    print("  SERVIDOR ONLINE APP BLANCA INICIADO", flush=True)
    print(f"  Puerto: {port}", flush=True)
    print("========================================", flush=True)

    server = ThreadingHTTPServer(("0.0.0.0", port), LobbyHandler)
    server.serve_forever()
