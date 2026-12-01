import numpy as np
import pytest
from spatialcap.filters import FILTER_KINDS, TimestampedFilter, HysteresisGate


@pytest.mark.parametrize("kind", FILTER_KINDS)
def test_stationary_noise_reduction(kind):
    rng = np.random.default_rng(20)
    noise = rng.normal(0, 2, 400)
    filt = TimestampedFilter(kind)
    filtered = np.array([filt.update([20 + value], i * 10_000)[0] for i, value in enumerate(noise)])
    assert np.std(filtered[100:]) < np.std(noise[100:])
    assert np.all(np.isfinite(filtered))


@pytest.mark.parametrize("kind", FILTER_KINDS)
def test_missing_stale_and_timestamps(kind):
    filt = TimestampedFilter(kind)
    assert filt.update([10, -5], 0).tolist() == [10, -5]
    valid = np.array([True, True])
    assert filt.update([np.nan, -5], 10_000, valid)[0] == 0
    assert valid.tolist() == [True, True]
    result = filt.update([100, -50], 1_000_000)
    assert result.tolist() == [100, -50] and filt.status["reason"] == "stale_gap"
    with pytest.raises(ValueError):
        filt.update([1, 2], 1_000_000)
    with pytest.raises(ValueError):
        filt.update([1], 1_010_000)


def test_median_rejects_isolated_impulse():
    filt = TimestampedFilter("median")
    output = [filt.update([value], i * 10_000)[0] for i, value in enumerate([0,0,0,0,100,0,0])]
    assert output == [0] * 7


def test_one_euro_faster_for_motion_than_fixed_low_cutoff():
    slow, adaptive = TimestampedFilter("one_euro", beta=0), TimestampedFilter("one_euro", beta=0.08)
    a = b = None
    for i in range(100):
        value = max(0, i - 30)
        a = slow.update([value], i * 10_000)[0]
        b = adaptive.update([value], i * 10_000)[0]
    assert abs(69 - b) < abs(69 - a) * 0.5


def test_kalman_covariance_stays_positive():
    filt = TimestampedFilter("kalman")
    for i in range(200):
        filt.update([np.sin(i / 10), np.cos(i / 10)], i * 11_000)
        assert np.min(np.linalg.eigvalsh(filt.covariance)) >= -1e-12


@pytest.mark.parametrize("kind", FILTER_KINDS)
def test_invalid_channel_reentry_does_not_invent_a_derivative(kind):
    filt = TimestampedFilter(kind)
    filt.update([10], 0)
    filt.update([1000], 10_000, [False])
    assert filt.update([50], 20_000).tolist() == [50]
    assert filt.status["reason"] == "channel_reentry"


def test_64_bit_time_end_does_not_wrap_invalid_channel_age():
    filt = TimestampedFilter()
    maximum = (1 << 63) - 1
    filt.update([0], maximum - 20_000, [False])
    assert filt.update([50], maximum - 10_000).tolist() == [50]
    with pytest.raises(ValueError):
        filt.update([50], maximum + 1)


def test_gate_has_hysteresis_dwell_and_stale_release():
    gate = HysteresisGate(10, 5, on_us=20_000, off_us=30_000)
    assert not gate.update(11, 0)
    assert not gate.update(11, 10_000)
    assert gate.update(11, 20_000)
    assert gate.update(7, 30_000)
    assert gate.update(4, 40_000)
    assert gate.update(4, 60_000)
    assert not gate.update(4, 70_000)
    assert not gate.update(11, 80_000)
    assert gate.update(11, 100_000)
    assert not gate.update(11, 1_000_000)


@pytest.mark.parametrize("kwargs", [{"kind":"unknown"}, {"tau_s":0}, {"beta":-1},
    {"median_window":4}, {"measurement_variance":0}, {"stale_us":0}, {"min_cutoff":float('nan')}])
def test_bad_filter_configuration_rejected(kwargs):
    with pytest.raises(ValueError):
        TimestampedFilter(**kwargs)
