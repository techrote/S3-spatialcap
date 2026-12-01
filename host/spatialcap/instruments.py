"""Six bounded, independent musical interpretations of a field vector.

NumPy reference renderer, not an ESP32 real-time performance claim. Synthesis
uses an audio sample clock; irregular control timestamps are replayed separately.
No import opens audio devices. Output is stereo float32, conservatively limited.
"""
from __future__ import annotations

from collections import deque
from itertools import islice
import math
from typing import Iterable, Mapping
import numpy as np

INSTRUMENTS = {
    "vector-theremin": "Continuous harmonic voice: centroid pitch, direction pan, spread and uncertainty colour",
    "field-resonator": "Electrode-driven damped coupled resonators; positive field change excites the object",
    "orbital-hand": "Eight persistent orbiters; meridian crossings trigger pentatonic pulses",
    "spatial-swarm": "Eight interacting particles; field attraction and separation become a moving chord",
    "gesture-memory": "Bounded trajectory loop with mutation and attraction toward the live field",
    "direct-electrode": "One coupled oscillator per electrode; no reconstructed coordinates",
}

_SCALE = np.array([0, 3, 5, 7, 10, 12, 15, 17, 19, 22, 24, 27, 29, 31], dtype=float)
_TAU = 2 * math.pi


def _finite(value, default=0.0):
    if value is None:
        return default
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("nonfinite instrument control")
    return result


class InstrumentEngine:
    MAX_BLOCK = 8192
    MAX_MEMORY = 512
    STALE_S = 0.25

    def __init__(self, name="direct-electrode", sample_rate=48000, channels=7, seed=1,
                 strength_scale=1000.0):
        name = name.lower().replace("_", " ").replace(" ", "-")
        if name not in INSTRUMENTS:
            raise ValueError(f"unknown instrument {name}; choose {tuple(INSTRUMENTS)}")
        if type(sample_rate) is not int or not 8000 <= sample_rate <= 96000:
            raise ValueError("sample rate must be 8000..96000")
        if type(channels) is not int or not 1 <= channels <= 14:
            raise ValueError("channel count must be 1..14")
        if not math.isfinite(strength_scale) or strength_scale <= 0:
            raise ValueError("strength scale must be positive")
        self.name, self.sample_rate, self.channels = name, sample_rate, channels
        self.strength_scale = strength_scale
        self.rng = np.random.default_rng(seed)
        self.phase = np.zeros(16)
        self.weights = np.zeros(channels)
        self.previous_weights = np.zeros(channels)
        # level, pitch in MIDI notes, timbre, pan, motion, spread, uncertainty
        self.target = np.array([0, 60, 0.3, 0, 0, 0.5, 0.0], dtype=float)
        self.smooth = self.target.copy()
        self.last_t_us = None
        self.samples_since_update = self.total_samples = 0
        self.stale_count = 0
        self._stale = False
        self.resonators = np.zeros(channels, dtype=np.complex128)
        self.orbit_angle = np.arange(8) * _TAU / 8
        self.orbit_energy = np.zeros(8)
        self.orbit_speed = np.linspace(0.35, 1.05, 8)
        self.orbit_note = 48 + _SCALE[:8].copy()
        self.orbit_envelope = np.zeros(8)
        self.spawn_cursor, self.last_spawn_us = 0, None
        self.swarm = self.rng.uniform(-0.7, 0.7, (8, 2))
        self.swarm_velocity = np.zeros((8, 2))
        self.memory = deque(maxlen=self.MAX_MEMORY)
        self.memory_play = []
        self.memory_position = 0.0
        self.memory_recording = True
        self.memory_mutation = 0.08
        self.memory_attraction = 0.3
        self._memory_clock = 0
        self._memory_cached = self.target.copy()
        self._previous_active = False
        self._previous_gesture = "idle"

    def update(self, control: Mapping):
        t_us = control.get("t_us")
        if type(t_us) is not int or t_us < 0 or (self.last_t_us is not None and t_us < self.last_t_us):
            raise ValueError("instrument requires a monotonic nonnegative microsecond timestamp")
        weights = np.asarray(control.get("proportions", []), dtype=float)
        if weights.size == 0 and "signal" in control:
            weights = np.asarray(control["signal"], dtype=float)
        if weights.shape != (self.channels,) or not np.isfinite(weights).all() or np.any(weights < 0):
            raise ValueError("instrument requires the configured finite nonnegative channel vector")
        total = float(weights.sum())
        if not math.isfinite(total):
            raise ValueError("field vector total exceeds finite numeric range")
        weights = weights / total if total > 0 else np.zeros(self.channels)
        strength = _finite(control.get("strength", 0))
        if strength < 0:
            raise ValueError("negative strength")
        active = bool(control.get("active", strength > 0)) and not bool(control.get("stale", False))
        level = -math.expm1(-strength / self.strength_scale) if active else 0.0
        center = control.get("centroid")
        center = np.zeros(3) if center is None else np.asarray(center, dtype=float)
        if center.ndim != 1 or center.size < 2 or not np.isfinite(center).all():
            raise ValueError("invalid centroid/control position")
        velocity = np.asarray(control.get("velocity", [0, 0, 0]), dtype=float)
        if not np.isfinite(velocity).all():
            raise ValueError("invalid velocity")
        motion = min(1.0, float(np.linalg.norm(velocity)) / 500.0)
        spread = min(1.0, max(0.0, _finite(control.get("spread", 0)) / 120.0))
        uncertainty = 1 - min(1.0, max(0.0, _finite(control.get("confidence", 0))))
        entropy = min(1.0, max(0.0, _finite(control.get("entropy", 0))))
        angle = math.atan2(center[1], center[0]) if np.linalg.norm(center[:2]) > 1e-9 else 0.0
        target = np.array([level, 60 + 24 * np.clip(center[0] / 100, -1, 1),
                           np.clip(0.25 + center[1] / 250 + 0.35 * entropy, 0, 1),
                           math.sin(angle) * 0.7, motion, spread, uncertainty])
        dt = 0.01 if self.last_t_us is None else min(0.1, (t_us - self.last_t_us) / 1e6)
        gesture = str(control.get("gesture", "idle"))
        # Everything has been validated before mutating DSP state.
        # A stale report is a fault heartbeat, not a fresh intentional hand exit.
        # It must not sustain orbiters or trigger trajectory-memory playback.
        if bool(control.get("stale", False)):
            self.last_t_us = t_us
            self.panic()
            return
        self.target = target
        self.previous_weights = self.weights.copy()
        self.weights = weights
        self.samples_since_update, self._stale = 0, False
        if self.name == "field-resonator" and active:
            excitation = np.maximum(0, weights * level - self.previous_weights * self.smooth[0])
            self.resonators += 0.8 * excitation
            magnitude = np.maximum(1, np.abs(self.resonators) / 4)
            self.resonators /= magnitude
        if self.name == "orbital-hand" and active:
            should_spawn = (not self._previous_active or motion > 0.08 or
                            (gesture != self._previous_gesture and gesture in ("circle", "sweep", "stab", "approach")))
            if should_spawn and (self.last_spawn_us is None or t_us - self.last_spawn_us >= 160_000):
                index = self.spawn_cursor % 8
                self.orbit_energy[index] = level
                self.orbit_angle[index] = angle % _TAU
                self.orbit_speed[index] = 0.25 + 1.5 * motion + 0.7 * spread
                self.orbit_note[index] = 48 + _SCALE[int(np.argmax(weights)) % len(_SCALE)]
                self.orbit_envelope[index] = 0.4 * level
                self.spawn_cursor += 1
                self.last_spawn_us = t_us
        if self.name == "spatial-swarm":
            attraction = np.clip(center[:2] / 120.0, -1, 1)
            # Bounded local force; eight agents, no population growth.
            offsets = self.swarm[:, None, :] - self.swarm[None, :, :]
            distance2 = np.sum(offsets * offsets, axis=2) + np.eye(8)
            repulsion = np.sum(offsets / (0.04 + distance2[:, :, None]), axis=1) * 0.035
            force = (attraction - self.swarm) * (0.5 + level) + repulsion
            self.swarm_velocity = np.clip(self.swarm_velocity * math.exp(-dt * 2) + dt * force, -1, 1)
            self.swarm = np.clip(self.swarm + dt * self.swarm_velocity, -1.5, 1.5)
        if self.name == "gesture-memory":
            action = control.get("memory_action")
            if action is not None:
                self.memory_command(action)
            if self.memory_recording and active:
                self.memory.append((t_us, target.copy()))
            if self._previous_active and not active and len(self.memory) >= 2 and not self.memory_play:
                self.memory_command("play")
        self._previous_active, self._previous_gesture = active, gesture
        self.last_t_us = t_us

    def memory_command(self, action):
        if action == "record":
            self.memory.clear()
            self.memory_recording = True
        elif action == "play":
            self.memory_play = list(self.memory)
            self.memory_position = 0.0
            self.memory_recording = False
        elif action == "layer":
            self.memory_play = list(self.memory)
            self.memory_recording = True
            self.memory_position = 0.0
        elif action == "clear":
            self.memory.clear()
            self.memory_play = []
            self.memory_position = 0.0
        else:
            raise ValueError("memory action must be record, play, layer or clear")

    def panic(self):
        """Immediately clear persistent musical state; output fades within 20 ms."""
        self.target[0] = 0
        self.weights.fill(0)
        self.resonators.fill(0)
        self.orbit_energy.fill(0)
        self.orbit_envelope.fill(0)
        self.memory_play = []
        self.samples_since_update = int(self.STALE_S * self.sample_rate) + 1
        self._previous_active = False

    def _osc(self, voice, frequency, modulation=0.0):
        frequency = min(self.sample_rate * 0.2, max(15.0, frequency))
        self.phase[voice] = (self.phase[voice] + _TAU * frequency / self.sample_rate) % _TAU
        return math.sin(self.phase[voice] + modulation)

    def _remember(self):
        if not self.memory_play:
            return self.target
        duration = max(0.01, (self.memory_play[-1][0] - self.memory_play[0][0]) / 1e6)
        self.memory_position = (self.memory_position + 1 / self.sample_rate) % duration
        # Update interpolation at 100 Hz; retain actual irregular capture timing.
        self._memory_clock += 1
        if self._memory_clock >= max(1, self.sample_rate // 100):
            self._memory_clock = 0
            moment = self.memory_play[0][0] + self.memory_position * 1e6
            times = [v[0] for v in self.memory_play]
            right = min(len(times) - 1, max(1, int(np.searchsorted(times, moment))))
            left = right - 1
            fraction = np.clip((moment - times[left]) / max(1, times[right] - times[left]), 0, 1)
            replay = self.memory_play[left][1] * (1 - fraction) + self.memory_play[right][1] * fraction
            live_mix = self.memory_attraction if self.target[0] > 0.01 else 0
            self._memory_cached = replay * (1 - live_mix) + self.target * live_mix
            self._memory_cached[1] += self.memory_mutation * 12 * math.sin(self.memory_position * _TAU / duration)
        return self._memory_cached

    def render(self, frame_count):
        if type(frame_count) is not int or not 0 <= frame_count <= self.MAX_BLOCK:
            raise ValueError(f"render blocks must contain 0..{self.MAX_BLOCK} frames")
        output = np.zeros((frame_count, 2), dtype=np.float32)
        if frame_count == 0:
            return output
        fs, channels = self.sample_rate, self.channels
        smoothing = 1 - math.exp(-1 / (0.012 * fs))
        release = 1 - math.exp(-1 / (0.020 * fs))
        pans = np.linspace(-0.8, 0.8, channels)
        frequencies = 130.81278265 * 2 ** (_SCALE[:channels] / 12)
        pole_radius = math.exp(-1 / (0.4 * fs))
        pole = pole_radius * np.exp(1j * _TAU * frequencies / fs)
        coupling = (1 - pole_radius) * 0.08
        noise = self.rng.uniform(-1, 1, frame_count) if self.name in ("vector-theremin", "field-resonator") else None
        for sample in range(frame_count):
            stale = self.last_t_us is None or self.samples_since_update >= self.STALE_S * fs
            if stale and not self._stale:
                self.stale_count += 1
                self._stale = True
            target = self._remember() if self.name == "gesture-memory" and not stale else self.target
            self.smooth[1:] += smoothing * (target[1:] - self.smooth[1:])
            desired_level = 0.0 if stale else target[0]
            if not stale and self.name == "orbital-hand":
                desired_level = max(desired_level, float(np.max(self.orbit_energy)) * 0.65)
            if not stale and self.name == "field-resonator":
                desired_level = max(desired_level, min(0.5, float(np.max(np.abs(self.resonators)))))
            self.smooth[0] += (release if desired_level < self.smooth[0] else smoothing) * (desired_level - self.smooth[0])
            level, note, timbre, pan, motion, spread, uncertainty = self.smooth
            left = right = 0.0
            if self.name == "vector-theremin":
                frequency = 440 * 2 ** ((note - 69) / 12)
                fundamental = self._osc(0, frequency)
                second = self._osc(1, frequency * 2, motion * 0.5 * math.sin(self.phase[0]))
                third = self._osc(2, frequency * 3)
                tone = (fundamental + 0.32 * timbre * second + 0.18 * spread * third) / 1.5
                tone += float(noise[sample]) * uncertainty * 0.035
                left, right = tone * math.sqrt((1 - pan) / 2), tone * math.sqrt((1 + pan) / 2)
            elif self.name == "direct-electrode":
                for index in range(channels):
                    adjacent = math.sin(self.phase[(index + 1) % channels])
                    tone = self._osc(index, frequencies[index], 0.18 * self.weights[(index + 1) % channels] * adjacent)
                    amplitude = math.sqrt(self.weights[index]) / math.sqrt(channels)
                    left += tone * amplitude * math.sqrt((1 - pans[index]) / 2)
                    right += tone * amplitude * math.sqrt((1 + pans[index]) / 2)
            elif self.name == "field-resonator":
                neighbors = np.roll(self.resonators, 1) + np.roll(self.resonators, -1)
                self.resonators = pole * self.resonators + coupling * neighbors / 2
                self.resonators += (1 - pole_radius) * self.weights * level * float(noise[sample]) * 3
                resonant = self.resonators.real
                left = float(np.sum(resonant * np.sqrt((1 - pans) / 2)))
                right = float(np.sum(resonant * np.sqrt((1 + pans) / 2)))
                # Resonator tails are independent of hand presence; stale transport
                # still releases the master envelope below.
            elif self.name == "orbital-hand":
                previous = self.orbit_angle.copy()
                self.orbit_angle = (self.orbit_angle + _TAU * self.orbit_speed / fs) % _TAU
                self.orbit_energy *= math.exp(-1 / (4 * fs))
                self.orbit_envelope *= math.exp(-1 / (0.13 * fs))
                self.orbit_envelope += (self.orbit_angle < previous) * self.orbit_energy
                for index in range(8):
                    tone = self._osc(index, 440 * 2 ** ((self.orbit_note[index] - 69) / 12))
                    stereo = math.sin(self.orbit_angle[index]) * 0.8
                    left += tone * self.orbit_envelope[index] * math.sqrt((1 - stereo) / 2) / 3
                    right += tone * self.orbit_envelope[index] * math.sqrt((1 + stereo) / 2) / 3
            elif self.name == "spatial-swarm":
                for index in range(8):
                    particle = self.swarm[index]
                    frequency = 110 * 2 ** ((_SCALE[index] + particle[1] * 5) / 12)
                    tone = self._osc(index, frequency, 0.15 * motion * math.sin(self.phase[(index + 1) % 8]))
                    stereo = float(np.clip(particle[0] * 0.6, -0.9, 0.9))
                    left += tone * math.sqrt((1 - stereo) / 2) / 5
                    right += tone * math.sqrt((1 + stereo) / 2) / 5
            else:  # gesture memory: three replay-controlled formant voices
                frequency = 440 * 2 ** ((note - 69) / 12)
                for index, ratio in enumerate((1.0, 1.501, 2.003)):
                    tone = self._osc(index, frequency * ratio, 0.15 * timbre * math.sin(self.phase[(index + 1) % 3]))
                    stereo = np.clip(pan + (index - 1) * 0.25, -0.9, 0.9)
                    left += tone * math.sqrt((1 - stereo) / 2) / 2.5
                    right += tone * math.sqrt((1 + stereo) / 2) / 2.5
            # Soft limiting bounds any coupled-mode excitation. Not loudness or
            # acoustic safety certification; start the browser master gain low.
            output[sample, 0] = 0.65 * math.tanh(left * level * 0.8)
            output[sample, 1] = 0.65 * math.tanh(right * level * 0.8)
            self.samples_since_update += 1
            self.total_samples += 1
        return output


def render_session(controls: Iterable[Mapping], name="direct-electrode", sample_rate=24000,
                   tail_s=0.5, seed=1):
    """Render timestamped controls with a bounded 10-minute offline duration.

    First control becomes t=0. The terminal control is held for 10 ms, then an
    explicit inactive frame releases the instrument before the requested tail.
    Audio duration is a replay choice, never measured acquisition latency.
    """
    if not math.isfinite(tail_s) or not 0 <= tail_s <= 10:
        raise ValueError("tail must be 0..10 seconds")
    rows = list(islice(controls, 120_001))
    if not rows:
        return np.empty((0, 2), dtype=np.float32)
    if len(rows) > 120_000:
        raise ValueError("control count exceeds offline render bound")
    origin = rows[0]["t_us"]
    previous = None
    for row in rows:
        timestamp = row.get("t_us")
        if type(timestamp) is not int or not 0 <= timestamp <= (1 << 63) - 1:
            raise ValueError("offline controls require bounded integer timestamps")
        if previous is not None and timestamp <= previous:
            raise ValueError("offline control timestamps must increase")
        if timestamp - origin > 600_000_000:
            raise ValueError("offline render duration exceeds ten minutes")
        previous = timestamp
    channels = len(rows[0].get("proportions", rows[0].get("signal", [])))
    engine = InstrumentEngine(name, sample_rate, channels, seed)
    result, produced = [], 0
    for index, row in enumerate(rows):
        engine.update(row)
        target = (round((rows[index + 1]["t_us"] - origin) * sample_rate / 1e6)
                  if index + 1 < len(rows) else produced + round(sample_rate * 0.01))
        if target < produced:
            raise ValueError("control timestamps regressed")
        while produced < target:
            count = min(256, target - produced)
            result.append(engine.render(count))
            produced += count
    final = dict(rows[-1], t_us=rows[-1]["t_us"] + 10_000, active=False, strength=0)
    engine.update(final)
    remaining = round(tail_s * sample_rate)
    while remaining:
        count = min(256, remaining)
        result.append(engine.render(count))
        remaining -= count
    return np.concatenate(result) if result else np.empty((0, 2), dtype=np.float32)
