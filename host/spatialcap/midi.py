"""Bounded MIDI 1.0/lower-zone MPE generation; no device I/O.

Channels are zero-based; channel 0 is the manager. Generated events establish
protocol behavior, not USB enumeration or real transport timing.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import struct
from typing import Iterable, Mapping
import numpy as np


@dataclass(frozen=True)
class MidiEvent:
    t_us: int
    data: tuple[int, ...]

    def __post_init__(self):
        if type(self.t_us) is not int or self.t_us < 0:
            raise ValueError("MIDI timestamp must be a nonnegative integer")
        if not self.data or type(self.data[0]) is not int or not 0x80 <= self.data[0] <= 0xEF:
            raise ValueError("only channel voice messages are supported")
        expected = 2 if self.data[0] & 0xF0 in (0xC0, 0xD0) else 3
        if len(self.data) != expected or any(type(v) is not int or not 0 <= v <= 127 for v in self.data[1:]):
            raise ValueError("invalid MIDI channel message")

    @property
    def channel(self):
        return self.data[0] & 15

    def usb_packet(self, cable=0):
        """USB MIDI 1.0 event packet; descriptors/transport belong to the device."""
        if type(cable) is not int or not 0 <= cable <= 15:
            raise ValueError("cable must be 0..15")
        return bytes(((cable << 4) | (self.data[0] >> 4), *self.data, *([0] * (3 - len(self.data)))))


def _unit(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("nonfinite musical control")
    return min(1.0, max(0.0, value))


@dataclass
class _Voice:
    channel: int
    note: int
    started_us: int
    expression: tuple[int, int, int] | None = None


class MPEController:
    """Stable electrode voices, coalesced expression, bounded channel allocation.

    update accepts the shared control dictionary or a ``voices`` list of up to
    fourteen {id, note (float), pressure, timbre} objects. Without explicit voices,
    vector mode maps electrodes to a pentatonic bank without coordinates.
    """
    def __init__(self, member_channels=(1, 2, 3, 4), rate_hz=100,
                 pitch_bend_range=48, stale_us=250_000, strength_scale=1000.0,
                 mode="vector"):
        channels = tuple(member_channels)
        if not channels or len(channels) > 15 or channels != tuple(range(1, len(channels) + 1)):
            raise ValueError("lower zone requires contiguous zero-based channels 1..N")
        if not math.isfinite(rate_hz) or not 1 <= rate_hz <= 200:
            raise ValueError("control rate must be 1..200 Hz")
        if type(pitch_bend_range) is not int or not 1 <= pitch_bend_range <= 96:
            raise ValueError("bend range must be 1..96 semitones")
        if type(stale_us) is not int or stale_us <= 0 or not math.isfinite(strength_scale) or strength_scale <= 0:
            raise ValueError("invalid timeout or strength scale")
        if mode not in ("vector", "theremin"):
            raise ValueError("mode must be vector or theremin")
        self.member_channels = channels
        self.interval_us = math.ceil(1e6 / rate_hz)
        self.pitch_bend_range = pitch_bend_range
        self.stale_us, self.strength_scale, self.mode = stale_us, strength_scale, mode
        self.voices = {}
        self._last_input = self._last_emit = self._last_clock = None
        self._pending = None
        self._configured = False
        self.coalesced_updates = self.stale_releases = 0

    def _clock(self, t_us):
        if type(t_us) is not int or t_us < 0:
            raise ValueError("timestamp must be a nonnegative integer")
        if self._last_clock is not None and t_us < self._last_clock:
            raise ValueError("MIDI clock regressed; start a new controller")
        self._last_clock = t_us

    @staticmethod
    def _rpn(t_us, channel, number, value, cents=None):
        pairs = [(101, 0), (100, number), (6, value)]
        if cents is not None:
            pairs.append((38, cents))
        pairs.extend(((101, 127), (100, 127)))
        return [MidiEvent(t_us, (0xB0 | channel, cc, val)) for cc, val in pairs]

    def configure(self, t_us=0):
        self._clock(t_us)
        # A receiver may release notes when its zone is configured again.
        # Clear matching local voice state before reconfiguration as well.
        events = self.panic(t_us) if self.voices else []
        events += self._rpn(t_us, 0, 6, len(self.member_channels))
        events += self._rpn(t_us, 0, 0, 2, 0)
        for channel in self.member_channels:
            events += self._rpn(t_us, channel, 0, self.pitch_bend_range, 0)
        self._configured = True
        return events

    def _extract(self, control):
        if not bool(control.get("active", True)) or control.get("stale", False):
            return []
        if "voices" in control:
            source = control["voices"]
            if not isinstance(source, (list, tuple)) or len(source) > 14:
                raise ValueError("at most fourteen explicit voices are accepted")
            result, seen = [], set()
            for value in source:
                identity, note = str(value["id"]), float(value["note"])
                pressure, timbre = _unit(value.get("pressure", 0.5)), _unit(value.get("timbre", 0.5))
                if not identity or len(identity) > 64 or identity in seen or not math.isfinite(note) or not 0 <= note <= 127:
                    raise ValueError("invalid or duplicate MIDI voice")
                seen.add(identity)
                if pressure > 0:
                    result.append(dict(id=identity, note=note, pressure=pressure, timbre=timbre))
            return result
        strength = float(control.get("strength", 0))
        if not math.isfinite(strength) or strength < 0:
            raise ValueError("invalid field strength")
        level = -math.expm1(-strength / self.strength_scale)
        if level < 0.01:
            return []
        if self.mode == "theremin":
            center = control.get("centroid")
            if center is None:
                return []
            xy = np.asarray(center, dtype=float)
            if xy.size < 2 or not np.isfinite(xy).all():
                raise ValueError("invalid centroid")
            return [dict(id="field", note=60 + 24 * float(np.clip(xy[0] / 100, -1, 1)),
                         pressure=level, timbre=_unit(0.5 + xy[1] / 200))]
        weights = np.asarray(control.get("proportions", []), dtype=float)
        if weights.ndim != 1 or not 1 <= weights.size <= 14 or not np.isfinite(weights).all() or np.any(weights < 0):
            raise ValueError("a finite 1..14 channel field vector is required")
        total = float(weights.sum())
        if total <= 0:
            return []
        weights = weights / total
        scale, result = (0, 3, 5, 7, 10), []
        for index, weight in enumerate(weights):
            identity = f"E{index}"
            if weight > (0.025 if identity in self.voices else 0.045):
                result.append(dict(id=identity, note=48 + 12 * (index // 5) + scale[index % 5],
                                   pressure=_unit(level * math.sqrt(weight * weights.size)),
                                   timbre=_unit(0.15 + 0.7 * weight + 0.15 * float(control.get("entropy", 0)))))
        return result

    def _release(self, identity, t_us):
        voice = self.voices.pop(identity)
        return [MidiEvent(t_us, (0x80 | voice.channel, voice.note, 0)),
                MidiEvent(t_us, (0xD0 | voice.channel, 0)),
                MidiEvent(t_us, (0xE0 | voice.channel, 0, 64))]

    def _flush(self, wanted, t_us):
        events = []
        wanted = sorted(wanted, key=lambda v: (-v["pressure"], v["id"] not in self.voices, v["id"]))[:len(self.member_channels)]
        wanted_ids = {v["id"] for v in wanted}
        for identity in list(self.voices):
            if identity not in wanted_ids:
                events += self._release(identity, t_us)
        for request in wanted:
            identity = request["id"]
            voice = self.voices.get(identity)
            if voice is not None and abs(request["note"] - voice.note) > self.pitch_bend_range:
                events += self._release(identity, t_us)
                voice = None
            is_new = voice is None
            if is_new:
                occupied = {v.channel for v in self.voices.values()}
                channel = next(c for c in self.member_channels if c not in occupied)
                voice = _Voice(channel, min(127, max(0, round(request["note"]))), t_us)
                self.voices[identity] = voice
            offset = (request["note"] - voice.note) / self.pitch_bend_range
            bend = min(16383, max(0, round(8192 + offset * (8191 if offset >= 0 else 8192))))
            expression = (bend, round(127 * request["pressure"]), round(127 * request["timbre"]))
            previous = voice.expression
            if previous is None or expression[0] != previous[0]:
                events.append(MidiEvent(t_us, (0xE0 | voice.channel, bend & 127, bend >> 7)))
            if previous is None or expression[1] != previous[1]:
                events.append(MidiEvent(t_us, (0xD0 | voice.channel, expression[1])))
            if previous is None or expression[2] != previous[2]:
                events.append(MidiEvent(t_us, (0xB0 | voice.channel, 74, expression[2])))
            if is_new:
                events.append(MidiEvent(t_us, (0x90 | voice.channel, voice.note, max(1, expression[1]))))
            voice.expression = expression
        self._last_emit = t_us
        return events

    def update(self, control: Mapping, now_us=None):
        t_us = control.get("t_us") if now_us is None else now_us
        self._clock(t_us)
        desired = self._extract(control)
        events = [] if self._configured else self.configure(t_us)
        self._last_input, self._pending = t_us, desired
        # Explicit releases bypass throttling. Continuous expression is coalesced.
        if not desired or self._last_emit is None or t_us - self._last_emit >= self.interval_us:
            events += self._flush(desired, t_us)
            self._pending = None
        else:
            self.coalesced_updates += 1
        return events

    def tick(self, t_us):
        self._clock(t_us)
        if self._last_input is not None and t_us - self._last_input >= self.stale_us:
            self._pending = None
            if self.voices:
                self.stale_releases += 1
                return self.panic(t_us)
            return []
        if self._pending is not None and (self._last_emit is None or t_us - self._last_emit >= self.interval_us):
            result = self._flush(self._pending, t_us)
            self._pending = None
            return result
        return []

    def panic(self, t_us):
        self._clock(t_us)
        events = []
        for identity in list(self.voices):
            events += self._release(identity, t_us)
        for channel in (0, *self.member_channels):
            events += [MidiEvent(t_us, (0xB0 | channel, 123, 0)), MidiEvent(t_us, (0xB0 | channel, 120, 0))]
        self._pending, self._last_emit = None, t_us
        return events

    def reconnect(self, t_us):
        result = self.panic(t_us)
        self._last_input = None
        return result + self.configure(t_us)


def _vlq(value):
    if not 0 <= value <= 0x0FFFFFFF:
        raise ValueError("MIDI event gap exceeds SMF range")
    result = [value & 127]
    while value > 127:
        value >>= 7
        result.insert(0, (value & 127) | 128)
    return bytes(result)


def write_midi(path: str | Path, events: Iterable[MidiEvent]):
    """Exclusive type-0 SMF output; 1000 ticks/quarter, 60 BPM, 1 ms/tick.

    Equal-time event order is preserved; regressions and >1M events are rejected.
    """
    data = bytearray(b"\x00\xff\x51\x03\x0f\x42\x40")
    previous_us = previous_tick = 0
    for count, event in enumerate(events):
        if count >= 1_000_000 or event.t_us < previous_us:
            raise ValueError("too many events or timestamp regression")
        tick = round(event.t_us / 1000)
        data.extend(_vlq(tick - previous_tick))
        data.extend(event.data)
        previous_us, previous_tick = event.t_us, tick
    data.extend(b"\x00\xff\x2f\x00")
    with Path(path).open("xb") as output:
        output.write(b"MThd" + struct.pack(">IHHH", 6, 0, 1, 1000))
        output.write(b"MTrk" + struct.pack(">I", len(data)) + data)
