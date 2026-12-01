"""Replay provenance and explicitly unavailable calibration stay independent of raw evidence."""
import hashlib
import json

import pytest

from spatialcap.cli import calibrate_idle, make_synthetic_session, replay_session
from spatialcap.geometry import geometry
from spatialcap.session import canonical_json, sha256_file, write_session


@pytest.mark.parametrize("explicit_null", [False, True])
def test_uncalibrated_replay_is_silent_and_preserves_unknown_baseline(tmp_path, explicit_null):
    # An artificial fixture exercises the physical-format path; it is not a
    # hardware recording or evidence that native acquisition has run.
    layout = geometry("field1")
    template = {
        "version": "0.2", "session_id": "unmeasured-format-fixture", "evidence_class": "physical",
        "firmware": {"git_sha": "test-fixture-no-device"},
        "acquisition": {"raw_units": "counts", "timebase": "device_monotonic_us"},
        "geometry": layout.to_dict(), "channels": [{"id": "E0", "gpio": 4}],
    }
    if explicit_null:
        template["calibration"] = None
    source = tmp_path / "source"
    frames = [{"version": "0.1", "seq": i, "t_us": i*10000,
               "raw": [50000+i % 3], "valid": [True], "dropped_total": 0} for i in range(40)]
    manifest = write_session(source, frames, template)
    before = {name: (source / name).read_bytes() for name in ("raw.ndjson", "manifest.json")}
    destination = tmp_path / "derived"
    report = replay_session(source, destination)
    rows = [json.loads(line) for line in (destination / "controls.ndjson").read_text().splitlines()]
    assert len(rows) == 40
    assert all(not row["active"] and not row["calibration_ready"] for row in rows)
    assert all(row["baseline"] is None and row["position"] is None for row in rows)
    provenance = report["calibration_input"]
    assert provenance["selection"] == "manifest" and not provenance["baseline_present"]
    assert provenance["declared_source_raw_sha256"] is None
    assert provenance["canonical_data_sha256"] == hashlib.sha256(b"{}").hexdigest()
    assert report["source_raw_sha256"] == manifest["raw_sha256"]
    assert before == {name: (source / name).read_bytes() for name in before}


def test_supplied_calibration_retains_separate_session_origin_and_canonical_data_digest(tmp_path):
    idle, movement = tmp_path / "idle", tmp_path / "movement"
    idle_manifest = make_synthetic_session(idle, duration_s=1, motion="idle", seed=91)
    movement_manifest = make_synthetic_session(movement, duration_s=1, motion="circle", seed=92)
    calibration_path = tmp_path / "calibration.json"
    calibration = calibrate_idle(idle, calibration_path, 0, 0.4)
    assert calibration["source_raw_sha256"] != movement_manifest["raw_sha256"]
    first = replay_session(movement, tmp_path / "first", calibration=calibration)
    second = replay_session(movement, tmp_path / "second", calibration=dict(reversed(list(calibration.items()))))
    provenance = first["calibration_input"]
    assert provenance["selection"] == "supplied" and provenance["baseline_present"]
    assert provenance["declared_source_raw_sha256"] == idle_manifest["raw_sha256"]
    expected_digest = hashlib.sha256(canonical_json(calibration).encode("utf-8")).hexdigest()
    assert provenance["canonical_data_sha256"] == expected_digest
    assert provenance["canonical_data_sha256"] != sha256_file(calibration_path)
    assert "not input-file bytes" in provenance["digest_scope"]
    assert first["calibration_input"] == second["calibration_input"]
    assert first["controls_sha256"] == second["controls_sha256"]
    assert json.loads((tmp_path / "first/replay.json").read_text())["calibration_input"] == provenance
    assert sha256_file(idle / "raw.ndjson") == idle_manifest["raw_sha256"]
    assert sha256_file(movement / "raw.ndjson") == movement_manifest["raw_sha256"]


def test_default_replay_identifies_manifest_calibration(tmp_path):
    source = tmp_path / "source"
    manifest = make_synthetic_session(source, duration_s=1)
    report = replay_session(source, tmp_path / "derived")
    provenance = report["calibration_input"]
    assert provenance["selection"] == "manifest" and provenance["baseline_present"]
    assert provenance["declared_source_raw_sha256"] is None
    expected_digest = hashlib.sha256(canonical_json(manifest["calibration"]).encode("utf-8")).hexdigest()
    assert provenance["canonical_data_sha256"] == expected_digest
