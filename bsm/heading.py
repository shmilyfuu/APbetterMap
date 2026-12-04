"""根据小地图中心金色箭头估计顺时针航向。"""
import math

import cv2
import numpy as np

from .locator import CENTER, normalized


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
    rows, columns = np.where(labels == component)
    points = np.column_stack((columns, rows)).astype(np.float32)
    centered = points-points.mean(axis=0)
    values, vectors = np.linalg.eigh(centered.T @ centered)
    if values[1] < 1.22*values[0]:
        return None
    axis = vectors[:, 1]
    projections = centered @ axis
    if abs(projections.max()+projections.min()) < .35:
        return None
    if projections.max() < -projections.min():
        axis = -axis
    return math.degrees(math.atan2(float(axis[0]), -float(axis[1]))) % 360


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
