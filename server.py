import html
import json
import logging
import math
import os
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

APP_NAME = "App Blanca"
VERSION = "2.0"
HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "8080"))
PLAYER_TTL = 12
MAX_BODY_SIZE = 16 * 1024
MAX_EVENTS = 40
STARTED_AT = time.time()

LOCK = threading.Lock()
STATE = {
    "status": "ONLINE",
    "minVersion": 1,
    "seq": 0,
    "players": {},
    "events": [],
}

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("appblanca")


def clean_players(now=None):
    """Remove players whose heartbeat has expired."""
    now = now or time.time()
    STATE["players"] = {
        player_id: player
        for player_id, player in STATE["players"].items()
        if now - player["last_seen"] < PLAYER_TTL
    }


class AppBlancaHandler(BaseHTTPRequestHandler):
    server_version = "AppBlancaServer/" + VERSION
    sys_version = ""

    def log_message(self, fmt, *args):
        # Keep Render logs useful without printing every frequent sync poll.
        if self.path.startswith("/tap"):
            log.info("%s - %s", self.client_address[0], fmt % args)

    def send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, code, page):
        body = page.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def dashboard(self):
        now = time.time()
        with LOCK:
            clean_players(now)
            players = sorted(STATE["players"].items())
            seq = STATE["seq"]
            status = STATE["status"]
            min_version = STATE["minVersion"]
            event_count = len(STATE["events"])

        player_rows = "".join(
            "<tr><td><span class='dot'></span>{}</td><td class='player-id'>ID: {}</td><td>Conectado</td></tr>".format(
                html.escape(str(player.get("name", "Jugador"))),
                html.escape(player_id),
            )
            for player_id, player in players
        )
        if not player_rows:
            player_rows = "<tr><td colspan='3' class='empty'>No hay jugadores conectados ahora</td></tr>"

        uptime = int(now - STARTED_AT)
        hours, remainder = divmod(uptime, 3600)
        minutes, seconds = divmod(remainder, 60)
        uptime_text = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        refreshed = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        safe_status = html.escape(str(status))

        return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0b1220">
<meta http-equiv="refresh" content="8">
<title>{APP_NAME} | Panel del servidor</title>
<style>
:root{{--bg:#08111f;--panel:#111d30;--panel2:#16243a;--line:#263750;--text:#edf4ff;--muted:#91a4bf;--cyan:#39d5e8;--green:#35d49a}}
*{{box-sizing:border-box}}
body{{margin:0;background:radial-gradient(ellipse at top,#152944 0,#08111f 58%);color:var(--text);font:15px system-ui,-apple-system,Segoe UI,Roboto,sans-serif;min-height:100vh}}
.wrap{{width:min(940px,100%);margin:auto;padding:28px 18px 40px}}
.top{{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-bottom:26px}}
.brand{{display:flex;align-items:center;gap:13px}}
.logo{{width:46px;height:46px;border-radius:14px;background:linear-gradient(135deg,#35d5e8,#4678ff);display:grid;place-items:center;color:#061322;font-size:24px;font-weight:900;box-shadow:0 8px 30px #2dbbd533}}
h1{{font-size:22px;margin:0;letter-spacing:.2px}} .sub{{color:var(--muted);font-size:13px;margin-top:3px}}
.pill{{border:1px solid #246c5b;background:#10352f;color:#62e5b5;padding:8px 12px;border-radius:99px;font-size:12px;font-weight:800;letter-spacing:.7px}}
.pill:before{{content:'';display:inline-block;width:7px;height:7px;border-radius:50%;background:#35d49a;margin-right:8px;box-shadow:0 0 12px #35d49a}}
.hero{{background:linear-gradient(120deg,#142943,#102035);border:1px solid var(--line);border-radius:22px;padding:24px;margin-bottom:16px}}
.eyebrow{{color:var(--cyan);font-size:11px;font-weight:800;letter-spacing:1.8px;text-transform:uppercase}}
.hero h2{{font-size:25px;margin:9px 0 7px}} .hero p{{margin:0;color:var(--muted);line-height:1.55}}
.metrics{{display:grid;grid-template-columns:repeat(3,1fr);gap:13px;margin:16px 0}}
.metric,.section{{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:19px}}
.metric .label{{color:var(--muted);font-size:12px}} .metric .value{{font-size:29px;font-weight:800;margin-top:7px;letter-spacing:-1px}}
.section-head{{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:12px}}
h3{{font-size:16px;margin:0}} .count{{font-size:12px;color:var(--cyan);background:#103344;padding:5px 9px;border-radius:20px}}
table{{width:100%;border-collapse:collapse}}td{{padding:12px 4px;border-top:1px solid var(--line);font-size:14px}}td:last-child{{text-align:right;color:var(--green);font-size:12px}}.player-id{{color:var(--muted);font-size:12px}}.dot{{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--green);margin:0 10px 1px 0}}.empty{{color:var(--muted);text-align:center;padding:22px 4px}}
.footer{{color:#71839d;font-size:12px;text-align:center;margin-top:22px;line-height:1.8}}
@media(max-width:560px){{.metrics{{grid-template-columns:1fr}}.metric{{padding:15px}}.metric .value{{font-size:25px}}.hero{{padding:20px}}.hero h2{{font-size:21px}}}}
</style>
</head>
<body>
<main class="wrap">
<header class="top">
 <div class="brand"><div class="logo">B</div><div><h1>App Blanca</h1><div class="sub">Panel de control del servidor</div></div></div>
 <div class="pill">{safe_status}</div>
</header>
<section class="hero">
 <div class="eyebrow">Infraestructura en línea</div>
 <h2>Servidor funcionando correctamente</h2>
 <p>Servicio de sincronización global para las sesiones compartidas de App Blanca. Los dispositivos conectados reciben los eventos en tiempo real mediante la API.</p>
</section>
<section class="metrics">
 <div class="metric"><div class="label">DISPOSITIVOS CONECTADOS</div><div class="value">{len(players)}</div></div>
 <div class="metric"><div class="label">EVENTOS PROCESADOS</div><div class="value">{seq}</div></div>
 <div class="metric"><div class="label">TIEMPO ACTIVO</div><div class="value">{uptime_text}</div></div>
</section>
<section class="section">
 <div class="section-head"><h3>Dispositivos en línea</h3><span class="count">{len(players)} ACTIVOS</span></div>
 <table><thead><tr><td>APODO</td><td>IDENTIFICADOR</td><td>ESTADO</td></tr></thead><tbody>{player_rows}</tbody></table>
</section>
<div class="footer">APP BLANCA SERVER · v{VERSION} · API mínima v{min_version}<br>Actualizado: {refreshed} · Esta página se actualiza automáticamente</div>
</main>
</body>
</html>"""

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/":
            self.send_html(200, self.dashboard())
            return

        if parsed.path == "/health":
            with LOCK:
                clean_players()
                payload = {
                    "status": STATE["status"],
                    "service": "App Blanca",
                    "version": VERSION,
                    "onlineCount": len(STATE["players"]),
                    "latestSeq": STATE["seq"],
                    "uptimeSeconds": int(time.time() - STARTED_AT),
                }
            self.send_json(200, payload)
            return

        if parsed.path == "/sync":
            qs = parse_qs(parsed.query)
            player_id = str(qs.get("id", ["ANON"])[0])[:64] or "ANON"
            player_name = str(qs.get("name", ["Jugador"])[0]).strip()
            player_name = " ".join(player_name.split())[:24] or "Jugador"
            try:
                since = int(qs.get("since", ["-1"])[0])
            except (TypeError, ValueError):
                since = -1

            now = time.time()
            with LOCK:
                STATE["players"][player_id] = {
                    "name": player_name,
                    "last_seen": now,
                }
                clean_players(now)
                new_events = [event for event in STATE["events"] if event["seq"] > since]
                response = {
                    "status": STATE["status"],
                    "minVersion": STATE["minVersion"],
                    "onlineCount": len(STATE["players"]),
                    "latestSeq": STATE["seq"],
                    "events": new_events,
                }

            self.send_json(200, response)
            return

        self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/tap":
            self.send_json(404, {"error": "Not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY_SIZE:
                self.send_json(400, {"error": "Invalid request size"})
                return
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                self.send_json(400, {"error": "JSON object required"})
                return
            nx = float(data.get("nx", 0.5))
            ny = float(data.get("ny", 0.5))
            if not math.isfinite(nx) or not math.isfinite(ny):
                raise ValueError("Coordinates must be finite")
            nx = max(0.0, min(1.0, nx))
            ny = max(0.0, min(1.0, ny))
            color = int(data.get("color", -16777216))
        except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
            self.send_json(400, {"error": "Invalid JSON or event data"})
            return

        with LOCK:
            STATE["seq"] += 1
            event = {
                "seq": STATE["seq"],
                "id": str(data.get("id", "ANON"))[:64] or "ANON",
                "nx": nx,
                "ny": ny,
                "color": color,
            }
            STATE["events"].append(event)
            STATE["events"] = STATE["events"][-MAX_EVENTS:]
            seq = STATE["seq"]

        log.info(
            "TAP #%s | jugador=%s | x=%.3f | y=%.3f",
            seq, event["id"], nx, ny,
        )
        self.send_json(200, {"ok": True, "seq": seq})

    def do_HEAD(self):
        if urlparse(self.path).path in ("/", "/health"):
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        else:
            self.send_json(404, {"error": "Not found"})


class AppBlancaServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64


if __name__ == "__main__":
    log.info("==============================================")
    log.info("       APP BLANCA - SERVIDOR INICIANDO")
    log.info("==============================================")
    log.info("Escuchando en %s:%s", HOST, PORT)
    log.info("Panel web: /")
    log.info("Estado API: /health")
    log.info("Sincronizacion: /sync")
    log.info("Eventos: POST /tap")
    try:
        with AppBlancaServer((HOST, PORT), AppBlancaHandler) as server:
            log.info("SERVIDOR ONLINE - listo para conexiones")
            server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        log.info("Apagado solicitado; cerrando servidor...")
