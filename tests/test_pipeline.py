import json
from pathlib import Path

import numpy as np
import pytest

from spatialcap.cli import make_synthetic_session, replay_session, calibrate_idle
from spatialcap.pipeline import ControlPipeline
from spatialcap.session import SessionError, iter_frames, load_session, sha256_file


def controls(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def test_raw_to_music_preserves_raw_and_releases(tmp_path):
    source, replay = tmp_path / "raw", tmp_path / "derived"
    manifest = make_synthetic_session(source, duration_s=2, rate_hz=50)
    digest = manifest["raw_sha256"]
    result = replay_session(source, replay)
    rows = controls(replay / "controls.ndjson")
    assert result["source_raw_sha256"] == digest == sha256_file(source / "raw.ndjson")
    assert len(rows) == 100 and rows[0]["centroid"] is None and not rows[-1]["active"]
    assert any(row["active"] for row in rows)
    assert all(not row["position_is_physical"] for row in rows)
    assert all(0 <= row["confidence"] <= 1 for row in rows)
    assert rows[-1]["signal"] == [0.0] * 7


def test_replay_does_not_read_truth_or_overwrite(tmp_path):
    source = tmp_path / "raw"
    make_synthetic_session(source, duration_s=2, rate_hz=50)
    replay_session(source, tmp_path / "first")
    (source / "truth.ndjson").write_text("not usable ground truth\n")
    replay_session(source, tmp_path / "second")
    assert (tmp_path / "first/controls.ndjson").read_bytes() == (tmp_path / "second/controls.ndjson").read_bytes()
    with pytest.raises(SessionError):
        replay_session(source, tmp_path / "first")


def test_physical_replay_requires_explicit_baseline_and_model(tmp_path):
    source = tmp_path / "raw"
    make_synthetic_session(source, duration_s=2, rate_hz=50)
    manifest, path = load_session(source)
    manifest["evidence_class"] = "physical"
    manifest.pop("calibration")
    pipeline = ControlPipeline(manifest)
    rows = list(pipeline.process(iter_frames(path, 7)))
    assert all(not row["active"] and not row["calibration_ready"] for row in rows)
    with pytest.raises(SessionError, match="explicit calibration"):
        ControlPipeline(manifest, method="lookup")
    with pytest.raises(SessionError):
        ControlPipeline(manifest, method="nonlinear", training={})


def test_channel_fault_reduces_confidence_and_blocks_gestures(tmp_path):
    source = tmp_path / "raw"
    make_synthetic_session(source, duration_s=3, rate_hz=50, scenario="invalid-channel")
    replay_session(source, tmp_path / "derived")
    rows = controls(tmp_path / "derived/controls.ndjson")
    bad = [row for row in rows if not all(row["valid"])]
    assert bad and all(row["confidence"] < 1 for row in bad)
    assert all(row["gesture"] == "idle" for row in bad)


def test_verified_idle_calibration_is_separate_and_hash_bound(tmp_path):
    source = tmp_path / "raw"
    make_synthetic_session(source, duration_s=2, motion="idle", rate_hz=100)
    calibration = calibrate_idle(source, tmp_path / "calibration.json", 0, 0.4)
    assert calibration["frames"] == 40
    assert np.max(np.abs(np.asarray(calibration["baseline"]) - 50000)) < 20
    assert calibration["source_raw_sha256"] == sha256_file(source / "raw.ndjson")
    with pytest.raises(SessionError):
        calibrate_idle(source, source / "calibration.json", 0, 0.4)
