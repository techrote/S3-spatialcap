import numpy as np
import pytest

from spatialcap.calibration import BaselineCalibrator, CalibrationConfig


def test_startup_requires_verified_idle_and_preserves_raw():
    c = BaselineCalibrator(3, config=CalibrationConfig(startup_frames=8))
    raw = [1100, 1200, 1300]
    for i in range(20):
        r = c.update(raw, i * 10000)
    assert not r["ready"] and r["reason"] == "calibration_required"
    for i in range(20, 28):
        r = c.update([1000, 1000, 1000], i * 10000, verified_idle=True)
    assert r["ready"] and not r["active"]
    np.testing.assert_array_equal(c.baseline, [1000, 1000, 1000])
    assert raw == [1100, 1200, 1300]


def test_long_stationary_hand_never_adapts_baseline():
    c = BaselineCalibrator(3, baseline=[1000] * 3, noise=[2] * 3)
    initial = c.baseline.copy()
    for i in range(6000):
        r = c.update([1100, 1200, 1300], i * 10000)
    np.testing.assert_array_equal(c.baseline, initial)
    assert r["active"] and np.all(r["signal"] > 0)
    assert not r["baseline_adapted"]


def test_explicit_idle_drift_adapts_but_large_shift_requires_recalibration():
    c = BaselineCalibrator(3, baseline=[1000] * 3, noise=[3] * 3,
                           config=CalibrationConfig(idle_tau_s=2))
    for i in range(1000):
        r = c.update([1002] * 3, i * 10000, verified_idle=True)
    assert 1001 < c.baseline[0] <= 1002
    r = c.update([1300] * 3, 10000000, verified_idle=True)
    assert r["baseline_shift"] and not r["active"] and not np.any(r["signal"])
    assert "baseline_shift_requires_recalibration" in r["faults"]
    old_epoch = c.calibration_epoch
    c.reset()
    assert not c.ready and c.calibration_epoch > old_epoch


def test_hysteresis_and_invalid_channels_do_not_create_music():
    c = BaselineCalibrator(2, baseline=[1000, 1000], noise=[1, 1])
    assert not c.update([1004, 1000], 0)["active"]
    assert c.update([1006, 1000], 10000)["active"]
    assert c.update([1004, 1000], 20000)["active"]
    assert not c.update([1002, 1000], 30000)["active"]
    bad = c.update([50000, 1000], 40000, valid=[False, True])
    assert not bad["active"] and not np.any(bad["signal"])


def test_gap_releases_then_valid_stream_can_reacquire():
    c = BaselineCalibrator(1, baseline=[1000], noise=[1])
    assert c.update([1100], 0)["active"]
    assert not c.update([1100], 1000000)["active"]
    assert c.update([1100], 1010000)["active"]
    with pytest.raises(ValueError):
        c.update([1100], 100)


def test_negative_polarity_and_per_channel_normalization():
    c = BaselineCalibrator(2, baseline=[1000, 1000], noise=[1, 1], gains=[2, 0.5], config=CalibrationConfig(polarity=-1))
    r = c.update([900, 800], 0)
    np.testing.assert_allclose(r["signal"], [200, 100])
    np.testing.assert_allclose(r["signed_delta"], [100, 200])


def test_invalid_startup_is_not_partially_certified():
    c = BaselineCalibrator(2, config=CalibrationConfig(startup_frames=4))
    for i in range(3):
        c.update([1000, 1000], i * 10000, verified_idle=True)
    r = c.update([1000, 1000], 30000, valid=[True, False], verified_idle=True)
    assert r["startup_progress"] == 0
    assert not r["ready"]


def test_startup_restarts_after_timestamp_gap():
    c = BaselineCalibrator(1, config=CalibrationConfig(startup_frames=4))
    for i in range(3):
        c.update([1000], i * 10000, verified_idle=True)
    r = c.update([1200], 1000000, verified_idle=True)
    assert not r["ready"] and r["startup_progress"] == 0.25
    assert "timestamp_gap" in r["faults"]
    for i in range(1, 4):
        r = c.update([1200], 1000000 + i * 10000, verified_idle=True)
    assert r["ready"]
    np.testing.assert_array_equal(r["baseline"], [1200])


def test_repeated_quantized_channel_is_suspicion_not_fabricated_failure():
    c = BaselineCalibrator(2, baseline=[1000, 1000], noise=[1, 1], config=CalibrationConfig(stuck_after_s=0.05))
    for i in range(10):
        r = c.update([1100, 1100 + i % 2], i * 10000)
    assert "stuck_channel_suspect" in r["faults"]
    assert np.all(r["valid"])


def test_serialized_calibration_preserves_noise_and_control_on_reload():
    import json
    original = BaselineCalibrator(2, baseline=[1000, 1100], noise=[8, 12], gains=[2, 0.5])
    saved = json.loads(json.dumps(original.snapshot()))
    restored = BaselineCalibrator(2, baseline=saved["baseline"], noise=saved["noise_sigma"], gains=saved["gains"])
    assert saved["noise"] == saved["noise_sigma"]
    for i, raw in enumerate(([1003, 1105], [1100, 1300], [1001, 1100])):
        a, b = original.update(raw, i * 10000), restored.update(raw, i * 10000)
        assert a["active"] == b["active"]
        np.testing.assert_array_equal(a["signal"], b["signal"])
        np.testing.assert_array_equal(a["noise"], b["noise"])


def test_malformed_mask_does_not_advance_calibration_state():
    c = BaselineCalibrator(2, baseline=[1000, 1000])
    c.update([1000, 1000], 0)
    for invalid in ([True], [1, 0], ["false", "true"]):
        with pytest.raises(ValueError):
            c.update([1100, 1200], 10000, valid=invalid)
    result = c.update([1100, 1200], 10000, valid=[True, True])
    assert result["active"]
    np.testing.assert_array_equal(result["signal"], [100, 200])


@pytest.mark.parametrize("kwargs", [
    {"gains": [1e308]}, {"baseline": [1e308]}, {"baseline": [-1]},
    {"noise": [1e308]}, {"config": CalibrationConfig(maximum_count=100), "baseline": [101]},
])
def test_calibration_rejects_unbounded_metadata(kwargs):
    with pytest.raises(ValueError):
        BaselineCalibrator(1, **kwargs)


def test_extreme_accepted_metadata_stays_finite():
    c = BaselineCalibrator(1, baseline=[0], noise=[1e-6], gains=[1e6],
                           config=CalibrationConfig(noise_floor=1e-6))
    result = c.update([4294967294], 2**63 - 1)
    assert np.all(np.isfinite(result["signal"])) and result["active"]
    with pytest.raises(ValueError):
        CalibrationConfig(noise_floor=1e-320)
    with pytest.raises(ValueError):
        CalibrationConfig(startup_frames=4.5)
    with pytest.raises(ValueError):
        BaselineCalibrator(True)
