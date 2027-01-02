"""The view: a local web page that shows a race in 3D, running or stored (D10, D11)."""

import json
import multiprocessing
import os
import queue
import secrets
import signal
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from gate_race import VERSION, track_file
from gate_race.replay import replay
from gate_race.verify import load

HERE = Path(__file__).parent
# Only this server, and the script and style written in the page itself.
POLICY = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
          "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
          "base-uri 'none'; form-action 'none'")
MAX_BODY = 1000  # bytes of a POST
PAGE_QUEUE = 8  # events that wait for a page


def _page(key, live):
    page = (HERE / "index.html").read_bytes().replace(b"__KEY__", key.encode())
    return page.replace(b"__LIVE__", json.dumps(live).encode())


class _Handler(BaseHTTPRequestHandler):
    """What both views share: the Host check, the headers, the page and three.js."""

    page = three = key = None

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
            self.send(self.page, "text/html")
        elif self.path == "/three.module.min.js":
            self.send(self.three, "text/javascript")
        else:
            self.send_error(404)

    def allowed(self):
        # As bytes: compare_digest refuses text that is not ASCII.
        given = self.headers.get("X-Key", "").encode()
        if secrets.compare_digest(given, self.key.encode()):
            return True
        self.send_error(403)
        return False

    def log_message(self, *args):
        pass


def _handler(live):
    """The shared handler with a key of its own."""
    key_ = secrets.token_urlsafe(32)

    class Handler(_Handler):
        key = key_
        page = _page(key_, live)
        three = (HERE / "three.module.min.js").read_bytes()

    return Handler


def make_server(result):
    """The server of one result, on a free port of this computer only."""
    _, course = track_file.load(result["track"])
    summary = {
        "track": result["track"], "team": result["team"],
        "version": result["version"], "other": result["version"] != VERSION,
        "start": [*course.start.tolist(), course.start_yaw],
        "gates": [[*gate.center.tolist(), gate.yaw] for gate in course.gates],
        "location": course.location,
        "walls": [[*wall.center.tolist(), wall.yaw, *wall.size] for wall in course.walls],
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

    class Handler(_handler(live=False)):
        def do_GET(self):
            if self.path == "/result":
                self.send(json.dumps(summary).encode(), "application/json")
            elif self.path in races:
                try:
                    body = json.dumps(flight(races[self.path])).encode()
                except Exception as error:  # whatever strange commands do to the physics
                    self.send_error(500, f"the replay failed: {type(error).__name__}")
                else:
                    self.send(body, "application/json")
            else:
                super().do_GET()

        def do_POST(self):
            if not self.allowed():
                return
            if self.path == "/exit":
                self.send(b"", "text/plain")
                self.server.shutdown()
            else:
                self.send_error(404)

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)


# ---- A running race. The server runs in a process of its own, beside the physics. ----


def make_live_server(ask, tracks):
    """Return (server, publish): `publish(kind, data)` sends an event to every page.

    `ask((control, track))` gets what the buttons say; `tracks` are the names Start may take.
    """
    pages, situation, lock = [], {}, threading.Lock()

    def publish(kind, data):
        event = f"event: {kind}\ndata: {json.dumps(data)}\n\n".encode()
        with lock:
            # What a page that connects now needs: the scene, the drone, how it ended.
            if kind in ("menu", "wait"):
                situation.clear()
            elif kind == "state" and data["time"] > 0:
                situation.pop("over", None)
                situation.pop("series", None)
            situation["scene" if kind in ("menu", "wait") else kind] = event
            for waiting, news in pages:
                waiting.append((kind, event))
                if len(waiting) > PAGE_QUEUE:  # a slow page: the oldest state is dropped
                    for index, (old, _) in enumerate(waiting):
                        if old == "state":
                            del waiting[index]
                            break
                news.set()

    class Handler(_handler(live=True)):
        def do_GET(self):
            if self.path == "/events":
                self.events()
            else:
                super().do_GET()

        def events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.end_headers()
            news = threading.Event()
            with lock:
                waiting = [(kind, situation[kind])
                           for kind in ("scene", "state", "over", "series") if kind in situation]
                page = waiting, news
                pages.append(page)
            try:
                while True:
                    with lock:
                        send = b"".join(event for _, event in waiting)
                        waiting.clear()
                        news.clear()
                    # With nothing to tell, a comment shows whether the page is still there.
                    self.wfile.write(send or b":\n\n")
                    news.wait(1.0)
            except OSError:
                pass
            finally:
                with lock:
                    pages.remove(page)

        def do_POST(self):
            if not self.allowed():
                return
            control = {"/control/start": "start", "/control/restart": "restart",
                       "/control/menu": "menu", "/exit": "exit"}.get(self.path)
            if control is None:
                self.send_error(404)
                return
            length = self.headers.get("Content-Length", "0")
            if not length.isdecimal() or int(length) > MAX_BODY:
                self.send_error(413)
                return
            body = self.rfile.read(int(length))
            choice = None
            if control == "start":
                track = races = None
                try:
                    data = json.loads(body)
                    track, races = data["track"], data.get("races")
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
                if track not in tracks or not (races is None or type(races) is int and 1 <= races <= 100):
                    self.send_error(400)
                    return
                choice = track, races
            self.send(b"", "text/plain")
            ask((control, choice))

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler), publish


def _serve(events, controls, tracks):
    """The web process: serves the pages until it gets None."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl-C is for the simulator
    parent = multiprocessing.parent_process()
    threading.Thread(target=lambda: (parent.join(), os._exit(1)), daemon=True).start()
    lock = threading.Lock()  # one pipe, several request threads

    def ask(control):
        with lock:
            controls.send(control)

    httpd, publish = make_live_server(ask, tracks)
    controls.send(httpd.server_address[1])
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    while (event := events.get()) is not None:
        publish(*event)
    httpd.shutdown()


class Live:
    """The simulator's end of the view: what it shows, and what its buttons say.

    Nothing here waits for the web process, except control() for a button.
    """

    def __init__(self, tracks):
        context = multiprocessing.get_context("spawn")
        self._events = context.Queue(30)
        self._events.cancel_join_thread()  # a dead web process must not hold up our end
        self._pipe, theirs = context.Pipe(duplex=False)
        self._process = context.Process(target=_serve,
                                        args=(self._events, theirs, list(tracks)))
        self._process.start()
        theirs.close()  # so that the pipe ends when the web process does
        self._asked = None
        self._gone = False
        self.address = f"http://127.0.0.1:{self._pipe.recv()}/"

    def tell(self, kind, data, wait=1.0):
        """Send an event to the pages; it is dropped if the web process does not take it."""
        try:
            self._events.put((kind, data), block=wait > 0, timeout=wait)
        except queue.Full:
            pass

    def state(self, obs, passed, reason=None, late=0.0):
        """The drone now; with a reason, the race is over."""
        self.tell("state", {"time": obs.time, "position": obs.exact.position.tolist(),
                            "attitude": obs.attitude.tolist(), "passed": passed,
                            "speed": float(np.linalg.norm(obs.exact.velocity))},
                  1.0 if reason else 0)
        if reason:
            self.tell("over", {"reason": reason, "gates": passed, "time": obs.time,
                               "late": late})

    def _receive(self):
        try:
            control = self._pipe.recv()
        except (EOFError, OSError):
            self._gone = True
            return "exit", None
        return control

    def wanted(self):
        """False once a button ends the race. Does not wait."""
        try:
            while not (self._asked or self._gone) and self._pipe.poll():
                control = self._receive()
                # A race goes on without its view, and Start has nothing to start in it.
                if not self._gone and control[0] != "start":
                    self._asked = control
        except OSError:  # poll() on Windows, once the web process is dead
            self._gone = True
        return not self._asked

    def take(self):
        """The control that has come, or None."""
        self.wanted()
        asked, self._asked = self._asked, None
        return asked

    def control(self):
        """Wait for the next button; "exit" if there is no view any more."""
        return ("exit", None) if self._gone else self._receive()

    def close(self):
        try:
            self._events.put(None, timeout=1.0)
        except queue.Full:
            pass
        self._process.join(5)
        if self._process.is_alive():
            self._process.kill()
            self._process.join()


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
