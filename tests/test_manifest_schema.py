"""Structural-schema parity and documented parser/semantic validation boundaries."""
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from spatialcap.capture import capture_lines
from spatialcap.cli import make_synthetic_session
from spatialcap.session import (MAX_MANIFEST_BYTES, SessionError, inspect_session,
                               loads_strict, validate_manifest, write_session)


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas/session-manifest-v0.2.schema.json").read_text())
FINALIZED = Draft202012Validator(SCHEMA)
TEMPLATE = Draft202012Validator({**SCHEMA, "$ref": "#/$defs/template"})


def manifest(n=7, *, complete=True):
    result = {
        "version": "0.2", "session_id": "schema-fixture", "evidence_class": "synthetic",
        "firmware": {"git_sha": "synthetic-no-device"},
        "acquisition": {"raw_units": "counts", "timebase": "device_monotonic_us"},
        "geometry": {"geometry_id": "SCHEMA-FIXTURE", "units": "mm", "electrodes": [
            {"id": f"E{i}", "position_mm": [i*10, 0, 0]} for i in range(n)]},
        "channels": [{"id": f"E{i}", "gpio": i+1, "polarity": 1, "gain": 1.0} for i in range(n)],
        "calibration": {"baseline": [50000.0]*n, "noise_mad": [0.0]*n,
                        "noise_sigma": [1.0]*n, "noise": [1.0]*n},
    }
    if complete:
        result.update(raw_file="raw.ndjson", raw_sha256="0"*64, frame_count=0)
    return result


def set_path(value, path, replacement):
    target = value
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = replacement


def agrees(value, expected, *, complete=True):
    validator = FINALIZED if complete else TEMPLATE
    assert validator.is_valid(value) is expected, list(validator.iter_errors(value))
    if expected:
        assert validate_manifest(value, complete=complete) is value
    else:
        with pytest.raises(SessionError):
            validate_manifest(value, complete=complete)


def test_schema_is_valid_draft_202012():
    Draft202012Validator.check_schema(SCHEMA)
    assert SCHEMA["$schema"] == "https://json-schema.org/draft/2020-12/schema"


@pytest.mark.parametrize("n", range(1, 15))
def test_bounded_channel_counts_and_all_calibration_aliases(n):
    value = manifest(n)
    agrees(value, True)
    template = manifest(n, complete=False)
    agrees(template, True, complete=False)
    agrees(template, False)


@pytest.mark.parametrize("path,replacement", [
    (("version",), "0.3"), (("session_id",), ""), (("session_id",), "x"*129),
    (("evidence_class",), "measured-by-simulation"), (("firmware",), []),
    (("firmware", "git_sha"), 123), (("acquisition", "raw_units"), "farads"),
    (("acquisition", "timebase"), "host_receipt"), (("channels",), []),
    (("channels", 0, "id"), 5), (("channels", 0, "gpio"), -1),
    (("channels", 0, "gpio"), 49), (("channels", 0, "gpio"), True),
    (("channels", 0, "polarity"), 0), (("channels", 0, "polarity"), True),
    (("channels", 0, "gain"), 0), (("channels", 0, "gain"), "1"),
    (("channels", 0, "gain"), True), (("geometry", "geometry_id"), ""),
    (("geometry", "geometry_id"), 3), (("geometry", "units"), "cm"),
    (("geometry", "electrodes", 0, "position_mm"), [0,0]),
    (("geometry", "electrodes", 0, "position_mm"), [0,0,"5"]),
    (("geometry", "electrodes", 0, "position_mm"), [0,0,True]),
    (("calibration",), []), (("calibration", "baseline"), [50000]*6),
    (("calibration", "baseline"), [-1]*7), (("calibration", "noise_mad"), [-1]*7),
    (("calibration", "noise_sigma"), [1]*6), (("calibration", "noise_sigma"), [0]*7),
    (("calibration", "noise_sigma"), [-1]*7), (("calibration", "noise_sigma"), [True]*7),
    (("calibration", "noise"), [1]*8), (("calibration", "noise"), [0]*7),
    (("calibration", "noise"), ["1"]*7), (("raw_file",), "../raw.ndjson"),
    (("raw_file",), "/tmp/raw.ndjson"), (("raw_file",), "..\\raw.ndjson"),
    (("raw_file",), ".."), (("raw_file",), "."), (("raw_file",), ""),
    (("raw_sha256",), "a"*63), (("raw_sha256",), "A"*64),
    (("raw_sha256",), "z"*64), (("frame_count",), -1),
    (("frame_count",), 2**63), (("frame_count",), True),
])
def test_structural_and_value_rejections_agree(path, replacement):
    value = manifest()
    set_path(value, path, replacement)
    agrees(value, False)


@pytest.mark.parametrize("key", ["session_id", "firmware", "acquisition", "geometry", "channels",
                                 "raw_file", "raw_sha256", "frame_count"])
def test_required_finalized_fields_agree(key):
    value = manifest()
    del value[key]
    agrees(value, False)


def test_geometry_id_must_exist_before_capture_or_replay():
    value = manifest()
    del value["geometry"]["geometry_id"]
    agrees(value, False)


def test_geometry_and_calibration_lengths_follow_channel_count():
    for n in range(1, 15):
        value = manifest(n)
        value["geometry"]["electrodes"] = value["geometry"]["electrodes"][:-1]
        agrees(value, False)
        for alias in ("baseline", "noise_mad", "noise_sigma", "noise"):
            value = manifest(n)
            value["calibration"][alias] += [1]
            agrees(value, False)


def test_metadata_extensions_and_null_calibration_remain_compatible():
    value = manifest()
    value["calibration"] = None
    value["environment"] = {"power": "operator description", "room": {"notes": ["example"]}}
    value["firmware"]["vendor_extension"] = {"build_flags": ["example"]}
    agrees(value, True)


def test_replay_raw_manifest_requires_source_object():
    value = manifest()
    value["evidence_class"] = "replay"
    agrees(value, False)
    value["source"] = {"raw_sha256": "a"*64, "evidence_class": "synthetic"}
    agrees(value, True)
    value["source"] = "unrecorded"
    agrees(value, False)


def test_runtime_remains_authoritative_for_id_uniqueness_and_order():
    value = manifest(2)
    value["channels"][1]["id"] = value["geometry"]["electrodes"][1]["id"] = "E0"
    # Different GPIOs make these different objects; uniqueItems cannot compare ID properties.
    assert FINALIZED.is_valid(value)
    with pytest.raises(SessionError, match="unique"):
        validate_manifest(value)
    value = manifest(2)
    value["geometry"]["electrodes"].reverse()
    assert FINALIZED.is_valid(value)
    with pytest.raises(SessionError, match="order"):
        validate_manifest(value)


@pytest.mark.parametrize("path,value", [(("frame_count",), 1.0),
    (("channels",0,"gpio"), 4.0), (("channels",0,"polarity"), 1.0)])
def test_schema_integer_values_do_not_replace_strict_integer_tokens(path, value):
    record = manifest()
    set_path(record, path, value)
    assert FINALIZED.is_valid(record)  # JSON Schema defines 1 and 1.0 as the same integral value.
    with pytest.raises(SessionError):
        validate_manifest(record)  # The recording implementation requires integer tokens.


def test_parser_limits_and_nonfinite_data_are_a_separate_gate():
    value = manifest()
    encoded = json.dumps(value)
    assert FINALIZED.is_valid(json.loads(encoded))
    for text in (encoded.replace('"version": "0.2"', '"version": "0.2", "version": "0.2"'),
                 " "*(MAX_MANIFEST_BYTES+1)+encoded, encoded.replace('"gain": 1.0', '"gain": NaN')):
        with pytest.raises(SessionError):
            loads_strict(text, MAX_MANIFEST_BYTES)
    for key in ("noise_sigma", "noise"):
        value = manifest()
        value["calibration"][key][0] = float("inf")
        with pytest.raises(SessionError):
            validate_manifest(value)


def test_real_writer_and_synthetic_generator_outputs_conform(tmp_path):
    value = make_synthetic_session(tmp_path / "simulated", duration_s=2, rate_hz=50)
    agrees(value, True)
    raw = {"version":"0.1", "seq":0, "t_us":0, "raw":[50000], "valid":[True], "dropped_total":0}
    value = write_session(tmp_path / "manual", [raw], manifest(1, complete=False))
    agrees(value, True)
    assert inspect_session(tmp_path / "manual")["frames"] == 1
    (tmp_path / "manual/raw.ndjson").write_bytes(b"changed\n")
    assert FINALIZED.is_valid(value)  # Schema validates the digest's form, not file contents.
    with pytest.raises(SessionError, match="SHA256"):
        inspect_session(tmp_path / "manual")


def test_finalized_incomplete_capture_is_not_misclassified_as_invalid_metadata(tmp_path):
    template = manifest(1, complete=False)
    template["firmware"]["git_sha"] = "await-device-info"
    raw = {"version":"0.1", "seq":0, "t_us":0, "raw":[50000], "valid":[True], "dropped_total":0}
    line = lambda obj: (json.dumps(obj)+"\n").encode()
    boot = {"record_type":"device_info", "firmware":{"git_sha":"a"*40},
            "acquisition":{"channel_order":[1], "mode":"oneshot"}}
    complete = capture_lines([line(boot),line(raw)], tmp_path / "capture", template)
    agrees(complete, True)
    assert complete["capture"]["status"] == "complete"
    incomplete = capture_lines([line(raw)], tmp_path / "incomplete", template)
    agrees(incomplete, True)
    assert incomplete["capture"]["status"] == "incomplete" and incomplete["frame_count"] == 0
    assert (tmp_path / "incomplete/wire.bin").read_bytes() == line(raw)
