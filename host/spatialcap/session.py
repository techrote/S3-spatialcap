"""Strict, bounded raw recording and immutable session replay.

Raw v0.1 remains unchanged. A v0.2 manifest binds raw bytes to firmware,
acquisition, ordered geometry and calibration. Derived data lives elsewhere.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Iterable, Iterator

import numpy as np

MAX_CHANNELS = 14
MAX_LINE_BYTES = 16_384
MAX_MANIFEST_BYTES = 262_144
MAX_COUNTER = (1 << 63) - 1
FRAME_KEYS = {"version", "seq", "t_us", "raw", "valid", "dropped_total", "scan_span_us"}
REQUIRED_FRAME_KEYS = FRAME_KEYS - {"scan_span_us"}


class SessionError(ValueError):
    """Input violates the recording contract or cross-frame invariants."""


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SessionError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def loads_strict(data: str | bytes, max_bytes: int = MAX_LINE_BYTES) -> Any:
    if len(data.encode("utf-8") if isinstance(data, str) else data) > max_bytes:
        raise SessionError("JSON record exceeds bounded input size")
    try:
        return json.loads(data, object_pairs_hook=_pairs,
                          parse_constant=lambda value: (_ for _ in ()).throw(
                              SessionError(f"non-finite JSON number: {value}")))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise SessionError(f"invalid JSON: {exc}") from exc


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True,
                          separators=(",", ":"))
    except (ValueError, TypeError) as exc:
        raise SessionError(f"not finite JSON data: {exc}") from exc


def _integer(value: Any, name: str, maximum: int = MAX_COUNTER) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        raise SessionError(f"{name} must be an integer in [0, {maximum}]")
    return value


def _finite(value: Any, name: str, *, positive: bool = False) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise SessionError(f"{name} must be finite numeric data")
    if positive and value <= 0:
        raise SessionError(f"{name} must be positive")
    return float(value)


def validate_frame(frame: Any, channel_count: int | None = None) -> dict[str, Any]:
    if not isinstance(frame, dict):
        raise SessionError("frame must be an object")
    if not REQUIRED_FRAME_KEYS <= frame.keys() or frame.keys() - FRAME_KEYS:
        raise SessionError("frame has missing or unknown fields")
    if frame["version"] != "0.1":
        raise SessionError("unsupported raw frame version")
    for key in ("seq", "t_us", "dropped_total"):
        _integer(frame[key], key)
    if "scan_span_us" in frame:
        _integer(frame["scan_span_us"], "scan_span_us")
    raw, valid = frame["raw"], frame["valid"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_CHANNELS:
        raise SessionError("raw must have 1–14 channels")
    if not isinstance(valid, list) or len(valid) != len(raw):
        raise SessionError("valid and raw lengths differ")
    if channel_count is not None and len(raw) != channel_count:
        raise SessionError("channel order/count does not match manifest")
    for index, value in enumerate(raw):
        _integer(value, f"raw[{index}]", (1 << 32) - 1)
    if any(type(value) is not bool for value in valid):
        raise SessionError("valid entries must be JSON booleans")
    return frame


def validate_manifest(manifest: Any, *, complete: bool = True) -> dict[str, Any]:
    if not isinstance(manifest, dict) or manifest.get("version") != "0.2":
        raise SessionError("expected session manifest version 0.2")
    required = {"session_id", "evidence_class", "firmware", "acquisition", "geometry", "channels"}
    if not required <= manifest.keys():
        raise SessionError(f"manifest missing {sorted(required - manifest.keys())}")
    if not isinstance(manifest["session_id"], str) or not 1 <= len(manifest["session_id"]) <= 128:
        raise SessionError("session_id must be a bounded nonempty string")
    if manifest["evidence_class"] not in {"synthetic", "physical", "replay"}:
        raise SessionError("unsupported evidence class")
    if manifest["evidence_class"] == "replay" and not isinstance(manifest.get("source"), dict):
        raise SessionError("replay manifests require source provenance")
    for key in ("firmware", "acquisition", "geometry"):
        if not isinstance(manifest[key], dict):
            raise SessionError(f"{key} must be an object")
    if not isinstance(manifest["firmware"].get("git_sha"), str):
        raise SessionError("firmware.git_sha must be recorded")
    acquisition = manifest["acquisition"]
    if acquisition.get("raw_units") != "counts" or acquisition.get("timebase") != "device_monotonic_us":
        raise SessionError("raw units/timebase must be explicit counts/device_monotonic_us")
    channels = manifest["channels"]
    if not isinstance(channels, list) or not 1 <= len(channels) <= MAX_CHANNELS:
        raise SessionError("manifest requires 1–14 ordered channels")
    ids = []
    for channel in channels:
        if not isinstance(channel, dict) or not isinstance(channel.get("id"), str):
            raise SessionError("channels require string IDs")
        ids.append(channel["id"])
        if "gpio" in channel and channel["gpio"] is not None:
            _integer(channel["gpio"], "gpio", 48)
        if type(channel.get("polarity", 1)) is not int or channel.get("polarity", 1) not in (-1, 1):
            raise SessionError("polarity must be +1 or -1")
        _finite(channel.get("gain", 1.0), "gain", positive=True)
    if len(set(ids)) != len(ids):
        raise SessionError("channel IDs must be unique")
    geometry = manifest["geometry"]
    if not isinstance(geometry.get("geometry_id"), str) or not geometry["geometry_id"]:
        raise SessionError("geometry.geometry_id must be a nonempty string")
    if geometry.get("units") != "mm":
        raise SessionError("geometry must use explicit millimetres")
    electrodes = geometry.get("electrodes")
    if not isinstance(electrodes, list) or len(electrodes) != len(channels):
        raise SessionError("geometry and channel counts differ")
    if [electrode.get("id") for electrode in electrodes if isinstance(electrode, dict)] != ids:
        raise SessionError("geometry electrode order must equal channel order")
    for electrode in electrodes:
        position = electrode.get("position_mm")
        if not isinstance(position, list) or len(position) != 3:
            raise SessionError("electrode positions require three components")
        for value in position:
            _finite(value, "position_mm")
    calibration = manifest.get("calibration")
    if calibration is not None:
        if not isinstance(calibration, dict):
            raise SessionError("calibration must be an object")
        for key in ("baseline", "noise_mad", "noise_sigma", "noise"):
            if key in calibration:
                values = calibration[key]
                if not isinstance(values, list) or len(values) != len(channels):
                    raise SessionError(f"calibration.{key} must match channel count")
                if key in ("noise_sigma", "noise"):
                    for value in values:
                        _finite(value, key, positive=True)
                elif any(_finite(value, key) < 0 for value in values):
                    raise SessionError(f"calibration.{key} must be nonnegative")
    if complete:
        for key in ("raw_file", "raw_sha256", "frame_count"):
            if key not in manifest:
                raise SessionError(f"completed manifest missing {key}")
        raw_file = manifest["raw_file"]
        if not isinstance(raw_file, str) or Path(raw_file).name != raw_file or raw_file in {".", "..", ""} or "\\" in raw_file:
            raise SessionError("raw_file must name a local sibling without path traversal")
        digest = manifest["raw_sha256"]
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise SessionError("raw_sha256 must be a lowercase SHA256 digest")
        _integer(manifest["frame_count"], "frame_count")
    canonical_json(manifest)
    return manifest


@dataclass
class StreamValidator:
    channel_count: int
    count: int = 0
    missing_sequence_frames: int = 0
    invalid_channel_samples: int = 0
    reported_device_drops: int = 0
    initial_reported_drops: int = 0
    _previous: dict[str, Any] | None = None
    _first_time: int | None = None
    _intervals: deque[int] = field(default_factory=lambda: deque(maxlen=16_384))
    _spans: deque[int] = field(default_factory=lambda: deque(maxlen=16_384))

    def accept(self, frame: dict[str, Any]) -> dict[str, Any]:
        validate_frame(frame, self.channel_count)
        if self._previous is not None:
            previous = self._previous
            if frame["seq"] <= previous["seq"]:
                raise SessionError("non-increasing sequence (reset/duplicate requires a new session)")
            if frame["t_us"] <= previous["t_us"]:
                raise SessionError("non-increasing device timestamp (reset requires a new session)")
            if frame["dropped_total"] < previous["dropped_total"]:
                raise SessionError("cumulative device drop counter decreased")
            self.missing_sequence_frames += frame["seq"] - previous["seq"] - 1
            self.reported_device_drops += frame["dropped_total"] - previous["dropped_total"]
            self._intervals.append(frame["t_us"] - previous["t_us"])
        else:
            self._first_time = frame["t_us"]
            self.initial_reported_drops = frame["dropped_total"]
        self.invalid_channel_samples += sum(not value for value in frame["valid"])
        if "scan_span_us" in frame:
            self._spans.append(frame["scan_span_us"])
        self._previous = {k: frame[k] for k in ("seq", "t_us", "dropped_total")}
        self.count += 1
        return frame

    def summary(self) -> dict[str, Any]:
        duration_us = 0 if self._previous is None else self._previous["t_us"] - self._first_time
        return {
            "frames": self.count, "duration_device_us": duration_us,
            "observed_frame_rate_hz": (self.count - 1) * 1e6 / duration_us if duration_us else None,
            "missing_sequence_frames": self.missing_sequence_frames,
            "reported_device_drops_during_capture": self.reported_device_drops,
            "device_drops_before_first_frame": self.initial_reported_drops,
            "invalid_channel_samples": self.invalid_channel_samples,
            "gap_p50_us": float(np.median(self._intervals)) if self._intervals else None,
            "gap_p95_us": float(np.percentile(self._intervals, 95)) if self._intervals else None,
            "scan_span_p95_us": float(np.percentile(self._spans, 95)) if self._spans else None,
            "quantiles_window": "last 16384 intervals/scans, all-frame mean rate",
            "note": "Source device/synthetic time, not physical end-to-end latency.",
        }


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(65_536), b""):
            digest.update(block)
    return digest.hexdigest()


def iter_frames(path: str | Path, channel_count: int, *, validator: StreamValidator | None = None) -> Iterator[dict[str, Any]]:
    validator = validator or StreamValidator(channel_count)
    with Path(path).open("rb") as stream:
        line_number = 0
        while line := stream.readline(MAX_LINE_BYTES + 1):
            line_number += 1
            try:
                if len(line) > MAX_LINE_BYTES or not line.endswith(b"\n"):
                    raise SessionError("oversized or unterminated raw record")
                yield validator.accept(loads_strict(line))
            except SessionError as exc:
                raise SessionError(f"raw line {line_number}: {exc}") from exc


def load_session(directory: str | Path, *, verify_hash: bool = True) -> tuple[dict[str, Any], Path]:
    directory = Path(directory)
    with (directory / "manifest.json").open("rb") as stream:
        manifest = loads_strict(stream.read(MAX_MANIFEST_BYTES + 1), MAX_MANIFEST_BYTES)
    validate_manifest(manifest)
    raw_path = directory / manifest["raw_file"]
    if raw_path.is_symlink() or not raw_path.is_file():
        raise SessionError("raw source must be a regular sibling file")
    if verify_hash and sha256_file(raw_path) != manifest["raw_sha256"]:
        raise SessionError("raw SHA256 mismatch; recording was changed or corrupted")
    return manifest, raw_path


def inspect_session(directory: str | Path) -> dict[str, Any]:
    manifest, raw_path = load_session(directory)
    validator = StreamValidator(len(manifest["channels"]))
    for _ in iter_frames(raw_path, validator.channel_count, validator=validator):
        pass
    if validator.count != manifest["frame_count"]:
        raise SessionError("manifest frame count does not match raw data")
    return {"session_id": manifest["session_id"], "evidence_class": manifest["evidence_class"],
            "raw_sha256": manifest["raw_sha256"], **validator.summary()}


def write_session(directory: str | Path, frames: Iterable[dict[str, Any]], manifest: dict[str, Any],
                  *, truth: Iterable[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Create a new session once. Partial failure remains visible, never reused."""
    manifest = json.loads(canonical_json(manifest))
    validate_manifest(manifest, complete=False)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    validator = StreamValidator(len(manifest["channels"]))
    with (directory / "raw.ndjson").open("xb") as stream:
        for frame in frames:
            validator.accept(frame)
            stream.write((canonical_json(frame) + "\n").encode("utf-8"))
    if truth is not None:
        with (directory / "truth.ndjson").open("x", encoding="utf-8", newline="\n") as stream:
            for label in truth:
                stream.write(canonical_json(label) + "\n")
        manifest["truth_file"] = "truth.ndjson"
        manifest["truth_sha256"] = sha256_file(directory / "truth.ndjson")
    manifest.update(raw_file="raw.ndjson", raw_sha256=sha256_file(directory / "raw.ndjson"),
                    frame_count=validator.count, stream_summary=validator.summary())
    validate_manifest(manifest)
    with (directory / "manifest.json").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    return manifest


def derive_path(session_directory: str | Path, output: str | Path) -> Path:
    """Derived output may not overwrite or sit inside its immutable source."""
    source = Path(session_directory).resolve()
    destination = Path(output).resolve()
    if destination == source or source in destination.parents:
        raise SessionError("derived output must be outside the immutable source session")
    if destination.exists():
        raise SessionError("refusing to overwrite existing output")
    return destination
