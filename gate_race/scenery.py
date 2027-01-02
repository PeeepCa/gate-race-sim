"""Camera images of a race: gates and walls before a patterned background that stays in the world."""

from contextlib import contextmanager

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from gate_race.blocks import RED, dark_world, draw_line, line_pieces, track_line
from gate_race.camera import (F, HEIGHT, WIDTH, bar_outlines, ned_offsets, project, wall_corners,
                              wall_outlines)
from gate_race.course import OUTER

STYLES = ("checker", "mosaic")
COLORS = np.array([(0, 140, 255), (30, 30, 230), (230, 120, 20), (60, 200, 60), (230, 230, 230)])
# Drawing fresh noise for every scene would cost more than all the rest.
_NOISE = np.random.default_rng(0).standard_normal(4 * HEIGHT * WIDTH * 3, dtype=np.float32)
_SHADES = (1.0, 0.8, 0.9, 0.7)
# How often the background pattern repeats around the drone and from zenith to nadir.
_AROUND, _DOWN = 4, 3
# The greys of a wall's faces, in the order of `wall_outlines`, and of their outlines.
_GREYS = (125, 75, 100, 75, 100, 55)
_EDGE = 170


def _body_rays():
    """Unit vector (HEIGHT, WIDTH, 3) in body axes through every pixel."""
    u, v = np.meshgrid(np.arange(WIDTH) + 0.5, np.arange(HEIGHT) + 0.5)
    rays = np.stack(((u - WIDTH / 2) / F, (v - HEIGHT / 2) / F, np.ones_like(u)), -1)
    rays /= np.linalg.norm(rays, axis=-1, keepdims=True)
    body = ned_offsets(rays.reshape(-1, 3), (1.0, 0.0, 0.0, 0.0))
    return body.reshape(rays.shape).astype(np.float32)


def _motion_blur(image, shift):
    """The image smeared along a straight line of `shift` pixels."""
    n = int(np.abs(shift).max() / 2) + 1
    points = n + np.linspace(-0.5, 0.5, 64)[:, None] * shift
    low = points.astype(int)
    part = points - low
    line = np.zeros((2 * n + 1, 2 * n + 1), np.float32)
    # Each point is shared between the four pixels around it.
    for x, y in ((0, 0), (1, 0), (0, 1), (1, 1)):
        np.add.at(line, (low[:, 1] + y, low[:, 0] + x),
                  np.abs((1 - x - part[:, 0]) * (1 - y - part[:, 1])))
    return cv2.filter2D(image, -1, line / len(points))


def background(rng, style):
    base = rng.integers(10, 240, 3).astype(np.float32)
    image = np.full((HEIGHT, WIDTH, 3), base, np.float32)
    if style == "checker":
        size = int(rng.integers(10, 60))
        rows, columns = np.ogrid[:HEIGHT, :WIDTH]
        odd = (rows // size + columns // size) % 2 == 1
        image[odd] += rng.uniform(20, 90)
    elif style == "mosaic":
        size = int(rng.integers(8, 48))
        cells = rng.standard_normal((HEIGHT // size + 1, WIDTH // size + 1, 3), dtype=np.float32)
        cells = cv2.resize(cells, None, fx=size, fy=size, interpolation=cv2.INTER_NEAREST)
        image += rng.uniform(10, 40) * cells[:HEIGHT, :WIDTH]
    return np.clip(image, 0, 255).astype(np.uint8)


def camera_effects(rng, image):
    """Motion blur, brightness, noise and JPEG compression."""
    if rng.random() < 0.5:
        half = int(rng.integers(1, 4))
        angle = rng.uniform(0, np.pi)
        end = np.round(half * np.array([np.cos(angle), np.sin(angle)])).astype(int)
        kernel = np.zeros((2 * half + 1, 2 * half + 1), np.float32)
        # Symmetric about the middle, so the blur does not move the corners.
        cv2.line(kernel, (half - end).tolist(), (half + end).tolist(), 1.0)
        image = cv2.filter2D(image, -1, kernel / kernel.sum())
    start = rng.integers(_NOISE.size - image.size)
    noise = _NOISE[start:start + image.size].reshape(image.shape)
    image = cv2.addWeighted(image, rng.uniform(0.4, 1.4), noise, rng.uniform(1, 10), 0,
                            dtype=cv2.CV_8U)
    quality = [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(50, 96))]
    return cv2.imdecode(cv2.imencode(".jpg", image, quality)[1], cv2.IMREAD_COLOR)


def _in_front(wall, points, normals, eye):
    """May the wall cover each of S upright or flat things, seen from `eye`?

    `points` (S, N, 3) are their corners, `normals` (S, K, 3) the level normals of their sides.
    It does not if a plane parts the two with the eye on the thing's side.
    """
    c, s = np.cos(wall.yaw), np.sin(wall.yaw)
    own = np.array(((c, s, 0.0), (-s, c, 0.0), (0.0, 0.0, 1.0)))
    axes = np.concatenate((np.broadcast_to(own, (len(points), 3, 3)), normals), axis=1)
    box = np.einsum("sma,na->smn", axes, wall_corners(wall))
    thing = np.einsum("sma,sna->smn", axes, points)
    at = np.einsum("sma,a->sm", axes, eye)
    low, high = box.min(axis=2), box.max(axis=2)
    # The margin is for walls that touch.
    parted = (((thing.min(axis=2) > high - 1e-9) & (at > high))
              | ((thing.max(axis=2) < low + 1e-9) & (at < low)))
    return ~parted.any(axis=1)


def _level_normals(sides):
    """Level normals (..., 3) of the directions `sides` (..., 3)."""
    return np.stack((-sides[..., 1], sides[..., 0], 0 * sides[..., 0]), axis=-1)


@contextmanager
def _behind(image, masks):
    """What is drawn inside stays out of the masks."""
    under = image.copy() if masks else None
    yield
    for mask in masks:
        cv2.copyTo(under, mask, image)


def _draw_walls(image, walls, position, attitude):
    """Draw the walls; (wall, mask) of those in view."""
    shown = []
    for wall in walls:
        faces = [(np.round(polygon * 16).astype(np.int32), _GREYS[number])
                 for number, polygon in wall_outlines(wall, position, attitude)]
        mask = np.zeros((HEIGHT, WIDTH), np.uint8)
        for points, _ in faces:
            cv2.fillConvexPoly(mask, points, 255, cv2.LINE_AA, 4)
            cv2.polylines(mask, [points], True, 255, 1, cv2.LINE_AA, 4)
        if cv2.countNonZero(mask):
            shown.append((wall, faces, mask))
    if not shown:
        return []
    corners = np.array([wall_corners(wall) for wall, _, _ in shown])
    normals = _level_normals(corners[:, [1, 2]] - corners[:, [0, 1]])
    over = np.array([_in_front(wall, corners, normals, position) for wall, _, _ in shown])
    np.fill_diagonal(over, False)
    # Walls that cross may each cover the other: then neither does, or there would be a hole.
    over &= ~over.T
    for i, (_, faces, _) in enumerate(shown):
        with _behind(image, [mask for j, (_, _, mask) in enumerate(shown) if over[j, i]]):
            for points, grey in faces:
                cv2.fillConvexPoly(image, points, (grey,) * 3, cv2.LINE_AA, 4)
                cv2.polylines(image, [points], True, (_EDGE,) * 3, 1, cv2.LINE_AA, 4)
    return [(wall, mask) for wall, _, mask in shown]


def _covering(shown, points, normals, eye):
    """For each of the S things: the numbers of the walls in `shown` that may cover it."""
    front = [_in_front(wall, points, normals, eye) for wall, _ in shown]
    return [tuple(j for j, some in enumerate(front) if some[i]) for i in range(len(points))]


class Scenery:
    """Background and gate colour fixed by the seed; exposure in s; a course with images "blocks".

    Walls are grey boxes with outlined faces that cover what is behind them.
    """

    def __init__(self, seed, exposure=0.0, blocks=None, walls=()):
        self._walls = walls
        self._exposure = exposure
        self._last = None
        # A stream of its own: default_rng(seed) is left for laying out a course.
        self._rng = np.random.default_rng([seed, 3])
        self._pattern = background(self._rng, STYLES[self._rng.integers(len(STYLES))])
        color = COLORS[self._rng.integers(len(COLORS))] + self._rng.integers(-40, 41, 3)
        self._color = np.clip(color, 0, 255)
        self._rays = _body_rays()
        self._line = None
        if blocks:
            self._pattern, self._color = dark_world(self._rng), RED
            self._line = track_line(blocks)

    def draw(self, gates, position, attitude):
        """BGR image of the gates as the drone's camera sees them."""
        turn = Rotation.from_quat(np.roll(attitude, -1)).as_matrix()
        # cv2 rather than `@`: a multithreaded BLAS is too slow here.
        north, east, down = cv2.split(cv2.transform(self._rays, turn))
        columns = (np.arctan2(east, north) / np.pi + 1) * (_AROUND * WIDTH / 2)
        rows = (np.arcsin(np.clip(down, -1, 1)) / np.pi + 0.5) * (_DOWN * HEIGHT)
        image = cv2.remap(self._pattern, columns, rows, cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_WRAP)
        shown = _draw_walls(image, self._walls, position, attitude)
        pieces, far = line_pieces(self._line, position, attitude) if self._line else [], np.inf
        over = [()] * len(self._line[0]) if self._line else []  # the walls over each piece
        if shown and self._line:
            left, right = self._line
            quads = np.stack((left[:-1], left[1:], right[1:], right[:-1]), axis=1)
            normals = _level_normals(quads[:, [1, 2]] - quads[:, [0, 1]])
            over = _covering(shown, quads, normals, position)

        def masks(numbers):
            return [shown[j][1] for j in numbers]

        def line(near, far):
            groups = {}
            for piece in pieces:
                if near < piece[0] <= far:
                    groups.setdefault(over[piece[3]], []).append(piece)
            for numbers, group in groups.items():
                with _behind(image, masks(numbers)):
                    draw_line(image, group, near, far)

        for gate in sorted(gates, key=lambda g: -np.linalg.norm(g.center - position)):
            if pieces:  # what is farther away than this gate comes first
                near = np.linalg.norm(gate.center - position)
                line(near, far)
                far = near
            hidden = ()
            if shown:
                normal = np.array((np.cos(gate.yaw), np.sin(gate.yaw), 0.0))
                hidden = _covering(shown, gate.corners(OUTER)[None], normal[None, None], position)[0]
            with _behind(image, masks(hidden)):
                for polygon, shade in zip(bar_outlines(gate, position, attitude), _SHADES):
                    points = np.round(polygon * 16).astype(np.int32)
                    cv2.fillConvexPoly(image, points, (self._color * shade).tolist(),
                                       cv2.LINE_AA, 4)
        if pieces:
            line(-1.0, far)
        if self._exposure and self._last is not None:
            ahead = ned_offsets(np.array([[0.0, 0.0, 1.0]]), attitude)
            was = project(ahead, np.zeros(3), self._last)[0][0]
            # Images come 30 times per second.
            image = _motion_blur(image, ((WIDTH / 2, HEIGHT / 2) - was) * 30 * self._exposure)
        self._last = np.array(attitude)
        return camera_effects(self._rng, image)
