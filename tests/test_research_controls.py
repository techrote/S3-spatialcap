import pytest
from spatialcap.evaluation import field13_ablation, vector_control_comparison


def test_raw_control_gain_invariance_is_not_general_nuisance_immunity():
    cases = vector_control_comparison()["cases"]
    for name, ratio in (("global_gain_half", 0.5), ("global_gain_double", 2.0)):
        assert cases[name]["strength_ratio_p50"] == pytest.approx(ratio)
        assert cases[name]["normalized_vector_l1_change_p95"] < 1e-12
    assert cases["common_mode_25_percent"]["normalized_vector_l1_change_p50"] > 0.01
    assert cases["per_channel_gain"]["normalized_vector_l1_change_p50"] > 0.05
    assert cases["missing_channel"]["valid_fraction_p50"] == pytest.approx(6 / 7)


def test_field13_readout_ablation_exposes_insufficient_observations():
    rows = {row["subset"]: row for row in field13_ablation()["rows"]}
    assert rows["single1"]["full_rank_points"] == 0
    assert rows["full13"]["full_rank_points"] == 27
    assert rows["distributed7"]["full_rank_points"] > 0
    for row in rows.values():
        assert len(set(row["channel_indices"])) == row["channels"]
