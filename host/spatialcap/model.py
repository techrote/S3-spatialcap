"""Bounded synthetic response model: controlled inverse problems, not electrostatics.

Counts and distances are model coordinates. No coefficient is fitted to ESP32-S3 data.
Raw samples, environment state and body truth are returned separately.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import islice
import math
from typing import Iterable, Sequence

import numpy as np

from .geometry import Geometry

MAX_BODIES = 4


@dataclass(frozen=True)
class Hand:
    position_mm: tuple[float, float, float]
    amplitude: float = 1.0
    extent_mm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    yaw_rad: float = 0.0

    def __post_init__(self):
        if len(self.position_mm) != 3 or not all(math.isfinite(v) and abs(v) <= 1e6 for v in self.position_mm):
            raise ValueError("body position must be a finite three-vector within +/-1e6 model mm")
        if not math.isfinite(self.amplitude) or not 0 <= self.amplitude <= 100:
            raise ValueError("body amplitude must be within [0,100]")
        if len(self.extent_mm) != 3 or not all(math.isfinite(v) and 0 <= v <= 1e4 for v in self.extent_mm):
            raise ValueError("body extent must be a finite three-vector within [0,1e4]")
        if not math.isfinite(self.yaw_rad):
            raise ValueError("body yaw must be finite")


@dataclass(frozen=True)
class ModelConfig:
    amplitude_counts: float = 2400.0
    reference_mm: float = 70.0
    softening_mm: float = 35.0
    falloff_power: float = 2.0
    cross_coupling: float = 0.02
    coupling_length_mm: float = 70.0
    common_mode_fraction: float = 0.015
    shield_mode: str = "none"
    shield_signal_scale: float = 0.8
    shield_noise_scale: float = 0.5

    def __post_init__(self):
        for key in ("amplitude_counts", "reference_mm", "softening_mm", "falloff_power", "coupling_length_mm"):
            value = getattr(self, key)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{key} must be finite and positive")
        if self.amplitude_counts > 1e9 or self.reference_mm > 1e4 or not 0.1 <= self.softening_mm <= 1e4 or self.falloff_power > 8:
            raise ValueError("response parameters exceed the bounded synthetic experiment domain")
        for key in ("cross_coupling", "common_mode_fraction"):
            if not 0 <= getattr(self, key) <= 1:
                raise ValueError(f"{key} must be within [0,1]")
        if self.shield_mode not in ("none", "passive", "driven"):
            raise ValueError("shield mode must be none, passive or driven")
        for key in ("shield_signal_scale", "shield_noise_scale"):
            value = getattr(self, key)
            if not math.isfinite(value) or not 0 <= value <= 2:
                raise ValueError(f"{key} must be within [0,2]")


class FieldModel:
    """Softened radial kernels plus bounded mixing and common-mode response.

    Extended bodies use seven weighted quadrature points (centre and +/- each axis),
    not a conducting-body solver. Shield factors are explicit sensitivity experiments;
    selecting 'driven' does not establish that physical shielding is beneficial.
    """

    def __init__(self, geometry: Geometry, config: ModelConfig | None = None):
        self.geometry = geometry
        self.config = config or ModelConfig()
        positions = geometry.positions
        distance = np.linalg.norm(positions[:, None, :] - positions[None, :, :], axis=2)
        mixing = np.exp(-distance / self.config.coupling_length_mm)
        np.fill_diagonal(mixing, 0)
        row_sums = mixing.sum(axis=1, keepdims=True)
        self.mixing = np.divide(mixing, row_sums, out=np.zeros_like(mixing), where=row_sums > 0)

    def response(self, hands: Iterable[Hand]) -> np.ndarray:
        cfg = self.config
        total = np.zeros(self.geometry.channel_count, dtype=float)
        for index, hand in enumerate(hands):
            if index >= MAX_BODIES:
                raise ValueError(f"at most {MAX_BODIES} body proxies are supported")
            centre = np.asarray(hand.position_mm, dtype=float)
            extents = np.asarray(hand.extent_mm, dtype=float)
            if np.any(extents):
                c, s = math.cos(hand.yaw_rad), math.sin(hand.yaw_rad)
                rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
                offsets = np.vstack((np.zeros(3), np.diag(extents), -np.diag(extents))) @ rotation.T
                weights = np.array([0.4] + [0.1] * 6)
            else:
                offsets, weights = np.zeros((1, 3)), np.ones(1)
            d2 = np.sum((self.geometry.positions[:, None, :] - (centre + offsets)[None, :, :]) ** 2, axis=2)
            kernel = (cfg.reference_mm ** 2 / (d2 + cfg.softening_mm ** 2)) ** (cfg.falloff_power / 2)
            total += cfg.amplitude_counts * hand.amplitude * (self.geometry.radii / 20) ** 2 * (kernel @ weights)
        total = total + cfg.cross_coupling * (self.mixing @ total)
        total += cfg.common_mode_fraction * float(np.mean(total))
        if cfg.shield_mode != "none":
            total *= cfg.shield_signal_scale
        return np.maximum(total, 0)


def predict_signal(geometry: Geometry, position: Sequence[float], *, amplitude: float = 1.0,
                   config: ModelConfig | None = None) -> np.ndarray:
    """Clean single point-proxy response for competing estimators and calibration grids."""
    return FieldModel(geometry, config).response([Hand(tuple(float(v) for v in position), amplitude)])


@dataclass(frozen=True)
class NoiseConfig:
    baseline_counts: float = 50000.0
    independent_std: float = 8.0
    correlated_std: float = 4.0
    drift_counts_per_second: float = 0.8
    random_walk_std_per_sqrt_second: float = 0.2
    saturation_counts: int = 1_000_000
    gain_std: float = 0.0
    polarity: int = 1

    def __post_init__(self):
        for key in ("baseline_counts", "independent_std", "correlated_std", "random_walk_std_per_sqrt_second", "gain_std"):
            value = getattr(self, key)
            if not math.isfinite(value) or not 0 <= value <= 4294967295:
                raise ValueError(f"{key} must be finite and within [0,2^32-1]")
        if not math.isfinite(self.drift_counts_per_second) or abs(self.drift_counts_per_second) > 1e9:
            raise ValueError("drift rate must be finite and within +/-1e9")
        if not 1 <= self.saturation_counts <= 4294967295:
            raise ValueError("saturation must fit unsigned raw counts")
        if self.polarity not in (-1, 1):
            raise ValueError("polarity must be +1 or -1")


class FieldSimulator:
    """Seeded streaming generator with fault and sequential-scan controls.

    frame(t_us, hands) returns (raw_frame, truth). A simulator cannot move backwards
    in time. Drop injection skips an entire sequence number and increments dropped_total;
    callers retain the next returned raw frame and its gap.
    """

    def __init__(self, geometry: Geometry, *, seed: int = 1, config: ModelConfig | None = None,
                 noise: NoiseConfig | None = None, channel_skew_us: int = 0):
        if not isinstance(channel_skew_us, int) or channel_skew_us < 0:
            raise ValueError("channel skew must be a nonnegative integer")
        self.geometry = geometry
        self.model = FieldModel(geometry, config)
        self.noise = noise or NoiseConfig()
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.channel_skew_us = channel_skew_us
        self.gains = np.clip(self.rng.normal(1, self.noise.gain_std, geometry.channel_count), 0.1, 3)
        self._walk = np.zeros(geometry.channel_count)
        self._offset = np.zeros(geometry.channel_count)
        self._last_us: int | None = None
        self._seq = 0
        self._dropped = 0

    def baseline_shift(self, counts: float | Sequence[float]) -> None:
        shift = np.broadcast_to(np.asarray(counts, dtype=float), (self.geometry.channel_count,))
        if not np.all(np.isfinite(shift)) or np.any(np.abs(self._offset + shift) > 1e12):
            raise ValueError("cumulative baseline shift must stay finite within +/-1e12 counts")
        self._offset += shift

    def frame(self, t_us: int, hands: Iterable[Hand] = (), *, invalid_channels: Iterable[int] = (),
              stuck_channels: dict[int, int] | None = None, drop: bool = False,
              velocity_mm_s: Sequence[float] | None = None) -> tuple[dict | None, dict]:
        if not isinstance(t_us, int) or isinstance(t_us, bool) or not 0 <= t_us <= 2**63 - 1:
            raise ValueError("timestamp must be a nonnegative int64")
        if self._last_us is not None and t_us <= self._last_us:
            raise ValueError("timestamps must be strictly increasing")
        dt = 0.0 if self._last_us is None else (t_us - self._last_us) / 1_000_000
        self._last_us = t_us
        self._walk += self.rng.normal(0, self.noise.random_walk_std_per_sqrt_second * math.sqrt(dt), self.geometry.channel_count)
        hands = tuple(islice(hands, MAX_BODIES + 1))
        if len(hands) > MAX_BODIES:
            raise ValueError(f"at most {MAX_BODIES} body proxies are supported")
        clean = self.model.response(hands)
        # Samples are time-offset by channel; one velocity proxy makes scan skew testable.
        if self.channel_skew_us and velocity_mm_s is not None:
            velocity = np.asarray(velocity_mm_s, dtype=float)
            if velocity.shape != (3,) or not np.all(np.isfinite(velocity)):
                raise ValueError("velocity must be a finite three-vector")
            for i in range(self.geometry.channel_count):
                offset_s = (i - self.geometry.channel_count + 1) * self.channel_skew_us / 1_000_000
                shifted = [Hand(tuple(np.asarray(h.position_mm) + velocity * offset_s), h.amplitude, h.extent_mm, h.yaw_rad) for h in hands]
                clean[i] = self.model.response(shifted)[i]
        baseline = self.noise.baseline_counts + self.noise.drift_counts_per_second * t_us / 1_000_000 + self._walk + self._offset
        noise_scale = 1 if self.model.config.shield_mode == "none" else self.model.config.shield_noise_scale
        noise = noise_scale * (self.rng.normal(0, self.noise.correlated_std) + self.rng.normal(0, self.noise.independent_std, self.geometry.channel_count))
        counts = baseline + self.noise.polarity * self.gains * clean + noise
        clipped = (counts <= 0) | (counts >= self.noise.saturation_counts)
        raw = np.rint(np.clip(counts, 0, self.noise.saturation_counts)).astype(np.uint64)
        valid = ~clipped
        for i in invalid_channels:
            if not 0 <= i < self.geometry.channel_count:
                raise ValueError("invalid channel index outside geometry")
            valid[i] = False
        for i, value in (stuck_channels or {}).items():
            if not 0 <= i < self.geometry.channel_count or not 0 <= value <= 4294967295:
                raise ValueError("stuck channel index/count outside bounds")
            raw[i] = value
            # Deliberately valid: inference must tolerate undiagnosed stuck channels.
        seq = self._seq
        self._seq += 1
        truth = {"evidence_class": "synthetic", "seq": seq, "t_us": t_us,
                 "hands": [asdict(h) for h in hands], "clean_signal": clean.tolist(),
                 "baseline": baseline.tolist(), "gains": self.gains.tolist(),
                 "clipped": clipped.tolist(), "injected_drop": drop}
        if drop:
            self._dropped += 1
            return None, truth
        frame = {"version": "0.1", "seq": seq, "t_us": t_us, "raw": raw.tolist(),
                 "valid": valid.tolist(), "scan_span_us": self.channel_skew_us * max(0, self.geometry.channel_count - 1),
                 "dropped_total": self._dropped}
        return frame, truth

    def metadata(self) -> dict:
        return {"evidence_class": "synthetic", "model": "softened-kernel-v1",
                "warning": "Not an electrostatic solver or ESP32-S3 transfer function",
                "seed": self.seed, "geometry": self.geometry.to_dict(), "model_config": asdict(self.model.config),
                "noise_config": asdict(self.noise), "channel_skew_us": self.channel_skew_us}


def trajectory(name: str, time_s: float, *, duration_s: float = 8.0) -> list[Hand]:
    """Analytic demonstrator paths; initial/final quiet windows are explicit."""
    if not math.isfinite(time_s) or not math.isfinite(duration_s) or duration_s <= 0:
        raise ValueError("trajectory times must be finite and duration positive")
    if time_s < 0.5 or time_s > duration_s - 0.5 or name == "idle":
        return []
    phase = (time_s - 0.5) / max(0.1, duration_s - 1)
    if name == "circle":
        return [Hand((55 * math.cos(4 * math.pi * phase), 55 * math.sin(4 * math.pi * phase), 55))]
    if name == "sweep":
        return [Hand((-95 + 190 * phase, 25 * math.sin(2 * math.pi * phase), 55))]
    if name == "approach":
        return [Hand((15, 10, 150 - 130 * math.sin(math.pi * phase)))]
    if name == "hold":
        return [Hand((25, -15, 55))]
    if name == "dual":
        return [Hand((-120 + 25 * math.sin(4 * math.pi * phase), 0, 50)), Hand((120, 35 * math.cos(4 * math.pi * phase), 65))]
    if name == "cross":
        return [Hand((-120 + 240 * phase, 0, 55)), Hand((120 - 240 * phase, 0, 55))]
    if name == "tremor":
        return [Hand((30 + 2 * math.sin(16 * math.pi * time_s), -10, 50))]
    raise ValueError(f"unknown synthetic trajectory {name!r}")
