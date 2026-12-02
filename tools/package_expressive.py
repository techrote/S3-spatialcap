"""Generate a self-contained extracted, offline-host delivery from the exact checkout."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def native_gallery(stage, gallery):
    report = {"status": "NOT RUN", "reason": "native C compiler gate is Linux only", "target_s3": "NOT RUN"}
    if sys.platform == "win32" or not shutil.which("cc"):
        return report
    source = ROOT / "firmware" / "expressive"
    trace = json.loads((gallery / "dual-field-take.json").read_text(encoding="utf-8"))["frames"]
    with tempfile.TemporaryDirectory() as tmp:
        exe, inp = Path(tmp) / "phase-witness", Path(tmp) / "trace.tsv"
        inp.write_text("".join(f"{round(f['t']*1e6)} {sum((1<<i) for i,v in enumerate(f['valid']) if v)} " + " ".join(str(v) for v in f["values"]) + "\n" for f in trace), encoding="ascii")
        subprocess.run(["cc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", str(source/"phase_field.c"), str(source/"native_witness.c"), "-lm", "-o", str(exe)], check=True)
        wav = gallery / "phase-field-native-vector.wav"
        result = subprocess.run([str(exe), str(inp), str(wav)], check=True, capture_output=True, text=True)
        def samples(path):
            with wave.open(str(path), "rb") as f:
                assert (f.getnchannels(),f.getsampwidth(),f.getframerate()) == (2,2,24000)
                raw = f.readframes(f.getnframes())
            return struct.unpack(f"<{len(raw)//2}h", raw)
        a, b = samples(gallery / "phase-field-vector.wav"), samples(wav)
        if abs(len(a)-len(b)) > 2:
            raise RuntimeError("native sample count differs")
        n = min(len(a),len(b))
        diff = math.sqrt(sum(((a[i]-b[i])/32767)**2 for i in range(n))/n)
        peak = max(map(abs,b))/32767
        if not .001 < peak <= .321 or any(b[-2400:]):
            raise RuntimeError("native headroom/release failed")
        report = {"status":"PASS", "target_s3":"NOT RUN", "host_witness":result.stdout.strip(), "compiler":subprocess.check_output(["cc","--version"],text=True).splitlines()[0],
                  "pcm_sha256":digest(wav),"peak":peak,"comparison_rms":diff,"compared_samples":n,
                  "parity":"comparative, not bitwise; no numerical equivalence threshold claimed"}
    return report

def build(out, predecessor):
    out = out.resolve()
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "SpatialCap-Expressive-Instruments-002"
        stage.mkdir()
        shutil.copytree(ROOT/"host"/"web",stage/"web")
        shutil.copytree(ROOT/"firmware"/"expressive",stage/"native")
        shutil.copytree(predecessor,stage/"original-gallery")
        shutil.copytree(ROOT/"evidence"/"expressive-002",stage/"evidence")
        for doc in ["EXPRESSIVE-INSTRUMENTS-002.md","FIELD-INSTRUMENT-001-FINAL.md","INFERENCE-AUDIT.md","PHYSICAL-CAMPAIGN.md"]:
            shutil.copy2(ROOT/"docs"/doc,stage/doc)
        gallery=stage/"gallery"
        subprocess.run(["node",str(ROOT/"host"/"web"/"expressive"/"gallery.mjs"),str(gallery)],cwd=ROOT,check=True)
        native=native_gallery(stage,gallery)
        (gallery/"native-qualification.json").write_text(json.dumps(native,indent=2)+"\n",encoding="utf-8")
        (stage/"START-HERE.txt").write_text(
            "SPATIALCAP EXPRESSIVE INSTRUMENTS 002 — Draft/HOLD\n\n"
            "1. Extract the entire ZIP. Open a terminal in the web directory.\n"
            "2. Windows: py -3 -m http.server 8765 --bind 127.0.0.1\n"
            "   Linux/macOS: python3 -m http.server 8765 --bind 127.0.0.1\n"
            "3. Open http://127.0.0.1:8765/expressive/ and click Enable audio.\n"
            "   The root URL opens the original six-instrument lab. Do not open file://.\n"
            "4. gallery/ contains matched new-instrument stereo WAVs, synthetic field takes and qualification.\n"
            "   original-gallery/ contains predecessor audio and MIDI examples; native/ is portable C source.\n"
            "All fields are synthetic. Physical S3 sensing, latency, USB, XYZ, two-hand separation, acoustic output and listening NOT RUN.\n",
            encoding="utf-8")
        sha = subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        tree = subprocess.check_output(["git","rev-parse","HEAD^{tree}"],cwd=ROOT,text=True).strip()
        manifest = {"source_sha":sha,"source_tree":tree,"evidence_class":"hosted-software","physical":"NOT RUN","files":{str(p.relative_to(stage)).replace("\\","/"):digest(p) for p in sorted(stage.rglob("*")) if p.is_file()}}
        (stage/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
        with zipfile.ZipFile(out,"x",compression=zipfile.ZIP_DEFLATED) as z:
            for p in sorted(stage.rglob("*")):
                if p.is_file():z.write(p,p.relative_to(stage.parent))
        with tempfile.TemporaryDirectory() as verify:
            with zipfile.ZipFile(out) as z:
                if z.testzip() is not None:raise RuntimeError("ZIP integrity failure")
                z.extractall(verify)
            extracted=Path(verify)/stage.name
            for name,sha256 in manifest["files"].items():
                if digest(extracted/name)!=sha256:raise RuntimeError("extracted digest mismatch: "+name)
            subprocess.run(["node",str(extracted/"web"/"test.mjs")],check=True,cwd=extracted)
        print(json.dumps({"package":str(out),"sha256":digest(out),"source_sha":sha,"files":len(manifest["files"]),"native":native}))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--predecessor",type=Path,required=True);a=p.parse_args();build(a.out,a.predecessor)
