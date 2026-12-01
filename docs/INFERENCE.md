# Field inference, motion and uncertainty

**Evidence class: software and synthetic-model reasoning. Physical gates: NOT RUN.**
The included algorithms support experiments; none converts a build or a small model
residual into a sensing-range, accuracy or latency claim. All coordinate outputs carry
`position_is_physical: false`. A future physical evaluation must establish its own
calibration provenance, held-out error and rejection criteria.

## Raw vector first

`extract_features(signal, positions, valid=None, strength_floor=1e-6)` expects calibrated
positive count deltas. It returns total strength, normalized proportions, centroid,
normalized entropy, dominant electrode and dominance, covariance, RMS spread,
anisotropy, spatial gradient and channel coverage. The optional strength floor belongs
to the calibration/noise experiment; its default only protects mathematical zero.

Invalid, negative and nonfinite channels are excluded and decrease `valid_fraction`.
An inactive frame returns `centroid: null`, never the origin. A planar array's centroid
has Z=0 by construction. The gradient fits a least-squares slope to **normalized
electrode weights**; it is not a physical electric-field gradient. Spread and anisotropy
describe the weighted electrode layout, not estimated hand size or orientation.

For two groups, `dual_field_controls(signal, [left_indices, right_indices])` returns group
strengths, proportions, balance and coactivation. The groups must partition the vector.
Both groups responding may mean two hands, one broad disturbance, body coupling or
cross-coupling. The API never reports hand identities or separate six-axis coordinates.

## Competing inference methods

| Method | Meaning of output | Cost and calibration | Rejection/limitation |
| --- | --- | --- | --- |
| `CentroidEstimator` | Weighted electrode coordinate | O(N), no fitted calibration | No-signal rejection; labelled electrode centroid, not hand XYZ |
| `LookupEstimator` | Inverse-distance interpolation between labelled calibration samples | O(MN), up to 4,096 training rows, k <= 32 | Rejects distant observations, calibration-strength extrapolation, insufficient valid channels and conflicting near-identical labels |
| `RidgeEstimator` | Regularized linear regression from log response to calibration coordinates | O(N) prediction plus O(MN) calibration-domain gate | Requires all fitted channels, rejects response/coordinate extrapolation and calibration aliases |
| `NonlinearEstimator` | Best point-proxy candidate for caller-supplied forward model | At most 32 starts × 100 iterations; default 9 × 24 | Rejects poor residual, ambiguous minima, deficient rank, ill-conditioning, unconverged optimization and boundary-constrained candidates |
| `ManifoldEstimator` | PCA axes of normalized field proportions | At most three control axes; O(Nd) prediction | Never emits XYZ; rejects missing channels and excessive projection/residual excursions |

LUT and ridge use `log1p(signal / channel_scale)`, with scales derived from the training
set. This preserves relative shape and overall strength while reducing extreme channel
dominance. Lookup weights are inverse-square distances in this response space. Its
reported residual is RMS log-response distance, and `neighbor_spread_mm` is disagreement
among neighboring labels. These are diagnostic quantities, not physical error bars.
Calibration-strength support is checked on the valid channel subset: predictions below
75% of the minimum training strength or above 135% of its maximum are rejected. Those
margins are declared heuristics, not a sensing range criterion. Body-gain shifts outside
that support require broader calibration or an explicit nuisance-gain model.

Ridge's reported training RMSE is an in-sample fit diagnostic. It is **not validation
accuracy**. The estimator checks calibration-domain distance before predicting and will
not silently fill a missing electrode with an invented measurement.

Nonlinear fitting uses bounded multistart damped Gauss-Newton updates with finite
differences. Position parameters are scaled by the search-box dimensions. `fit_gain=True`
fits a bounded global response gain at every trial; this makes body/grounding amplitude
confounding visible. Local observability then projects out the gain direction before
reporting conditioning. The solver may still be confidently wrong when the forward
model is wrong. Comparison must include extended bodies, gain shifts, coupling and
multiple hands, not only the exact model used for fitting.

The final iterate receives a first-order stationarity check on a dimensionless projected
gradient. Exhausting the iteration budget never counts as convergence by itself.
`optimizer_converged`, `optimizer_gradient_norm`, iteration counts and full forward-call
counts expose this distinction. By default, a candidate within 1% of a search-box edge
or gain interval edge produces no position. `allow_boundary=True` is an explicit research
override and retains the boundary diagnostics.

`weakest_response_singular_per_model_mm` exposes absolute local sensitivity in normalized
response units. `residual_position_scale_model_mm` divides the per-channel RMS fitting
residual by that weakest sensitivity. It describes how a local residual-sized response
perturbation could move a model coordinate; it is **not** a measured accuracy, confidence
interval or model-bias bound. It reduces the heuristic confidence for locally insensitive
responses. A small fitting residual can still hide systematic bias or exact aliases.
Every nonlinear candidate records its single-source, transfer, search-volume and gain
assumptions in machine-readable fields.

All `confidence` values are **heuristic quality scores, not calibrated probabilities**.
They combine applicable coverage, residual, neighbor disagreement or model conditioning.
Neither a score of 1 nor a small residual establishes physical XYZ accuracy. The API
includes a machine-readable `reason` and preserves `position: null` when abstaining.

## Minimal use

```python
import numpy as np
from spatialcap.geometry import geometry
from spatialcap.model import FieldModel, Hand
from spatialcap.features import extract_features
from spatialcap.inference import NonlinearEstimator, local_observability

layout = geometry("field7")
model = FieldModel(layout)
forward = lambda xyz: model.response([Hand(tuple(xyz))])
signal = forward([20, -15, 60])  # SYNTHETIC, not a measurement
features = extract_features(signal, layout.positions)
solver = NonlinearEstimator(forward, [[-80, -80, 5], [80, 80, 140]])
candidate = solver.predict(signal)
diagnostic = local_observability(forward, [20, -15, 60], project_gain=True)
```

Use an independently sampled calibration grid for `LookupEstimator` and `RidgeEstimator`.
Reserve complete trajectories and nuisance configurations for validation. Do not treat
random neighboring frames from one trajectory as independent train/test sessions.

## Geometry and observability

`local_observability(forward, point, step=1, normalize=True, project_gain=False)` computes
a finite-difference response Jacobian and its singular values. Central differences are
computed at `step` and `step/2`, with Richardson refinement removing their leading
truncation term. `rank` uses the largest of a relative threshold of 1e-6, an absolute floor
of 1e-12 and the observed derivative-refinement discrepancy. This prevents a collinear
radial model from acquiring a false third dimension through finite-difference error.
`derivative_uncertainty_norm`, `rank_cutoff` and both steps are retained. This discrepancy
is a numerical diagnostic, not a physical noise estimate or rigorous global error bound.
`condition_number` is null when the parameter dimension is not numerically resolved.
The weakest right-singular direction
identifies the modeled parameter combination with the least response change.

All parameter axes need comparable units. Conditioning changes when coordinates are
rescaled; report the units, finite-difference step and whether nuisance gain was removed.
Default response normalization divides by the current response norm so that comparisons
are not dominated by the arbitrary model count scale. A full-rank Jacobian is a local
result and does not establish global uniqueness.

The regression tests retain three important counterexamples:

- FIELD-1 cannot locally recover three coordinates from a single observation.
- A planar radial model produces the same vector above and below the plane. Allowing
  both half-spaces gives two minima; the nonlinear estimator abstains.
- Swapping two identical hand proxies leaves a summed response unchanged. Coincident
  hands collapse a nominal six-parameter Jacobian to at most three independent axes.
  Two co-located unit-gain sources are exactly one source at gain two; the tests retain
  the high-quality but source-count-wrong fit as an unavoidable observational alias.

FIELD-3D, opposing planes and denser arrays can be compared with the same diagnostic.
More channels or full local rank do not establish physical tracking. In particular,
unknown body amplitude, extent, orientation and grounding add nuisance dimensions.
Direct group controls remain available when two-hand identity cannot be recovered.

## Filtering for musical control

`TimestampedFilter(kind).update(values, t_us, valid=None)` accepts signed finite vectors
of 1–14 channels and monotonic integer microsecond timestamps. It returns a NumPy vector;
the caller must retain validity flags. Invalid channels return zero and never update
from the invalid value. A gap longer than 250 ms (configurable) resets state. The first
valid observation after a stale channel reinitializes that channel.

| Kind | Behavior | Tradeoff to measure |
| --- | --- | --- |
| `ema` | Exact exponential step for a specified time constant | Predictable lag and jitter reduction |
| `median` | Odd, bounded per-channel window, at most 31 samples | Rejects isolated impulses, introduces sample-count delay |
| `one_euro` | Low-pass derivative raises cutoff as speed increases | Stable slow movement, faster response during motion; beta is unit-dependent |
| `alpha_beta` | Position/velocity prediction and innovation correction | Good sustained ramps; can overshoot abrupt stops |
| `kalman` | Independent constant-velocity state and 2×2 covariance per channel | Requires explicit process/measurement noise assumptions; covariance is model uncertainty |

The adaptive cutoff follows the design described by Casiez, Roussel and Vogel in the
[1€ filter paper and author implementation](https://gery.casiez.net/1euro/). Our code is
an independent bounded implementation of the equations. The Kalman specimen uses the
linear predict/update framework described by Welch and Bishop in
[An Introduction to the Kalman Filter](https://www.cs.unc.edu/~welch/media/pdf/kalman_intro.pdf),
with a Joseph covariance update for numerical stability. The constant-velocity/noise
assumptions are testable modeling choices, not facts about native touch sensing.

`HysteresisGate` separates activation and release thresholds, with independent dwell
times. Invalid/stale input releases presence immediately. A channel returning from an
invalid sample reinitializes its filter, avoiding a derivative spike across missing data.
Compare filters on stationary
noise, steps, ramps, reversals and missing samples. Report known synthetic delay versus
the fixture's truth separately from any future acquisition/USB/audio latency.

## Motion and bounded gestures

`MotionTracker.update(features, t_us)` estimates centroid velocity, acceleration,
trajectory curvature, absolute/relative strength derivative and normalized-vector speed.
Any missing channel resets motion history: a failed electrode must not masquerade as a
fast hand movement. Inactive, duplicate/backward-time and stale cases are explicit.

`GestureTracker.update(features, t_us)` includes motion outputs and returns `gesture`,
`state`, `events`, `direction` and `reason`. Current primitives are:

- **Hold:** sustained small centroid motion and small relative-strength change.
- **Sweep:** sustained centroid speed above a configurable threshold.
- **Approach/retreat:** sustained rising/falling strength. These names are instrument
  metaphors; amplitude can change for reasons other than distance.
- **Stab:** rapid strength increase followed by a retreat within a bounded interval.
- **Circle:** coherent angular progression around a fitted trajectory center, sufficient
  radius, approximate closure and a bounded radial spread.
- **Tremor:** repeated reversals within a bounded small excursion and time window.

History is capped at 256 observations by default. Circle/tremor events clear their
history and share a cooldown; held states emit only transition events. Idle, faults and
stale frames release and clear accumulated candidates. This is an interpretable control
grammar, not a validated gesture-recognition classifier. Physical threshold tuning,
false-positive rates, gesture segmentation accuracy and musical feel are **NOT RUN**.

## Software regression gates

```sh
python -m pytest -q tests/test_features.py tests/test_inference.py tests/test_filters.py tests/test_gestures.py
```

Tests cover mathematical degeneracies, missing/invalid channels, no-hand behavior,
calibration aliases and extrapolation, exact-model held-out positions, nuisance gain,
global planar ambiguity, covariance stability, synthetic stationary jitter, adaptive
filter responsiveness, impulse rejection, motion release and all implemented gestures.
The exact-model inverse test is deliberately narrow; it establishes numerical behavior,
not empirical tracking. Repository integration reports compare mismatched fixtures too.
