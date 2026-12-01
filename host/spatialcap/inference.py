"""Competing estimators with explicit abstention and model-space confidence.

Confidence scores are heuristics, not calibrated probabilities. Training positions
and forward functions retain their caller's evidence class; no physical claim is
made by these algorithms.
"""
from __future__ import annotations
from itertools import product
import math
import numpy as np
from .features import _vector, extract_features


def _result(method, position=None, confidence=0.0, residual=None, reason="ok", **extra):
    return {"method": method,
            "position": None if position is None else np.asarray(position, dtype=float).tolist(),
            "confidence": float(np.clip(confidence, 0.0, 1.0)),
            "residual": None if residual is None else float(residual),
            "reason": reason, "confidence_is_probability": False,
            "position_is_physical": False, **extra}


class CentroidEstimator:
    """Electrode-space baseline; planar centroid has z=0 by definition."""
    def __init__(self, positions, strength_floor=1e-6):
        self.positions = np.asarray(positions, dtype=float)
        self.strength_floor = strength_floor

    def predict(self, signal, valid=None):
        features = extract_features(signal, self.positions, valid, self.strength_floor)
        if not features["active"]:
            return _result("centroid", reason="no_signal", kind="electrode_centroid")
        return _result("centroid", features["centroid"], features["valid_fraction"],
                       reason="electrode_centroid_not_hand_XYZ", kind="electrode_centroid")


class _CalibrationSpace:
    def __init__(self, training_signals, training_positions, max_training=4096, ood_factor=3.0):
        if not isinstance(max_training, int) or not 2 <= max_training <= 4096:
            raise ValueError("max_training must be 2..4096")
        signals = np.asarray(training_signals, dtype=float)
        positions = np.asarray(training_positions, dtype=float)
        if (signals.ndim != 2 or not 1 <= signals.shape[1] <= 14
                or not 2 <= len(signals) <= max_training
                or positions.shape != (len(signals), 3)
                or not np.all(np.isfinite(signals)) or np.any(signals < 0)
                or not np.all(np.isfinite(positions))
                or np.any(signals.sum(axis=1) <= 1e-12)):
            raise ValueError("finite nonnegative calibration MxN and positions Mx3 required; 2..4096 rows")
        if ood_factor <= 0 or not math.isfinite(ood_factor):
            raise ValueError("ood_factor must be positive")
        self.training_signals, self.training_positions = signals.copy(), positions.copy()
        self.scale = np.maximum(np.median(signals, axis=0), np.max(signals, axis=0) * 0.01 + 1e-9)
        self.samples = np.log1p(signals / self.scale)
        self.lower, self.upper = positions.min(axis=0), positions.max(axis=0)
        self.extent = max(float(np.linalg.norm(self.upper - self.lower)), 1.0)
        nearest = []
        for begin in range(0, len(signals), 64):
            delta = self.samples[begin:begin + 64, None, :] - self.samples[None, :, :]
            distances = np.sqrt(np.mean(delta * delta, axis=2))
            local = np.arange(min(64, len(signals) - begin))
            distances[local, begin + local] = np.inf
            nearest.extend(distances.min(axis=1).tolist())
        self.ood_threshold = max(float(np.percentile(nearest, 95)) * ood_factor, 0.12)
        self.signal_min, self.signal_max = signals.min(axis=0), signals.max(axis=0)

    def query(self, signal, valid):
        values, mask = _vector(signal, valid)
        if len(values) != self.samples.shape[1]:
            raise ValueError("channel count does not match calibration")
        if values.sum() <= 1e-9:
            return None, mask, None, "no_signal"
        if mask.sum() < max(3, math.ceil(len(mask) * 0.6)):
            return None, mask, None, "insufficient_channels"
        sample = np.log1p(values / self.scale)
        distances = np.sqrt(np.mean((self.samples[:, mask] - sample[mask]) ** 2, axis=1))
        training_strength = self.training_signals[:, mask].sum(axis=1)
        # A shape match outside observed calibration strength is still an
        # extrapolation. Margins are explicit support heuristics, not detection range.
        if values.sum() < 0.75 * training_strength.min() or values.sum() > 1.35 * training_strength.max():
            return sample, mask, distances, "outside_calibration_strength"
        if float(distances.min()) > self.ood_threshold:
            return sample, mask, distances, "outside_calibration"
        allowance = 0.35 * np.maximum(self.signal_max - self.signal_min, self.signal_max * 0.1)
        if np.any(values[mask] > (self.signal_max + allowance)[mask]):
            return sample, mask, distances, "outside_calibration"
        return sample, mask, distances, "ok"

    def ambiguous(self, distances, ambiguity_mm):
        best = float(distances.min())
        close = np.flatnonzero(distances <= best * 1.08 + 1e-7)
        if len(close) < 2:
            return False
        candidates = self.training_positions[close]
        return bool(np.max(np.linalg.norm(candidates - candidates[0], axis=1)) > ambiguity_mm)


class LookupEstimator(_CalibrationSpace):
    """Inverse-distance interpolation in log-response calibration space."""
    def __init__(self, training_signals, training_positions, k=4, ambiguity_mm=None, **kwargs):
        super().__init__(training_signals, training_positions, **kwargs)
        if not 1 <= k <= min(len(self.samples), 32):
            raise ValueError("k must be 1..min(calibration rows,32)")
        self.k = k
        self.ambiguity_mm = max(20.0, self.extent * 0.25) if ambiguity_mm is None else float(ambiguity_mm)

    def predict(self, signal, valid=None):
        _, mask, distances, reason = self.query(signal, valid)
        if reason != "ok":
            return _result("lookup", reason=reason, kind="calibrated_model_position")
        best = float(distances.min())
        if self.ambiguous(distances, self.ambiguity_mm):
            return _result("lookup", residual=best, reason="ambiguous_calibration", kind="calibrated_model_position")
        nearest = np.argsort(distances, kind="stable")[:self.k]
        weights = 1.0 / np.maximum(distances[nearest], 1e-10) ** 2
        weights /= weights.sum()
        position = weights @ self.training_positions[nearest]
        spread = float(np.sqrt(weights @ np.sum((self.training_positions[nearest] - position) ** 2, axis=1)))
        confidence = float(mask.mean()) * math.exp(-(best / self.ood_threshold) ** 2 - spread / self.extent)
        return _result("lookup", position, confidence, best, neighbor_spread_mm=spread,
                       kind="calibrated_model_position", residual_units="log_response_RMS")


class RidgeEstimator(_CalibrationSpace):
    """Small regularized log-response regression with explicit extrapolation rejection."""
    def __init__(self, training_signals, training_positions, regularization=1e-2, **kwargs):
        super().__init__(training_signals, training_positions, **kwargs)
        if regularization <= 0 or not math.isfinite(regularization):
            raise ValueError("regularization must be positive")
        self.mean, self.std = self.samples.mean(axis=0), np.maximum(self.samples.std(axis=0), 1e-6)
        design = np.column_stack(((self.samples - self.mean) / self.std, np.ones(len(self.samples))))
        penalty = np.eye(design.shape[1]) * regularization
        penalty[-1, -1] = 0.0
        self.coefficients = np.linalg.solve(design.T @ design + penalty, design.T @ self.training_positions)
        self.training_rmse_mm = float(np.sqrt(np.mean((design @ self.coefficients - self.training_positions) ** 2)))

    def predict(self, signal, valid=None):
        sample, mask, distances, reason = self.query(signal, valid)
        if reason != "ok":
            return _result("ridge", reason=reason, kind="calibrated_model_position")
        if not mask.all():
            return _result("ridge", reason="missing_channel", kind="calibrated_model_position")
        distance = float(distances.min())
        if self.ambiguous(distances, max(20.0, self.extent * 0.25)):
            return _result("ridge", residual=distance, reason="ambiguous_calibration")
        position = np.r_[((sample - self.mean) / self.std), 1.0] @ self.coefficients
        margin = np.maximum((self.upper - self.lower) * 0.05, 1e-6)
        if np.any(position < self.lower - margin) or np.any(position > self.upper + margin):
            return _result("ridge", residual=distance, reason="coordinate_extrapolation", kind="calibrated_model_position")
        confidence = math.exp(-(distance / self.ood_threshold) ** 2 - self.training_rmse_mm / self.extent)
        return _result("ridge", position, confidence, distance, kind="calibrated_model_position",
                       residual_units="nearest_log_response_RMS", training_rmse_mm=self.training_rmse_mm)


class ManifoldEstimator:
    """PCA of normalized electrode proportions: nonphysical expressive control axes."""
    def __init__(self, training_signals, dimensions=2):
        values = np.asarray(training_signals, dtype=float)
        if (values.ndim != 2 or not 2 <= len(values) <= 4096 or not 1 <= values.shape[1] <= 14
                or not np.all(np.isfinite(values)) or np.any(values < 0)
                or np.any(values.sum(axis=1) <= 0) or not 1 <= dimensions <= min(3, values.shape[1], len(values))):
            raise ValueError("finite active calibration samples and 1..3 dimensions required")
        weights = values / values.sum(axis=1, keepdims=True)
        self.mean = weights.mean(axis=0)
        _, singular, vectors = np.linalg.svd(weights - self.mean, full_matrices=False)
        self.axes = vectors[:dimensions]
        self.energy = (singular[:dimensions] ** 2 / max(float(np.sum(singular ** 2)), 1e-15)).tolist()
        projected = (weights - self.mean) @ self.axes.T
        self.scale = np.maximum(np.max(np.abs(projected), axis=0), 1e-9)
        self.residual_limit = max(float(np.percentile(np.linalg.norm((weights - self.mean) - projected @ self.axes, axis=1), 99)) * 2.0, 0.05)

    def predict(self, signal, valid=None):
        values, mask = _vector(signal, valid)
        if len(values) != len(self.mean):
            raise ValueError("channel count does not match manifold")
        if not mask.all() or values.sum() <= 1e-9:
            return _result("manifold", reason="missing_channel" if not mask.all() else "no_signal", control=None,
                           kind="nonphysical_control_space")
        centered = values / values.sum() - self.mean
        projection = self.axes @ centered
        residual = float(np.linalg.norm(centered - projection @ self.axes))
        outside = residual > self.residual_limit or bool(np.any(np.abs(projection) > 1.5 * self.scale))
        return _result("manifold", confidence=0.0 if outside else math.exp(-(residual / self.residual_limit) ** 2),
                       residual=residual, reason="outside_calibration" if outside else "nonphysical_control_axes",
                       control=None if outside else (projection / self.scale).tolist(),
                       explained_variance=self.energy, kind="nonphysical_control_space")


def local_observability(forward, point, step=1.0, normalize=True, project_gain=False) -> dict:
    """Finite-difference response Jacobian and SVD, in the supplied model only.

    Gain projection removes response changes indistinguishable from global gain.
    All parameter axes need comparable units or caller-supplied scaling. Local
    full rank does not establish global uniqueness or physical sensitivity.
    """
    point = np.asarray(point, dtype=float)
    if (point.ndim != 1 or not 1 <= len(point) <= 12 or not np.all(np.isfinite(point))
            or not math.isfinite(step) or step <= 0):
        raise ValueError("finite bounded parameter vector and positive step required")
    response = np.asarray(forward(point), dtype=float)
    if response.ndim != 1 or not np.all(np.isfinite(response)):
        raise ValueError("forward must return a finite vector")
    coarse_columns, fine_columns = [], []
    for axis in range(len(point)):
        delta = np.zeros(len(point)); delta[axis] = step
        high, low = np.asarray(forward(point + delta)), np.asarray(forward(point - delta))
        half_high, half_low = np.asarray(forward(point + delta / 2)), np.asarray(forward(point - delta / 2))
        if any(value.shape != response.shape or not np.all(np.isfinite(value))
               for value in (high, low, half_high, half_low)):
            raise ValueError("forward shape and finiteness must be stable")
        coarse_columns.append((high - low) / (2.0 * step))
        fine_columns.append((half_high - half_low) / step)
    coarse, fine = np.column_stack(coarse_columns), np.column_stack(fine_columns)
    if project_gain and np.dot(response, response) > 1e-20:
        for matrix in (coarse, fine):
            matrix -= response[:, None] * ((response @ matrix) / (response @ response))[None, :]
    if normalize:
        scale = max(float(np.linalg.norm(response)), 1e-12)
        coarse, fine = coarse / scale, fine / scale
    # Richardson refinement removes the leading central-difference truncation
    # term. Rank also must exceed the observed refinement discrepancy: otherwise
    # a line array's radial y/z degeneracy can look falsely three-dimensional.
    jacobian = (4.0 * fine - coarse) / 3.0
    derivative_uncertainty = float(np.linalg.norm(fine - coarse, ord=2) / 3.0)
    _, singular, directions = np.linalg.svd(jacobian, full_matrices=True)
    cutoff = max(float(singular[0]) * 1e-6 if len(singular) else 0.0, derivative_uncertainty, 1e-12)
    rank = int(np.count_nonzero(singular > cutoff))
    condition = float(singular[0] / singular[-1]) if rank == len(point) and len(singular) >= len(point) else None
    return {"singular_values": singular.tolist(), "rank": rank,
            "parameter_count": len(point), "condition_number": condition,
            "weakest_direction": directions[-1].tolist(), "gain_projected": bool(project_gain),
            "jacobian": jacobian.tolist(), "evidence_class": "model_only",
            "finite_difference_step": float(step), "refinement_step": float(step / 2),
            "derivative_uncertainty_norm": derivative_uncertainty, "rank_cutoff": cutoff,
            "rank_interpretation": "numerically_resolved_model_rank"}


class NonlinearEstimator:
    """Bounded multistart damped Gauss-Newton inverse with optional nuisance gain.

    Caller-supplied forward response avoids canonizing a toy field model as the
    S3 transfer function. Work is bounded by start and iteration counts.
    """
    def __init__(self, forward, bounds, seeds=None, max_iterations=24, residual_limit=0.25,
                 fit_gain=False, gain_bounds=(0.25, 4.0), ambiguity_mm=20.0, max_condition=1000.0,
                 allow_boundary=False, gradient_tolerance=1e-5):
        limits = np.asarray(bounds, dtype=float)
        if limits.shape != (2, 3) or not np.all(np.isfinite(limits)) or np.any(limits[1] <= limits[0]):
            raise ValueError("bounds must be finite [lower_xyz,upper_xyz]")
        if (not isinstance(max_iterations, int) or not 1 <= max_iterations <= 100
                or not math.isfinite(residual_limit) or residual_limit <= 0):
            raise ValueError("bounded iteration count and positive residual_limit required")
        self.forward = forward
        self.lower, self.upper = limits
        self.span = self.upper - self.lower
        self.max_iterations = max_iterations
        self.residual_limit = float(residual_limit)
        self.fit_gain = bool(fit_gain)
        self.allow_boundary = bool(allow_boundary)
        self.gradient_tolerance = float(gradient_tolerance)
        if not math.isfinite(self.gradient_tolerance) or self.gradient_tolerance <= 0:
            raise ValueError("gradient_tolerance must be positive and finite")
        self.gain_bounds = tuple(map(float, gain_bounds))
        if len(self.gain_bounds) != 2 or not 0 < self.gain_bounds[0] < self.gain_bounds[1] or not np.all(np.isfinite(self.gain_bounds)):
            raise ValueError("gain bounds must be positive and ordered")
        self.max_condition = float(max_condition)
        if not math.isfinite(self.max_condition) or self.max_condition <= 1:
            raise ValueError("max_condition must be finite and greater than one")
        self.ambiguity_mm = float(ambiguity_mm)
        if not math.isfinite(self.ambiguity_mm) or self.ambiguity_mm <= 0:
            raise ValueError("ambiguity_mm must be positive")
        if seeds is None:
            points = [np.array([0.5, 0.5, 0.5])]
            points.extend(np.array(p) for p in product((0.2, 0.8), repeat=3))
            self.seeds = [self.lower + self.span * point for point in points]
        else:
            array = np.asarray(seeds, dtype=float)
            if array.ndim != 2 or array.shape[1] != 3 or not 1 <= len(array) <= 32 or not np.all(np.isfinite(array)):
                raise ValueError("1..32 finite xyz seeds required")
            self.seeds = [np.clip(point, self.lower, self.upper) for point in array]

    def predict(self, signal, valid=None):
        observed, mask = _vector(signal, valid)
        minimum = 4 if self.fit_gain else 3
        if observed.sum() <= 1e-9:
            return _result("nonlinear", reason="no_signal", kind="model_position")
        if mask.sum() < minimum:
            return _result("nonlinear", reason="insufficient_channels", kind="model_position")
        scale = max(float(np.linalg.norm(observed[mask])), 1e-9)
        evaluations = 0

        def evaluate(point):
            nonlocal evaluations
            evaluations += 1
            predicted = np.asarray(self.forward(point), dtype=float)
            if predicted.shape != observed.shape or not np.all(np.isfinite(predicted)) or np.any(predicted < 0):
                raise ValueError("forward response must match finite nonnegative channel vector")
            gain = 1.0
            if self.fit_gain:
                gain = float(np.clip(np.dot(predicted[mask], observed[mask]) / max(np.dot(predicted[mask], predicted[mask]), 1e-18), *self.gain_bounds))
            return (predicted[mask] * gain - observed[mask]) / scale, gain

        solutions = []
        derivative_step = np.maximum(self.span * 1e-3, 0.05)
        total_iterations = 0
        for seed in self.seeds:
            point = seed.copy()
            residual, gain = evaluate(point)
            damping = 1e-3
            for iteration in range(self.max_iterations):
                total_iterations += 1
                columns = []
                for axis in range(3):
                    high, low = point.copy(), point.copy()
                    high[axis] = min(point[axis] + derivative_step[axis], self.upper[axis])
                    low[axis] = max(point[axis] - derivative_step[axis], self.lower[axis])
                    columns.append((evaluate(high)[0] - evaluate(low)[0]) / max(high[axis] - low[axis], 1e-9))
                jacobian = np.column_stack(columns)
                scaled = jacobian * self.span[None, :]
                delta = np.linalg.solve(scaled.T @ scaled + damping * np.eye(3), -(scaled.T @ residual))
                delta = np.clip(delta, -0.25, 0.25)
                candidate = np.clip(point + delta * self.span, self.lower, self.upper)
                next_residual, next_gain = evaluate(candidate)
                if np.dot(next_residual, next_residual) < np.dot(residual, residual):
                    point, residual, gain = candidate, next_residual, next_gain
                    damping = max(damping * 0.4, 1e-9)
                    if np.linalg.norm(delta) < 1e-5 or np.linalg.norm(residual) < 1e-8:
                        break
                else:
                    damping = min(damping * 8.0, 1e6)
                    if damping >= 1e6:
                        break
            solutions.append((float(np.linalg.norm(residual)), point, gain, iteration + 1))
        solutions.sort(key=lambda item: item[0])
        error, position, gain, best_iterations = solutions[0]
        alternatives = [p for e, p, _, _ in solutions[1:] if e <= error * 1.1 + 0.01
                        and np.linalg.norm(p - position) > self.ambiguity_mm]
        # Check first-order stationarity at the actual final iterate. Reaching the
        # iteration limit is not proof that the numerical inverse converged.
        final_residual, _ = evaluate(position)
        columns = []
        for axis in range(3):
            high, low = position.copy(), position.copy()
            high[axis] = min(position[axis] + derivative_step[axis], self.upper[axis])
            low[axis] = max(position[axis] - derivative_step[axis], self.lower[axis])
            columns.append((evaluate(high)[0] - evaluate(low)[0]) / max(high[axis] - low[axis], 1e-9))
        gradient = (np.column_stack(columns) * self.span[None, :]).T @ final_residual
        at_lower = (position - self.lower) < 1e-5 * self.span
        at_upper = (self.upper - position) < 1e-5 * self.span
        projected_gradient = np.where((at_lower & (gradient > 0)) | (at_upper & (gradient < 0)), 0.0, gradient)
        gradient_norm = float(np.max(np.abs(projected_gradient)))
        converged = gradient_norm <= self.gradient_tolerance
        # Domain-limited forward functions need one-sided derivatives at search boundaries.
        masked_forward = lambda point: np.asarray(self.forward(np.clip(point, self.lower, self.upper)))[mask]
        observability = local_observability(masked_forward, position, step=0.1, project_gain=self.fit_gain)
        evaluations += 13  # Jacobian base plus four response evaluations on each of three axes.
        boundary_axes = np.flatnonzero(((position - self.lower) < 0.01 * self.span)
                                      | ((self.upper - position) < 0.01 * self.span)).tolist()
        gain_margin = 0.01 * (self.gain_bounds[1] - self.gain_bounds[0])
        gain_boundary = self.fit_gain and (gain - self.gain_bounds[0] < gain_margin
                                          or self.gain_bounds[1] - gain < gain_margin)
        weakest = observability["singular_values"][-1]
        residual_position_scale = error / math.sqrt(int(mask.sum())) / weakest if weakest > 1e-12 else None
        extra = {"kind": "model_position", "gain": gain, "forward_evaluations": evaluations,
                 "condition_number": observability["condition_number"], "rank": observability["rank"],
                 "alternate_minima": len(alternatives), "residual_units": "relative_L2",
                 "optimizer_converged": converged, "optimizer_gradient_norm": gradient_norm,
                 "optimizer_iterations": best_iterations, "total_iterations": total_iterations,
                 "search_boundary_axes": boundary_axes, "gain_at_boundary": bool(gain_boundary),
                 "weakest_response_singular_per_model_mm": float(weakest),
                 "residual_position_scale_model_mm": residual_position_scale,
                 "assumed_source_count": 1,
                 "assumptions": ["caller_forward_model", "bounded_search_volume", "single_source",
                                 "bounded_global_gain" if self.fit_gain else "fixed_response_gain"]}
        if error > self.residual_limit:
            return _result("nonlinear", residual=error, reason="model_mismatch", **extra)
        if alternatives:
            return _result("nonlinear", residual=error, reason="ambiguous_minima", **extra)
        if observability["rank"] < 3:
            return _result("nonlinear", residual=error, reason="unobservable", **extra)
        condition = observability["condition_number"]
        if condition > self.max_condition:
            return _result("nonlinear", residual=error, reason="ill_conditioned", **extra)
        if not converged:
            return _result("nonlinear", residual=error, reason="optimizer_not_converged", **extra)
        if not self.allow_boundary and boundary_axes:
            return _result("nonlinear", residual=error, reason="search_boundary", **extra)
        if not self.allow_boundary and gain_boundary:
            return _result("nonlinear", residual=error, reason="gain_boundary", **extra)
        confidence = mask.mean() * math.exp(-(error / self.residual_limit) ** 2) / (1.0 + max(condition - 10.0, 0.0) / 50.0)
        confidence /= 1.0 + residual_position_scale / (0.1 * float(np.linalg.norm(self.span)))
        near_boundary = bool(boundary_axes or gain_boundary)
        if near_boundary:
            confidence *= 0.5
        return _result("nonlinear", position, confidence, error,
                       reason="boundary_candidate" if near_boundary else "model_candidate",
                       near_boundary=near_boundary, **extra)
