import math
import numpy as np
import pytest
from spatialcap.gestures import MotionTracker, GestureTracker


def feature(x=0, y=0, strength=1000, active=True, valid_fraction=1.0):
    return {"centroid":[x,y,0] if active else None, "strength":strength if active else 0,
            "active":active, "valid_fraction":valid_fraction, "proportions":[0.5,0.5]}


def test_motion_is_timestamped_and_stale_never_becomes_velocity():
    tracker = MotionTracker(smoothing_s=0)
    assert not tracker.update(feature(), 0)["motion_valid"]
    got = tracker.update(feature(x=1), 10_000)
    assert got["velocity"] == [100,0,0]
    assert got["curvature"] == 0
    stale = tracker.update(feature(x=100), 1_000_000)
    assert stale["velocity"] == [0,0,0] and not stale["motion_valid"]
    with pytest.raises(ValueError):
        tracker.update(feature(), 1_000_000)


def test_fault_cannot_appear_as_gesture_motion():
    tracker = MotionTracker()
    tracker.update(feature(), 0)
    result = tracker.update(feature(x=100, valid_fraction=6/7), 10_000)
    assert not result["motion_valid"]
    assert not tracker.update(feature(x=100), 20_000)["motion_valid"]


def test_hold_emits_once_and_long_history_is_bounded():
    tracker = GestureTracker()
    events = []
    for i in range(1500):
        result = tracker.update(feature(), i * 10_000)
        events += result["events"]
    assert events.count("hold") == 1 and result["gesture"] == "hold"
    assert len(tracker.history) <= 256
    assert tracker.update(feature(active=False), 15_000_000)["events"] == ["release"]
    assert tracker.update(feature(active=False), 15_010_000)["events"] == []


def test_sweep_and_strength_motion_have_interpretable_labels():
    sweep, approach, retreat = GestureTracker(), GestureTracker(), GestureTracker()
    labels = [set(), set(), set()]
    for i in range(100):
        t = i * 0.01
        for j, (tracker, f) in enumerate([(sweep, feature(x=50*t)),
            (approach, feature(strength=100*math.exp(2*t))), (retreat, feature(strength=1000*math.exp(-2*t))) ]):
            labels[j].add(tracker.update(f, i*10_000)["gesture"])
    assert "sweep" in labels[0] and "approach" in labels[1] and "retreat" in labels[2]


def test_circle_is_not_a_straight_sweep():
    circle, line = GestureTracker(), GestureTracker()
    events, line_events = [], []
    for i in range(220):
        theta = 2*math.pi*i/150
        events += circle.update(feature(x=25*math.cos(theta), y=25*math.sin(theta)), i*10_000)["events"]
        line_events += line.update(feature(x=i*.5), i*10_000)["events"]
    assert "circle" in events and "circle" not in line_events
    assert events.count("circle") <= 2


def test_tremor_is_a_bounded_small_oscillation():
    tracker = GestureTracker()
    events = []
    for i in range(150):
        events += tracker.update(feature(x=5*math.sin(2*math.pi*8*i*.01)), i*10_000)["events"]
    assert "tremor" in events


def test_rapid_strength_pulse_produces_stab():
    tracker = GestureTracker()
    events = []
    values = [200]*10 + list(np.linspace(200,1000,12)) + list(np.linspace(1000,200,16)) + [200]*20
    for i, strength in enumerate(values):
        events += tracker.update(feature(strength=strength), i*10_000)["events"]
    assert "stab" in events and events.count("stab") == 1


def test_stale_active_frame_releases_and_restarts_cleanly():
    tracker = GestureTracker()
    tracker.update(feature(), 0)
    assert tracker.update(feature(), 1_000_000)["events"] == ["release"]
    result = tracker.update(feature(x=100), 1_010_000)
    # The stale frame did not arm any accumulated circle/hold/strength event.
    assert result["gesture"] not in ("circle", "hold", "stab")
    with pytest.raises(ValueError):
        tracker.update(feature(), 1_000_000)


def test_malformed_active_features_release_instead_of_entering():
    tracker = GestureTracker()
    tracker.update(feature(), 0)
    bad = feature(x=float("nan"))
    result = tracker.update(bad, 10_000)
    assert result["gesture"] == "idle" and result["events"] == ["release"]
