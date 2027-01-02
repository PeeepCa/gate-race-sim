"""The page in a real browser. The clock is moved with window.viewer instead of waiting."""

import json
import os
import shutil
import subprocess
import threading

import pytest
from playwright.sync_api import expect, sync_playwright
from test_view import WALLS, make_result, walls_result

from gate_race.view import make_server

CHROMIUM = os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium")
ARGS = ["--use-gl=swiftshader", "--enable-unsafe-swiftshader"]
WAIT = 60_000  # ms; drawing without a graphics chip is slow


@pytest.fixture(scope="module")
def result():
    return make_result()


@pytest.fixture(scope="module")
def browser():
    path = shutil.which(CHROMIUM)
    if path is None:
        pytest.skip(f"no browser at {CHROMIUM}; set CHROMIUM to a Chromium program")
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(executable_path=path, args=ARGS)
        yield chromium
        chromium.close()


@pytest.fixture
def program(result, tmp_path):
    path = tmp_path / "r.json"
    path.write_text(json.dumps(result))
    process = subprocess.Popen(["gate-race", "view", str(path), "--no-browser"],
                               stdout=subprocess.PIPE, text=True)
    yield process, process.stdout.readline().split()[-1]
    process.kill()


def open_page(browser, address, size=(480, 320), loop=False):
    page = browser.new_page(viewport={"width": size[0], "height": size[1]},
                            device_scale_factor=1)
    page.set_default_timeout(WAIT)
    page.errors, page.hosts = [], []
    page.on("pageerror", lambda error: page.errors.append(str(error)))
    page.on("request", lambda request: page.hosts.append(request.url.startswith(address)))
    if not loop:
        page.add_init_script("window.noLoop = true")
    page.goto(address)
    expect(page.locator("#list button")).to_have_count(10, timeout=WAIT)
    return page


def draw(page):
    """One frame, 0.1 s after the last."""
    page.evaluate("window.clock = (window.clock || performance.now()) + 1000;"
                  "viewer.draw(window.clock)")


def state(page):
    return page.evaluate("viewer.state")


def shown(page):
    return page.locator("#t").text_content(), page.locator("#g").text_content()


def to_the_end(page, race):
    page.evaluate(f"viewer.seek({race['time'] - 0.01})")
    draw(page)


def clean(page):
    assert page.errors == []
    assert page.hosts and all(page.hosts), "a request to another host"


def test_menu(browser, program, result):
    page = open_page(browser, program[1])
    expect(page.locator("#menu")).to_contain_text("easy")
    expect(page.locator("#menu")).to_contain_text("Test team")
    for button, race in zip(page.locator("#list button").all(), result["races"]):
        text = button.text_content()
        for part in race["reason"], f"{race['gates']}/8", f"{race['time']:.2f} s":
            assert part in text, text
    draw(page)
    clean(page)


def test_buttons(browser, program, result):
    process, address = program
    race = result["races"][0]
    page = open_page(browser, address)
    page.click("#list button >> nth=0")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    draw(page)
    assert shown(page) == ("0.00", "0/8")

    page.click("#play")  # Start
    draw(page)
    assert state(page)["on"] and state(page)["time"] > 0
    expect(page.locator("#play")).to_have_text("Pause")
    page.click("#play")  # Pause
    paused = state(page)["time"]
    draw(page)
    assert state(page) == {"time": paused, "on": False, "view": 0}

    for view, name in (1, "onboard"), (2, "free"), (0, "chase"):
        page.click("#cam")
        draw(page)
        assert state(page)["view"] == view
        expect(page.locator("#cam")).to_have_text(f"Camera: {name}")

    page.click("#play")
    to_the_end(page, race)
    assert shown(page) == (f"{race['time']:.2f}", "8/8")
    expect(page.locator("#done")).to_have_text(f"Finished in {race['time']:.2f} s")
    assert not state(page)["on"]

    page.click("#again")  # Restart
    assert state(page)["on"] and state(page)["time"] == 0
    expect(page.locator("#done")).to_be_hidden()

    page.click("#exit")  # back to the menu
    expect(page.locator("#menu")).to_be_visible()
    expect(page.locator("#bar")).to_be_hidden()

    race = result["races"][1]  # one that hit the ground
    page.click("#list button >> nth=1")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    page.click("#play")
    to_the_end(page, race)
    assert shown(page) == (f"{race['time']:.2f}", "0/8")
    expect(page.locator("#done")).to_have_text(f"Ground hit after {race['time']:.2f} s")

    page.click("#exit")
    page.click("#quit")
    expect(page.locator("#ended")).to_contain_text("close this page")
    assert process.wait(30) == 0
    clean(page)


def test_keys(browser, program):
    process, address = program
    page = open_page(browser, address)
    page.keyboard.press("2")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    page.keyboard.press("Space")  # the Start button has the focus
    assert state(page)["on"]
    page.keyboard.press("Space")
    assert not state(page)["on"]
    page.keyboard.press("c")
    assert state(page)["view"] == 1
    draw(page)
    page.keyboard.press("r")
    assert state(page)["on"] and state(page)["time"] == 0
    page.keyboard.press("Escape")
    expect(page.locator("#menu")).to_be_visible()
    page.keyboard.press("Escape")  # does not end the program
    assert process.poll() is None
    page.keyboard.press("q")
    expect(page.locator("#ended")).to_be_visible()
    assert process.wait(30) == 0
    clean(page)


def test_plays_by_itself(browser, program):
    page = open_page(browser, program[1], size=(320, 240), loop=True)
    page.click("#list button >> nth=1")
    page.click("#play")
    expect(page.locator("#done")).to_contain_text("Ground hit", timeout=WAIT)
    clean(page)


def test_phone(browser, program):
    page = open_page(browser, program[1], size=(390, 760))
    page.click("#list button >> nth=0")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    page.click("#cam")  # the longest label
    boxes = [button.bounding_box() for button in page.locator("#bar button").all()]
    assert len({box["y"] for box in boxes}) <= 2
    assert all(box["x"] >= 0 and box["x"] + box["width"] <= 390 for box in boxes)
    clean(page)


def test_quality(browser, program):
    page = open_page(browser, program[1], size=(320, 240))
    assert page.evaluate("viewer.quality") == "low"  # no graphics chip here
    page.click("#list button >> nth=0")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    page.evaluate("viewer.seek(1)")
    draw(page)
    before = shown(page), state(page)
    for name in "medium", "high", "ultra":
        page.click("#quality")
        expect(page.locator("#quality")).to_have_text(f"Quality: {name}")
        draw(page)
        assert page.evaluate("viewer.quality") == name
        assert (shown(page), state(page)) == before
    page.reload()  # the choice stays, also in the menu
    expect(page.locator("#list button")).to_have_count(10, timeout=WAIT)
    expect(page.locator("#quality2")).to_have_value("ultra")
    page.keyboard.press("g")
    assert page.evaluate("viewer.quality") == "low"
    draw(page)
    clean(page)


def test_location(browser, program):
    page = open_page(browser, program[1], size=(320, 240))
    expect(page.locator("#location2")).to_have_value("meadow")
    page.click("#list button >> nth=0")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    page.evaluate("viewer.seek(1)")
    draw(page)
    before, pictures = (shown(page), state(page)), set()
    for quality in "low", "medium", "high", "ultra":
        expect(page.locator("#quality")).to_have_text(f"Quality: {quality}")
        for name in "hall", "night", "blocks", "meadow":
            page.keyboard.press("l")
            expect(page.locator("#location")).to_have_text(f"Location: {name}")
            draw(page)
            assert page.evaluate("viewer.location") == name
            assert (shown(page), state(page)) == before
            pictures.add(page.locator("#c").screenshot())
        page.keyboard.press("g")
    assert len(pictures) == 16
    clean(page)


def test_location_in_the_menu(browser, program):
    page = open_page(browser, program[1], size=(320, 240))
    expect(page.locator("#track")).to_be_hidden()  # only for a running program
    page.select_option("#quality2", "medium")
    assert page.evaluate("viewer.quality") == "medium"
    page.select_option("#quality2", "low")
    page.select_option("#location2", "hall")
    assert page.evaluate("viewer.location") == "hall"
    draw(page)
    # The same moment again: the propellers have not turned.
    picture = "viewer.draw(window.clock); document.getElementById('c').toDataURL()"
    switched = page.evaluate(picture)
    page.click("#list button >> nth=0")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    page.keyboard.press("Escape")
    assert page.evaluate(picture) == switched
    clean(page)


def test_a_slow_computer_gets_a_lower_quality(browser, program):
    page = browser.new_page(viewport={"width": 320, "height": 240}, device_scale_factor=1)
    # hides that no graphics chip is here
    page.add_init_script("for (const kind of [WebGLRenderingContext, WebGL2RenderingContext])"
                         " kind.prototype.getExtension = (get => function (name) {"
                         " return /renderer_info/.test(name) ? null : get.call(this, name); }"
                         ")(kind.prototype.getExtension);")
    page.goto(program[1])
    expect(page.locator("#quality2")).to_have_value("medium", timeout=WAIT)
    page.click("#list button >> nth=0", timeout=WAIT)
    expect(page.locator("#quality")).to_have_text("Quality: low", timeout=WAIT)
    page.close()


def test_ultra_draws_no_lines(browser, program):
    page = open_page(browser, program[1], size=(600, 400))
    for key in "gggl":  # ultra, in the hall
        page.keyboard.press(key)
    page.click("#list button >> nth=0")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    page.evaluate("viewer.seek(1)")
    draw(page)
    shading = page.evaluate("viewer.shading()")
    width, light = shading["width"], shading["light"]
    # The empty floor at the left lower edge of the picture has no corner.
    floor = [light[y * width + x] for y in range(shading["height"] // 5) for x in range(width // 4)]
    assert min(floor) > 0.95
    clean(page)


# ---- Walls. The test finds the page's scene through three.js's own hook for its developer tools. ----

SCENES = """
window.scenes = [];
window.__THREE_DEVTOOLS__ = new EventTarget();
__THREE_DEVTOOLS__.addEventListener('observe', e => e.detail.isScene && scenes.push(e.detail));
"""

# The meshes of the page's scene in the axes of one wall (along, up, across). An object
# named 'wall', with what is in it, is a wall; all else is the location, the gates, the drone.
TOOLS = """
const scene = scenes[0];
scene.updateMatrixWorld(true);
const isWall = part => !!part && (part.name === 'wall' || isWall(part.parent));
const local = ([n, e, d, yaw]) => (x, y, z) => {
  const dx = x - e, dz = z + n, s = Math.sin(yaw), c = Math.cos(yaw);
  return [dx * s - dz * c, y + d, dx * c + dz * s];
};
function corners(mesh, instance) {
  const at = mesh.geometry.attributes.position, m = mesh.matrixWorld.clone();
  if (mesh.isInstancedMesh) {
    const own = m.clone();
    mesh.getMatrixAt(instance, own);
    m.multiply(own);
  }
  const e = m.elements;
  return Array.from({length: at.count}, (_, i) => {
    const x = at.getX(i), y = at.getY(i), z = at.getZ(i);
    return [0, 1, 2].map(k => e[k] * x + e[k + 4] * y + e[k + 8] * z + e[k + 12]);
  });
}
"""

# For each object named 'wall': the corners of the box around its meshes, by each of the walls.
BOXES = "walls => {" + TOOLS + """
  const found = [];
  scene.traverse(part => part.name === 'wall' && found.push(part));
  return found.map(wall => walls.map(values => {
    const to = local(values), low = [1e9, 1e9, 1e9], high = [-1e9, -1e9, -1e9];
    wall.traverseVisible(mesh => {
      if (mesh.isMesh) for (const p of corners(mesh, 0).map(p => to(...p)))
        p.forEach((v, k) => { low[k] = Math.min(low[k], v); high[k] = Math.max(high[k], v); });
    });
    return [...low, ...high];
  }));
}"""

# The numbers of the walls in which something else is, between the heights `bottom` and `top`.
INSIDE = "([walls, bottom, top]) => {" + TOOLS + """
  // A triangle is in a box if something of it is left after cutting at all six sides.
  const cut = (shape, axis, sign, limit) => shape.flatMap((a, i) => {
    const b = shape[(i + 1) % shape.length], da = sign * a[axis] - limit, db = sign * b[axis] - limit;
    const cross = da * db < 0 ? [a.map((v, k) => v + (b[k] - v) * da / (da - db))] : [];
    return da <= 0 ? [a, ...cross] : cross;
  });
  const meshes = [];
  scene.traverseVisible(part => part.isMesh && !isWall(part) && meshes.push(part));
  const boxes = walls.map(wall => {
    const [, , d, , along, across, height] = wall, edge = .02;
    return {to: local(wall), low: [edge - along / 2, Math.max(bottom + d, -height / 2), edge - across / 2],
            high: [along / 2 - edge, Math.min(top + d, height / 2), across / 2 - edge]};
  });
  const found = new Set();
  for (const mesh of meshes) {
    const index = mesh.geometry.index, count = index ? index.count : mesh.geometry.attributes.position.count;
    for (let instance = 0; instance < (mesh.isInstancedMesh ? mesh.count : 1); instance++) {
      const world = corners(mesh, instance);
      boxes.forEach(({to, low, high}, number) => {
        if (found.has(number)) return;
        const here = world.map(p => to(...p));
        for (let i = 0; i < count; i += 3) {
          let shape = [0, 1, 2].map(j => here[index ? index.getX(i + j) : i + j]);
          if ([0, 1, 2].some(k => shape.every(p => p[k] < low[k]) || shape.every(p => p[k] > high[k]))) continue;
          for (let k = 0; k < 3; k++) shape = cut(cut(shape, k, 1, high[k]), k, -1, -low[k]);
          if (shape.length) { found.add(number); break; }
        }
      });
    }
  }
  return [...found].sort();
}"""

# The picture of the same moment with the walls and without them.
PICTURES = """() => {
  const picture = () => (viewer.draw(window.clock), document.getElementById('c').toDataURL());
  const walls = [];
  scenes[0].traverse(part => part.name === 'wall' && walls.push(part));
  const with_ = picture();
  walls.forEach(wall => wall.visible = false);
  const without = picture();
  walls.forEach(wall => wall.visible = true);
  return [with_ !== without, picture() === with_];
}"""


def drawn(page, walls):
    """The page has one object 'wall' for each wall, of its place, heading and size."""
    boxes = page.evaluate(BOXES, walls)
    assert len(boxes) == len(walls), f"{len(boxes)} walls drawn of {len(walls)}"
    for number, wall in enumerate(walls):
        half = [wall[4] / 2, wall[6] / 2, wall[5] / 2]
        expected = pytest.approx([-v for v in half] + half, abs=0.03)
        assert any(box[number] == expected for box in boxes), f"wall {number} is not drawn"


@pytest.fixture(scope="module")
def walled(tmp_path_factory):
    result = walls_result(tmp_path_factory.mktemp("walls"))
    httpd = make_server(result)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield result, f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()
    httpd.server_close()


def open_walls(browser, address):
    page = browser.new_page(viewport={"width": 320, "height": 240}, device_scale_factor=1)
    page.set_default_timeout(WAIT)
    page.errors = []
    page.on("pageerror", lambda error: page.errors.append(str(error)))
    page.add_init_script("window.noLoop = true;" + SCENES)
    page.goto(address)
    expect(page.locator("#list button")).to_have_count(10, timeout=WAIT)
    page.click("#list button >> nth=0")
    expect(page.locator("#bar")).to_be_visible(timeout=WAIT)
    return page


def test_walls_are_drawn_everywhere(browser, walled):
    page = open_walls(browser, walled[1])
    draw(page)
    for quality in "low", "medium", "high", "ultra":
        expect(page.locator("#quality")).to_have_text(f"Quality: {quality}")
        for name in "hall", "night", "blocks", "meadow":
            page.keyboard.press("l")
            draw(page)
            drawn(page, WALLS)
            assert page.evaluate(PICTURES) == [True, True], (quality, name)
        page.keyboard.press("g")
    assert page.errors == []


@pytest.mark.parametrize("location, bottom, top", [
    # What stands on the ground: trunks and masts, in a band below the leaves.
    ("meadow", 0.4, 1.0), ("night", 0.4, 1.0),
    # Blocks also float.
    ("blocks", 0.4, 100),
])
def test_nothing_stands_in_a_wall(browser, walled, location, bottom, top):
    page = open_walls(browser, walled[1])
    for quality in "low", "medium":
        while page.evaluate("viewer.location") != location:
            page.keyboard.press("l")
        draw(page)
        assert page.evaluate(INSIDE, [WALLS, bottom, top]) == [], quality
        page.keyboard.press("g")
    assert page.errors == []


def test_a_wall_hit_is_shown(browser, walled):
    result, address = walled
    race = result["races"][0]
    assert race["reason"] == "wall hit"
    page = open_walls(browser, address)
    page.click("#play")
    to_the_end(page, race)
    expect(page.locator("#done")).to_have_text(f"Wall hit after {race['time']:.2f} s")
    assert page.errors == []
