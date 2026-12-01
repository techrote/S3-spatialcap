"""Comparative research under explicit synthetic assumptions, never sensor evidence."""
from __future__ import annotations
from collections import Counter
from itertools import product
import json
from pathlib import Path
import platform
import time
import numpy as np

from .calibration import BaselineCalibrator
from .features import dual_field_controls, extract_features
from .filters import FILTER_KINDS, TimestampedFilter
from .geometry import GEOMETRY_NAMES, geometry
from .inference import (CentroidEstimator, LookupEstimator, ManifoldEstimator, NonlinearEstimator,
                        RidgeEstimator, local_observability)
from .model import FieldModel, FieldSimulator, Hand, ModelConfig, NoiseConfig
from .pipeline import finite_json, synthetic_grid

SEED = 20261201


def _percentile(values, percentile):
    return float(np.percentile(values, percentile)) if values else None


def inference_comparison(*, quick=False):
    layout = geometry("field7")
    forward = FieldModel(layout)
    train_signal, train_position = synthetic_grid(layout)
    bounds = [[-100, -100, 10], [100, 100, 180]]
    estimators = {
        "centroid": CentroidEstimator(layout.positions),
        "lookup": LookupEstimator(train_signal, train_position),
        "ridge": RidgeEstimator(train_signal, train_position),
        "nonlinear_fixed_gain": NonlinearEstimator(lambda p: forward.response([Hand(tuple(p))]), bounds,
            seeds=[[0, 0, 40], [-50, 40, 110], [50, -40, 130]], max_iterations=20),
        "nonlinear_fit_gain": NonlinearEstimator(lambda p: forward.response([Hand(tuple(p))]), bounds,
            seeds=[[0, 0, 40], [-50, 40, 110], [50, -40, 130]], max_iterations=20, fit_gain=True),
        "manifold": ManifoldEstimator(train_signal),
    }
    rng = np.random.default_rng(SEED)
    count = 10 if quick else 64
    points = rng.uniform([-80, -80, 25], [80, 80, 140], (count, 3))
    cases = {}
    altered = FieldModel(layout, ModelConfig(falloff_power=2.5, cross_coupling=0.12, common_mode_fraction=0.15))
    for case in ("matched_point", "gain_only", "extended_rotated_body", "transfer_mismatch", "missing_channel", "out_of_volume", "two_sources", "no_hand"):
        rows = []
        for index, point in enumerate(points):
            truth = point.copy()
            valid = np.ones(layout.channel_count, dtype=bool)
            if case == "no_hand":
                signal, truth = np.zeros(layout.channel_count), None
            elif case == "two_sources":
                signal = forward.response([Hand(tuple(point)), Hand(tuple(-point * [1, 1, -1]), 0.8)])
                truth = None
            elif case == "out_of_volume":
                truth = point + [200, 140, 150]
                signal = forward.response([Hand(tuple(truth))])
            elif case == "gain_only":
                signal = forward.response([Hand(tuple(point), amplitude=0.55 + 1.6 * (index + 1) / count)])
            elif case == "extended_rotated_body":
                signal = forward.response([Hand(tuple(point), amplitude=1.35, extent_mm=(45, 20, 10), yaw_rad=index * 0.37)])
            elif case == "transfer_mismatch":
                signal = altered.response([Hand(tuple(point))])
            else:
                signal = forward.response([Hand(tuple(point))])
                if case == "missing_channel":
                    valid[2] = False
            if case != "no_hand":
                signal = np.maximum(0, signal + rng.normal(0, 8, layout.channel_count))
            rows.append((signal, valid, truth))
        cases[case] = {}
        for name, estimator in estimators.items():
            errors, xy_errors, residuals, confidences, timings, reasons = [], [], [], [], [], Counter()
            accepted = 0
            for signal, valid, truth in rows:
                begin = time.perf_counter_ns()
                prediction = estimator.predict(signal, valid)
                timings.append((time.perf_counter_ns() - begin) / 1000)
                reasons[prediction["reason"]] += 1
                position = prediction.get("position")
                accepted += position is not None or prediction.get("control") is not None
                confidences.append(prediction["confidence"])
                if prediction.get("residual") is not None:
                    residuals.append(prediction["residual"])
                if position is not None and truth is not None:
                    delta = np.asarray(position) - truth
                    errors.append(float(np.linalg.norm(delta)))
                    xy_errors.append(float(np.linalg.norm(delta[:2])))
            cases[case][name] = {
                "samples": count, "accepted": int(accepted), "coverage": accepted / count,
                "accepted_error_p50_model_mm": _percentile(errors, 50),
                "accepted_error_p95_model_mm": _percentile(errors, 95),
                "accepted_xy_error_p50_model_mm": _percentile(xy_errors, 50),
                "confidence_p50": _percentile(confidences, 50), "residual_p50": _percentile(residuals, 50),
                "host_runtime_p50_us": _percentile(timings, 50), "host_runtime_p95_us": _percentile(timings, 95),
                "reasons": dict(reasons),
                "interpretation": "electrode centroid, not XYZ estimator" if name == "centroid" else
                    "nonphysical expressive space, no XYZ error" if name == "manifold" else
                    "model inference; accepted-only errors must be read with coverage"}
    return {"seed": SEED, "training_rows": len(train_signal), "holdout_points_per_case": count,
            "training": "clean point proxy on a regular grid; held-out positions off-grid",
            "confidence": "heuristic, not probabilities; model mismatch can be confidently wrong",
            "two_sources": "no unique single-hand target exists", "cases": cases}


def geometry_comparison():
    points = list(product((-50, 0, 50), (-50, 0, 50), (25, 70, 130)))
    results = {}
    for name in GEOMETRY_NAMES:
        layout = geometry(name)
        model = FieldModel(layout)
        forward = lambda point: model.response([Hand(tuple(point))])
        modes = {}
        for gain_unknown in (False, True):
            samples = [local_observability(forward, point, project_gain=gain_unknown) for point in points]
            conditions = [item["condition_number"] for item in samples if item["condition_number"] is not None]
            weakest = [item["singular_values"][-1] if item["rank"] == 3 else 0 for item in samples]
            modes["unknown_gain" if gain_unknown else "known_gain"] = {
                "full_rank_points": sum(item["rank"] == 3 for item in samples), "points": len(points),
                "condition_p50_full_rank": _percentile(conditions, 50),
                "condition_p95_full_rank": _percentile(conditions, 95),
                "weakest_normalized_singular_p50_per_mm": _percentile(weakest, 50),
                "rank_histogram": dict(Counter(str(item["rank"]) for item in samples))}
        results[name] = {"channels": layout.channel_count, "geometry_id": layout.geometry_id, **modes}
    planar = FieldModel(geometry("field7"))
    upper = planar.response([Hand((20, -15, 60))])
    lower = planar.response([Hand((20, -15, -60))])
    return {"model": "softened-kernel-v1", "points_model_mm": points, "geometries": results,
            "planar_mirror_relative_vector_difference": float(np.linalg.norm(upper - lower) / np.linalg.norm(upper)),
            "warning": "Local full rank is not global identifiability or physical tracking. Results depend on the surrogate."}


def dual_comparison():
    rows = []
    for separation in (150, 240, 350):
        layout = geometry("dual10", separation_mm=separation)
        model = FieldModel(layout)
        leakage, coupling = [], []
        for y in np.linspace(-50, 50, 21):
            left = model.response([Hand((-separation / 2, float(y), 60))])
            leakage.append(float(left[5:].sum() / left.sum()))
            both = model.response([Hand((-separation / 2, float(y), 60)), Hand((separation / 2, 0, 65))])
            coupling.append(dual_field_controls(both, [range(5), range(5, 10)])["coactivation"])
        one = model.response([Hand((0, 0, 60), amplitude=2)])
        two_colocated = model.response([Hand((0, 0, 60)), Hand((0, 0, 60))])
        six_forward = lambda p: model.response([Hand(tuple(p[:3])), Hand(tuple(p[3:]))])
        separated = local_observability(six_forward, [-separation / 2, 0, 60, separation / 2, 0, 65])
        coincident = local_observability(six_forward, [0, 0, 60, 0, 0, 60])
        rows.append({"separation_model_mm": separation, "one_source_opposite_group_fraction_p50": _percentile(leakage, 50),
                     "two_source_group_coactivation_p50": _percentile(coupling, 50),
                     "separated_six_parameter_rank": separated["rank"], "coincident_six_parameter_rank": coincident["rank"],
                     "one_double_amplitude_vs_two_colocated_relative_difference": float(np.linalg.norm(one - two_colocated) / np.linalg.norm(one))})
    return {"rows": rows, "decision": "Offer group strengths/balance/coactivation; do not assert two hand coordinates.",
            "warning": "Label permutation/source-count ambiguity remain even with a full-rank local six-parameter Jacobian."}


def vector_control_comparison():
    """Measure control sensitivity to declared nuisances without inventing XYZ truth."""
    layout = geometry("field7")
    model = FieldModel(layout)
    rng = np.random.default_rng(SEED + 17)
    points = rng.uniform([-80, -80, 25], [80, 80, 140], (64, 3))
    cases = {}
    for case in ("global_gain_half", "global_gain_double", "common_mode_25_percent",
                 "per_channel_gain", "missing_channel", "extended_rotated_body"):
        ratios, distances, centroids, entropy_changes, valid_fractions = [], [], [], [], []
        for point in points:
            reference = model.response([Hand(tuple(point))])
            signal, valid = reference.copy(), np.ones(7, dtype=bool)
            if case == "global_gain_half": signal *= 0.5
            elif case == "global_gain_double": signal *= 2.0
            elif case == "common_mode_25_percent": signal += reference.mean() * 0.25
            elif case == "per_channel_gain": signal *= [0.65, 1.35, 0.8, 1.2, 0.9, 1.1, 1.0]
            elif case == "missing_channel": valid[2] = False
            else: signal = model.response([Hand(tuple(point), extent_mm=(45, 20, 10), yaw_rad=0.7)])
            base = extract_features(reference, layout.positions)
            altered = extract_features(signal, layout.positions, valid)
            ratios.append(altered["strength"] / base["strength"])
            distances.append(float(np.sum(np.abs(np.asarray(altered["proportions"]) - base["proportions"]))))
            centroids.append(float(np.linalg.norm(np.asarray(altered["centroid"]) - base["centroid"])))
            entropy_changes.append(abs(altered["entropy"] - base["entropy"]))
            valid_fractions.append(altered["valid_fraction"])
        cases[case] = {"samples": len(points), "strength_ratio_p50": _percentile(ratios, 50),
                       "normalized_vector_l1_change_p50": _percentile(distances, 50),
                       "normalized_vector_l1_change_p95": _percentile(distances, 95),
                       "electrode_centroid_change_p50_model_mm": _percentile(centroids, 50),
                       "entropy_absolute_change_p50": _percentile(entropy_changes, 50),
                       "valid_fraction_p50": _percentile(valid_fractions, 50)}
    return {"cases": cases, "seed": SEED + 17,
            "conditions": "Clean positive deltas before thresholding/quantization; same 64 proxy positions per case",
            "interpretation": "Normalized shape is invariant to ideal global gain. Absolute strength deliberately is not. Common mode, channel gain and failures alter the musical control.",
            "warning": "Control displacement is not hand error or musical usability. Noise and thresholds break ideal invariances. No physical robustness is established."}


def field13_ablation():
    """Subsample one fixed forward response; do not silently change its coupling."""
    model = FieldModel(geometry("field13"))
    points = list(product((-50, 0, 50), (-50, 0, 50), (25, 70, 130)))
    subsets = {"full13": list(range(13)), "grid12_without_reference": list(range(12)),
               "distributed7": [0, 3, 4, 5, 7, 8, 11], "corners4": [0, 3, 8, 11], "single1": [5]}
    rows = []
    for name, channels in subsets.items():
        forward = lambda point: model.response([Hand(tuple(point))])[channels]
        results = [local_observability(forward, point, project_gain=True) for point in points]
        conditions = [item["condition_number"] for item in results if item["rank"] == 3]
        rows.append({"subset": name, "channel_indices": channels, "channels": len(channels),
                     "full_rank_points": sum(item["rank"] == 3 for item in results), "points": len(points),
                     "condition_p50_full_rank": _percentile(conditions, 50)})
    return {"rows": rows, "gain": "unknown global amplitude projected out",
            "interpretation": "Compare information lost by discarding channels of the same modeled layout. This does not predict physical scan-time savings or useful range.",
            "reference": "Channel 12 is an ordinary modeled sensing electrode; it is not assumed immune to the body."}


def filter_comparison():
    rows = []
    for rate in (25, 50, 100, 200):
        rng = np.random.default_rng(SEED + rate)
        times = np.arange(4 * rate) / rate
        truth = np.where(times < 2, 0.0, 100.0)
        observed = truth + rng.normal(0, 2, len(times))
        for kind in FILTER_KINDS:
            filter_ = TimestampedFilter(kind)
            output = np.asarray([filter_.update([value], round(t * 1e6))[0] for t, value in zip(times, observed)])
            resting = (times >= 0.5) & (times < 1.9)
            crossed = np.flatnonzero((times >= 2) & (output >= 90))
            rows.append({"rate_hz": rate, "filter": kind, "stationary_noise_std_units": float(np.std(output[resting])),
                         "input_noise_std_units": float(np.std(observed[resting])),
                         "step_90_percent_delay_ms": float((times[crossed[0]] - 2) * 1000) if len(crossed) else None,
                         "overshoot_units": float(max(0, output[times >= 2].max() - 100)),
                         "full_trace_rmse_units": float(np.sqrt(np.mean((output - truth) ** 2))),
                         "tuning": "documented TimestampedFilter defaults; no per-case tuning"})
    return {"rows": rows, "input": "unit step 0→100 at 2s, Gaussian sigma=2, 4s, deterministic seed",
            "latency": "synthetic step-response delay only; excludes sensing, USB and audio",
            "warning": "Different tuning changes the tradeoff; not a universal best-filter ranking."}


def calibration_comparison():
    reports = {}
    for name in ("stationary_hand", "idle_drift", "idle_shift", "unknown_startup", "stuck_channel"):
        layout = geometry("field7")
        simulator = FieldSimulator(layout, seed=SEED, noise=NoiseConfig(drift_counts_per_second=0.1))
        calibrator = BaselineCalibrator(7)
        signals, baseline_start, last = [], None, None
        faults, active_idle = Counter(), 0
        for i in range(2000):
            idle = i < 50 or name in ("idle_drift", "idle_shift")
            hands = [] if idle else [Hand((20, -10, 60))]
            if name == "unknown_startup":
                hands, idle = [Hand((20, -10, 60))], False
            if name == "idle_shift" and i == 1000:
                simulator.baseline_shift(500)
            if name == "idle_drift" and i > 50:
                simulator.baseline_shift(0.005)
            stuck = {2: 50000} if name == "stuck_channel" and i >= 50 else None
            frame, _ = simulator.frame(i * 10000, hands, stuck_channels=stuck)
            last = calibrator.update(frame["raw"], frame["t_us"], frame["valid"], verified_idle=idle)
            if i == 50 and last["baseline"] is not None:
                baseline_start = last["baseline"].copy()
            signals.append(float(np.sum(last["signal"])))
            faults.update(last["faults"])
            active_idle += bool(last["active"] and idle)
        baseline_change = None if baseline_start is None or last["baseline"] is None else float(np.max(np.abs(last["baseline"] - baseline_start)))
        reports[name] = {"frames": 2000, "final_ready": last["ready"], "final_active": last["active"],
                         "final_reason": last["reason"], "baseline_max_change_after_start_counts": baseline_change,
                         "late_vs_early_hold_strength_ratio": float(np.median(signals[-200:]) / max(np.median(signals[100:300]), 1)) if name == "stationary_hand" else None,
                         "fault_frames": dict(faults), "active_verified_idle_frames": int(active_idle)}
    return {"scenarios": reports, "decision": "Only verified idle adapts baseline; sustained interaction freezes it. Shift under verified idle latches recalibration.",
            "limitation": "An unverified baseline shift can look like a body; observations alone cannot guarantee discrimination."}


def acquisition_budget():
    rows = []
    for channels, scan_us, control_us, rate in product((1, 7, 10, 13), (100, 250, 500, 1000, 2500), (100, 500, 2000), (25, 50, 100, 200)):
        scan, period = channels * scan_us, 1e6 / rate
        bytes_per_frame = 160 + channels * 18
        serial_bps = bytes_per_frame * 10 * rate
        rows.append({"channels": channels, "assumed_scan_us_per_channel": scan_us,
                     "assumed_control_us": control_us, "requested_rate_hz": rate,
                     "assumed_sequential_scan_us": scan, "compute_and_scan_fraction": (scan + control_us) / period,
                     "json_uart_bit_rate_required": serial_bps,
                     "fits_assumed_deadline_and_921600_uart": scan + control_us <= period and serial_bps <= 921600})
    return {"evidence_class": "engineering-budget-assumptions", "rows": rows,
            "assumptions": "8N1 UART, conservative JSON size; no overlap credit; scan/control times are swept inputs",
            "target_100hz": "hypothesis to measure, not a demonstrated S3 acquisition rate",
            "synthesis": {"sample_rates_to_measure": [24000, 48000], "block_frames": [64, 128, 256],
                          "cycles_per_128_frames_at_assumed_240MHz_48kHz": 640000,
                          "warning": "Gross theoretical CPU budget excludes sensing/USB/RTOS; no target DSP benchmark."}}


def evaluate_lab(output, *, quick=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    from .cli import revision
    report = {"version": "1.0", "mission": "FIELD-INSTRUMENT-RENAISSANCE-001", "evidence_class": "synthetic",
              "source_sha": revision(), "seed": SEED, "platform": platform.platform(), "numpy": np.__version__,
              "quick": bool(quick), "inference": inference_comparison(quick=quick),
              "geometry": geometry_comparison(), "dual": dual_comparison(), "filters": filter_comparison(),
              "vector_controls": vector_control_comparison(), "field13_ablation": field13_ablation(),
              "calibration": calibration_comparison(), "budget": acquisition_budget(),
              "physical_gates": "NOT RUN", "disposition": "Draft/HOLD"}
    report = finite_json(report)
    (output / "results.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    _write_report(output, report)
    return {"source_sha": report["source_sha"], "evidence_class": "synthetic", "quick": quick,
            "inference_cases": len(report["inference"]["cases"]), "geometries": len(report["geometry"]["geometries"]),
            "budget_scenarios": len(report["budget"]["rows"]), "results": str(output / "results.json")}


def _write_report(output, report):
    lines = ["# Synthetic field laboratory results", "", "**Synthetic results only. All physical gates: NOT RUN.**", "",
             f"Source `{report['source_sha']}`; seed {SEED}; NumPy {report['numpy']}; quick={report['quick']}.", "",
             "## Held-out model position comparison", "",
             "Errors use surrogate millimetres and accepted predictions only. Read coverage alongside error. Centroid is an electrode-space baseline; manifold has no XYZ.", "",
             "| Case | Method | Coverage | Median XYZ error (model mm) | P95 XYZ error (model mm) | Host median μs |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    def fmt(value):
        return "—" if value is None else f"{value:.3f}"
    for case, methods in report["inference"]["cases"].items():
        for name, row in methods.items():
            lines.append(f"| {case} | {name} | {row['coverage']:.1%} | {fmt(row['accepted_error_p50_model_mm'])} | {fmt(row['accepted_error_p95_model_mm'])} | {fmt(row['host_runtime_p50_us'])} |")
    lines += ["", "## Geometry with unknown body gain", "", "Local rank is a model diagnostic, not physical positioning evidence.", "",
              "| Geometry | Channels | Full rank / points | Median condition |", "| --- | ---: | ---: | ---: |"]
    for name, row in report["geometry"]["geometries"].items():
        mode = row["unknown_gain"]
        lines.append(f"| {name} | {row['channels']} | {mode['full_rank_points']} / {mode['points']} | {fmt(mode['condition_p50_full_rank'])} |")
    lines += ["", "## Raw-vector control sensitivity", "", report["vector_controls"]["conditions"], "",
              "| Nuisance | Strength ratio | Normalized vector L1 change | Electrode centroid change (model mm) |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for name, row in report["vector_controls"]["cases"].items():
        lines.append(f"| {name} | {fmt(row['strength_ratio_p50'])} | {fmt(row['normalized_vector_l1_change_p50'])} | {fmt(row['electrode_centroid_change_p50_model_mm'])} |")
    lines += ["", report["vector_controls"]["interpretation"], "", report["vector_controls"]["warning"], "",
              "## FIELD-13 channel ablation", "", "Subsets of one fixed model, with unknown global gain projected out.", "",
              "| Subset | Channels | Full rank / points | Median condition |", "| --- | ---: | ---: | ---: |"]
    for row in report["field13_ablation"]["rows"]:
        lines.append(f"| {row['subset']} | {row['channels']} | {row['full_rank_points']} / {row['points']} | {fmt(row['condition_p50_full_rank'])} |")
    lines += ["", "## Interpretation limits", "", "- The planar surrogate has an exact above/below mirror ambiguity without a half-space prior.",
              "- Two co-located equal sources alias one source at twice the amplitude in this additive model.",
              "- Confidence is heuristic. Model mismatch can remain inside calibration and produce a confident wrong answer.",
              "- Vector/group controls avoid coordinate claims but remain sensitive to nuisance coupling and gain.",
              "- Budget sweeps are assumptions; host Python runtimes do not estimate Xtensa execution time.",
              "- All raw physical acquisition, noise, range, accuracy, latency, shielding, USB and musical feel gates remain NOT RUN.", "",
              "Full parameters, residuals, coverage, filter/calibration summaries and budget sweeps are in `results.json`.", ""]
    (output / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
