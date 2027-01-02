import http.client
import json
import signal
import subprocess
import threading
import urllib.request
import zipfile

import pytest
from test_verify import fly

from gate_race import VERSION, track_file
from gate_race.replay import replay
from gate_race.view import make_server
from gate_race.verify import checksum

FALL = [[0, 0.0, 0.0, 0.0, 0.0]]  # no thrust: on the ground within a second


def make_result():
    """A result on easy: race 1 flown to the finish, the other nine fall at once."""
    _, course = track_file.load("easy")
    races = [fly(course, 0)]
    for seed in range(1, 10):
        races.append({"seed": seed, **replay(course, seed, FALL), "late": 0.0, "skipped": 0.0,
                      "commands": FALL, "sha256": checksum(FALL)})
    return {"version": VERSION, "track": "easy", "team": "Test team",
            "seeds": list(range(10)), "races": races}


@pytest.fixture(scope="module")
def result():
    return make_result()


@pytest.fixture
def web(result):
    httpd = make_server(result)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd, thread
    httpd.shutdown()
    httpd.server_close()


def ask(httpd, path, method="GET", host=None, **headers):
    port = httpd.server_address[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    connection.request(method, path, headers={"Host": host or f"127.0.0.1:{port}", **headers})
    answer = connection.getresponse()
    body = answer.read()
    connection.close()
    return answer, body


def page_key(httpd):
    return ask(httpd, "/")[1].decode().split("const KEY = '")[1].split("'")[0]


def test_listens_on_this_computer_only(web):
    assert web[0].server_address[0] == "127.0.0.1"


def test_page_and_three(web):
    answer, body = ask(web[0], "/")
    assert answer.status == 200 and b"<canvas" in body and b"__KEY__" not in body
    policy = answer.getheader("Content-Security-Policy")
    assert "default-src 'self'" in policy and "http" not in policy
    answer, body = ask(web[0], "/three.module.min.js")
    assert answer.status == 200 and len(body) > 600_000
    assert answer.getheader("Content-Type").startswith("text/javascript")
    assert len(page_key(web[0])) >= 32
    assert ask(web[0], "/nothing")[0].status == 404


def test_result(web, result):
    data = json.loads(ask(web[0], "/result")[1])
    assert (data["track"], data["team"]) == ("easy", "Test team")
    assert len(data["gates"]) == 8 and len(data["gates"][0]) == 4 and len(data["start"]) == 4
    assert data["races"] == [{key: race[key] for key in ("seed", "reason", "gates", "time")}
                             for race in result["races"]]


def test_race(web, result):
    data = json.loads(ask(web[0], "/race/0")[1])
    race = result["races"][0]
    assert (data["reason"], data["time"]) == ("finished", race["time"])
    assert len(data["passes"]) == race["gates"] == 8
    assert data["path"][0][0] == 0 and data["path"][-1][0] == race["time"]
    assert json.loads(ask(web[0], "/race/1")[1])["reason"] == "ground hit"
    for path in "/race/10", "/race/-1", "/race/x", "/race/":
        assert ask(web[0], path)[0].status == 404, path


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1", "127.0.0.1:1",
                                  "evil.example:{port}", "localhost.evil.example:{port}"])
def test_other_host_is_refused(web, host):
    httpd = web[0]
    host = host.format(port=httpd.server_address[1])
    key = page_key(httpd)
    for path in "/", "/result", "/race/1", "/three.module.min.js":
        assert ask(httpd, path, host=host)[0].status == 403, path
    assert ask(httpd, "/exit", "POST", host=host, **{"X-Key": key})[0].status == 403
    assert ask(httpd, "/", "HEAD", host=host)[0].status == 403
    assert web[1].is_alive()


def test_localhost_is_allowed(web):
    assert ask(web[0], "/", host=f"localhost:{web[0].server_address[1]}")[0].status == 200


def test_exit_needs_the_key(web):
    httpd, thread = web
    for headers in {}, {"X-Key": "wrong"}, {"X-Key": "\xe9"}:
        assert ask(httpd, "/exit", "POST", **headers)[0].status == 403
    assert ask(httpd, "/")[0].status == 200
    assert ask(httpd, "/exit", "POST", **{"X-Key": page_key(httpd)})[0].status == 200
    thread.join(10)
    assert not thread.is_alive()


def test_ctrl_c_ends_with_exit_0(result, tmp_path):
    path = tmp_path / "r.json"
    path.write_text(json.dumps(result))
    process = subprocess.Popen(["gate-race", "view", str(path), "--no-browser"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        address = process.stdout.readline().split()[-1]
        assert address.startswith("http://127.0.0.1:")
        assert urllib.request.urlopen(address, timeout=30).status == 200
        process.send_signal(signal.SIGINT)
        _, errors = process.communicate(timeout=30)
    finally:
        process.kill()
    assert process.returncode == 0 and "Traceback" not in errors, errors


def test_bad_file(tmp_path):
    path = tmp_path / "r.json"
    path.write_text("{}")
    done = subprocess.run(["gate-race", "view", str(path), "--no-browser"],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "wrong fields" in done.stdout
    assert "Traceback" not in done.stderr


def test_wheel_holds_the_page(tmp_path):
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(tmp_path)], check=True,
                   capture_output=True, timeout=300)
    names = zipfile.ZipFile(next(tmp_path.glob("*.whl"))).namelist()
    for name in "index.html", "three.module.min.js", "LICENSE.three":
        assert f"gate_race/view/{name}" in names


# A wall under the start, so that a falling drone hits it, two by the first gate, two where
# masts stand at night and two large ones where trees and blocks stand. [n, e, d, yaw, size]
WALLS = [[0, 0, -0.5, 0.0, 1, 1, 1], [6, 3, -1.75, 0.6, 3, 0.3, 3.5],
         [8, 9, -1.5, 0.0, 1, 0.4, 3], [-9, -9, -1.5, 0.0, 1, 0.4, 3],
         [8, 45, -6, 0.0, 50, 40, 12], [8, -45, -6, 0.0, 50, 40, 12]]


def walls_result(folder):
    """A track file with walls, and a result on it: every drone falls into the first wall."""
    path = folder / "boxed.json"
    path.write_text(json.dumps({
        "name": "boxed", "start": [0, 0, -1.8], "start_yaw": 0,
        "gates": [{"center": [n, 0, -2], "yaw": 0} for n in (8, 16)],
        "walls": [{"center": wall[:3], "yaw": wall[3], "size": wall[4:]} for wall in WALLS]}))
    _, course = track_file.load(str(path))
    races = [{"seed": seed, **replay(course, seed, FALL), "late": 0.0, "skipped": 0.0,
              "commands": FALL, "sha256": checksum(FALL)} for seed in range(10)]
    return {"version": VERSION, "track": str(path), "team": "Test team",
            "seeds": list(range(10)), "races": races}


def test_result_has_the_walls(tmp_path):
    httpd = make_server(walls_result(tmp_path))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        data = json.loads(ask(httpd, "/result")[1])
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert data["walls"] == WALLS
