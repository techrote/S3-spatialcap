"""FIELD-7 end-to-end raw-to-control path, with replaceable estimators."""
from __future__ import annotations

from itertools import product
import math
from typing import Iterable

import numpy as np

from .calibration import BaselineCalibrator, CalibrationConfig
from .features import dual_field_controls, extract_features
from .filters import TimestampedFilter
from .geometry import Geometry
from .gestures import GestureTracker
from .inference import (CentroidEstimator, LookupEstimator, ManifoldEstimator,
                        NonlinearEstimator, RidgeEstimator)
from .model import FieldModel, Hand
from .session import SessionError, StreamValidator

METHODS = ("centroid", "lookup", "ridge", "nonlinear", "manifold")


def synthetic_grid(layout: Geometry, *, side: int = 7, heights: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Model calibration only, no physical learned transfer function."""
    if not 3 <= side <= 13 or not 2 <= heights <= 12:
        raise ValueError("bounded grid needs side 3..13 and heights 2..12")
    positions = np.asarray(list(product(np.linspace(-90, 90, side),
                                       np.linspace(-90, 90, side),
                                       np.linspace(15, 150, heights))))
    model = FieldModel(layout)
    signals = np.asarray([model.response([Hand(tuple(point))]) for point in positions])
    return signals, positions


def make_estimator(method: str, layout: Geometry, *, training: dict | None = None):
    if method not in METHODS:
        raise ValueError(f"unknown method {method}")
    if method == "centroid":
        return CentroidEstimator(layout.positions)
    if method == "nonlinear":
        model = FieldModel(layout)
        return NonlinearEstimator(lambda point: model.response([Hand(tuple(point))]),
                                  [[-100, -100, 10], [100, 100, 180]], fit_gain=True)
    if training is None:
        signals, positions = synthetic_grid(layout)
    else:
        if training.get("geometry_id") != layout.geometry_id:
            raise SessionError("training grid geometry differs from recording")
        signals, positions = np.asarray(training["signals"]), np.asarray(training["positions_mm"])
    if method == "lookup":
        return LookupEstimator(signals, positions)
    if method == "ridge":
        return RidgeEstimator(signals, positions)
    return ManifoldEstimator(signals, dimensions=min(2, layout.channel_count))


def finite_json(value):
    if isinstance(value, np.ndarray):
        return finite_json(value.tolist())
    if isinstance(value, np.generic):
        return finite_json(value.item())
    if isinstance(value, dict):
        return {key: finite_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite_json(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise SessionError("derived algorithm emitted non-finite output")
    return value


class ControlPipeline:
    """Bounded state, baseline freeze and uncertainty-preserving musical control.

    Position is always labelled model/centroid control space. Calibration truth
    never enters live inference. Absence/faults override any filter tail.
    """
    def __init__(self, manifest: dict, *, method: str = "centroid", filter_kind: str = "one_euro",
                 calibration: dict | None = None, training: dict | None = None):
        self.manifest = manifest
        self.layout = Geometry.from_dict(manifest["geometry"])
        self.validator = StreamValidator(self.layout.channel_count)
        if method != "centroid" and manifest["evidence_class"] != "synthetic" and training is None:
            raise SessionError("non-synthetic coordinate/control fitting requires an explicit calibration grid")
        if method == "nonlinear" and manifest["evidence_class"] != "synthetic":
            raise SessionError("bundled nonlinear forward model is synthetic only; supply a physically validated model separately")
        self.estimator = make_estimator(method, self.layout, training=training)
        self.filter = TimestampedFilter(filter_kind)
        self.gestures = GestureTracker()
        # Missing and explicitly unknown calibration both require verified idle;
        # the recording contract permits null without inventing a baseline.
        self.calibration = calibration if calibration is not None else (manifest.get("calibration") or {})
        polarities = [channel.get("polarity", 1) for channel in manifest["channels"]]
        if len(set(polarities)) != 1:
            raise SessionError("this specimen requires common sensor polarity; normalize mixed hardware separately")
        baseline = self.calibration.get("baseline")
        noise = self.calibration.get("noise_sigma", self.calibration.get("noise"))
        if noise is None and self.calibration.get("noise_mad") is not None:
            noise = np.maximum(1.0, np.asarray(self.calibration["noise_mad"]) * 1.4826)
        self.calibrator = BaselineCalibrator(self.layout.channel_count, baseline=baseline, noise=noise,
                                            gains=[channel.get("gain", 1.0) for channel in manifest["channels"]],
                                            config=CalibrationConfig(polarity=polarities[0]))
        self.method = method
        self.group_indices = [[i for i, group in enumerate(self.layout.groups) if group == name]
                              for name in ("left", "right")]

    def update(self, frame: dict, *, verified_idle: bool = False) -> dict:
        self.validator.accept(frame)
        calibrated = self.calibrator.update(frame["raw"], frame["t_us"], frame["valid"],
                                            verified_idle=verified_idle)
        mask = calibrated["valid"]
        filtered = np.maximum(0, self.filter.update(calibrated["signal"], frame["t_us"], mask))
        if not calibrated["active"]:
            filtered.fill(0)
            self.filter.reset()
        features = extract_features(filtered, self.layout.positions, mask)
        estimate = self.estimator.predict(filtered, mask)
        gesture = self.gestures.update(features, frame["t_us"])
        # Confidence is estimator-specific. Field confidence expresses channel
        # availability and threshold clearance, not position probability.
        snr = float(np.max(np.divide(calibrated["signal"], calibrated["noise"],
                                    out=np.zeros_like(filtered), where=mask)))
        field_confidence = features["valid_fraction"] * min(1.0, snr / 20.0) if features["active"] else 0.0
        result = {**features, **gesture, "t_us": frame["t_us"], "seq": frame["seq"],
                  "signal": filtered, "unfiltered_signal": calibrated["signal"],
                  "raw": frame["raw"], "valid": mask, "signed_delta": calibrated["signed_delta"],
                  "baseline": calibrated["baseline"], "noise_sigma": calibrated["noise"],
                  "calibration_ready": calibrated["ready"], "calibration_reason": calibrated["reason"],
                  "calibration_epoch": calibrated["calibration_epoch"], "faults": calibrated["faults"],
                  "position": estimate["position"], "inference": estimate,
                  "confidence": field_confidence if self.method == "centroid" else estimate["confidence"],
                  "field_confidence": field_confidence, "control_axes": estimate.get("control"),
                  "evidence_class": self.manifest["evidence_class"],
                  "position_is_physical": False, "dropped_total": frame["dropped_total"],
                  "scan_span_us": frame.get("scan_span_us")}
        if all(self.group_indices):
            result["dual"] = dual_field_controls(filtered, self.group_indices, mask)
        return finite_json(result)

    def process(self, frames: Iterable[dict], *, verified_idle_until_us: int | None = None):
        for frame in frames:
            yield self.update(frame, verified_idle=verified_idle_until_us is not None and
                              frame["t_us"] < verified_idle_until_us)
