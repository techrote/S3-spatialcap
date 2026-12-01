import json
import numpy as np
import pytest

from spatialcap.geometry import Electrode, Geometry, GEOMETRY_NAMES, audit_pins, geometry
from spatialcap.model import FieldModel, FieldSimulator, Hand, ModelConfig, NoiseConfig, predict_signal, trajectory


@pytest.mark.parametrize("name", GEOMETRY_NAMES)
def test_geometries_have_ordered_unique_raw_channels(name):
    g = geometry(name)
    assert g.positions.shape == (g.channel_count, 3)
    assert np.isfinite(g.positions).all()
    assert len({e.id for e in g.electrodes}) == g.channel_count
    restored = Geometry.from_dict(json.loads(json.dumps(g.to_dict())))
    np.testing.assert_allclose(restored.positions, g.positions)
    assert not g.to_dict()["board_pinout_verified"]


def test_shield_budget_is_audit_not_automatic_board_approval():
    assert audit_pins(geometry("field13"), driven_shield=True)
    assert not audit_pins(geometry("field7"))
    with pytest.raises(ValueError):
        Electrode("bad", (0, 0, float("nan")))


def test_forward_model_symmetry_and_unobservable_planar_sign():
    g = geometry("field7")
    upper = predict_signal(g, (10, 20, 60))
    lower = predict_signal(g, (10, 20, -60))
    np.testing.assert_allclose(upper, lower)
    centre = predict_signal(g, (0, 0, 60))
    np.testing.assert_allclose(centre[1:], centre[1])
    assert centre[0] > centre[1]
    assert np.all(predict_signal(g, (0, 0, 20)) > predict_signal(g, (0, 0, 120)))


def test_multibody_superposition_is_an_explicit_model_assumption():
    model = FieldModel(geometry("dual10"))
    left, right = Hand((-120, 0, 50)), Hand((120, 0, 50))
    np.testing.assert_allclose(model.response([left, right]), model.response([left]) + model.response([right]))
    assert model.response([left])[:5].sum() > model.response([left])[5:].sum()
    np.testing.assert_array_equal(model.response([]), np.zeros(10))


def test_extended_body_and_wrong_gain_challenge_identical_point_inverse():
    g = geometry("field7")
    model = FieldModel(g)
    point = model.response([Hand((30, 10, 50))])
    extended = model.response([Hand((30, 10, 50), 0.8, (40, 20, 10), 0.7)])
    assert np.linalg.norm(point - extended) > 100
    assert np.isfinite(extended).all()


def test_seeded_recording_is_repeatable_and_truth_separate():
    g = geometry("field7")
    a, b = FieldSimulator(g, seed=42), FieldSimulator(g, seed=42)
    for i in range(30):
        hands = trajectory("sweep", i / 100)
        fa, ta = a.frame(i * 10000, hands)
        fb, tb = b.frame(i * 10000, hands)
        assert fa == fb and ta == tb
        assert "hands" not in fa and "baseline" not in fa
        assert ta["evidence_class"] == "synthetic"


def test_faults_drops_shift_and_scan_skew_are_visible():
    g = geometry("field7")
    s = FieldSimulator(g, seed=2, channel_skew_us=1000,
                       noise=NoiseConfig(independent_std=0, correlated_std=0, random_walk_std_per_sqrt_second=0, drift_counts_per_second=0))
    f0, _ = s.frame(0, [Hand((0, 0, 50))])
    dropped, _ = s.frame(10000, drop=True)
    s.baseline_shift(1000)
    f2, _ = s.frame(20000, [Hand((0, 0, 50))], invalid_channels=[2], stuck_channels={3: 123})
    assert dropped is None and f2["seq"] == 2 and f2["dropped_total"] == 1
    assert f2["valid"][2] is False and f2["raw"][3] == 123
    assert f2["raw"][0] == f0["raw"][0] + 1000
    assert f2["scan_span_us"] == 6000
    with pytest.raises(ValueError):
        s.frame(20000)
    slow, _ = FieldSimulator(g, seed=1, channel_skew_us=1000).frame(10000, [Hand((0, 0, 50))], velocity_mm_s=(1000, 0, 0))
    instantaneous, _ = FieldSimulator(g, seed=1).frame(10000, [Hand((0, 0, 50))])
    assert slow["raw"] != instantaneous["raw"]


def test_clipping_masks_counts_and_no_model_is_silently_physical():
    s = FieldSimulator(geometry("field1"), noise=NoiseConfig(saturation_counts=50001))
    f, t = s.frame(0, [Hand((0, 0, 0))])
    assert f["raw"] == [50001] and f["valid"] == [False]
    assert t["clipped"] == [True]
    assert s.metadata()["evidence_class"] == "synthetic"
    assert "Not an electrostatic" in s.metadata()["warning"]


def test_shield_scenario_can_reduce_signal_without_guaranteeing_benefit():
    g = geometry("field7")
    bare = predict_signal(g, (0, 0, 50))
    shield = predict_signal(g, (0, 0, 50), config=ModelConfig(shield_mode="driven", shield_signal_scale=0.6))
    np.testing.assert_allclose(shield, 0.6 * bare)


@pytest.mark.parametrize("kwargs", [{"softening_mm": 0}, {"falloff_power": float("nan")}, {"cross_coupling": 2}])
def test_invalid_model_parameters_rejected(kwargs):
    with pytest.raises(ValueError):
        ModelConfig(**kwargs)


def test_model_capacity_and_numeric_domain_are_bounded():
    model = FieldModel(geometry("field13"))
    with pytest.raises(ValueError):
        model.response([Hand((0, 0, 50))] * 5)
    with pytest.raises(ValueError):
        Hand((float("inf"), 0, 50))
    with pytest.raises(ValueError):
        Hand((0, 0, 50), amplitude=1e308)
    extreme = model.response([Hand((0, 0, 0), amplitude=100)] * 4)
    assert np.all(np.isfinite(extreme)) and np.all(extreme >= 0)
    simulator = FieldSimulator(geometry("field1"))
    with pytest.raises(ValueError):
        simulator.baseline_shift(1e308)
