"""Reproducible command-line laboratory. Nothing runs at import time."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from functools import partial
import hashlib
import http.server
import json
import math
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np

from . import __version__
from .geometry import GEOMETRY_NAMES, geometry
from .model import FieldSimulator, Hand, ModelConfig, NoiseConfig, trajectory
from .pipeline import ControlPipeline
from .session import (MAX_MANIFEST_BYTES, SessionError, canonical_json, derive_path,
                      inspect_session, iter_frames, load_session, loads_strict,
                      sha256_file, write_session)

SCENARIOS = ("normal", "drift", "baseline-shift", "invalid-channel", "dropout", "gain-shape", "stuck", "scan-skew")
TRAJECTORIES = ("idle", "circle", "sweep", "approach", "hold", "dual", "cross", "tremor")


def revision() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"],
                                       cwd=Path(__file__).resolve().parents[2], stderr=subprocess.DEVNULL,
                                       text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unavailable"


def json_output(path: str | Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(data, indent=2, allow_nan=False) + "\n")


def make_synthetic_session(directory, *, geometry_name="field7", motion="circle", duration_s=8.0,
                           rate_hz=100, seed=1, scenario="normal"):
    if not math.isfinite(duration_s) or not 1 <= duration_s <= 3600 or not 10 <= rate_hz <= 1000:
        raise ValueError("simulation duration 1..3600 s and rate 10..1000 Hz required")
    frames = int(round(duration_s * rate_hz))
    if frames > 200_000:
        raise ValueError("one synthetic session is bounded to 200000 frames")
    if motion not in TRAJECTORIES or scenario not in SCENARIOS:
        raise ValueError("unknown trajectory or scenario")
    layout = geometry(geometry_name)
    noise = NoiseConfig(drift_counts_per_second=12.0 if scenario == "drift" else 0.8,
                        gain_std=0.15 if scenario == "gain-shape" else 0)
    config = ModelConfig(falloff_power=2.4 if scenario == "gain-shape" else 2.0)
    skew = 250 if scenario == "scan-skew" else 0

    def records():
        simulator = FieldSimulator(layout, seed=seed, config=config, noise=noise, channel_skew_us=skew)
        for index in range(frames):
            t_us = round(index * 1e6 / rate_hz)
            hands = trajectory(motion, t_us * 1e-6, duration_s=duration_s)
            if scenario == "gain-shape":
                hands = [Hand(hand.position_mm, amplitude=1.4, extent_mm=(35, 18, 10), yaw_rad=index * 0.01) for hand in hands]
            if scenario == "baseline-shift" and index == frames // 2:
                simulator.baseline_shift(600)
            bad = [min(2, layout.channel_count - 1)] if scenario == "invalid-channel" and frames // 3 < index < 2 * frames // 3 else []
            stuck = {0: 50000} if scenario == "stuck" and index > frames // 3 else None
            drop = scenario == "dropout" and index > 100 and index % 53 == 0
            velocity = None
            if skew and hands:
                next_hands = trajectory(motion, t_us * 1e-6 + 0.001, duration_s=duration_s)
                if len(next_hands) == len(hands):
                    velocity = (np.asarray(next_hands[0].position_mm) - hands[0].position_mm) / 0.001
            yield simulator.frame(t_us, hands, invalid_channels=bad, stuck_channels=stuck,
                                  drop=drop, velocity_mm_s=velocity)

    manifest = {
        "version": "0.2", "session_id": f"synthetic-{geometry_name}-{motion}-{scenario}-{seed}",
        "evidence_class": "synthetic", "firmware": {"git_sha": revision(), "name": "host-generator", "sdk": "not-applicable"},
        "software": {"spatialcap_version": __version__, "numpy_version": np.__version__},
        "geometry": layout.to_dict(),
        "channels": [{"id": electrode.id, "gpio": electrode.gpio, "polarity": 1, "gain": 1.0} for electrode in layout.electrodes],
        "acquisition": {"mode": "synthetic", "raw_units": "counts", "timebase": "device_monotonic_us",
                        "requested_rate_hz": rate_hz, "channel_skew_us": skew,
                        "channel_order": [electrode.gpio for electrode in layout.electrodes],
                        "physical_sample_rate": "NOT RUN"},
        "calibration": {"method": "known-synthetic-starting-baseline", "baseline": [noise.baseline_counts] * layout.channel_count,
                        "noise_sigma": [math.hypot(noise.independent_std, noise.correlated_std)] * layout.channel_count,
                        "noise_mad": [math.hypot(noise.independent_std, noise.correlated_std) / 1.4826] * layout.channel_count,
                        "verified_idle_intervals_us": [[0, 500000]], "physical_validity": "none"},
        "generator": {"seed": seed, "duration_s": duration_s, "motion": motion, "scenario": scenario,
                      "model": "softened-kernel-v1", "model_config": asdict(config), "noise_config": asdict(noise)},
        "limitations": "Synthetic controlled inverse problem; no physical electrostatic or S3 response claim.",
    }
    return write_session(directory, (frame for frame, _ in records() if frame is not None), manifest,
                         truth=(truth for _, truth in records()))


def read_json_file(path):
    with Path(path).open("rb") as stream:
        return loads_strict(stream.read(MAX_MANIFEST_BYTES + 1), MAX_MANIFEST_BYTES)


def replay_session(source, output, *, method="centroid", filter_kind="one_euro", calibration=None, training=None):
    # Validate full stream before opening a derived output, including frame_count.
    summary = inspect_session(source)
    manifest, raw_path = load_session(source)
    destination = derive_path(source, output)
    destination.mkdir(parents=True, exist_ok=False)
    pipeline = ControlPipeline(manifest, method=method, filter_kind=filter_kind,
                               calibration=calibration, training=training)
    states, active, faults = {}, 0, {}
    with (destination / "controls.ndjson").open("x", encoding="utf-8", newline="\n") as stream:
        for control in pipeline.process(iter_frames(raw_path, len(manifest["channels"]))):
            stream.write(canonical_json(control) + "\n")
            states[control["gesture"]] = states.get(control["gesture"], 0) + 1
            active += int(control["active"])
            for fault in control["faults"]:
                faults[fault] = faults.get(fault, 0) + 1
    result = {"version": "0.2", "evidence_class": "replay", "source_evidence_class": manifest["evidence_class"],
              "source_session_id": manifest["session_id"], "source_raw_sha256": manifest["raw_sha256"],
              "software_git_sha": revision(), "method": method, "filter": filter_kind,
              "controls_sha256": sha256_file(destination / "controls.ndjson"), "source_summary": summary,
              "active_frames": active, "gesture_frames": states, "fault_frames": faults,
              "calibration_input": {
                  "selection": "supplied" if calibration is not None else "manifest",
                  "baseline_present": pipeline.calibration.get("baseline") is not None,
                  "declared_source_raw_sha256": pipeline.calibration.get("source_raw_sha256"),
                  "canonical_data_sha256": hashlib.sha256(canonical_json(pipeline.calibration).encode("utf-8")).hexdigest(),
                  "digest_scope": "selected calibration object as canonical UTF-8 JSON; not input-file bytes",
              },
              "calibration_final": pipeline.calibrator.snapshot(), "physical_qualification": "NOT RUN"}
    json_output(destination / "replay.json", result)
    return result


def read_controls(path):
    controls = []
    with Path(path).open("rb") as stream:
        while line := stream.readline(16385):
            controls.append(loads_strict(line))
            if len(controls) > 200_000:
                raise SessionError("offline rendering limited to 200000 controls")
    return controls


def render_audio(controls_path, output, instrument, sample_rate=24000):
    from .instruments import render_session
    data = render_session(read_controls(controls_path), name=instrument, sample_rate=sample_rate)
    if not np.isfinite(data).all() or np.max(np.abs(data), initial=0) > 1:
        raise SessionError("rendered audio violates finite normalized PCM bound")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as file:
        with wave.open(file, "wb") as wav:
            wav.setnchannels(2)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(np.rint(data * 32767).astype("<i2").tobytes())
    return {"instrument": instrument, "sample_rate": sample_rate, "samples": len(data),
            "peak": float(np.max(np.abs(data), initial=0)),
            "rms": float(np.sqrt(np.mean(data ** 2))) if len(data) else 0.0,
            "sha256": sha256_file(output), "evidence_class": "offline-render", "listening_test": "NOT RUN"}


def render_midi(controls_path, output):
    from .midi import MPEController, write_midi
    controller = MPEController()
    controls = read_controls(controls_path)
    events = []
    for control in controls:
        events.extend(controller.update(control))
    events.extend(controller.panic(controls[-1]["t_us"] + 10000 if controls else 0))
    write_midi(output, events)
    return {"events": len(events), "sha256": sha256_file(output),
            "evidence_class": "generated-MIDI", "physical_USB_timing": "NOT RUN"}


def calibrate_idle(source, output, start_s, end_s):
    if not 0 <= start_s < end_s:
        raise ValueError("verified idle interval must have 0 <= start < end")
    manifest, raw_path = load_session(source)
    destination = derive_path(source, output)
    selected = [frame["raw"] for frame in iter_frames(raw_path, len(manifest["channels"]))
                if start_s * 1e6 <= frame["t_us"] < end_s * 1e6 and all(frame["valid"])]
    if not 32 <= len(selected) <= 100_000:
        raise SessionError("calibration requires 32..100000 all-valid verified-idle frames")
    counts = np.asarray(selected)
    baseline = np.median(counts, axis=0)
    mad = np.median(np.abs(counts - baseline), axis=0)
    result = {"method": "operator-verified-idle-median-mad", "baseline": baseline.tolist(),
              "noise_mad": mad.tolist(), "noise_sigma": np.maximum(1, 1.4826 * mad).tolist(),
              "source_raw_sha256": manifest["raw_sha256"], "evidence_class": manifest["evidence_class"],
              "verified_idle_interval_us": [round(start_s * 1e6), round(end_s * 1e6)],
              "frames": len(selected), "warning": "The operator asserts no hand; software cannot prove an empty field."}
    json_output(destination, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="SpatialCap raw-first laboratory; physical gates remain NOT RUN.")
    sub = parser.add_subparsers(dest="command", required=True)
    sim = sub.add_parser("simulate", help="create a new immutable synthetic session")
    sim.add_argument("output"); sim.add_argument("--geometry", choices=GEOMETRY_NAMES, default="field7")
    sim.add_argument("--motion", choices=TRAJECTORIES, default="circle")
    sim.add_argument("--scenario", choices=SCENARIOS, default="normal")
    sim.add_argument("--seconds", type=float, default=8); sim.add_argument("--rate", type=int, default=100)
    sim.add_argument("--seed", type=int, default=1)
    inspect = sub.add_parser("inspect", help="verify raw hash, schema, gaps and provenance")
    inspect.add_argument("session")
    replay = sub.add_parser("replay", help="write derived controls outside the raw session")
    replay.add_argument("session"); replay.add_argument("output")
    replay.add_argument("--method", choices=("centroid", "lookup", "ridge", "nonlinear", "manifold"), default="centroid")
    replay.add_argument("--filter", choices=("ema", "median", "one_euro", "alpha_beta", "kalman"), default="one_euro")
    replay.add_argument("--calibration"); replay.add_argument("--grid")
    cal = sub.add_parser("calibrate", help="compute baseline from an explicitly verified idle interval")
    cal.add_argument("session"); cal.add_argument("output")
    cal.add_argument("--idle-start", type=float, default=0); cal.add_argument("--idle-end", type=float, required=True)
    audio = sub.add_parser("render-audio", help="render a stereo WAV without a DAW")
    audio.add_argument("controls"); audio.add_argument("output")
    audio.add_argument("--instrument", default="direct-electrode", choices=("vector-theremin", "field-resonator", "orbital-hand", "spatial-swarm", "gesture-memory", "direct-electrode"))
    audio.add_argument("--sample-rate", type=int, default=24000)
    midi = sub.add_parser("render-midi", help="generate a bounded MPE Standard MIDI File")
    midi.add_argument("controls"); midi.add_argument("output")
    cap = sub.add_parser("capture", help="record actual serial input; requires physical wiring manifest")
    cap.add_argument("output"); cap.add_argument("--manifest", required=True); cap.add_argument("--port", required=True)
    cap.add_argument("--seconds", type=float, default=30); cap.add_argument("--baud", type=int, default=921600)
    serve = sub.add_parser("serve", help="serve the host instrument locally")
    serve.add_argument("--port", type=int, default=8765)
    evaluate = sub.add_parser("evaluate", help="run reproducible comparative synthetic research")
    evaluate.add_argument("output"); evaluate.add_argument("--quick", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "simulate":
            result = make_synthetic_session(args.output, geometry_name=args.geometry, motion=args.motion,
                                            duration_s=args.seconds, rate_hz=args.rate, seed=args.seed, scenario=args.scenario)
        elif args.command == "inspect":
            result = inspect_session(args.session)
        elif args.command == "replay":
            result = replay_session(args.session, args.output, method=args.method, filter_kind=args.filter,
                                    calibration=read_json_file(args.calibration) if args.calibration else None,
                                    training=read_json_file(args.grid) if args.grid else None)
        elif args.command == "calibrate":
            result = calibrate_idle(args.session, args.output, args.idle_start, args.idle_end)
        elif args.command == "render-audio":
            result = render_audio(args.controls, args.output, args.instrument, args.sample_rate)
        elif args.command == "render-midi":
            result = render_midi(args.controls, args.output)
        elif args.command == "capture":
            from .capture import capture_serial
            result = capture_serial(args.port, args.output, read_json_file(args.manifest), duration_s=args.seconds, baud=args.baud)
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0 if result["capture"]["status"] == "complete" else 2
        elif args.command == "evaluate":
            from .evaluation import evaluate_lab
            result = evaluate_lab(args.output, quick=args.quick)
        elif args.command == "serve":
            web = Path(__file__).resolve().parents[1] / "web"
            if not (web / "index.html").is_file():
                raise SessionError("host/web assets unavailable; run from a source checkout")
            handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(web))
            with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
                print(f"SpatialCap synthetic instrument: http://127.0.0.1:{args.port}", flush=True)
                server.serve_forever()
            return 0
        else:
            raise AssertionError(args.command)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(f"SpatialCap: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
