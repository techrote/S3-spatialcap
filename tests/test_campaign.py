import csv
import json

import numpy as np
import pytest

from spatialcap.campaign import LABEL_FIELDS, analyze_session, main, make_plan
from spatialcap.geometry import geometry
from spatialcap.session import SessionError, sha256_file, validate_manifest, write_session


def make_source(directory, *, test_idle_offset=0, dropped=False):
    layout = geometry("field1")
    manifest = {"version": "0.2", "session_id": "campaign-unit-fixture", "evidence_class": "synthetic",
                "firmware": {"git_sha": "synthetic-test"},
                "acquisition": {"raw_units": "counts", "timebase": "device_monotonic_us"},
                "geometry": layout.to_dict(), "channels": [{"id": "E0", "gpio": 4, "polarity": 1, "gain": 1}]}
    frames = []
    for index in range(120):
        if dropped and index == 50:
            continue
        value = 1000 + index % 3 - 1
        if 40 <= index < 80:
            value += test_idle_offset
        if index >= 80:
            value += 100
        frames.append({"version": "0.1", "seq": index, "t_us": index * 10000, "raw": [value],
                       "valid": [index != 90], "dropped_total": int(dropped and index > 50), "scan_span_us": 1000})
    return write_session(directory, frames, manifest)


def write_labels(path, digest, *, modify=None):
    rows = []
    for name, lo, hi, split, distance in (("train", 0, 39, "train_idle", ""),
                                         ("empty", 40, 79, "test_idle", ""),
                                         ("near", 80, 119, "test_present", "50")):
        row = dict.fromkeys(LABEL_FIELDS, "")
        row.update(source_raw_sha256=digest, trial_id=name, seq_start=str(lo), seq_end=str(hi), split=split,
                   distance_mm=distance, independent_ground_truth="true", ground_truth_method="synthetic unit fixture",
                   label_time_uncertainty_us="0")
        rows.append(row)
    if modify:
        modify(rows)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=LABEL_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_plan_is_incomplete_not_run_and_never_approves_pins(tmp_path):
    output = tmp_path / "campaign"
    result = make_plan(output)
    assert result["status"] == "NOT RUN" and result["templates"] == 8
    for path in (output / "manifests").glob("*.json"):
        manifest = json.loads(path.read_text())
        validate_manifest(manifest, complete=False)
        assert manifest["status"] == "NOT RUN" and manifest["template_only"]
        assert not manifest["board"]["pinout_verified"]
        assert not manifest["geometry"]["board_pinout_verified"]
        assert "raw_sha256" not in manifest
    assert (output / "labels.csv").read_text().strip() == ",".join(LABEL_FIELDS)
    plan = json.loads((output / "plan.json").read_text())
    assert plan["physical_experiments_executed"] == 0
    assert {h["phase"] for h in plan["hypotheses"]} == {"P0", "P1", "P2", "P3", "P4"}
    for hypothesis in plan["hypotheses"]:
        assert all(hypothesis[key] for key in ("hypothesis", "independent_variable", "measurement", "outcomes", "interpretation"))
    with pytest.raises(FileExistsError):
        make_plan(output)


def test_raw_analysis_preserves_evidence_and_accounts_for_gaps(tmp_path):
    source = tmp_path / "source"
    manifest = make_source(source, dropped=True)
    report = analyze_session(source)
    assert report["evidence_class"] == "synthetic" and not report["raw_modified"]
    assert report["source_raw_sha256"] == sha256_file(source / "raw.ndjson") == manifest["raw_sha256"]
    assert report["stream"]["missing_sequence_frames"] == 1
    assert report["stream"]["reported_device_drops_during_capture"] == 1
    assert report["stream"]["invalid_channel_samples"] == 1
    assert report["detection"]["status"] == "NOT EVALUATED"
    assert report["statistics_scope"] == "whole recording, no idle assertion"


def test_frozen_threshold_held_out_metrics_and_fault_coverage(tmp_path):
    manifest = make_source(tmp_path / "source")
    labels = tmp_path / "labels.csv"
    write_labels(labels, manifest["raw_sha256"])
    report = analyze_session(tmp_path / "source", labels_path=labels)
    result = report["detection"]
    assert result["status"] == "EVALUATED"
    assert result["held_out_false_positive_fraction"] == 0
    assert result["held_out_detection_fraction"] == 1
    assert result["trials"][1]["abstained_invalid_frames"] == 1
    assert result["trials"][1]["eligible_frames"] == 39
    assert result["independent_labels_declared"] and not result["physical_reference_eligible"]
    assert result["range_claim_mm"] is None
    contaminated = make_source(tmp_path / "contaminated", test_idle_offset=1000)
    other_labels = tmp_path / "other_labels.csv"
    write_labels(other_labels, contaminated["raw_sha256"])
    other = analyze_session(tmp_path / "contaminated", labels_path=other_labels)["detection"]
    assert other["threshold_sigma"] == result["threshold_sigma"]
    assert other["baseline_counts"] == result["baseline_counts"]
    assert other["held_out_false_positive_fraction"] == 1  # held-out failure cannot refit the threshold


@pytest.mark.parametrize("modify", [
    lambda rows: rows[0].update(source_raw_sha256="0" * 64),
    lambda rows: rows[1].update(seq_start="30"),
    lambda rows: rows[1].update(trial_id="train"),
    lambda rows: rows[1].update(independent_ground_truth="yes"),
    lambda rows: rows[2].update(distance_mm="nan"),
    lambda rows: rows[2].update(seq_end="999"),
])
def test_labels_require_hash_binding_disjoint_trials_and_finite_truth(tmp_path, modify):
    manifest = make_source(tmp_path / "source")
    labels = tmp_path / "labels.csv"
    write_labels(labels, manifest["raw_sha256"], modify=modify)
    with pytest.raises(SessionError):
        analyze_session(tmp_path / "source", labels_path=labels)


def test_timing_uncertainty_trims_edges_and_can_abstain(tmp_path):
    manifest = make_source(tmp_path / "source")
    labels = tmp_path / "labels.csv"
    write_labels(labels, manifest["raw_sha256"], modify=lambda rows: rows[2].update(label_time_uncertainty_us="20000"))
    result = analyze_session(tmp_path / "source", labels_path=labels)["detection"]
    assert result["trials"][1]["captured_frames_after_timing_trim"] == 36
    write_labels(labels, manifest["raw_sha256"], modify=lambda rows: rows[2].update(label_time_uncertainty_us=str(2**63 - 1)))
    result = analyze_session(tmp_path / "source", labels_path=labels)["detection"]
    assert result["status"] == "NOT EVALUATED"


def test_robust_drift_rejects_isolated_spike(tmp_path):
    source = tmp_path / "source"
    layout = geometry("field1")
    manifest = {"version": "0.2", "session_id": "linear-drift-synthetic", "evidence_class": "synthetic",
                "firmware": {"git_sha": "synthetic-test"},
                "acquisition": {"raw_units": "counts", "timebase": "device_monotonic_us"},
                "geometry": layout.to_dict(), "channels": [{"id": "E0"}]}
    frames = [{"version": "0.1", "seq": i, "t_us": i * 10000, "raw": [1000 + 2 * i + (100000 if i == 25 else 0)],
               "valid": [True], "dropped_total": 0} for i in range(100)]
    write_session(source, frames, manifest)
    stats = analyze_session(source)["channels"][0]
    assert stats["drift_counts_per_second"] == pytest.approx(200)
    assert stats["detrended_sigma_counts"] == pytest.approx(0)
    assert stats["short_lag_sigma_counts"] == pytest.approx(0)


def test_cli_never_writes_analysis_inside_source(tmp_path):
    source = tmp_path / "source"
    manifest = make_source(source)
    assert main(["analyze", str(source), "--output", str(source / "analysis.json")]) == 2
    assert not (source / "analysis.json").exists()
    output = tmp_path / "analysis.json"
    assert main(["analyze", str(source), "--output", str(output)]) == 0
    assert json.loads(output.read_text())["source_raw_sha256"] == manifest["raw_sha256"]
    assert main(["analyze", str(source), "--output", str(output)]) == 2
