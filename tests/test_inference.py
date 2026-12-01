from itertools import product
import json
import numpy as np
import pytest
from spatialcap.geometry import geometry
from spatialcap.model import FieldModel, Hand
from spatialcap.inference import (CentroidEstimator, LookupEstimator, RidgeEstimator,
    ManifoldEstimator, NonlinearEstimator, local_observability)


@pytest.fixture(scope="module")
def corpus():
    model = FieldModel(geometry())
    forward = lambda p: model.response([Hand(tuple(p))])
    positions = np.array(list(product((-60., -30., 0., 30., 60.), (-60., 0., 60.), (20., 60., 100.))))
    signals = np.array([forward(p) for p in positions])
    return forward, positions, signals


def test_centroid_is_a_labeled_electrode_observable(corpus):
    forward, _, _ = corpus
    estimate = CentroidEstimator(geometry().positions).predict(forward([20, 10, 60]))
    assert estimate["position"][2] == 0
    assert estimate["kind"] == "electrode_centroid" and not estimate["position_is_physical"]
    assert CentroidEstimator(geometry().positions).predict([0] * 7)["position"] is None


def test_lookup_hits_calibration_and_heldout_is_bounded(corpus):
    forward, positions, signals = corpus
    lut = LookupEstimator(signals, positions)
    got = lut.predict(signals[17])
    np.testing.assert_allclose(got["position"], positions[17], atol=1e-5)
    heldout = lut.predict(forward([15, -15, 70]))
    assert heldout["position"] is not None
    assert np.linalg.norm(np.asarray(heldout["position"]) - [15,-15,70]) < 50
    assert 0 <= heldout["confidence"] <= 1


def test_calibration_ood_and_missing_channels(corpus):
    _, positions, signals = corpus
    for estimator in (LookupEstimator(signals, positions), RidgeEstimator(signals, positions)):
        assert estimator.predict([0] * 7)["reason"] == "no_signal"
        assert estimator.predict(signals[0] * 100)["reason"] in ("outside_calibration", "outside_calibration_strength")
        assert estimator.predict(signals[0] * 0.0001)["reason"] == "outside_calibration_strength"
        assert estimator.predict(signals[0], [False] * 5 + [True] * 2)["reason"] == "insufficient_channels"
        json.dumps(estimator.predict(signals[0]), allow_nan=False)
    assert RidgeEstimator(signals, positions).predict(signals[0], [False] + [True] * 6)["reason"] == "missing_channel"


def test_identical_vectors_with_distant_labels_abstain():
    signals = np.array([[10,20,30],[10,20,30],[15,20,25],[15,20,25]])
    positions = [[0,0,10],[0,0,100],[20,0,10],[20,0,100]]
    assert LookupEstimator(signals, positions).predict(signals[0])["reason"] == "ambiguous_calibration"
    assert RidgeEstimator(signals, positions).predict(signals[0])["reason"] == "ambiguous_calibration"


def test_manifold_keeps_control_space_separate_from_xyz(corpus):
    _, _, signals = corpus
    manifold = ManifoldEstimator(signals)
    result = manifold.predict(signals[5])
    assert result["position"] is None and len(result["control"]) == 2
    assert result["kind"] == "nonphysical_control_space"
    # Normalized-vector manifold deliberately ignores global strength.
    np.testing.assert_allclose(result["control"], manifold.predict(signals[5] * 3)["control"])
    assert manifold.predict([0] * 7)["control"] is None


def test_nonlinear_recovers_heldout_matched_model(corpus):
    forward, _, _ = corpus
    estimator = NonlinearEstimator(forward, [[-80,-80,5],[80,80,140]], max_iterations=30)
    for point in ([18,-23,55], [-45,28,85]):
        got = estimator.predict(forward(point))
        assert got["position"] is not None, got
        assert np.linalg.norm(np.array(got["position"]) - point) < 0.1
        assert got["residual"] < 1e-4 and got["rank"] == 3
        assert got["forward_evaluations"] <= 9 * (1 + 30 * 7) + 20
        assert got["optimizer_converged"]


def test_nonlinear_explicit_gain_nuisance(corpus):
    forward, _, _ = corpus
    estimator = NonlinearEstimator(forward, [[-80,-80,5],[80,80,140]], fit_gain=True, max_iterations=30)
    got = estimator.predict(forward([18,-23,55]) * 1.7)
    assert got["position"] is not None, got
    assert np.linalg.norm(np.array(got["position"]) - [18,-23,55]) < 1
    assert got["gain"] == pytest.approx(1.7, abs=0.02)


def test_planar_reflection_is_global_ambiguity(corpus):
    forward, _, _ = corpus
    np.testing.assert_allclose(forward([20,10,50]), forward([20,10,-50]))
    estimator = NonlinearEstimator(forward, [[-80,-80,-120],[80,80,120]])
    result = estimator.predict(forward([20,10,50]))
    assert result["position"] is None and result["reason"] == "ambiguous_minima"


def test_model_mismatch_and_underdetermined_models_abstain(corpus):
    forward, _, _ = corpus
    estimator = NonlinearEstimator(forward, [[-80,-80,5],[80,80,140]], residual_limit=0.05)
    assert estimator.predict([10000,0,0,0,0,0,0])["reason"] == "model_mismatch"
    assert estimator.predict([0] * 7)["reason"] == "no_signal"
    one = lambda p: np.repeat(1000 / (20 + abs(p[2])), 7)
    got = NonlinearEstimator(one, [[-50,-50,5],[50,50,100]]).predict(one([0,0,50]))
    assert got["position"] is None and got["reason"] in ("unobservable", "ambiguous_minima")


def test_jacobian_exposes_geometry_degeneracy(corpus):
    forward, _, _ = corpus
    assert local_observability(forward, [0,0,0])["rank"] == 2
    assert local_observability(forward, [10,15,60])["rank"] == 3
    one = FieldModel(geometry("field1"))
    result = local_observability(lambda p: one.response([Hand(tuple(p))]), [10,15,60])
    assert result["rank"] == 1 and result["condition_number"] is None
    projected = local_observability(lambda p: one.response([Hand(tuple(p))]), [10,15,60], project_gain=True)
    assert projected["rank"] == 0


def test_swapped_two_hands_are_observationally_identical():
    model = FieldModel(geometry("dual10"))
    pair = lambda q: model.response([Hand(tuple(q[:3])), Hand(tuple(q[3:]))])
    first, second = [-100,10,55], [100,-10,65]
    np.testing.assert_allclose(pair(first + second), pair(second + first))
    coincident = local_observability(pair, [0,0,60,0,0,60])
    assert coincident["rank"] <= 3 and coincident["parameter_count"] == 6


@pytest.mark.parametrize("signals,positions", [([[0,0,0],[1,1,1]], [[0,0,0],[1,1,1]]),
    ([[1,2],[3,4]], [[0,0,0]]), ([[1,float('nan')],[2,3]], [[0,0,0],[1,1,1]])])
def test_bad_calibration_rejected(signals, positions):
    with pytest.raises(ValueError):
        LookupEstimator(signals, positions)


def test_nonlinear_finite_but_ill_conditioned_fit_abstains():
    forward = lambda p: np.array([100+p[0], 100+p[1], 100+0.00001*p[2], 100+p[0]+p[1]])
    estimate = NonlinearEstimator(forward, [[-20,-20,1],[20,20,100]], seeds=[[0,0,50]])
    result = estimate.predict(forward([0,0,50]))
    assert result["position"] is None and result["reason"] == "ill_conditioned"


def test_bounded_forward_is_not_evaluated_outside_search_domain():
    def forward(p):
        assert np.all(np.asarray(p) >= 0) and np.all(np.asarray(p) <= 10)
        return np.array([10+p[0], 10+p[1], 10+p[2], 10+sum(p)])
    got = NonlinearEstimator(forward, [[0,0,0],[10,10,10]], seeds=[[0,0,0]]).predict(forward([0,0,0]))
    assert got["reason"] == "search_boundary" and got["position"] is None


@pytest.mark.parametrize("kwargs", [{"max_iterations":1.2}, {"gain_bounds":[1,2,3]},
    {"max_condition":float('inf')}, {"ambiguity_mm":0}, {"gradient_tolerance":0}])
def test_bad_inverse_configuration_rejected(kwargs):
    with pytest.raises(ValueError):
        NonlinearEstimator(lambda p: np.ones(7), [[-1,-1,0],[1,1,2]], **kwargs)


def test_iteration_budget_exhaustion_is_not_an_accepted_coordinate(corpus):
    forward, _, _ = corpus
    solver = NonlinearEstimator(forward, [[-100,-100,10],[100,100,180]],
                                seeds=[[0,0,60]], max_iterations=1, residual_limit=10)
    got = solver.predict(forward([70,-60,130]))
    assert got["position"] is None and got["reason"] == "optimizer_not_converged"
    assert not got["optimizer_converged"] and got["optimizer_iterations"] == 1


def test_free_gain_cannot_hide_far_outside_search_volume(corpus):
    forward, _, _ = corpus
    solver = NonlinearEstimator(forward, [[-100,-100,10],[100,100,180]], fit_gain=True,
                                seeds=[[0,0,40],[-50,40,110],[50,-40,130]], max_iterations=20)
    got = solver.predict(forward([230,100,240]))
    assert got["position"] is None
    assert got["reason"] in ("search_boundary", "gain_boundary", "optimizer_not_converged")


def test_gain_bound_rejects_constrained_amplitude_solution(corpus):
    forward, _, _ = corpus
    solver = NonlinearEstimator(forward, [[-100,-100,10],[100,100,180]], fit_gain=True,
                                gain_bounds=[0.5, 2.0], seeds=[[20,-10,60]])
    got = solver.predict(forward([20,-10,60]) * 2)
    assert got["position"] is None and got["reason"] == "gain_boundary"


def test_colocated_sources_are_an_unavoidable_one_source_alias(corpus):
    forward, _, _ = corpus
    # Two additive identical sources produce the same observations as one at gain 2.
    signal = forward([20,-10,60]) + forward([20,-10,60])
    got = NonlinearEstimator(forward, [[-100,-100,10],[100,100,180]], fit_gain=True).predict(signal)
    assert got["position"] is not None and got["confidence"] > 0.9
    assert got["assumed_source_count"] == 1 and "single_source" in got["assumptions"]


@pytest.mark.parametrize("step", [4.0, 1.0, 0.5, 0.1, 0.05])
def test_linear_array_never_gains_fake_dimension_from_difference_step(step):
    model = FieldModel(geometry("linear7"))
    forward = lambda p: model.response([Hand(tuple(p))])
    result = local_observability(forward, [50,50,70], step=step, project_gain=True)
    assert result["rank"] == 2 and result["condition_number"] is None
    assert result["rank_cutoff"] >= result["derivative_uncertainty_norm"]
