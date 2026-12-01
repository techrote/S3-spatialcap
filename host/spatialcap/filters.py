"""Bounded timestamp-aware control filters; tuning is in the supplied signal units."""
from __future__ import annotations
from collections import deque
import math
import numpy as np


FILTER_KINDS = ("ema", "median", "one_euro", "alpha_beta", "kalman")


def _timestamp(t_us):
    if isinstance(t_us, bool) or not isinstance(t_us, (int, np.integer)) or not 0 <= t_us <= (1 << 63) - 1:
        raise ValueError("t_us must be a nonnegative signed-64-bit integer")
    return int(t_us)


class TimestampedFilter:
    """Independent channel filters with fixed-size state and explicit stale reset.

    update returns an ndarray. Invalid channels return zero and never update from
    the bad measurement; callers must retain their validity mask. Missing intervals
    longer than stale_us reset all channels rather than extrapolating indefinitely.
    A channel returning from an invalid sample starts fresh to avoid a derivative
    spike from treating a multi-frame gap as one ordinary sample interval.
    """
    def __init__(self, kind="one_euro", *, tau_s=0.04, median_window=5,
                 min_cutoff=1.5, beta=0.025, derivative_cutoff=1.0,
                 alpha=0.55, velocity_beta=0.08, process_variance=100.0,
                 measurement_variance=4.0, stale_us=250_000):
        if kind not in FILTER_KINDS:
            raise ValueError(f"kind must be one of {FILTER_KINDS}")
        for name, value in {"tau_s": tau_s, "min_cutoff": min_cutoff,
                            "derivative_cutoff": derivative_cutoff,
                            "process_variance": process_variance,
                            "measurement_variance": measurement_variance}.items():
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive")
        if not math.isfinite(beta) or beta < 0 or not 0 < alpha <= 1 or not 0 <= velocity_beta <= 1:
            raise ValueError("invalid adaptive or alpha-beta gains")
        if not isinstance(median_window, int) or not 1 <= median_window <= 31 or median_window % 2 == 0:
            raise ValueError("median_window must be odd and 1..31")
        if not isinstance(stale_us, int) or stale_us <= 0:
            raise ValueError("stale_us must be a positive integer")
        self.kind, self.tau_s, self.window = kind, tau_s, median_window
        self.min_cutoff, self.beta, self.derivative_cutoff = min_cutoff, beta, derivative_cutoff
        self.alpha, self.velocity_beta = alpha, velocity_beta
        self.process_variance, self.measurement_variance = process_variance, measurement_variance
        self.stale_us = stale_us
        self.reset()

    def reset(self):
        self.t_us = None
        self.x = None
        self.status = {"reset": True, "reason": "initial"}

    @staticmethod
    def _lowpass_alpha(cutoff, dt):
        ratio = 2.0 * math.pi * cutoff * dt
        return ratio / (1.0 + ratio)

    def _initialize(self, values, mask, t_us, reason):
        self.x = values.copy()
        self.v = np.zeros_like(values)
        self.dx = np.zeros_like(values)
        self.previous_raw = values.copy()
        self.last_valid = np.where(mask, t_us, 0).astype(np.int64)
        self.previous_valid = mask.copy()
        self.covariance = np.tile(np.diag([self.measurement_variance, 100.0]), (len(values), 1, 1))
        self.history = [deque([value] if ok else [], maxlen=self.window) for value, ok in zip(values, mask)]
        self.t_us = t_us
        self.status = {"reset": True, "reason": reason, "valid_fraction": float(mask.mean())}
        return np.where(mask, self.x, 0.0).copy()

    def update(self, values, t_us, valid=None):
        t_us = _timestamp(t_us)
        # Filters also support signed values, unlike positive field feature extraction.
        values = np.asarray(values, dtype=float)
        if values.ndim != 1 or not 1 <= len(values) <= 14:
            raise ValueError("values must contain 1..14 channels")
        mask = np.ones(values.shape, bool) if valid is None else np.asarray(valid, dtype=bool)
        if mask.shape != values.shape:
            raise ValueError("valid shape mismatch")
        mask = mask & np.isfinite(values)
        values = np.where(mask, values, 0.0)
        if self.t_us is not None and t_us <= self.t_us:
            raise ValueError("timestamps must increase strictly")
        if self.x is None:
            return self._initialize(values, mask, t_us, "initial")
        if self.x.shape != values.shape:
            raise ValueError("channel count changed; create a new filter")
        if t_us - self.t_us > self.stale_us:
            return self._initialize(values, mask, t_us, "stale_gap")
        dt = (t_us - self.t_us) * 1e-6
        reset_channels = mask & (~self.previous_valid | (t_us - self.last_valid > self.stale_us))
        for i in np.flatnonzero(reset_channels):
            self.x[i], self.v[i], self.dx[i], self.previous_raw[i] = values[i], 0.0, 0.0, values[i]
            self.covariance[i] = np.diag([self.measurement_variance, 100.0])
            self.history[i].clear()
        updating = mask & ~reset_channels
        if self.kind == "ema":
            a = -math.expm1(-dt / self.tau_s)
            self.x[updating] += a * (values[updating] - self.x[updating])
        elif self.kind == "median":
            for i in np.flatnonzero(mask):
                self.history[i].append(float(values[i]))
                self.x[i] = float(np.median(self.history[i]))
        elif self.kind == "one_euro":
            raw_dx = (values - self.previous_raw) / dt
            da = self._lowpass_alpha(self.derivative_cutoff, dt)
            self.dx[updating] += da * (raw_dx[updating] - self.dx[updating])
            cutoff = self.min_cutoff + self.beta * np.abs(self.dx)
            a = self._lowpass_alpha(cutoff, dt)
            self.x[updating] += a[updating] * (values[updating] - self.x[updating])
        elif self.kind == "alpha_beta":
            predicted = self.x + self.v * dt
            innovation = values - predicted
            self.x[updating] = predicted[updating] + self.alpha * innovation[updating]
            self.v[updating] += self.velocity_beta * innovation[updating] / dt
        elif self.kind == "kalman":
            transition = np.array([[1.0, dt], [0.0, 1.0]])
            process = self.process_variance * np.array([[dt ** 4 / 4.0, dt ** 3 / 2.0],
                                                        [dt ** 3 / 2.0, dt ** 2]])
            for i in np.flatnonzero(updating):
                state = transition @ np.array([self.x[i], self.v[i]])
                covariance = transition @ self.covariance[i] @ transition.T + process
                gain = covariance[:, 0] / (covariance[0, 0] + self.measurement_variance)
                state += gain * (values[i] - state[0])
                correction = np.eye(2) - np.outer(gain, [1.0, 0.0])
                # Joseph covariance update retains PSD under finite precision.
                self.covariance[i] = correction @ covariance @ correction.T + self.measurement_variance * np.outer(gain, gain)
                self.x[i], self.v[i] = state
        self.previous_raw[mask] = values[mask]
        self.last_valid[mask] = t_us
        self.previous_valid = mask.copy()
        self.t_us = t_us
        self.status = {"reset": bool(reset_channels.any()), "reason": "channel_reentry" if reset_channels.any() else "ok",
                       "valid_fraction": float(mask.mean())}
        return np.where(mask, self.x, 0.0).copy()


class HysteresisGate:
    """Presence gate with separate activation/release dwell and stale release."""
    def __init__(self, on_threshold, off_threshold, on_us=20_000, off_us=80_000, stale_us=250_000):
        if not np.all(np.isfinite([on_threshold, off_threshold])) or not 0 <= off_threshold < on_threshold:
            raise ValueError("0 <= off_threshold < on_threshold required")
        if not all(isinstance(x, int) and x >= 0 for x in (on_us, off_us)) or stale_us <= 0:
            raise ValueError("nonnegative dwell and positive stale interval required")
        self.on_threshold, self.off_threshold = on_threshold, off_threshold
        self.on_us, self.off_us, self.stale_us = on_us, off_us, stale_us
        self.active, self.pending, self.t_us = False, None, None

    def update(self, strength, t_us, valid=True):
        t_us = _timestamp(t_us)
        if self.t_us is not None and t_us <= self.t_us:
            raise ValueError("timestamps must increase strictly")
        stale = self.t_us is not None and t_us - self.t_us > self.stale_us
        self.t_us = t_us
        if stale or not valid or not math.isfinite(strength):
            self.active, self.pending = False, None
            return False
        crossing = strength <= self.off_threshold if self.active else strength >= self.on_threshold
        if not crossing:
            self.pending = None
            return self.active
        if self.pending is None:
            self.pending = t_us
        dwell = self.off_us if self.active else self.on_us
        if t_us - self.pending >= dwell:
            self.active, self.pending = not self.active, None
        return self.active
