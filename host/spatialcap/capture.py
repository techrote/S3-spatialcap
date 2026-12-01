"""Serial capture with byte-for-byte wire evidence and explicit incomplete results."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Iterable

from .session import (MAX_LINE_BYTES, SessionError, StreamValidator, canonical_json,
                      loads_strict, sha256_file, validate_manifest)


def capture_lines(lines: Iterable[bytes], directory: str | Path, template: dict,
                  *, require_device_info: bool = True) -> dict:
    """Create one immutable capture. Offline fixtures must say synthetic/replay."""
    manifest = loads_strict(canonical_json(template), 262_144)
    validate_manifest(manifest, complete=False)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    validator = StreamValidator(len(manifest["channels"]))
    device_info, error = None, None
    records, metadata_count = 0, 0
    started = datetime.now(timezone.utc).isoformat()
    with (directory / "wire.bin").open("xb") as wire, \
         (directory / "raw.ndjson").open("xb") as raw, \
         (directory / "transport.ndjson").open("x", encoding="utf-8") as transport:
        try:
            for line in lines:
                if not isinstance(line, bytes):
                    raise SessionError("wire capture requires bytes")
                offset = wire.tell()
                wire.write(line)
                records += 1
                if len(line) > MAX_LINE_BYTES or not line.endswith(b"\n"):
                    raise SessionError("oversized or unterminated transport record")
                stripped = line.strip()
                if not stripped:
                    continue
                if not stripped.startswith(b"{"):
                    transport.write(canonical_json({"kind": "console", "wire_offset": offset,
                                                    "line_b64": base64.b64encode(line).decode("ascii")}) + "\n")
                    continue
                record = loads_strict(line)
                if not isinstance(record, dict):
                    raise SessionError("JSON transport record must be an object")
                kind = record.get("record_type")
                if kind == "device_info":
                    if validator.count or device_info is not None:
                        raise SessionError("device restarted/reconfigured; start a new session")
                    actual = record.get("acquisition", {})
                    if not isinstance(actual, dict):
                        raise SessionError("device acquisition configuration must be an object")
                    expected_order = [channel.get("gpio") for channel in manifest["channels"]]
                    if actual.get("channel_order") != expected_order:
                        raise SessionError("device GPIO order differs from session wiring manifest")
                    firmware = record.get("firmware")
                    if not isinstance(firmware, dict) or not isinstance(firmware.get("git_sha"), str):
                        raise SessionError("device_info missing firmware identity")
                    expected_sha = manifest["firmware"].get("git_sha")
                    if expected_sha not in {"await-device-info", "unavailable", firmware["git_sha"]}:
                        raise SessionError("device firmware differs from requested identity")
                    device_info = record
                    manifest["firmware"] = firmware
                    manifest["acquisition"].update(actual)
                    manifest["acquisition"].update(raw_units="counts", timebase="device_monotonic_us")
                    manifest["device_info"] = record
                elif kind is not None:
                    if kind not in {"status", "acquisition_status"}:
                        raise SessionError(f"unknown tagged transport record: {kind}")
                else:
                    if require_device_info and device_info is None:
                        raise SessionError("raw data arrived before device identity; restart capture with boot metadata")
                    validator.accept(record)
                    raw.write(line)
                    continue
                metadata_count += 1
                transport.write(canonical_json({"kind": kind, "wire_offset": offset,
                                                "record": record}) + "\n")
        except (SessionError, OSError, KeyboardInterrupt) as exc:
            error = f"{type(exc).__name__}: {exc}"
            transport.write(canonical_json({"kind": "capture_ended", "error": error,
                                            "wire_records": records}) + "\n")
    if not validator.count:
        error = error or "no raw frames captured"
    if require_device_info and device_info is None:
        error = error or "no device identity received"
    manifest.update(raw_file="raw.ndjson", raw_sha256=sha256_file(directory / "raw.ndjson"),
                    frame_count=validator.count, stream_summary=validator.summary(),
                    wire_file="wire.bin", wire_sha256=sha256_file(directory / "wire.bin"),
                    transport_file="transport.ndjson", transport_sha256=sha256_file(directory / "transport.ndjson"),
                    capture={"host_started_utc": started, "host_finished_utc": datetime.now(timezone.utc).isoformat(),
                             "status": "incomplete" if error else "complete", "error": error,
                             "wire_records": records, "metadata_records": metadata_count,
                             "host_time_is_not_sensor_latency": True})
    validate_manifest(manifest)
    with (directory / "manifest.json").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    return manifest


def capture_serial(port: str, directory: str | Path, template: dict, *, duration_s: float = 30,
                   baud: int = 921600) -> dict:
    if not 0.1 <= duration_s <= 86_400 or not 9600 <= baud <= 4_000_000:
        raise ValueError("duration/baud outside bounded capture settings")
    if template.get("evidence_class") != "physical":
        raise SessionError("a real serial capture requires an explicit physical session template")
    import serial
    connection = serial.Serial(port=None, baudrate=baud, timeout=0.1)
    connection.dtr = False
    connection.rts = False
    connection.port = port
    connection.open()

    def lines():
        buffer = bytearray()
        deadline = time.monotonic() + duration_s
        while time.monotonic() < deadline:
            chunk = connection.read(min(4096, max(1, connection.in_waiting)))
            buffer.extend(chunk)
            while b"\n" in buffer:
                position = buffer.index(10) + 1
                line = bytes(buffer[:position])
                del buffer[:position]
                yield line
            if len(buffer) > MAX_LINE_BYTES:
                yield bytes(buffer)
                return
        if buffer:
            yield bytes(buffer)

    try:
        result = capture_lines(lines(), directory, template)
    finally:
        connection.close()
    return result
