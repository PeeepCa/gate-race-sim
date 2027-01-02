"""Camera images of a track with "images": "blocks": dark outlined blocks and a blue line through the gates."""

import cv2
import numpy as np

from gate_race.camera import HEIGHT, NEAR, WIDTH, _camera_frame, _clip, _pixels

RED = np.array([18, 43, 217])  # BGR
_HALF = 0.7  # m, half the width of the line
_LOW = 0.6  # m, the line passes a gate so far below its centre


def dark_world(rng):
    """A nearly black image with outlined dark blocks."""
    image = np.full((HEIGHT, WIDTH, 3), rng.integers(0, 12), np.uint8)
    middle = rng.uniform((0.2 * WIDTH, 0.2 * HEIGHT), (0.8 * WIDTH, 0.8 * HEIGHT))

    def fill(points, shade, line):
        points = np.round(points).astype(np.int32)
        cv2.fillConvexPoly(image, points, [shade] * 3, cv2.LINE_AA)
        cv2.polylines(image, [points], True, [line] * 3, 1, cv2.LINE_AA)

    for size in np.sort(rng.uniform(8, 110, rng.integers(30, 80))):
        center = rng.uniform((0, 0), (WIDTH, HEIGHT))
        front = center + size * rng.uniform(0.3, 1.0, 2) * ((-1, -1), (1, -1), (1, 1), (-1, 1))
        back = middle + (front - middle) * rng.uniform(0.6, 0.9)
        shade, line = int(rng.integers(5, 35)), int(rng.integers(55, 130))
        for i in range(4):
            j = (i + 1) % 4
            # Only the sides that face the middle of the image are seen.
            if (middle - center) @ ((front[i] + front[j]) / 2 - center) > 0:
                fill(np.array((front[i], front[j], back[j], back[i])), shade // 2, line)
        fill(front, shade, line)
    return image


def track_line(course):
    """Left and right edge (N, 3) of the line from the start through the gates in order."""
    low = np.array([0.0, 0.0, _LOW])
    points = [course.start + low, *(gate.center + low for gate in course.gates)]
    yaws = [course.start_yaw, *(gate.yaw for gate in course.gates)]
    ahead = [np.array([np.cos(yaw), np.sin(yaw), 0.0]) for yaw in yaws]
    path, way = [], []
    for a, b, u, v in zip(points, points[1:], ahead, ahead[1:]):
        length = np.linalg.norm(b - a)
        t = np.linspace(0, 1, max(4, int(length / 0.7)), endpoint=False)[:, None]
        path.append((2 * t**3 - 3 * t**2 + 1) * a + (t**3 - 2 * t**2 + t) * length * u
                    + (3 * t**2 - 2 * t**3) * b + (t**3 - t**2) * length * v)
        way.append(6 * (t**2 - t) * (a - b) + (3 * t**2 - 4 * t + 1) * length * u
                   + (3 * t**2 - 2 * t) * length * v)
    path, way = np.vstack((*path, points[-1])), np.vstack((*way, ahead[-1]))
    side = np.stack((-way[:, 1], way[:, 0], 0 * way[:, 0]), axis=1)
    # Where the line runs straight up there is no side, and it narrows to a point.
    side *= _HALF / np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-6)
    return path - side, path + side


def line_pieces(edges, position, attitude):
    """The pieces of the line before the camera: distance in m, outline, two bright edges, number."""
    left, right = edges
    middle = (left[:-1] + right[:-1] + left[1:] + right[1:]) / 4
    distances = np.linalg.norm(middle - position, axis=1)
    left, right = (_camera_frame(edge, position, attitude) for edge in edges)

    def pixels(points):
        # Far outside the image the numbers would be too large for OpenCV.
        return np.round(np.clip(_pixels(points), -9999, 9999) * 16).astype(np.int32)

    pieces = []
    for i, distance in enumerate(distances):
        quad = np.array((left[i], left[i + 1], right[i + 1], right[i]))
        if (quad[:, 2] < NEAR).all():
            continue
        outline = pixels(_clip(quad))
        if (outline.max(0) < 0).any() or (outline.min(0) > (16 * WIDTH, 16 * HEIGHT)).any():
            continue
        bright = []
        for edge in (left[i:i + 2], right[i:i + 2]):
            if (edge[:, 2] >= NEAR).all():
                bright.append((pixels(edge), int(np.clip(14 / edge[:, 2].mean(), 1, 7))))
        pieces.append((distance, outline, bright, i))
    return pieces


def draw_line(image, pieces, near, far):
    """Draw the pieces of the line that are between `near` and `far` m from the drone."""
    chosen = [piece for piece in pieces if near < piece[0] <= far]
    mask = np.zeros((HEIGHT, WIDTH), np.uint8)
    for _, outline, _, _ in chosen:
        cv2.fillConvexPoly(mask, outline, 255, cv2.LINE_AA, 4)
    # One blend for all of them, so that neighbours do not add up.
    half = cv2.addWeighted(image, 0.5, np.full_like(image, (170, 130, 10)), 0.5, 0)
    cv2.copyTo(half, mask, image)
    for _, _, bright, _ in chosen:
        for points, width in bright:
            cv2.polylines(image, [points], False, (250, 220, 40), width, cv2.LINE_AA, 4)
