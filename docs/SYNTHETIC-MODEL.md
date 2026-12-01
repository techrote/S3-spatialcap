# Synthetic field model and calibration

**Synthetic evidence only. No coefficient is fitted to ESP32-S3 measurements.** This model
creates controlled inverse problems. It is not a finite-element electrostatic solver, a
prediction of sensing range, or a capacitance-to-counter calibration.

## Model

For electrode centre `e_i`, radius `a_i`, body proxy `h` and relative strength `A`:

```text
s_i = 2400 A (a_i / 20)^2 [70^2 / (||e_i - h||^2 + 35^2)]^(p/2)
p = 2 by default
```

Lengths are synthetic millimetres and 2400 is an arbitrary count scale. Softening prevents
contact singularities. Radius-squared scaling is an area hypothesis. Multiple body
contributions add linearly; real body coupling need not follow that approximation.
At most four body proxies and fourteen electrodes are supported; finite parameter domains
prevent overflow and unbounded body enumeration.
An extended body uses a centre quadrature point (weight 0.4) and +/- offsets on each of
three body axes (weight 0.1 each). Extent and yaw deliberately challenge a point inverse.

Cross-coupling adds `c M s`, where off-diagonal `M` is proportional to
`exp(-electrode_distance / coupling_length)` with rows normalized to one. Default `c=0.02`,
coupling length 70 mm. A common-mode term adds `0.015 * mean(s)` to every channel.

The simulator adds per-channel gain, signed polarity, baseline, linear drift, independent
baseline random walks, independent Gaussian noise and correlated common noise. Counts clip
into a chosen synthetic range; clipping invalidates the channel. Defaults: baseline 50,000,
noise standard deviations 8 independent + 4 common counts, drift 0.8 counts/s and random walk
0.2 counts/sqrt(s). Seeds make complete sequences repeatable. No count limit is labelled a
measured S3 limit.

`FieldSimulator.frame()` returns a raw v0.1 record and a **separate** truth record containing
body coordinates, true baseline, clean field, gains and injected faults. Truth never replaces
raw counts. Dropped frames advance sequence numbers. Invalid/stuck/clipped cases stay
observable; a stuck channel may intentionally remain marked valid to challenge diagnosis.

## Geometry experiments

| Name | Layout | Question |
| --- | --- | --- |
| `field1` | One pad | Can amplitude alone be musically useful? |
| `field7` | Centre + 70 mm hexagonal ring | Principal relative field controller |
| `linear7` | Seven pads at 35 mm pitch | Which off-axis ambiguities remain? |
| `field3d` | Four corners on two heights | Does a second plane improve Z conditioning? |
| `opposed6` | Side/base/top pairs | Does directional diversity improve observability? |
| `tetra4` | Three base vertices + upper vertex | Can fewer non-coplanar pads outperform more planar pads? |
| `dual10` | Two configurable five-pad groups | When do group controls become cross-coupled? |
| `field13` | 4×3 grid + displaced reference | Which channels add useful redundancy? |

Factories expose explicit positions, radii, provisional GPIOs and groups with
`board_pinout_verified=false`. FIELD-13 uses GPIO1,2,4..14 unshielded. Shield use reserves
GPIO14; GPIO3 requires separate strap/board audit. `audit_pins()` exposes conflicts but cannot
approve a board. Geometry files are neither PCB designs nor spatial-resolution evidence.

## Limits and adversarial cases

A planar radial model gives identical vectors at `(x,y,z)` and `(x,y,-z)`. Positive-Z solver
bounds are an explicit play-volume prior. Unknown body strength, extent and grounding-like
gain can mimic distance. Two-body sums can resemble a one-body field. Smoothness does not
establish accuracy. Hold out complete trajectories, seeds, gains, shapes and environments.

Optional sequential channel skew evaluates a moving proxy at different offsets ending at
the frame timestamp. `scan_span_us` reports that synthetic span. Chosen skew values do not
measure S3 timing. Shield modes `passive` and `driven` apply explicit signal/noise factors,
including factors that reduce useful signal. They do not solve shield voltage, loading,
phase or stability. They answer "what if these factors changed?", not "does shielding work?"
The firmware does not enable a shield output.

## Calibration authority

`BaselineCalibrator` uses a median of 32 consecutive valid **externally verified idle**
frames, with noise estimated as `1.4826 * median absolute deviation` and a configurable
floor. Robust estimation does not prove an operator's idle assertion. Startup with a hand
and no idle authority remains `calibration_required`.

Ordinary interaction never changes baseline. Slow exponential adaptation requires verified
idle and absence of strong response, timestamp gaps or a latched baseline shift. A 60-second
stationary-hand fixture verifies baseline stays unchanged. The tradeoff is explicit: this
cannot also track arbitrary unobserved environmental drift. Long performances may require
an acknowledged hands-away recalibration.

Presence has entry/release hysteresis (default 5/3 noise standard deviations). Signed deltas
remain separate; musical signals are nonnegative, normalized, deadbanded and validity-masked.
Large coherent excursions during verified idle latch a shift flag and suppress derived
signal until explicit recalibration. During unverified interaction a similar excursion may
be a close hand, so it is not labelled proven environmental change.

Exactly repeated counts yield `stuck_channel_suspect` only when other channels vary.
Quantization can cause repeats, so this flag does not fabricate confirmed failure.
Zero/saturated counts, invalid channels and timestamp gaps remain explicit. A gap releases
active output for reacquisition. Calibration snapshots are derived metadata, never raw edits.
They preserve the count-domain noise standard deviation as `noise_sigma` (`noise` remains
a compatibility alias). Metadata bounds prevent a corrupted baseline or normalization gain
from producing infinite control values: baselines/noise stay within the configured count
range, gain is at most 1e6 and the noise floor is at least 1e-6 counts. These are numerical
limits, not measured sensor properties. Rejected frames do not advance calibration time.

## Reproduction

```bash
python -m pip install -e '.[test]'
python -m pytest tests/test_model.py tests/test_calibration.py -q
```

Public APIs: `geometry`, `Hand`, `ModelConfig`, `NoiseConfig`, `FieldModel`, `FieldSimulator`,
`trajectory`, `BaselineCalibrator`. Physical replay may use an independently verified
calibration. Synthetic truth must never be a hidden estimator input.
