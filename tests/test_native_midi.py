from pathlib import Path
import os
import shutil
import subprocess
import sys
import pytest


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("cc"), reason="C99 sanitizer gate runs on Linux")
def test_native_midi_core_under_sanitizers(tmp_path):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path / "native_field_midi"
    subprocess.run(["cc", "-std=c99", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(root / "tests/native_field_midi.c"),
                    str(root / "firmware/control/spatialcap_control.c"), "-lm", "-o", str(binary)], check=True)
    # LeakSanitizer cannot run under the workspace ptrace runtime. This core has
    # no heap allocations; address and undefined-behavior checks remain enabled.
    result = subprocess.run([str(binary)], capture_output=True, text=True,
                            env={**os.environ, "ASAN_OPTIONS": "detect_leaks=0"})
    assert result.returncode == 0, result.stderr
    assert "PASS" in result.stdout
