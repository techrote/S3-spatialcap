"""Conservative calibration: a stationary hand is never silently absorbed into idle."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from typing import Sequence
import numpy as np


@dataclass(frozen=True)
class CalibrationConfig:
    startup_frames: int = 32
    noise_floor: float = 1.0
    presence_sigma: float = 5.0
    release_sigma: float = 3.0
    idle_tau_s: float = 30.0
    shift_sigma: float = 12.0
    polarity: int = 1
    stale_after_s: float = 0.25
    stuck_after_s: float = 2.0
    maximum_count: int = 4294967295

    def __post_init__(self):
        if not isinstance(self.startup_frames, int) or isinstance(self.startup_frames, bool) or not 4 <= self.startup_frames <= 4096:
            raise ValueError("startup_frames must be within 4..4096")
        for key in ("noise_floor", "presence_sigma", "release_sigma", "idle_tau_s", "shift_sigma", "stale_after_s", "stuck_after_s"):
            if not math.isfinite(getattr(self, key)) or getattr(self, key) <= 0:
                raise ValueError(f"{key} must be finite and positive")
        if self.release_sigma >= self.presence_sigma:
            raise ValueError("release threshold must be below presence threshold")
        if isinstance(self.polarity, bool) or self.polarity not in (-1, 1):
            raise ValueError("polarity must be +1 or -1")
        if not isinstance(self.maximum_count, int) or isinstance(self.maximum_count, bool) or not 1 <= self.maximum_count <= 4294967295:
            raise ValueError("maximum count must fit uint32")
        if not 1e-6 <= self.noise_floor <= self.maximum_count:
            raise ValueError("noise floor must be within [1e-6, maximum_count]")


class BaselineCalibrator:
    """Bounded idle median/MAD startup and externally gated slow adaptation.

    update(raw,t_us,valid=None,verified_idle=False) returns separate raw-derived
    values. reset() starts a new verified-idle calibration; record it in metadata.
    Quiet and motionless do not prove no hand, so unverified interaction cannot
    update the baseline. Startup with a hand is unknowable without idle authority.
    """

    def __init__(self, channel_count: int, *, baseline: Sequence[float] | None = None,
                 noise: Sequence[float] | None = None, gains: Sequence[float] | None = None,
                 config: CalibrationConfig | None = None):
        if not isinstance(channel_count, int) or isinstance(channel_count, bool) or not 1 <= channel_count <= 14:
            raise ValueError("channel count must be within 1..14")
        self.channel_count = channel_count
        self.config = config or CalibrationConfig()
        self.gains = self._vector(gains if gains is not None else np.ones(channel_count), "gains")
        if np.any(self.gains <= 0) or np.any(self.gains > 1e6):
            raise ValueError("normalization gains must be within (0,1e6]")
        self.baseline = None if baseline is None else self._vector(baseline, "baseline")
        if self.baseline is not None and (np.any(self.baseline < 0) or np.any(self.baseline > self.config.maximum_count)):
            raise ValueError("baseline outside configured count range")
        self.noise = self._vector(noise if noise is not None else np.full(channel_count, self.config.noise_floor), "noise")
        if np.any(self.noise <= 0) or np.any(self.noise > self.config.maximum_count):
            raise ValueError("noise estimates must be within (0, maximum_count]")
        self.noise = np.maximum(self.noise, self.config.noise_floor)
        self._startup: deque[np.ndarray] = deque(maxlen=self.config.startup_frames)
        self._last_us: int | None = None
        self._last_raw: np.ndarray | None = None
        self._flat_s = np.zeros(channel_count)
        self._active = False
        self._shift_latched = False
        self.calibration_epoch = 0

    def _vector(self, value, name: str) -> np.ndarray:
        result = np.asarray(value, dtype=float)
        if result.shape != (self.channel_count,) or not np.all(np.isfinite(result)):
            raise ValueError(f"{name} must be a finite vector matching channel count")
        return result.copy()

    @property
    def ready(self) -> bool:
        return self.baseline is not None

    def reset(self) -> None:
        self.baseline = None
        self._startup.clear()
        self._active = False
        self._shift_latched = False
        self._last_raw = None
        self._flat_s.fill(0)
        self.calibration_epoch += 1

    def update(self, raw: Sequence[float], t_us: int, valid: Sequence[bool] | None = None,
               *, verified_idle: bool = False) -> dict:
        values = self._vector(raw, "raw")
        if np.any(values < 0) or np.any(values > 4294967295):
            raise ValueError("raw values outside unsigned count range")
        if not isinstance(t_us, int) or isinstance(t_us, bool) or not 0 <= t_us <= 2**63 - 1:
            raise ValueError("timestamp must be a nonnegative int64")
        if self._last_us is not None and t_us <= self._last_us:
            raise ValueError("timestamps must be strictly increasing")
        dt = 0.0 if self._last_us is None else (t_us - self._last_us) / 1_000_000
        stale_gap = self._last_us is not None and dt > self.config.stale_after_s
        mask = np.ones(self.channel_count, dtype=bool) if valid is None else np.asarray(valid)
        if mask.shape != (self.channel_count,) or mask.dtype != np.bool_:
            raise ValueError("validity vector must contain booleans matching channel count")
        mask = mask.copy()
        # Commit the timestamp only after validating the complete input frame.
        self._last_us = t_us
        faults = []
        saturation = (values <= 0) | (values >= self.config.maximum_count)
        mask &= ~saturation
        if np.any(saturation):
            faults.append("saturated_or_zero_count")
        if not np.all(mask):
            faults.append("invalid_channels")
        if stale_gap:
            faults.append("timestamp_gap")
        if self._last_raw is not None and not stale_gap:
            same = values == self._last_raw
            self._flat_s = np.where(same & mask, self._flat_s + dt, 0)
            if np.any(self._flat_s >= self.config.stuck_after_s) and np.any(~same & mask):
                faults.append("stuck_channel_suspect")
        self._last_raw = values.copy()
        if self.baseline is None:
            if stale_gap:
                self._startup.clear()
            if verified_idle and np.all(mask):
                self._startup.append(values.copy())
            else:
                self._startup.clear()
            if len(self._startup) == self.config.startup_frames:
                window = np.asarray(self._startup)
                self.baseline = np.median(window, axis=0)
                mad = np.median(np.abs(window - self.baseline), axis=0)
                self.noise = np.maximum(1.4826 * mad, self.config.noise_floor)
                self.calibration_epoch += 1
            else:
                return self._result(np.zeros(self.channel_count), np.zeros(self.channel_count), mask,
                                    False, "calibration_required", faults, False, False)
        signed = self.config.polarity * (values - self.baseline)
        standardized = signed / self.noise
        level = float(np.max(standardized[mask])) if np.any(mask) else 0
        threshold = self.config.release_sigma if self._active else self.config.presence_sigma
        active = level >= threshold and bool(np.any(mask)) and not stale_gap
        self._active = active
        shifted = bool(np.any(mask) and np.mean(np.abs(standardized[mask]) >= self.config.shift_sigma) >= 0.7)
        # A global unverified excursion may be a close hand, not environmental drift.
        if verified_idle and shifted:
            self._shift_latched = True
        if self._shift_latched:
            faults.append("baseline_shift_requires_recalibration")
        adapted = False
        if verified_idle and not active and not self._shift_latched and not stale_gap and dt > 0:
            alpha = -math.expm1(-min(dt, 1.0) / self.config.idle_tau_s)
            self.baseline[mask] += alpha * (values[mask] - self.baseline[mask])
            adapted = True
        signal = np.where(mask & (standardized >= self.config.release_sigma), np.maximum(signed, 0) * self.gains, 0)
        if not active or self._shift_latched:
            signal.fill(0)
            active = False
        reason = "baseline_shift" if self._shift_latched else "stale_gap" if stale_gap else "active" if active else "idle"
        return self._result(signal, signed, mask, active, reason, faults, adapted, self._shift_latched)

    def _result(self, signal, signed, valid, active, reason, faults, adapted, shift):
        return {"signal": signal, "signed_delta": signed,
                "baseline": None if self.baseline is None else self.baseline.copy(),
                "noise": self.noise.copy(), "valid": valid, "active": active,
                "ready": self.ready, "reason": reason, "faults": tuple(faults),
                "baseline_adapted": adapted, "baseline_shift": shift,
                "calibration_epoch": self.calibration_epoch,
                "startup_progress": len(self._startup) / self.config.startup_frames}

    def snapshot(self) -> dict:
        return {"method": "verified-idle-median-mad-v1", "epoch": self.calibration_epoch,
                "baseline": None if self.baseline is None else self.baseline.tolist(),
                "noise_sigma": self.noise.tolist(), "noise": self.noise.tolist(),
                "noise_alias_note": "noise is retained for pre-integration callers; new sessions use noise_sigma",
                "gains": self.gains.tolist(),
                "polarity": self.config.polarity,
                "authority": "operator-verified idle required; quiet hand is not automatically identifiable"}
