"""Generate reproducible software witnesses and audition material, without devices."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import platform
import sys
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from spatialcap.cli import make_synthetic_session, render_audio, render_midi, replay_session, revision
from spatialcap.instruments import INSTRUMENTS
from spatialcap.session import inspect_session


def qualify(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    raw, derived = output / "field7-raw", output / "field7-controls"
    manifest = make_synthetic_session(raw, duration_s=3, motion="circle", seed=20261201)
    replay = replay_session(raw, derived)
    audio = []
    for instrument in INSTRUMENTS:
        audio.append(render_audio(derived / "controls.ndjson", output / f"{instrument}.wav", instrument, 16000))
    midi = render_midi(derived / "controls.ndjson", output / "field-expression.mid")
    report = {"evidence_class": "hosted-software", "source_sha": revision(),
              "platform": platform.platform(), "python": platform.python_version(),
              "raw": inspect_session(raw), "replay": replay, "audio": audio, "midi": midi,
              "physical_sensing": "NOT RUN", "physical_usb": "NOT RUN", "listening": "NOT RUN"}
    (output / "qualification.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (output / "README.txt").write_text(
        "SpatialCap hosted software witnesses. All raw data is SYNTHETIC.\n"
        "The WAVs are generated audition material, not recordings of an S3.\n"
        "Import field7-raw/manifest.json and field7-raw/raw.ndjson in the host visualizer.\n"
        "No range, accuracy, latency, noise, grounding, USB timing or feel has been physically measured.\n",
        encoding="utf-8")
    print(json.dumps({"source_sha": report["source_sha"], "raw_frames": manifest["frame_count"],
                      "instruments": len(audio), "midi_events": midi["events"], "status": "PASS"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    qualify(args.out)
    if __import__("os").environ.get("CI") == "true":
        package = Path(args.out).parent / "SpatialCap-Expressive-Instruments-002.zip"
        subprocess.run([sys.executable, str(Path(__file__).with_name("package_expressive.py")), "--out", str(package), "--predecessor", args.out], check=True)
