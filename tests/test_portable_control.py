"""Cross-check optional allocation-free C specimen against the host equations."""
import ctypes as c
from pathlib import Path
import shutil
import subprocess
import numpy as np
import pytest
from spatialcap.features import extract_features
from spatialcap.filters import TimestampedFilter, HysteresisGate
from spatialcap.geometry import geometry

Float = c.c_float
Float3 = Float * 3
MAX_N = 14


class Features(c.Structure):
    _fields_ = [("strength", Float), ("proportions", Float * MAX_N), ("centroid", Float3),
                ("spread", Float), ("entropy", Float), ("dominance", Float),
                ("valid_mask", c.c_uint16), ("valid_count", c.c_uint8),
                ("dominant_channel", c.c_uint8), ("active", c.c_bool)]


class FilterConfig(c.Structure):
    _fields_ = [("min_cutoff_hz", Float), ("beta", Float),
                ("derivative_cutoff_hz", Float), ("stale_us", c.c_uint32)]


class Filter(c.Structure):
    _fields_ = [("config", FilterConfig), ("value", Float * MAX_N),
                ("previous_raw", Float * MAX_N), ("derivative", Float * MAX_N),
                ("last_us", c.c_uint64), ("previous_valid", c.c_uint16),
                ("count", c.c_uint8), ("initialized", c.c_bool)]


class Gate(c.Structure):
    _fields_ = [("on_threshold", Float), ("off_threshold", Float), ("on_us", c.c_uint32),
                ("off_us", c.c_uint32), ("stale_us", c.c_uint32), ("last_us", c.c_uint64),
                ("crossing_us", c.c_uint64), ("active", c.c_bool),
                ("initialized", c.c_bool), ("pending", c.c_bool)]


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler unavailable; portable core compile is NOT RUN")
    root = Path(__file__).resolve().parents[1]
    output = tmp_path_factory.mktemp("control") / "control.so"
    subprocess.run([compiler, "-shared", "-fPIC", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-pedantic", str(root / "firmware/control/spatialcap_control.c"), "-lm", "-o", str(output)],
                   check=True, capture_output=True, text=True)
    dll = c.CDLL(str(output))
    dll.sc_extract_features.argtypes = [c.POINTER(Float), c.POINTER(Float3), c.c_size_t,
                                       c.c_uint16, Float, c.POINTER(Features)]
    dll.sc_one_euro_init.argtypes = [c.POINTER(Filter), c.c_size_t, FilterConfig]
    dll.sc_one_euro_update.argtypes = [c.POINTER(Filter), c.POINTER(Float), c.c_uint16, c.c_uint64,
                                      c.POINTER(Float), c.POINTER(c.c_uint16), c.POINTER(c.c_bool)]
    dll.sc_presence_init.argtypes = [c.POINTER(Gate), Float, Float, c.c_uint32, c.c_uint32, c.c_uint32]
    dll.sc_presence_update.argtypes = [c.POINTER(Gate), Float, c.c_bool, c.c_uint64, c.POINTER(c.c_bool)]
    return dll


@pytest.mark.parametrize("layout_name", ["field1", "field7", "field3d", "dual10", "field13"])
def test_c_observables_match_python_with_faults(lib, layout_name):
    layout = geometry(layout_name)
    n = layout.channel_count
    positions = np.asarray(layout.positions, dtype=np.float32)
    xyz = (Float3 * n)(*[Float3(*row) for row in positions])
    rng = np.random.default_rng(12)
    for _ in range(30):
        signal = rng.uniform(0, 10000, n).astype(np.float32)
        valid = rng.random(n) > 0.15
        mask = sum(1 << i for i, ok in enumerate(valid) if ok)
        out = Features()
        assert lib.sc_extract_features((Float*n)(*signal), xyz, n, mask, 1e-6, c.byref(out)) == 0
        expected = extract_features(signal, positions, valid)
        assert out.active == expected["active"] and out.valid_count == expected["valid_channels"]
        assert out.strength == pytest.approx(expected["strength"], rel=2e-6)
        if out.active:
            np.testing.assert_allclose(list(out.centroid), expected["centroid"], atol=2e-5)
            assert out.spread == pytest.approx(expected["spread"], abs=2e-5)
            assert out.entropy == pytest.approx(expected["entropy"], abs=1e-6)
            assert out.dominance == pytest.approx(expected["dominance"], abs=1e-6)


def test_c_missing_and_bad_values_are_explicit(lib):
    positions = (Float3 * 3)(Float3(0,0,0), Float3(10,0,0), Float3(20,0,0))
    out = Features()
    assert lib.sc_extract_features((Float*3)(0,float('nan'),-1), positions, 3, 7, 1e-6, c.byref(out)) == 0
    assert not out.active and out.valid_mask == 1 and out.dominant_channel == 255
    assert lib.sc_extract_features((Float*3)(0,0,0), positions, 0, 7, 1e-6, c.byref(out)) == -1


def test_c_filter_matches_python_and_releases_invalid_channels(lib):
    state, out_mask, reset = Filter(), c.c_uint16(), c.c_bool()
    assert lib.sc_one_euro_init(c.byref(state), 3, FilterConfig(1.5, 0.025, 1, 250000)) == 0
    host = TimestampedFilter("one_euro")
    rng = np.random.default_rng(4)
    t_us = 0
    for i in range(180):
        values = (100 * np.sin(i*.05 + np.arange(3)) + rng.normal(0, .5, 3)).astype(np.float32)
        valid = [True, i not in (40, 41), True]
        if i == 60:
            values[2] = np.nan
        t_us += 700000 if i == 90 else 10000
        mask = sum(1 << j for j, ok in enumerate(valid) if ok)
        output = (Float*3)()
        assert lib.sc_one_euro_update(c.byref(state), (Float*3)(*values), mask, t_us, output, c.byref(out_mask), c.byref(reset)) == 0
        expected = host.update(values, t_us, valid)
        np.testing.assert_allclose(list(output), expected, atol=3e-5, rtol=2e-6)
        assert reset.value == host.status["reset"]
    assert lib.sc_one_euro_update(c.byref(state), (Float*3)(1,2,3), 7, t_us, output, c.byref(out_mask), c.byref(reset)) == -2


def test_c_presence_matches_host_hysteresis(lib):
    gate, active = Gate(), c.c_bool()
    assert lib.sc_presence_init(c.byref(gate), 10, 5, 20000, 30000, 250000) == 0
    host = HysteresisGate(10, 5, on_us=20000, off_us=30000)
    for i, value in enumerate([0,20,20,20,7,7,2,2,2,2,20,20,20,0]):
        valid = i != 13
        assert lib.sc_presence_update(c.byref(gate), value, valid, i*10000, c.byref(active)) == 0
        assert active.value == host.update(value, i*10000, valid)
    assert not active.value
