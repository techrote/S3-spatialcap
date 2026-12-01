import hashlib
import json

import pytest

from spatialcap.session import (SessionError, StreamValidator, derive_path, inspect_session,
                               loads_strict, validate_frame, validate_manifest, write_session)


def manifest(n=1):
    return {"version": "0.2", "session_id": "test", "evidence_class": "synthetic",
            "firmware": {"git_sha": "synthetic-no-device"},
            "acquisition": {"raw_units": "counts", "timebase": "device_monotonic_us"},
            "geometry": {"units": "mm", "geometry_id": "test", "electrodes": [
                {"id": f"E{i}", "position_mm": [i, 0, 0]} for i in range(n)]},
            "channels": [{"id": f"E{i}", "polarity": 1, "gain": 1} for i in range(n)],
            "calibration": {"baseline": [100] * n, "noise_mad": [1] * n}}


def frame(seq=0, t_us=0, **changes):
    return {"version": "0.1", "seq": seq, "t_us": t_us, "raw": [100],
            "valid": [True], "dropped_total": 0, **changes}


@pytest.mark.parametrize("changes", [{"raw": [True]}, {"raw": [-1]}, {"raw": [2**32]},
                                        {"raw": [1.0]}, {"valid": [1]}, {"valid": []},
                                        {"seq": True}, {"t_us": -1}, {"version": "1"},
                                        {"unknown": 1}, {"scan_span_us": float("nan")}])
def test_malformed_raw_rejected(changes):
    with pytest.raises(SessionError):
        validate_frame(frame(**changes))


def test_parser_bounds_duplicates_and_nonfinite():
    for value in ['{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', ' ' * 16385]:
        with pytest.raises(SessionError):
            loads_strict(value)


def test_sequence_and_drop_accounting():
    validator = StreamValidator(1)
    validator.accept(frame(20, 1000, dropped_total=3))
    validator.accept(frame(23, 4000, dropped_total=4, valid=[False]))
    report = validator.summary()
    assert report["missing_sequence_frames"] == 2
    assert report["reported_device_drops_during_capture"] == 1
    assert report["device_drops_before_first_frame"] == 3
    assert report["invalid_channel_samples"] == 1
    with pytest.raises(SessionError):
        validator.accept(frame(24, 5000, dropped_total=0))
    with pytest.raises(SessionError):
        validator.accept(frame(23, 6000, dropped_total=4))
    with pytest.raises(SessionError):
        validator.accept(frame(24, 3000, dropped_total=4))


def test_immutable_hash_and_replay(tmp_path):
    directory = tmp_path / "session"
    result = write_session(directory, [frame(), frame(1, 10000)], manifest())
    assert inspect_session(directory)["frames"] == 2
    assert result["raw_sha256"] == hashlib.sha256((directory / "raw.ndjson").read_bytes()).hexdigest()
    with pytest.raises(FileExistsError):
        write_session(directory, [], manifest())
    with pytest.raises(SessionError):
        derive_path(directory, directory / "derived.json")
    with (directory / "raw.ndjson").open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(SessionError, match="SHA256"):
        inspect_session(directory)


def test_manifest_order_and_traversal(tmp_path):
    value = manifest(2)
    value["geometry"]["electrodes"].reverse()
    with pytest.raises(SessionError):
        validate_manifest(value, complete=False)
    value = write_session(tmp_path / "source", [frame()], manifest())
    for path in ["../raw.ndjson", "/tmp/raw.ndjson", "..\\raw.ndjson"]:
        value["raw_file"] = path
        with pytest.raises(SessionError):
            validate_manifest(value)


def test_replay_requires_origin_and_count_is_verified(tmp_path):
    value = manifest()
    value["evidence_class"] = "replay"
    with pytest.raises(SessionError):
        validate_manifest(value, complete=False)
    directory = tmp_path / "session"
    value = write_session(directory, [frame()], manifest())
    value["frame_count"] = 12
    (directory / "manifest.json").write_text(json.dumps(value))
    with pytest.raises(SessionError, match="count"):
        inspect_session(directory)
