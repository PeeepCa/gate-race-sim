"""The view: a local web page that plays a result file in 3D (D10, D11)."""

import json
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from gate_race import track_file
from gate_race.replay import replay
from gate_race.verify import load

HERE = Path(__file__).parent
# Only this server, and the script and style written in the page itself.
POLICY = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
          "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
          "base-uri 'none'; form-action 'none'")


def make_server(result):
    """The server of one result, on a free port of this computer only."""
    _, course = track_file.load(result["track"])
    key = secrets.token_urlsafe(32)
    page = (HERE / "index.html").read_bytes().replace(b"__KEY__", key.encode())
    three = (HERE / "three.module.min.js").read_bytes()
    summary = {
        "track": result["track"], "team": result["team"],
        "start": [*course.start.tolist(), course.start_yaw],
        "gates": [[*gate.center.tolist(), gate.yaw] for gate in course.gates],
        "races": [{name: race[name] for name in ("seed", "reason", "gates", "time")}
                  for race in result["races"]],
    }
    flights, lock = {}, threading.Lock()

    def flight(race):
        with lock:
            if race["seed"] not in flights:
                again = replay(course, race["seed"], race["commands"], path=True)
                flights[race["seed"]] = {name: again[name]
                                         for name in ("path", "passes", "time", "reason")}
            return flights[race["seed"]]

    races = {f"/race/{race['seed']}": race for race in result["races"]}

    class Handler(BaseHTTPRequestHandler):
        def parse_request(self):
            if not super().parse_request():
                return False
            port = self.server.server_address[1]
            # Another web page could reach us under its own host name.
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                self.send_error(403)
                return False
            return True

        def send(self, body, kind):
            self.send_response(200)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def end_headers(self):
            self.send_header("Content-Security-Policy", POLICY)
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def do_GET(self):
            if self.path == "/":
                self.send(page, "text/html")
            elif self.path == "/three.module.min.js":
                self.send(three, "text/javascript")
            elif self.path == "/result":
                self.send(json.dumps(summary).encode(), "application/json")
            elif self.path in races:
                try:
                    body = json.dumps(flight(races[self.path])).encode()
                except Exception as error:  # whatever strange commands do to the physics
                    self.send_error(500, f"the replay failed: {type(error).__name__}")
                else:
                    self.send(body, "application/json")
            else:
                self.send_error(404)

        def do_POST(self):
            # As bytes: compare_digest refuses text that is not ASCII.
            given = self.headers.get("X-Key", "").encode()
            if not secrets.compare_digest(given, key.encode()):
                self.send_error(403)
            elif self.path == "/exit":
                self.send(b"", "text/plain")
                self.server.shutdown()
            else:
                self.send_error(404)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)


def view(path, browser=True):
    """Play a result file in the browser until Exit or Ctrl-C; return the exit code."""
    try:
        result = load(path)
    except ValueError as error:
        print(f"cannot show {path.name}: {error}")
        return 1
    with make_server(result) as httpd:
        address = f"http://127.0.0.1:{httpd.server_address[1]}/"
        print(f"the view is at {address}", flush=True)
        if browser:
            webbrowser.open(address)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
