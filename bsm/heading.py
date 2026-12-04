"""根据小地图中心金色箭头的完整轮廓估计顺时针航向。"""
from functools import lru_cache
import math

import cv2
import numpy as np

from .locator import CENTER, normalized

SHAPE_SIZE = 40
SHAPE_AREA = 220
ANGLE_STEP = 2
MIN_OVERLAP = .70
MIN_DIRECTION_MARGIN = .05
_POPCOUNT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def normalized_shape(mask):
    moments = cv2.moments(mask, binaryImage=True)
    area = moments["m00"]
    if area < 1:
        return None
    scale = math.sqrt(SHAPE_AREA / area)
    center = (SHAPE_SIZE - 1) / 2
    transform = np.array([
        [scale, 0, center - scale * moments["m10"] / area],
        [0, scale, center - scale * moments["m01"] / area],
    ], dtype=np.float32)
    return cv2.warpAffine(mask, transform, (SHAPE_SIZE, SHAPE_SIZE),
                          flags=cv2.INTER_NEAREST)


@lru_cache(maxsize=1)
def arrow_templates():
    masks = []
    # Build north-pointing triangular and notched silhouettes of varying proportions.
    for angle in range(0, 360, ANGLE_STEP):
        radians = math.radians(angle)
        rotation = np.array([[math.cos(radians), -math.sin(radians)],
                             [math.sin(radians), math.cos(radians)]])
        for width in (.45, .60, .75, .90, 1.05, 1.20):
            for notch in (0, .15, .30, .45):
                vertices = np.array([[0, -1], [width / 2, 0], [0, -notch],
                                     [-width / 2, 0]], dtype=np.float32)
                moments = cv2.moments(vertices)
                center = np.array([moments["m10"], moments["m01"]]) / moments["m00"]
                points = (vertices - center) @ rotation.T
                points *= math.sqrt(SHAPE_AREA / moments["m00"])
                points += (SHAPE_SIZE - 1) / 2
                mask = np.zeros((SHAPE_SIZE, SHAPE_SIZE), dtype=np.uint8)
                cv2.fillPoly(mask, [np.rint(points * 16).astype(np.int32)], 1, shift=4)
                masks.append(np.packbits(mask.ravel()))
    templates = np.stack(masks)
    areas = _POPCOUNT[templates].sum(axis=1)
    return templates, areas


def silhouette_heading(mask):
    shape = normalized_shape(mask)
    if shape is None:
        return None
    packed = np.packbits(shape.ravel() != 0)
    area = _POPCOUNT[packed].sum()
    templates, template_areas = arrow_templates()
    intersections = _POPCOUNT[np.bitwise_and(templates, packed)].sum(axis=1)
    overlap = intersections / (template_areas + area - intersections)
    scores = overlap.reshape(360 // ANGLE_STEP, -1).max(axis=1)
    best = int(scores.argmax())
    angles = np.arange(len(scores)) * ANGLE_STEP
    direction = best * ANGLE_STEP
    distances = np.abs((angles - direction + 180) % 360 - 180)
    alternative = scores[distances >= 60].max()
    if scores[best] < MIN_OVERLAP or scores[best] - alternative < MIN_DIRECTION_MARGIN:
        return None
    return float(direction)


def estimate_heading(frame):
    frame = normalized(frame)
    x, y = CENTER
    crop = frame[y-14:y+15, x-14:x+15]
    if crop.shape[:2] != (29, 29):
        return None
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    gold = cv2.inRange(hsv, (12, 100, 185), (42, 255, 255))
    _, labels, stats, centroids = cv2.connectedComponentsWithStats(gold)
    near = [i for i in np.unique(labels[11:18, 11:18])
            if i and 24 <= stats[i, cv2.CC_STAT_AREA] <= 260]
    if not near:
        return None
    component = min(near, key=lambda i: math.dist(centroids[i], (14, 14)))
    left, top, width, height, _ = stats[component]
    if left == 0 or top == 0 or left + width >= 29 or top + height >= 29:
        return None
    return silhouette_heading((labels == component).astype(np.uint8))


def angle_delta(target, origin):
    return (target - origin + 180.0) % 360.0 - 180.0


class HeadingTracker:
    """保留短暂缺测前的航向，并确认幅度较大的角度变化。"""

    HOLD_SECONDS = 2.0
    JUMP_DEGREES = 75.0
    CONFIRM_DEGREES = 30.0
    SMOOTH_SECONDS = .065
    DEADBAND_DEGREES = 2.0

    def __init__(self):
        self.reset()

    def reset(self):
        self.context = None
        self.angle = self.last_valid = self.pending = None

    def update(self, measured, now, context):
        if context is None:
            self.reset()
            return None
        if context != self.context:
            self.reset()
            self.context = context

        if self.last_valid is not None and now - self.last_valid > self.HOLD_SECONDS:
            self.angle = self.last_valid = self.pending = None

        if measured is None or not math.isfinite(measured):
            if self.pending is not None and now - self.pending[1] > self.HOLD_SECONDS:
                self.pending = None
            return self.angle

        measured %= 360.0
        if self.angle is None:
            self.angle, self.last_valid = measured, now
            return self.angle

        delta = angle_delta(measured, self.angle)
        if abs(delta) >= self.JUMP_DEGREES:
            if (self.pending is None or now - self.pending[1] > self.HOLD_SECONDS
                    or abs(angle_delta(measured, self.pending[0])) > self.CONFIRM_DEGREES):
                self.pending = measured, now
                return self.angle
            self.angle = measured
        elif abs(delta) > self.DEADBAND_DEGREES:
            dt = max(0.0, now - self.last_valid)
            alpha = -math.expm1(-dt / self.SMOOTH_SECONDS)
            self.angle = (self.angle + delta * alpha) % 360.0
        self.last_valid = now
        self.pending = None
        return self.angle
