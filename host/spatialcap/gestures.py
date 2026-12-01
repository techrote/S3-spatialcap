"""Bounded interpretable field-motion primitives.

Approach/retreat denote rising/falling strength, not measured distance. Spatial
rates describe electrode centroids, not verified hand motion.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass
import math
import numpy as np
from .filters import _timestamp


def _zero_motion(reason):
    return {"velocity": [0.0, 0.0, 0.0], "speed": 0.0,
            "acceleration": [0.0, 0.0, 0.0], "curvature": 0.0,
            "strength_velocity": 0.0, "relative_strength_velocity": 0.0,
            "vector_velocity": 0.0, "motion_valid": False, "motion_reason": reason}


class MotionTracker:
    def __init__(self, smoothing_s=0.04, stale_us=250_000):
        if not math.isfinite(smoothing_s) or smoothing_s < 0 or not isinstance(stale_us, int) or stale_us <= 0:
            raise ValueError("nonnegative smoothing and positive stale interval required")
        self.smoothing_s, self.stale_us = smoothing_s, stale_us
        self.t_us, self.previous = None, None
        self.velocity = np.zeros(3)
        self.strength_velocity = 0.0

    def update(self, features, t_us):
        t_us = _timestamp(t_us)
        if self.t_us is not None and t_us <= self.t_us:
            raise ValueError("timestamps must increase strictly")
        dt = None if self.t_us is None else (t_us - self.t_us) * 1e-6
        stale = self.t_us is not None and t_us - self.t_us > self.stale_us
        self.t_us = t_us
        centroid = features.get("centroid")
        strength = float(features.get("strength", 0.0))
        weights = np.asarray(features.get("proportions", []), dtype=float)
        eligible = bool(features.get("active", False)) and centroid is not None and features.get("valid_fraction", 1.0) >= 0.999
        if eligible:
            centroid = np.asarray(centroid, dtype=float)
            eligible = centroid.shape == (3,) and np.all(np.isfinite(centroid)) and math.isfinite(strength) and strength > 0
            eligible = eligible and weights.ndim == 1 and 1 <= len(weights) <= 14 and np.all(np.isfinite(weights))
        if not eligible:
            self.previous, self.velocity, self.strength_velocity = None, np.zeros(3), 0.0
            return _zero_motion("inactive_or_invalid")
        current = (centroid.copy(), strength, weights.copy())
        if self.previous is None or stale or self.previous[2].shape != weights.shape:
            self.previous, self.velocity, self.strength_velocity = current, np.zeros(3), 0.0
            return _zero_motion("stale_gap" if stale else "initial")
        alpha = 1.0 if self.smoothing_s == 0 else -math.expm1(-dt / self.smoothing_s)
        raw_velocity = (centroid - self.previous[0]) / dt
        velocity = self.velocity + alpha * (raw_velocity - self.velocity)
        acceleration = (velocity - self.velocity) / dt
        strength_rate = (strength - self.previous[1]) / dt
        self.strength_velocity += alpha * (strength_rate - self.strength_velocity)
        speed = float(np.linalg.norm(velocity))
        curvature = float(np.linalg.norm(np.cross(velocity, acceleration)) / max(speed ** 3, 1e-9)) if speed > 1e-3 else 0.0
        result = {"velocity": velocity.tolist(), "speed": speed, "acceleration": acceleration.tolist(),
                  "curvature": min(curvature, 1e3), "strength_velocity": float(self.strength_velocity),
                  "relative_strength_velocity": float(self.strength_velocity / max(strength, self.previous[1], 1e-9)),
                  "vector_velocity": float(np.linalg.norm(weights - self.previous[2]) / dt),
                  "motion_valid": True, "motion_reason": "ok"}
        self.previous, self.velocity = current, velocity
        return result


@dataclass(frozen=True)
class GestureConfig:
    hold_speed: float = 4.0
    hold_relative_rate: float = 0.15
    hold_us: int = 500_000
    sweep_speed: float = 25.0
    approach_relative_rate: float = 0.6
    motion_dwell_us: int = 60_000
    stale_us: int = 250_000
    circle_window_us: int = 2_500_000
    circle_min_radius: float = 8.0
    event_cooldown_us: int = 700_000
    history_capacity: int = 256


class GestureTracker:
    """Holds, sweeps, strength approach/retreat, stabs, circles and tremor.

    Events are transitions/pulses, so a held gesture cannot flood a note generator.
    Invalid, inactive or stale input releases state and clears history.
    """
    def __init__(self, config=None):
        self.config = GestureConfig() if config is None else config
        if not isinstance(self.config.history_capacity, int) or not 16 <= self.config.history_capacity <= 1024:
            raise ValueError("history capacity must be 16..1024")
        if any(not isinstance(value, int) or value <= 0 for value in (self.config.hold_us, self.config.stale_us,
                  self.config.circle_window_us, self.config.event_cooldown_us, self.config.motion_dwell_us)):
            raise ValueError("gesture time intervals must be positive")
        if any(not math.isfinite(value) or value <= 0 for value in (self.config.hold_speed,
                  self.config.hold_relative_rate, self.config.sweep_speed,
                  self.config.approach_relative_rate, self.config.circle_min_radius)):
            raise ValueError("gesture thresholds must be finite and positive")
        self.motion = MotionTracker(stale_us=self.config.stale_us)
        self.history = deque(maxlen=self.config.history_capacity)
        self.state, self.candidate, self.candidate_since = "idle", None, None
        self.last_pulse = -10**15
        self.stab_start, self.stab_strength, self.stab_peak = None, 0.0, 0.0
        self.t_us = None

    def _release(self, motion, reason):
        events = ["release"] if self.state != "idle" else []
        self.state, self.candidate, self.candidate_since = "idle", None, None
        self.history.clear()
        self.stab_start = None
        return {**motion, "gesture": "idle", "state": "idle", "events": events,
                "reason": reason, "direction": [0.0, 0.0, 0.0]}

    def _circle(self):
        if len(self.history) < 12:
            return False
        points = np.array([item[1] for item in self.history])[:, :2]
        center = points.mean(axis=0)
        radii = np.linalg.norm(points - center, axis=1)
        radius = float(np.median(radii))
        if radius < self.config.circle_min_radius or np.std(radii) > radius * 0.4:
            return False
        angles = np.unwrap(np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0]))
        increments = np.diff(angles)
        signed, total = abs(float(increments.sum())), float(np.abs(increments).sum())
        closed = np.linalg.norm(points[-1] - points[0]) < radius * 1.1
        return signed > 1.7 * math.pi and signed / max(total, 1e-9) > 0.8 and closed

    def _tremor(self, t_us):
        recent = [item for item in self.history if t_us - item[0] <= 700_000]
        if len(recent) < 12 or recent[-1][0] - recent[0][0] < 450_000:
            return False
        points = np.array([item[1] for item in recent])[:, :2]
        spans = np.ptp(points, axis=0)
        axis = int(np.argmax(spans))
        if not 2.0 <= spans[axis] <= 20.0:
            return False
        velocity = np.diff(points[:, axis])
        signs = np.sign(velocity[np.abs(velocity) > 0.15])
        reversals = int(np.count_nonzero(signs[1:] != signs[:-1]))
        return reversals >= 5

    def update(self, features, t_us):
        motion = self.motion.update(features, t_us)
        t_us = int(t_us)
        previous_time, self.t_us = self.t_us, t_us
        if not features.get("active", False) or features.get("valid_fraction", 1.0) < 0.999:
            return self._release(motion, "inactive_or_invalid")
        if previous_time is not None and t_us - previous_time > self.config.stale_us:
            return self._release(motion, "stale_gap")
        if features.get("centroid") is None:
            return self._release(motion, "no_centroid")
        if motion["motion_reason"] == "inactive_or_invalid":
            return self._release(motion, "invalid_features")
        if not motion["motion_valid"]:
            self.state = "present"
            return {**motion, "gesture": "present", "state": "present", "events": ["enter"],
                    "reason": "initial", "direction": [0.0, 0.0, 0.0]}
        centroid = np.asarray(features["centroid"], dtype=float)
        strength = float(features["strength"])
        self.history.append((t_us, centroid.copy()))
        while self.history and t_us - self.history[0][0] > self.config.circle_window_us:
            self.history.popleft()
        rate, speed = motion["relative_strength_velocity"], motion["speed"]
        if rate > 2.0 and self.stab_start is None:
            self.stab_start, self.stab_strength, self.stab_peak = t_us, strength, strength
        if self.stab_start is not None:
            self.stab_peak = max(self.stab_peak, strength)
            if t_us - self.stab_start > 400_000:
                self.stab_start = None
        pulse = None
        if t_us - self.last_pulse >= self.config.event_cooldown_us:
            if self.stab_start is not None and rate < -1.2 and self.stab_peak > self.stab_strength * 1.25:
                pulse, self.stab_start = "stab", None
            elif self._circle():
                pulse = "circle"
                self.history.clear()
            elif self._tremor(t_us):
                pulse = "tremor"
                self.history.clear()
        direction = (np.asarray(motion["velocity"]) / speed).tolist() if speed > 1e-9 else [0.0, 0.0, 0.0]
        if pulse is not None:
            self.last_pulse = t_us
            return {**motion, "gesture": pulse, "state": self.state, "events": [pulse],
                    "reason": "bounded_temporal_pattern", "direction": direction}
        if abs(rate) < self.config.hold_relative_rate and speed < self.config.hold_speed:
            candidate, dwell = "hold", self.config.hold_us
        elif rate > self.config.approach_relative_rate:
            candidate, dwell = "approach", self.config.motion_dwell_us
        elif rate < -self.config.approach_relative_rate:
            candidate, dwell = "retreat", self.config.motion_dwell_us
        elif speed > self.config.sweep_speed:
            candidate, dwell = "sweep", self.config.motion_dwell_us
        else:
            candidate, dwell = "present", 0
        if candidate != self.candidate:
            self.candidate, self.candidate_since = candidate, t_us
        events = []
        if t_us - self.candidate_since >= dwell and candidate != self.state:
            self.state = candidate
            events = [candidate]
        return {**motion, "gesture": self.state, "state": self.state, "events": events,
                "reason": "field_strength_proxy" if self.state in ("approach", "retreat") else "centroid_motion",
                "direction": direction}
