"""Prepare unexecuted physical campaigns and analyze immutable raw sessions.

Usage: python -m spatialcap.campaign plan OUTPUT
       python -m spatialcap.campaign analyze SESSION [--labels labels.csv]
No command flashes a device, approves a pinout, or infers a physical range.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
from pathlib import Path
import sys

import numpy as np

from .geometry import geometry
from .session import (SessionError, StreamValidator, derive_path, iter_frames,
                      load_session, sha256_file, validate_manifest)

MAX_ANALYSIS_FRAMES = 250_000
MAX_LABEL_BYTES = 4_194_304
MAX_LABEL_ROWS = 4096
LABEL_FIELDS = (
    "source_raw_sha256", "trial_id", "seq_start", "seq_end", "split", "distance_mm",
    "x_mm", "y_mm", "z_mm", "independent_ground_truth", "ground_truth_method",
    "label_time_uncertainty_us", "notes",
)

# These are proposed experiments. Levels never assert that a stimulus is detectable.
HYPOTHESES = (
    {"id": "P0-idle", "phase": "P0", "requires": "actual board and pin audit", "geometry": "field1",
     "hypothesis": "A fixed bare input and a fixed insulated electrode have distinguishable baseline distributions.",
     "independent_variable": "electrode connected", "levels": ["bare input", "40 mm insulated disc"],
     "measurement": "30 s raw counts, validity, timestamps and gaps per condition",
     "outcomes": "Changed median; unchanged median; or unstable/invalid acquisition",
     "interpretation": "Changed counts establish a loading response only; invalid acquisition blocks later phases.",
     "duration_s": 30},
    {"id": "P0-drift", "phase": "P0", "requires": "P0-idle", "geometry": "field1",
     "hypothesis": "Idle baseline variation over five minutes can exceed short-window noise.",
     "independent_variable": "elapsed time", "levels": ["stationary setup, hands absent"],
     "measurement": "300 s raw counts, ambient notes and robust drift slope",
     "outcomes": "Slow change; abrupt steps; or stable baseline",
     "interpretation": "Choose verified-idle recalibration policy from observed changes; never absorb a held hand.",
     "duration_s": 300},
    {"id": "P0-size", "phase": "P0", "requires": "P0-idle", "geometry": "field1",
     "hypothesis": "Electrode area changes useful response and idle variability together.",
     "independent_variable": "disc diameter mm", "levels": ["15", "30", "50", "80"],
     "measurement": "Separate idle and known-pose dwell trials with constant wire, insulation and orientation",
     "outcomes": "SNR improves; only baseline grows; or noise/coupling dominates",
     "interpretation": "Select a repeatable information/noise tradeoff, not the largest raw count.",
     "duration_s": 30},
    {"id": "P0-distance", "phase": "P0", "requires": "P0-idle and independent position reference", "geometry": "field1",
     "hypothesis": "A frozen detector separates held-out present and absent trials at some tested poses.",
     "independent_variable": "nominal pad-to-hand distance mm", "levels": ["10", "20", "50", "100", "200"],
     "measurement": "5 s dwells, approach/recede order, held-out idle false alarms and per-pose detection",
     "outcomes": "Detection meets a preregistered criterion; misses; or false alarms exceed it",
     "interpretation": "Report tested poses and trial coverage; do not turn the furthest successful dwell into guaranteed range.",
     "duration_s": 30},
    {"id": "P0-ground", "phase": "P0", "requires": "P0-idle", "geometry": "field1",
     "hypothesis": "Approved power/host connection arrangements change baseline or response.",
     "independent_variable": "documented power and host arrangement",
     "levels": ["laptop USB, approved setup", "approved isolated battery with local logging", "approved USB supply"],
     "measurement": "Matched idle and known-pose trials; record every connected cable and logging path",
     "outcomes": "Consistent shifts; changed variability; or no detectable difference",
     "interpretation": "Constrain instrument deployment; a connected logger can change the condition being tested.",
     "duration_s": 30},
    {"id": "P1-vector", "phase": "P1", "requires": "P0 acquisition and repeatable FIELD-1 response", "geometry": "field7",
     "hypothesis": "Lateral movement changes channel proportions beyond total-strength variation.",
     "independent_variable": "known lateral trajectory", "levels": ["left-right", "front-back", "circle", "stationary hold"],
     "measurement": "All seven raw channels, scan span, strength, proportions, centroid and uncertainty",
     "outcomes": "Distinct relative patterns; only common-mode strength; or intermittent faults",
     "interpretation": "Prefer direct field control if coordinate information is weak; sequential samples are not simultaneous.",
     "duration_s": 30},
    {"id": "P1-interference", "phase": "P1", "requires": "P1-vector", "geometry": "field7",
     "hypothesis": "Digital activity changes raw variation or lost-frame counts.",
     "independent_variable": "one activity source at a time", "levels": ["quiet", "USB MIDI activity", "audio activity", "radio activity if separately implemented"],
     "measurement": "Matched idle/hold repeats, signed deltas, scan spans and device/host gaps",
     "outcomes": "Changed noise; changed scheduling; both; or neither",
     "interpretation": "Separate acquisition disturbance from transport pressure; unavailable activity modes remain NOT RUN.",
     "duration_s": 30},
    {"id": "P2-grid", "phase": "P2", "requires": "P1 repeatability and independent position reference", "geometry": "field7",
     "hypothesis": "An estimator calibrated on one grid generalizes to new poses and a separately captured session.",
     "independent_variable": "held-out pose/session", "levels": ["training grid", "off-grid validation session", "new orientation/gain condition"],
     "measurement": "Label uncertainty, per-axis error, P50/P95 distance error, coverage and abstention",
     "outcomes": "Generalization; gain/height confounding; boundary failure; or useful non-Cartesian controls only",
     "interpretation": "Report direct-vector musical controls beside coordinate estimates; never use inferred position as truth.",
     "duration_s": 180},
    {"id": "P3-music", "phase": "P3", "requires": "P1 usable controls; P2 only for coordinate claims", "geometry": "field7",
     "hypothesis": "Distinct mappings offer different controllability, repeatability and creative use.",
     "independent_variable": "instrument mapping", "levels": ["direct electrode", "vector theremin", "field resonator", "orbital hand", "spatial swarm", "gesture memory"],
     "measurement": "Counterbalanced tasks, performer notes, raw vector, control/MIDI logs and independent timing where available",
     "outcomes": "Repeatable articulation; useful unstable texture; excessive effort; or unusable feedback",
     "interpretation": "Separate subjective preference from timing/accuracy measurements; do not demand XYZ for useful music.",
     "duration_s": 120},
    {"id": "P4-geometry", "phase": "P4", "requires": "P0/P1 baseline and an explicit information deficit", "geometry": "field3d",
     "hypothesis": "Non-coplanar or denser layouts improve information enough to justify their costs.",
     "independent_variable": "layout with matched electrical conditions", "levels": ["field3d", "opposed6", "tetra4", "field13"],
     "measurement": "Matched pose trials, raw rank/conditioning, held-out errors, abstention and acquisition budget",
     "outcomes": "Improved Z discrimination; redundant channels; or added noise/calibration burden",
     "interpretation": "Compare against FIELD-7 and channel subsets; more electrodes do not establish better tracking.",
     "duration_s": 180},
    {"id": "P4-dual", "phase": "P4", "requires": "P1 and validated single-group measurements", "geometry": "dual10",
     "hypothesis": "Separated groups support two useful field controls before full two-hand localization.",
     "independent_variable": "group separation and moving-hand assignment", "levels": ["150 mm", "240 mm", "350 mm"],
     "measurement": "Move left while right holds, reverse, then cross; measure cross-coupling and group-control independence",
     "outcomes": "Independent controls; interfering controls; or non-identifiable localization",
     "interpretation": "Curate two-field music even if body identity/XYZ cannot be recovered.",
     "duration_s": 60},
)


def _write_csv(path: Path, fields, rows) -> None:
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def make_plan(output: str | Path) -> dict:
    """Create a new planning directory; never fill in physical observations."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    templates = output / "manifests"
    templates.mkdir()
    names = ("field1", "field7", "linear7", "field3d", "opposed6", "tetra4", "dual10", "field13")
    for name in names:
        layout = geometry(name)
        manifest = {
            "version": "0.2", "session_id": f"REPLACE-{name}-run-id", "evidence_class": "physical",
            "status": "NOT RUN", "template_only": True,
            "firmware": {"git_sha": "REPLACE_WITH_BUILT_FIRMWARE_SHA", "sdk": "ESP-IDF v5.5.2"},
            "board": {"model": "REPLACE_WITH_ACTUAL_BOARD", "pinout_verified": False},
            "acquisition": {"raw_units": "counts", "timebase": "device_monotonic_us", "mode": "oneshot",
                            "requested_period_us": 20000 if name == "field13" else 10000,
                            "simultaneous": False, "shield": "disabled"},
            "geometry": layout.to_dict(),
            "channels": [{"id": e.electrode_id, "gpio": e.gpio, "gain": 1.0, "polarity": 1} for e in layout.electrodes],
            "environment": {"power_and_host_connections": "NOT RECORDED", "surface_and_support": "NOT RECORDED",
                            "wire_lengths_mm": [], "insulation": "NOT RECORDED", "radio_and_audio_state": "NOT RECORDED"},
            "ground_truth": {"method": "NOT RECORDED", "independent": False, "timing_uncertainty_us": None},
            "campaign": {"status": "NOT RUN", "operator_descriptor": "non-identifying descriptor only", "run_id": "REPLACE"},
        }
        validate_manifest(manifest, complete=False)
        (templates / f"{name}.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    rows = []
    for h in HYPOTHESES:
        for level_no, level in enumerate(h["levels"], 1):
            for repeat in range(1, 4):
                rows.append({"run_id": f"{h['id']}-{level_no:02d}-r{repeat}", "hypothesis_id": h["id"],
                             "phase": h["phase"], "requires": h["requires"], "geometry": h["geometry"],
                             "independent_variable": h["independent_variable"], "level": level,
                             "repeat": repeat, "planned_seconds": h["duration_s"], "status": "NOT RUN",
                             "session_path": "", "order_note": "randomize/counterbalance feasible condition order; retain phase dependencies"})
    _write_csv(output / "runs.csv", tuple(rows[0]), rows)
    _write_csv(output / "labels.csv", LABEL_FIELDS, [])
    grid = []
    for split, xy, zs in (("train", (-70, 0, 70), (20, 60, 100)), ("test", (-35, 35), (40, 80, 120))):
        for z in zs:
            for y in xy:
                for x in xy:
                    grid.append({"pose_id": f"{split}-{len(grid):03d}", "split": split,
                                 "session_group": "calibration" if split == "train" else "independent_validation",
                                 "x_mm": x, "y_mm": y, "z_mm": z, "status": "NOT RUN"})
    _write_csv(output / "grid_points.csv", tuple(grid[0]), grid)
    plan = {"version": "0.1", "status": "NOT RUN", "evidence_class": "planning_only",
            "physical_experiments_executed": 0, "run_count": len(rows), "hypotheses": HYPOTHESES,
            "notes": ["Every template is incomplete and leaves pinout approval false.",
                      "Distances and grid points are proposed stimuli, not detectable ranges.",
                      "Separate raw capture from labels; bind labels to the completed raw SHA256.",
                      "No active electronics, network dependency or driven shield is enabled."]}
    (output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    return {"status": "NOT RUN", "output": str(output), "planned_runs": len(rows), "templates": len(names), "grid_poses": len(grid)}


def _labels(path: str | Path, digest: str) -> list[dict]:
    path = Path(path)
    with path.open("rb") as stream:
        data = stream.read(MAX_LABEL_BYTES + 1)
    if len(data) > MAX_LABEL_BYTES:
        raise SessionError("label CSV exceeds 4 MiB")
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8")))
        if reader.fieldnames != list(LABEL_FIELDS):
            raise SessionError("label CSV header differs from the campaign template")
        result = []
        trials = set()
        for row in reader:
            if len(result) >= MAX_LABEL_ROWS or None in row or any(value is None for value in row.values()):
                raise SessionError("label rows are malformed or exceed the bounded row count")
            if row["source_raw_sha256"] != digest:
                raise SessionError("labels are not bound to this raw SHA256")
            trial = row["trial_id"]
            if not 1 <= len(trial) <= 128 or trial in trials:
                raise SessionError("each trial needs a unique bounded ID and one contiguous interval")
            trials.add(trial)
            if row["split"] not in {"train_idle", "test_idle", "test_present"}:
                raise SessionError("split must be train_idle, test_idle or test_present")
            if row["independent_ground_truth"] not in {"true", "false"}:
                raise SessionError("independent_ground_truth must explicitly be true or false")
            for key in ("seq_start", "seq_end", "label_time_uncertainty_us"):
                if not row[key].isascii() or not row[key].isdigit():
                    raise SessionError(f"label {key} must be a nonnegative integer")
                row[key] = int(row[key])
                if row[key] > 2**63 - 1:
                    raise SessionError(f"label {key} exceeds int64")
            if row["seq_end"] < row["seq_start"]:
                raise SessionError("label interval is reversed")
            for key in ("distance_mm", "x_mm", "y_mm", "z_mm"):
                if row[key] != "":
                    row[key] = float(row[key])
                    if not math.isfinite(row[key]) or abs(row[key]) > 1e6 or (key == "distance_mm" and row[key] < 0):
                        raise SessionError(f"invalid finite bounded coordinate: {key}")
                else:
                    row[key] = None
            row["independent_ground_truth"] = row["independent_ground_truth"] == "true"
            if row["independent_ground_truth"] and not row["ground_truth_method"].strip():
                raise SessionError("independent labels require a recorded method")
            result.append(row)
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        if isinstance(exc, SessionError):
            raise
        raise SessionError(f"invalid labels: {exc}") from exc
    result.sort(key=lambda row: row["seq_start"])
    if any(b["seq_start"] <= a["seq_end"] for a, b in zip(result, result[1:])):
        raise SessionError("label intervals overlap; train/test separation is ambiguous")
    return result


def _mad(values: np.ndarray) -> float:
    return float(1.4826 * np.median(np.abs(values - np.median(values))))


def _label_mask(label, seq, times):
    if label["seq_start"] < seq[0] or label["seq_end"] > seq[-1]:
        raise SessionError("label interval extends outside captured sequence bounds")
    mask = (seq >= label["seq_start"]) & (seq <= label["seq_end"])
    if not mask.any():
        raise SessionError("label interval contains no captured frames")
    frame_times = times[mask]
    margin = label["label_time_uncertainty_us"]
    first, last = int(frame_times[0]), int(frame_times[-1])
    if 2 * margin > last - first:
        mask.fill(False)
    elif margin:
        mask &= (times >= first + margin) & (times <= last - margin)
    return mask


def _channel_stats(raw, valid, seq, times, selected, channel_id) -> dict:
    keep = valid & selected
    values, t = raw[keep].astype(float), times[keep]
    result = {"channel": channel_id, "valid_samples": int(keep.sum()),
              "invalid_samples_in_scope": int((~valid & selected).sum()),
              "zero_counts_in_scope": int(((raw == 0) & selected).sum()),
              "uint32_max_counts_in_scope": int(((raw == 2**32 - 1) & selected).sum())}
    if not len(values):
        result.update(median_counts=None, robust_sigma_counts=None, short_lag_sigma_counts=None,
                      drift_counts_per_second=None, detrended_sigma_counts=None)
        return result
    t = (t - t[0]).astype(float) / 1e6
    centres, medians = [], []
    if t[-1] > 0:
        bins = np.minimum((t / t[-1] * 16).astype(int), 15)
        for index in range(16):
            mask = bins == index
            if mask.any():
                centres.append(float(np.median(t[mask])))
                medians.append(float(np.median(values[mask])))
    slopes = [(medians[j] - medians[i]) / (centres[j] - centres[i])
              for i in range(len(centres)) for j in range(i + 1, len(centres)) if centres[j] > centres[i]]
    slope = float(np.median(slopes)) if slopes else None
    pair_mask = keep[1:] & keep[:-1] & (np.diff(seq) == 1)
    differences = raw[1:].astype(float)[pair_mask] - raw[:-1].astype(float)[pair_mask]
    result.update(median_counts=float(np.median(values)), p05_counts=float(np.percentile(values, 5)),
                  p95_counts=float(np.percentile(values, 95)), robust_sigma_counts=_mad(values),
                  short_lag_sigma_counts=_mad(differences) / math.sqrt(2) if len(differences) else None,
                  drift_counts_per_second=slope,
                  detrended_sigma_counts=_mad(values - slope * t) if slope is not None else None,
                  drift_method="median pairwise slopes between at most 16 temporal-bin medians")
    return result


def _detection(raw, valid, seq, times, labels, manifest) -> dict:
    result = {"status": "NOT EVALUATED", "source_evidence_class": manifest["evidence_class"],
              "range_claim_mm": None, "position_accuracy_claim_mm": None,
              "limitation": "Trial fractions describe recorded conditions only. Correlated frames are not independent replications; no continuous range is inferred."}
    groups = {name: np.zeros(len(seq), dtype=bool) for name in ("train_idle", "test_idle", "test_present")}
    intervals = []
    for label in labels:
        # Trim boundaries using the declared label timing uncertainty.
        mask = _label_mask(label, seq, times)
        groups[label["split"]] |= mask
        intervals.append((label, mask))
    complete = np.all(valid & (raw > 0) & (raw < 2**32 - 1), axis=1)
    train = groups["train_idle"] & complete
    if int(train.sum()) < 32 or not groups["test_idle"].any() or not groups["test_present"].any():
        result["reason"] = "Need at least 32 complete training-idle frames and separate held-out idle/present trials after timing-uncertainty trimming."
        return result
    baseline = np.median(raw[train], axis=0)
    noise = np.maximum(1.0, 1.4826 * np.median(np.abs(raw[train] - baseline), axis=0))
    polarity = np.asarray([channel.get("polarity", 1) for channel in manifest["channels"]])
    score = np.max((raw.astype(float) - baseline) * polarity / noise, axis=1)
    threshold = max(5.0, float(np.quantile(score[train], 0.99, method="higher")))
    positive = score > threshold
    trials = []
    for label, mask in intervals:
        if label["split"] == "train_idle":
            continue
        eligible = mask & complete
        count = int(eligible.sum())
        trials.append({"trial_id": label["trial_id"], "split": label["split"], "distance_mm": label["distance_mm"],
                       "captured_frames_after_timing_trim": int(mask.sum()), "eligible_frames": count,
                       "abstained_invalid_frames": int((mask & ~complete).sum()),
                       "positive_frames": int((eligible & positive).sum()),
                       "positive_fraction": float(np.mean(positive[eligible])) if count else None,
                       "independent_ground_truth": label["independent_ground_truth"],
                       "label_time_uncertainty_us": label["label_time_uncertainty_us"]})
    def fraction(name):
        mask = groups[name] & complete
        return float(np.mean(positive[mask])) if mask.any() else None
    independent = bool(trials) and all(row["independent_ground_truth"] for row in trials)
    result.update(status="EVALUATED", threshold_method="max(5 sigma, training-idle 99th percentile); strict greater-than; frozen on held-out trials",
                  baseline_counts=baseline.tolist(), noise_sigma_counts=noise.tolist(), threshold_sigma=threshold,
                  train_idle_frames=int(train.sum()), held_out_false_positive_fraction=fraction("test_idle"),
                  held_out_detection_fraction=fraction("test_present"), trials=trials,
                  independent_labels_declared=independent,
                  physical_reference_eligible=manifest["evidence_class"] == "physical" and independent,
                  authority_note="Evidence class and label independence are operator declarations, not independently authenticated by this script.")
    distances = sorted({row["distance_mm"] for row in trials if row["split"] == "test_present" and row["distance_mm"] is not None})
    result["tested_distance_summary"] = []
    for distance in distances:
        matching = [row for row in trials if row["split"] == "test_present" and row["distance_mm"] == distance]
        usable = [row["positive_fraction"] for row in matching if row["positive_fraction"] is not None]
        result["tested_distance_summary"].append({"distance_mm": distance, "trials": len(matching), "usable_trials": len(usable),
                                                   "trial_detection_fraction_median": float(np.median(usable)) if usable else None,
                                                   "trial_detection_fraction_min": min(usable) if usable else None})
    return result


def analyze_session(directory: str | Path, *, labels_path: str | Path | None = None) -> dict:
    manifest, raw_path = load_session(directory)
    count, channels = manifest["frame_count"], len(manifest["channels"])
    if not 1 <= count <= MAX_ANALYSIS_FRAMES:
        raise SessionError(f"analysis requires 1..{MAX_ANALYSIS_FRAMES} frames; divide longer experiments into separate captures")
    raw = np.empty((count, channels), dtype=np.uint32)
    valid = np.empty((count, channels), dtype=bool)
    seq, times = np.empty(count, dtype=np.int64), np.empty(count, dtype=np.int64)
    validator = StreamValidator(channels)
    for index, frame in enumerate(iter_frames(raw_path, channels, validator=validator)):
        if index >= count:
            raise SessionError("manifest frame count does not match raw data")
        raw[index], valid[index], seq[index], times[index] = frame["raw"], frame["valid"], frame["seq"], frame["t_us"]
    if validator.count != count:
        raise SessionError("manifest frame count does not match raw data")
    labels = [] if labels_path is None else _labels(labels_path, manifest["raw_sha256"])
    selected = np.ones(count, dtype=bool)
    if labels:
        selected.fill(False)
        for row in labels:
            if row["split"] in {"train_idle", "test_idle"}:
                selected |= _label_mask(row, seq, times)
    scope = "operator-labelled idle intervals" if labels else "whole recording, no idle assertion"
    result = {"version": "0.1", "analysis": "campaign-raw-v1", "session_id": manifest["session_id"],
              "evidence_class": manifest["evidence_class"], "source_raw_sha256": manifest["raw_sha256"],
              "raw_modified": False, "statistics_scope": scope, "stream": validator.summary(),
              "interpretation": "Raw variation includes movement, drift and noise unless idle is independently established. Counter values are not capacitance. Timestamp rate is not end-to-end latency.",
              "channels": [_channel_stats(raw[:, i], valid[:, i], seq, times, selected, channel["id"])
                           for i, channel in enumerate(manifest["channels"])],
              "detection": _detection(raw, valid, seq, times, labels, manifest) if labels else {
                  "status": "NOT EVALUATED", "reason": "No independent train/test trial labels supplied.", "range_claim_mm": None}}
    if labels_path is not None:
        result["labels_sha256"] = sha256_file(labels_path)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="create an unexecuted P0-P4 campaign kit")
    plan.add_argument("output")
    analyze = sub.add_parser("analyze", help="analyze hash-verified raw counts without editing them")
    analyze.add_argument("session")
    analyze.add_argument("--labels")
    analyze.add_argument("--output", help="new JSON file outside the immutable session; default stdout")
    args = parser.parse_args(argv)
    try:
        result = make_plan(args.output) if args.command == "plan" else analyze_session(args.session, labels_path=args.labels)
        text = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if args.command == "analyze" and args.output:
            destination = derive_path(args.session, args.output)
            with destination.open("x", encoding="utf-8") as stream:
                stream.write(text)
        else:
            print(text, end="")
        return 0
    except (SessionError, OSError, ValueError) as exc:
        print(f"campaign: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
