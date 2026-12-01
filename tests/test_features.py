import json
import numpy as np
import pytest
from spatialcap.features import extract_features, dual_field_controls
from spatialcap.geometry import geometry


def test_idle_has_no_position_and_serializes_strictly():
    f = extract_features(np.zeros(7), geometry().positions)
    assert f["centroid"] is None and not f["active"]
    assert f["proportions"] == [0.0] * 7
    json.dumps(f, allow_nan=False)


def test_uniform_hex_is_symmetric_and_planar():
    f = extract_features(np.ones(7), geometry().positions)
    np.testing.assert_allclose(f["centroid"], [0, 0, 0], atol=1e-12)
    assert f["entropy"] == pytest.approx(1)
    assert f["spread"] == pytest.approx(np.sqrt(6 * 70 ** 2 / 7))
    assert f["anisotropy"] < 1e-12
    assert not f["position_is_physical"]


def test_single_electrode_dominance_and_gradient():
    f = extract_features([0, 1, 0, 0, 0, 0, 0], geometry().positions)
    assert f["centroid"] == [70, 0, 0]
    assert f["entropy"] == 0 and f["dominance"] == 1 and f["spread"] == 0
    assert f["gradient"][0] > 0 and abs(f["gradient"][2]) < 1e-12


def test_invalid_channels_are_not_zero_measurements():
    raw = np.array([10, np.nan, np.inf, -1, 5, 3, 9])
    valid = np.ones(7, dtype=bool); valid[0] = False
    before = valid.copy()
    f = extract_features(raw, geometry().positions, valid)
    assert f["strength"] == 17 and f["valid_channels"] == 3
    assert f["valid_fraction"] == pytest.approx(3 / 7)
    np.testing.assert_array_equal(valid, before)
    json.dumps(f, allow_nan=False)


def test_noise_floor_and_field1():
    assert not extract_features([2], [[0, 0, 0]], strength_floor=3)["active"]
    f = extract_features([2], [[0, 0, 0]])
    assert f["entropy"] == 0 and f["dominance"] == 1 and f["spread"] == 0


@pytest.mark.parametrize("signal,positions,valid", [([], [], None), ([1] * 15, [[0,0,0]] * 15, None),
    ([1,2], [[0,0,0]], None), ([1], [[float('nan'),0,0]], None), ([1], [[0,0,0]], [True,False])])
def test_shapes_rejected(signal, positions, valid):
    with pytest.raises(ValueError):
        extract_features(signal, positions, valid)


def test_dual_controls_do_not_invent_hands():
    f = dual_field_controls([3] * 5 + [1] * 5, [list(range(5)), list(range(5,10))])
    assert f["strengths"] == [15, 5] and f["balance"] == -0.5
    assert f["coactivation"] == 0.5 and not f["separate_hands_claimed"]
    with pytest.raises(ValueError):
        dual_field_controls([1, 1], [[0], [0]])
