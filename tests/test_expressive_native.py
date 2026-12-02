from pathlib import Path
import shutil
import subprocess
import sys
import wave
import pytest

@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("cc"), reason="portable C witness compiled on Linux")
def test_native_phase_field(tmp_path):
    root = Path(__file__).resolve().parents[1] / "firmware" / "expressive"
    exe = tmp_path / "phase-witness"
    subprocess.run(["cc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", str(root / "phase_field.c"), str(root / "native_witness.c"), "-lm", "-o", str(exe)], check=True)
    trace = tmp_path / "field.tsv"
    trace.write_text("".join(f"{i*20000} 127 .2 .1 .4 .2 .5 .1 .1\n" for i in range(50)), encoding="ascii")
    out = tmp_path / "native.wav"
    subprocess.run([str(exe), str(trace), str(out)], check=True)
    import struct
    with wave.open(str(out), "rb") as f:
        assert f.getframerate() == 24000 and f.getnchannels() == 2 and f.getsampwidth() == 2
        raw = f.readframes(f.getnframes())
    data = struct.unpack(f"<{len(raw)//2}h", raw)
    assert 50 < max(map(abs, data)) <= 10486
    assert all(x == 0 for x in data[-2400:])
