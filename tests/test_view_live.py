"""The view of a running race: the web server, the command and the page in a real browser."""

import argparse
import http.client
import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect
from pymavlink.dialects.v20 import common as mavlink
from test_view import FALL, WALLS, ask, page_key, walls_result
from test_view_page import SCENES, WAIT, browser, clean, drawn  # noqa: F401  (browser is a fixture)
from udp_client import free_port

from gate_race import VERSION, cli, server, track_file
from gate_race.replay import replay
from gate_race.view import Live, make_live_server, make_server
from gate_race.verify import checksum

ROOT = Path(__file__).parents[1]
PRACTICE = str(ROOT / "examples" / "practice.json")
TRACKS = {"easy": "easy", PRACTICE: "practice.json"}
MENU = {"tracks": [], "chosen": "easy", "seeds": 1}


# ---- The web server alone ----

@pytest.fixture
def web():
    asked = []
    httpd, publish = make_live_server(asked.append, list(TRACKS))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd, publish, asked
    httpd.shutdown()
    httpd.server_close()


class Events:
    """The server-sent events as (kind, data)."""

    def __init__(self, port):
        self.connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        self.connection.request("GET", "/events")
        self.answer = self.connection.getresponse()

    def next(self):
        kind = None
        while True:
            line = self.answer.readline().decode()
            assert line, "the events ended"
            if line.startswith("event: "):
                kind = line[7:].strip()
            elif line.startswith("data: "):
                return kind, json.loads(line[6:])

    def until(self, kind, test=lambda data: True):
        while True:
            got, data = self.next()
            if got == kind and test(data):
                return data

    def close(self):
        self.connection.close()


def post(httpd_or_port, path, body=None, key=None):
    port = getattr(httpd_or_port, "server_address", (None, httpd_or_port))[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    headers = {} if key is None else {"X-Key": key}
    connection.request("POST", path, body, headers)
    status = connection.getresponse().status
    connection.close()
    return status


def test_other_host_and_no_key_are_refused(web):
    httpd, _, asked = web
    key = page_key(httpd)
    assert ask(httpd, "/events", host="evil.example")[0].status == 403
    for path in "/control/start", "/control/restart", "/control/menu", "/exit":
        assert post(httpd, path) == 403
        assert post(httpd, path, key="wrong") == 403
        assert ask(httpd, path, "POST", host="evil.example", **{"X-Key": key})[0].status == 403
    assert asked == []


def test_controls(web):
    httpd, _, asked = web
    key = page_key(httpd)
    for body in None, "easy", "[]", '{"track": "../x.json"}', '{"track": ["easy"]}':
        assert post(httpd, "/control/start", body, key) == 400, body
    for races in 0, 101, -1, 1.5, "2", True, [1]:
        assert post(httpd, "/control/start", json.dumps({"track": "easy", "races": races}), key) == 400, races
    assert post(httpd, "/control/start", "x" * 100_000, key) == 413
    assert post(httpd, "/control/other", key=key) == 404
    assert asked == []
    assert post(httpd, "/control/start", '{"track": "easy", "races": 5}', key) == 200
    for path in "/control/restart", "/control/menu", "/exit":
        assert post(httpd, path, key=key) == 200
    deadline = time.perf_counter() + 5
    while len(asked) < 4 and time.perf_counter() < deadline:  # the answer goes out before the button counts
        time.sleep(0.01)
    assert asked == [("start", ("easy", 5)), ("restart", None), ("menu", None), ("exit", None)]


def test_a_late_page_gets_the_present_situation(web):
    httpd, publish, _ = web
    publish("menu", MENU)
    publish("wait", {"race": 1})
    publish("state", {"time": 0.5})
    publish("state", {"time": 1.5})
    events = Events(httpd.server_address[1])
    assert events.next() == ("wait", {"race": 1})
    assert events.next() == ("state", {"time": 1.5})
    publish("over", {"reason": "finished"})
    assert events.next() == ("over", {"reason": "finished"})
    events.close()


def test_a_page_that_does_not_read_holds_nothing_up(web):
    httpd, publish, _ = web
    publish("menu", MENU)
    stuck = Events(httpd.server_address[1])
    other = Events(httpd.server_address[1])
    begun = time.perf_counter()
    for number in range(20_000):
        publish("state", {"time": number, "more": "x" * 1000})
    publish("series", {"finished": 1})
    assert time.perf_counter() - begun < 10
    assert other.until("series") == {"finished": 1}
    stuck.close()
    other.close()


def test_note_for_another_version():
    _, course = track_file.load("easy")
    races = [{"seed": seed, **replay(course, seed, FALL), "late": 0.0, "skipped": 0.0,
              "commands": FALL, "sha256": checksum(FALL)} for seed in (0,)]
    for version, other in (VERSION, False), ("0.0.9", True):
        httpd = make_server({"version": version, "track": "easy", "team": "t",
                             "seeds": [0], "races": races})
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        assert json.loads(ask(httpd, "/result")[1])["other"] is other
        httpd.shutdown()
        httpd.server_close()


# ---- The race and its view ----

class Watcher:
    def __init__(self, ends_after):
        self.states, self.begun, self.ends_after = [], time.perf_counter(), ends_after

    def state(self, obs, passed, reason=None, late=0.0):
        self.states.append((obs.time, passed, reason))

    def wanted(self):
        return time.perf_counter() - self.begun < self.ends_after


def test_a_control_ends_a_race():
    _, course = track_file.load(PRACTICE)
    watcher = Watcher(ends_after=5.0)  # the drawing processes take a part of it
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.bind(("127.0.0.1", 0))
        assert server.race(course, 0, mavlink_port=client.getsockname()[1],
                           vision_port=free_port(), live=watcher) is None
    assert time.perf_counter() - watcher.begun >= 8.0  # with the 3 s of silence
    assert len(watcher.states) > 20
    assert set(watcher.states) == {(0.0, 0, None)}


def test_a_dead_web_process_holds_nothing_up():
    _, course = track_file.load(PRACTICE)
    live = Live(TRACKS)
    try:
        live._process.kill()
        live._process.join(10)
        obs = type("Obs", (), {})()
        obs.time, obs.attitude = 1.0, track_file.np.array([1.0, 0, 0, 0])
        obs.exact = type("Exact", (), {})()
        obs.exact.position = obs.exact.velocity = course.start
        begun = time.perf_counter()
        for _ in range(3000):
            assert live.wanted()
            live.state(obs, 0)
        assert time.perf_counter() - begun < 5
        assert live.control() == ("exit", None)
    finally:
        live.close()


def test_a_broken_pipe_means_the_view_is_gone():
    class Pipe:  # on Windows, once the web process is dead
        def poll(self):
            raise BrokenPipeError

    live = Live.__new__(Live)
    live._pipe, live._asked, live._gone = Pipe(), None, False
    assert live.wanted() and live.wanted()  # the race goes on
    assert live.control() == ("exit", None)


@pytest.mark.parametrize("control", ["exit", "menu", "restart"])
def test_a_complete_series_is_kept(control, tmp_path, monkeypatch):
    _, course = track_file.load(PRACTICE)
    out, written = tmp_path / "r.json", []
    race = {"reason": "ground hit", "gates": 0, "time": 1.0, "late": 0.0, "skipped": 0.0,
            "commands": FALL}
    monkeypatch.setattr(server, "race", lambda *args, **kwargs: dict(race))

    class Stub:  # the control comes in the silence after the last race, once
        takes = 0

        def tell(self, kind, data):
            if kind == "series":
                written.append(out.exists())

        def take(self):
            self.takes += 1
            return (control, None) if self.takes == 2 else None

    args = argparse.Namespace(seeds=2, out=out, team="us", mavlink_port=1, vision_port=2)
    then = cli._series(args, "practice.json", course, "127.0.0.1", Stub())
    assert [race["seed"] for race in json.loads(out.read_text())["races"]] == [0, 1]
    # Restart begins a new series, which runs to its end.
    assert then == (None if control == "restart" else control)
    assert written == [True] * (2 if control == "restart" else 1)


# ---- The command ----

class Program:
    """`gate-race` with the view, and the socket of its client."""

    def __init__(self, *options, track=PRACTICE):
        self.client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.client.bind(("127.0.0.1", 0))
        self.client.settimeout(0.01)
        self.mavlink, self.vision = self.client.getsockname()[1], free_port()
        track = ["--track", track] if track else []
        self.process = subprocess.Popen(
            ["gate-race", *track, "--no-browser", *options,
             "--mavlink-port", str(self.mavlink), "--vision-port", str(self.vision)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        line = self.process.stdout.readline()
        assert line.startswith("the view is at "), line or self.process.stderr.read()
        self.address = line.split()[-1]
        self.port = int(self.address.rstrip("/").rsplit(":", 1)[1])
        httpd = type("Address", (), {"server_address": ("127.0.0.1", self.port)})
        self.key = page_key(httpd)

    def post(self, path, body=None):
        assert post(self.port, path, body, self.key) == 200

    def start(self, track=PRACTICE):
        self.post("/control/start", json.dumps({"track": track}))

    def end(self):
        out, errors = self.process.communicate(timeout=40)
        assert self.process.returncode == 0 and "Traceback" not in errors, errors
        return out

    def kill(self):
        self.process.kill()
        self.process.wait()
        self.client.close()


class Faller:
    """A client that lets every drone fall; `yaw` marks its commands."""

    def __init__(self, client):
        self.client, self.yaw, self.over = client, 0.0, False
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        mav = mavlink.MAVLink(None, srcSystem=255, srcComponent=1)
        address, first, sent = None, 0.0, 0.0
        while not self.over:
            try:
                heard = self.client.recvfrom(2048)[1]
            except (TimeoutError, socket.timeout, ConnectionError):
                continue
            except OSError:
                return
            now = time.perf_counter()
            if heard != address:
                address, first = heard, now
            if now - first > 0.3 and now - sent > 1 / 60:
                sent = now
                self.client.sendto(mav.set_attitude_target_encode(
                    0, 1, 1, 128, [1, 0, 0, 0], 0.0, 0.0, self.yaw, 0.0).pack(mav), address)


def test_nothing_before_start_and_exit_in_a_race(tmp_path):
    out = tmp_path / "r.json"
    program = Program("--team", "us", "--out", str(out), track=None)
    try:
        events = Events(program.port)
        menu = events.until("menu")
        assert [track["key"] for track in menu["tracks"]] == ["easy", "medium", "hard", "hall", "walls"]
        assert menu["chosen"] == "easy"
        program.client.settimeout(2)
        with pytest.raises((TimeoutError, socket.timeout)):
            program.client.recvfrom(2048)  # no race before Start
        program.start("easy")
        program.client.settimeout(30)
        program.client.recvfrom(2048)
        assert events.until("state")["time"] == 0
        program.post("/exit")
        printed = program.end()
        events.close()
    finally:
        program.kill()
    assert not out.exists() and "race 1/1" not in printed


def test_exit_in_a_race_goes_to_the_menu(tmp_path):
    program = Program()
    try:
        events = Events(program.port)
        assert events.until("menu")["chosen"] == PRACTICE
        program.start()
        assert events.until("wait")["race"] == 1
        program.post("/control/menu")
        assert events.until("menu")["chosen"] == PRACTICE
        program.post("/exit")
        program.end()
        events.close()
    finally:
        program.kill()


def test_races_from_the_menu_and_a_folder_of_tracks():
    program = Program("--tracks", str(ROOT / "examples"), track=None)
    faller = Faller(program.client)
    try:
        events = Events(program.port)
        menu = events.until("menu")
        assert [track["key"] for track in menu["tracks"]][5:] == [PRACTICE]
        assert [track["location"] for track in menu["tracks"]] == ["meadow"] * 3 + ["hall", "meadow", "meadow"]
        assert menu["ranked"] is False
        program.post("/control/start", json.dumps({"track": PRACTICE, "races": 2}))
        assert events.until("wait")["races"] == 2
        assert events.until("series")["races"] == 2
        program.post("/exit")
        assert "race 2/2" in program.end()
        events.close()
    finally:
        faller.over = True
        program.kill()


def test_restart_in_race_2_of_a_ranked_result(tmp_path):
    out = tmp_path / "r.json"
    program = Program("--seeds", "10", "--team", "us", "--out", str(out), track="easy")
    faller = Faller(program.client)
    faller.yaw = 0.5
    try:
        events = Events(program.port)
        program.start("easy")
        assert events.until("over")["reason"] == "ground hit"  # race 1, the old one
        assert events.until("wait")["race"] == 2
        events.until("state", lambda state: state["time"] > 0.1)
        faller.yaw = 0.0
        program.post("/control/restart")
        assert events.until("wait")["race"] == 1
        series = events.until("series")
        assert (series["finished"], series["races"], series["average"]) == (0, 10, None)
        assert series["written"] == str(out)
        result = json.loads(out.read_text())  # at once
        program.post("/control/menu")
        events.until("menu")
        program.post("/exit")
        printed = program.end()
        events.close()
    finally:
        faller.over = True
        program.kill()
    assert [race["seed"] for race in result["races"]] == list(range(10))
    assert all(command[4] == 0 for race in result["races"] for command in race["commands"])
    assert printed.count("race 1/10") == 2 and "finished 0/10" in printed


# ---- The page ----

def client_of(program, races):
    return subprocess.Popen(
        [sys.executable, str(ROOT / "examples" / "client.py"), "--races", str(races),
         "--mavlink-port", str(program.mavlink), "--vision-port", str(program.vision)],
        stdout=subprocess.DEVNULL,
    )


def open_live(browser, program, size=(480, 300), script=None):
    page = browser.new_page(viewport={"width": size[0], "height": size[1]},
                            device_scale_factor=1)
    page.set_default_timeout(WAIT)
    page.errors, page.hosts = [], []
    page.on("pageerror", lambda error: page.errors.append(str(error)))
    page.on("request", lambda request: page.hosts.append(
        request.url.startswith(program.address)))
    if script:
        page.add_init_script(script)
    page.goto(program.address)
    expect(page.locator("#menu")).to_be_visible()
    return page


def until(page, true):
    """Wait; the page's policy refuses what wait_for_function does."""
    deadline = time.perf_counter() + WAIT / 1000
    while not page.evaluate(true):
        assert time.perf_counter() < deadline, true
        time.sleep(0.05)


def test_page(browser, tmp_path):  # noqa: F811
    out = tmp_path / "r.json"
    program = Program("--team", "us", "--out", str(out))
    program.client.close()  # the example program listens there
    client = None
    try:
        page = open_live(browser, program, (900, 560))
        choices = page.locator("#track option")
        expect(choices).to_have_count(5)
        expect(choices.nth(4)).to_have_text("practice, 1 gate")
        expect(page.locator("#track")).to_have_value(PRACTICE)
        expect(page.locator("#races")).to_be_disabled()  # a result file has the races of --seeds
        page.select_option("#track", "hall")
        expect(page.locator("#location2")).to_have_value("hall")
        page.keyboard.press("5")
        expect(page.locator("#track")).to_have_value(PRACTICE)
        expect(page.locator("#location2")).to_have_value("meadow")
        page.screenshot(path="/tmp/view-t9-menu.png")
        page.click("#start")
        expect(page.locator("#done")).to_contain_text("Waiting for your program")
        expect(page.locator("#round")).to_have_text("race 1 of 1, seed 0")
        expect(page.locator("#bar button:visible")).to_have_text(
            ["Restart", "Camera: chase", "Quality: low", "Location: meadow", "Exit"])
        client = client_of(program, 100)
        until(page, "viewer.state.time > 1.2")
        page.screenshot(path="/tmp/view-t9.png")
        for view, name in (1, "onboard"), (2, "free"), (0, "chase"):
            page.click("#cam")
            expect(page.locator("#cam")).to_have_text(f"Camera: {name}")
            assert page.evaluate("viewer.state.view") == view
        expect(page.locator("#done")).to_contain_text("Finished 1/1", timeout=WAIT)
        race = json.loads(out.read_text())["races"][0]
        expect(page.locator("#t")).to_have_text(f"{race['time']:.2f}")
        expect(page.locator("#g")).to_have_text("1/1")
        assert page.evaluate("viewer.state.trail") > 20

        page.reload()  # the present situation at once
        expect(page.locator("#done")).to_contain_text("Finished 1/1", timeout=WAIT)
        expect(page.locator("#t")).to_have_text(f"{race['time']:.2f}")

        page.keyboard.press("r")  # the series again
        expect(page.locator("#done")).to_contain_text("Waiting for your program")
        until(page, "viewer.state.time > 0.3")
        page.keyboard.press("c")  # one camera further, not two
        assert page.evaluate("viewer.state.view") == 1
        page.click("#again")  # in the flight
        expect(page.locator("#done")).to_contain_text("Waiting for your program")
        page.keyboard.press("Escape")
        expect(page.locator("#menu")).to_be_visible()
        expect(page.locator("#bar")).to_be_hidden()
        page.click("#quit")
        expect(page.locator("#ended")).to_contain_text("close this page")
        program.end()
        clean(page)
        page.close()
    finally:
        if client:
            client.kill()
            client.wait()
        program.kill()


def test_walls_live(browser, tmp_path):  # noqa: F811
    track = walls_result(tmp_path)["track"]
    program = Program(track=track)
    faller = None
    try:
        events = Events(program.port)
        menu = {entry["key"]: entry["walls"] for entry in events.until("menu")["tracks"]}
        assert menu[track] == WALLS and menu["easy"] == [] and len(menu["walls"]) == 6
        page = open_live(browser, program, script=SCENES)
        expect(page.locator("#track")).to_have_value(track)
        drawn(page, WALLS)
        page.click("#start")
        assert events.until("wait")["walls"] == WALLS
        expect(page.locator("#done")).to_contain_text("Waiting for your program")
        drawn(page, WALLS)
        faller = Faller(program.client)
        expect(page.locator("#done")).to_contain_text("Wall hit after", timeout=WAIT)
        clean(page)
        page.close()
        program.post("/exit")
        program.end()
        events.close()
    finally:
        if faller:
            faller.over = True
        program.kill()


def lateness(browser, tmp_path, view):  # noqa: F811
    """The lateness of 10 short races."""
    out = tmp_path / f"{view}.json"
    options = ["--seeds", "10", "--team", "us", "--out", str(out)]
    page = client = None
    if view:
        program = Program(*options)
        program.client.close()
        mavlink_port, vision_port, process = program.mavlink, program.vision, program.process
    else:
        mavlink_port, vision_port = free_port(), free_port()
        process = subprocess.Popen(
            ["gate-race", "--track", PRACTICE, "--no-view", *options,
             "--mavlink-port", str(mavlink_port), "--vision-port", str(vision_port)],
            stdout=subprocess.DEVNULL)
    try:
        if view:
            page = open_live(browser, program)
            page.click("#start")
        client = subprocess.Popen(
            [sys.executable, str(ROOT / "examples" / "client.py"), "--races", "10",
             "--mavlink-port", str(mavlink_port), "--vision-port", str(vision_port)],
            stdout=subprocess.DEVNULL)
        if view:
            expect(page.locator("#done")).to_contain_text("/10", timeout=300_000)
            clean(page)
            page.close()
        else:
            process.wait(300)
        races = json.loads(out.read_text())["races"]
    finally:
        for child in client, process:
            if child:
                child.kill()
                child.wait()
    assert len(races) == 10
    assert sum(race["reason"] == "finished" for race in races) >= 9
    return [race["late"] for race in races]


@pytest.mark.parametrize("view", [True, False])
def test_the_view_does_not_make_the_race_late(browser, tmp_path, view):  # noqa: F811
    late = lateness(browser, tmp_path, view)
    print(f"view {view}: largest lateness {max(late):.3f} s of", [round(x, 3) for x in late])
    assert max(late) <= 0.1
