"""Raw-vector observables. Centroids describe electrodes, never measured hand XYZ."""
from __future__ import annotations
import math
import numpy as np


def _vector(signal, valid=None):
    values = np.asarray(signal, dtype=float)
    if values.ndim != 1 or not 1 <= len(values) <= 14:
        raise ValueError("signal must contain 1..14 channels")
    mask = np.ones(len(values), dtype=bool) if valid is None else np.asarray(valid, dtype=bool)
    if mask.shape != values.shape:
        raise ValueError("valid must have the signal shape")
    mask = mask & np.isfinite(values) & (values >= 0)
    return np.where(mask, values, 0.0), mask


def extract_features(signal, positions, valid=None, strength_floor: float = 1e-6) -> dict:
    """Finite JSON-compatible observables from calibrated positive deltas.

    Invalid channels contribute zero and reduce valid_fraction. Gradient is a
    least-squares slope of normalized weights (1/mm). Spread is the RMS electrode
    distance about the centroid. Inactive frames have no centroid.
    """
    values, mask = _vector(signal, valid)
    xyz = np.asarray(positions, dtype=float)
    if xyz.shape != (len(values), 3) or not np.all(np.isfinite(xyz)):
        raise ValueError("positions must be finite channel_count by 3")
    if not math.isfinite(strength_floor) or strength_floor < 0:
        raise ValueError("strength_floor must be finite and nonnegative")
    strength = float(values.sum())
    active = strength > strength_floor and bool(mask.any())
    count = int(mask.sum())
    result = {
        "strength": strength, "proportions": [0.0] * len(values),
        "centroid": None, "spread": 0.0, "anisotropy": 0.0,
        "entropy": 0.0, "dominance": 0.0, "dominant_channel": None,
        "gradient": [0.0, 0.0, 0.0], "valid_fraction": count / len(values),
        "active": active, "valid_channels": count,
        "kind": "electrode_observables", "position_is_physical": False,
    }
    if not active:
        return result
    weights = values / strength
    centroid = weights @ xyz
    centered = xyz - centroid
    covariance = (centered.T * weights) @ centered
    eigenvalues = np.maximum(np.linalg.eigvalsh(covariance), 0.0)
    entropy = -float(np.sum(weights[weights > 0] * np.log(weights[weights > 0])))
    design = xyz[mask] - xyz[mask].mean(axis=0)
    slopes = np.linalg.lstsq(design, weights[mask] - weights[mask].mean(), rcond=1e-9)[0]
    result.update(
        proportions=weights.tolist(), centroid=centroid.tolist(),
        spread=float(np.sqrt(eigenvalues.sum())),
        anisotropy=float((eigenvalues[-1] - eigenvalues[-2]) / max(eigenvalues.sum(), 1e-15)),
        entropy=entropy / math.log(count) if count > 1 else 0.0,
        dominance=float(weights.max()), dominant_channel=int(np.argmax(weights)),
        gradient=slopes.tolist(), covariance=covariance.tolist(),
    )
    return result


def dual_field_controls(signal, groups, valid=None) -> dict:
    """Group controls, without asserting one hand per group or separated hands."""
    values, mask = _vector(signal, valid)
    if len(groups) != 2:
        raise ValueError("two electrode groups are required")
    indices = [list(map(int, group)) for group in groups]
    if not all(indices) or sorted(indices[0] + indices[1]) != list(range(len(values))):
        raise ValueError("groups must partition all channels exactly once")
    totals = [float(values[group].sum()) for group in indices]
    total = sum(totals)
    proportions = [value / total if total else 0.0 for value in totals]
    return {"strengths": totals, "proportions": proportions,
            "balance": proportions[1] - proportions[0],
            "coactivation": 2.0 * min(proportions),
            "valid_fraction": [float(mask[group].mean()) for group in indices],
            "separate_hands_claimed": False,
            "reason": "group response may include shared body and inter-group coupling"}
