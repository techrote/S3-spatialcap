import json

from spatialcap.capture import capture_lines
from spatialcap.session import inspect_session


def template():
    return {"version": "0.2", "session_id": "capture-fixture", "evidence_class": "synthetic",
            "firmware": {"git_sha": "await-device-info"},
            "acquisition": {"raw_units": "counts", "timebase": "device_monotonic_us"},
            "channels": [{"id": "E0", "gpio": 4}],
            "geometry": {"geometry_id": "FIELD-1", "units": "mm", "electrodes": [
                {"id": "E0", "position_mm": [0, 0, 0]}]}}


def line(obj):
    return (json.dumps(obj) + "\n").encode()


def boot(gpio=4):
    return line({"record_type": "device_info", "firmware": {"git_sha": "abc"},
                 "acquisition": {"channel_order": [gpio], "mode": "oneshot"}})


def raw(seq=0, t_us=0):
    return line({"version": "0.1", "seq": seq, "t_us": t_us, "raw": [50000],
                 "valid": [True], "dropped_total": 0})


def test_capture_keeps_exact_wire_and_raw(tmp_path):
    records = [b"boot log\n", boot(), raw(), raw(1, 10000)]
    result = capture_lines(records, tmp_path / "capture", template())
    assert result["capture"]["status"] == "complete"
    assert result["firmware"]["git_sha"] == "abc"
    assert (tmp_path / "capture/wire.bin").read_bytes() == b"".join(records)
    assert (tmp_path / "capture/raw.ndjson").read_bytes() == b"".join(records[2:])
    assert inspect_session(tmp_path / "capture")["frames"] == 2


def test_reset_ends_session_and_preserves_record(tmp_path):
    records = [boot(), raw(), boot(), raw(1, 10000)]
    result = capture_lines(records, tmp_path / "capture", template())
    assert result["capture"]["status"] == "incomplete"
    assert result["frame_count"] == 1
    assert "restarted" in result["capture"]["error"]
    assert (tmp_path / "capture/wire.bin").read_bytes().endswith(boot())


def test_gpio_mismatch_and_missing_identity_fail_closed(tmp_path):
    result = capture_lines([boot(5), raw()], tmp_path / "wrong", template())
    assert result["frame_count"] == 0
    assert "GPIO order" in result["capture"]["error"]
    result = capture_lines([raw()], tmp_path / "missing", template())
    assert result["capture"]["status"] == "incomplete"
    assert "before device identity" in result["capture"]["error"]


def test_malformed_record_is_retained_and_not_silently_skipped(tmp_path):
    broken = b'{"version":"0.1","raw":[NaN]}\n'
    result = capture_lines([boot(), raw(), broken, raw(1, 10000)], tmp_path / "bad", template())
    assert result["frame_count"] == 1
    assert result["capture"]["status"] == "incomplete"
    assert broken in (tmp_path / "bad/wire.bin").read_bytes()
