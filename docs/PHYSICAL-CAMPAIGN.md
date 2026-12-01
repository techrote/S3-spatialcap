# First physical campaign: hypotheses, evidence and prepared tools

**Status: NOT RUN.** The mission has no ESP32-S3, electrodes or independent physical
reference. This document is an executable preparation kit. All distances, pad sizes,
durations and success criteria below are proposed experimental inputs. None establishes
sensing range, physical noise, timing, accuracy, grounding behaviour or musical feel.

Start with [HARDWARE.md](HARDWARE.md), [MEASUREMENT.md](MEASUREMENT.md), the
[acquisition specimen](../firmware/acquisition/README.md) and the exact board's vendor
documentation. The acquisition builds are cloud evidence. Their pin assignments remain
provisional until the actual board and connected circuitry are checked.

## Generate the kit

```bash
python -m pip install -e '.[test,capture]'
python -m spatialcap.campaign plan campaign-not-run
```

The command creates a new directory and refuses an existing destination:

| File | Purpose |
| --- | --- |
| `plan.json` | Eleven hypotheses with dependencies, independent variables, measurements, possible outcomes and interpretations |
| `runs.csv` | Condition levels and three proposed repeats, all marked NOT RUN |
| `manifests/*.json` | Eight incomplete geometry/session templates; board and geometry pin approval remain false |
| `labels.csv` | Empty, hash-bound independent-label contract |
| `grid_points.csv` | 27 proposed training poses and 12 off-grid validation poses in a separate session group |

The templates deliberately contain no raw hash, frame count, baseline observation or
completed calibration. Replace the session ID, firmware identity, actual board, pin map,
electrode dimensions, wires, insulation, power/host connections and environment. The
placeholder firmware SHA will not pass capture identity matching. Do not flip an audit
flag merely to make a template look complete. Record the actual review and its result.
Keep the generated files as the unexecuted plan. Make a run-specific copy for capture,
remove its planning-only `template_only` and top-level `status` fields, and fill its actual
identity/configuration. The capture tool records its own complete/incomplete status;
that status is not a declaration that a physical hypothesis passed.

Keep unavailable conditions NOT RUN. The kit does not implement isolated battery logging,
radio stress, physical ground truth, active electronics or shield drive. For example, a
USB-connected logger can change the electrical condition of a nominal battery test; that
condition is only meaningful when its complete connection topology is recorded.

## P0 — FIELD-1 establishes the measurement

**Dependency:** actual board/pin audit, stable boot and repeatable raw acquisition.

| Hypothesis | Independent variable | Measurement | Possible outcome and interpretation |
| --- | --- | --- | --- |
| A connected insulated electrode changes loading | Bare input versus one fixed disc | At least 30 s of raw counts, validity and timestamp gaps | A median shift establishes a loading response; unstable or invalid acquisition blocks later phases |
| Slow environmental change differs from short-window noise | Elapsed time, with setup fixed | Five-minute idle capture and robust drift estimate | Slow drift informs recalibration cadence; abrupt steps require investigation and explicit new calibration |
| Larger pads alter both signal and nuisance response | 15/30/50/80 mm disc diameter, one change per run | Separate idle and independently positioned dwell trials | Improved counts alone are insufficient; compare false alarms, detections and repeatability |
| Presence is separable at some tested poses | Proposed 10/20/50/100/200 mm pad-to-hand distances | Five-second dwells, at least three approaches/recedes, separate training idle and held-out idle | Success at a point supports that tested condition only; misses and false alarms remain reportable results |
| The complete connection arrangement matters | Approved host/power configurations | Matched idle and known-pose trials, all cables and logging paths recorded | A change constrains deployment assumptions; it does not identify a universal grounding rule |

Keep the hand, support and cables mechanically separate. Use an independently measured
reference such as a nonconductive jig, ruler and synchronized video, and record pose and
timing uncertainty. A conductive phantom is a separate comparison with specified boundary
conditions, not a verified substitute for a person. Record hand orientation and a
non-identifying hand/body descriptor. Avoid unneeded personal data.

Do not connect participants to protective earth, mains or external driven signals. The
native-input baseline uses low-voltage insulated electrodes and the documented series
resistor/wiring guidance. Protection and shield questions remain explicit hardware work.

## P1 — FIELD-7 preserves the array

**Dependency:** FIELD-1 acquisition and response are sufficiently repeatable to interpret.

The primary hypothesis is that lateral movement changes relative channel proportions
beyond a common change in total strength. Use left-right and front-back sweeps, a circle,
and stationary holds. Keep all seven raw counts, acquisition order and scan spans. Extract
strength, normalized vector, gradient, centroid, spread and confidence separately. A scan
is sequential; do not describe seven values as simultaneous hand measurements.

If proportions are stable while total strength changes, FIELD-7 may offer less independent
spatial information than the geometry suggests. That is a useful result: compare direct
field synthesis against coordinate control instead of forcing an XYZ estimate.

Test one digital activity source at a time against a quiet baseline when that activity is
actually implemented. Distinguish altered raw variation from longer acquisition gaps or
transport drops. Preserve adverse cases and failed runs. Repeat a long stationary hand
hold to check that a baseline policy does not gradually erase the performer.

## P2 — Calibration must survive independent validation

**Dependency:** usable FIELD-7 raw data and an independent position reference.

The hypothesis is that a calibrated estimator generalizes beyond the poses and nuisance
conditions used to fit it. The generated grid proposes training positions at x/y
-70, 0 and 70 mm, z 20, 60 and 100 mm; validation uses offset x/y positions and different
heights in a separately captured session. These are reference locations, not claims that
the device can detect a hand there.

Compare centroid, LUT, ridge, nonlinear-model and manifold approaches as appropriate to
their assumptions. The bundled synthetic nonlinear kernel is not a measured transfer
function and must not be silently used as physical calibration. Reserve complete sessions,
trajectories, orientations and relevant environmental conditions. Adjacent frames from
one dwell are strongly related and are not independent validation trials.

Report per-axis errors, P50/P95 Euclidean errors where independent positions exist,
coverage, abstention and out-of-calibration failures. Propagate reference uncertainty.
Also evaluate useful direct-vector controls without assigning physical coordinates.
The campaign analyzer below evaluates presence detection; it does not calculate XYZ
accuracy from the optional position columns or manufacture a learned physical model.

## P3 — Music tests a different hypothesis

**Dependency:** stable field controls. P2 is necessary for coordinate claims, not for
playing a coordinate-free instrument.

Compare direct electrode, vector theremin, field resonator, orbital hand, spatial swarm
and gesture memory mappings. Counterbalance order and give comparable familiarization
time. Ask for specific repeatable tasks: sustained level, deliberate articulation,
approach/recede, lateral movement, a repeated phrase and free exploration.

Record the raw vector, calibration epochs, derived controls and MIDI/audio configuration.
Use separate performer notes for controllability, effort, surprise and preference.
Interesting unstable textures may be musically valuable despite poor positional
accuracy. A smooth display can still feel unresponsive. Neither judgment is established
by offline renders. End-to-end timing requires an independent physical reference; device
timestamps and generated MIDI events alone do not measure it.

## P4 — Change geometry to answer a demonstrated deficit

**Dependency:** an understood P0/P1 baseline and a specific question.

For non-coplanar layouts, test whether new electrode directions improve held-out height
discrimination under matched gain/orientation changes. Compare FIELD-3D, opposed plates
and tetrahedral layouts with FIELD-7 and channel subsets. For FIELD-13, measure whether
extra channels add useful information or mainly acquisition and calibration cost. The
displaced reference pad remains a sensor; it is not presumed hand-immune.

For FIELD-DUAL, vary group separation, hold one hand while moving the other, reverse the
roles, then cross. Measure group interference before attempting body identity or two-hand
XYZ. Independent group controls may remain useful even when localization is ambiguous.

Only after native sensing is characterized should a separate shield or active-field
proposal be considered. State the information deficit, timing/loading/stability questions
and comparative measurement needed. No generated plan enables a driven shield or makes
an active circuit mandatory.

## Capture and analyze without changing raw evidence

After editing a manifest to match the actual setup and flashing the selected candidate,
open capture and reset the device so its identity precedes raw frames. Example command
structure, with a real port and reviewed manifest substituted:

```bash
spatialcap capture captures/p0-run-001 --manifest campaign-not-run/manifests/field1.json --port COM7 --seconds 30 --baud 921600
spatialcap inspect captures/p0-run-001
python -m spatialcap.campaign analyze captures/p0-run-001 --output reports/p0-run-001.json
```

Create the output parent directory first. Reports must be new files outside the immutable
session. Capture preserves wire bytes, tagged device/status records and original raw lines.
Analysis verifies the raw SHA256, schema, monotonic sequence/time and completed frame count.
It handles up to 250,000 frames, preserving invalid samples and reporting their counts.
Longer experiments should use explicitly separated captures with their own configuration.

Per-channel statistics include median, 5th/95th percentiles, scaled median absolute
deviation, short-lag variation and a robust drift slope. The slope is the median of
pairwise slopes between up to sixteen temporal-bin medians. Detrended variation is
reported separately. Short-lag scale uses consecutive sequence numbers and divides the
scaled difference MAD by sqrt(2); interpreting it as single-sample noise additionally
assumes stationary independent noise. Correlation and movement invalidate that shortcut.

Without labels the report calls these **whole-recording variations**. It cannot separate
hand movement from environmental drift or physical noise. Labelled idle intervals restrict
the descriptive statistics, but the script cannot prove the operator's empty-field claim.
Zero and uint32-limit counts are reported as count endpoints, not an inferred S3 clipping
threshold. Frame rate comes from recorded device time, and is never called musical latency.

## Independent labels and a frozen detection test

Copy the completed capture's `raw_sha256` into every row of the separate label CSV. Use one
contiguous interval per unique trial ID. `seq_start` and `seq_end` are inclusive raw sequence
numbers. Allowed splits are `train_idle`, `test_idle` and `test_present`; intervals cannot
overlap. Training and test trials are distinct even when captured in one fixed-configuration
session. This tool's detector evaluation is within-session; transfer between sessions is a
separate experiment, not an implied result.

Record `independent_ground_truth` as `true` or `false`, the reference method and conservative
`label_time_uncertainty_us`. The analyzer trims that uncertainty from both interval edges;
if no usable interval remains, it abstains. Optional distance and x/y/z columns must contain
finite measured values with their method documented. Do not copy a solver's estimate into
the independent truth columns.

```bash
python -m spatialcap.campaign analyze captures/p0-run-001 --labels campaign-not-run/labels.csv --output reports/p0-detection.json
```

At least 32 complete training-idle frames establish per-channel median baseline and
`max(1 count, 1.4826 MAD)` noise scale. The frame score is the largest signed standardized
channel response. The fixed threshold is the larger of five standard deviations and the
training-idle 99th percentile, with a strict greater-than decision. Test data never changes
that baseline, scale or threshold. This is an explicit research detector, not the musical
pipeline's hysteretic presence state machine.

The report includes held-out false-positive and detection fractions, per-trial counts,
invalid-frame abstention and summaries at each tested distance. Examine coverage before
interpreting conditional detection. No binomial confidence interval treats every frame as
an independent repeat. Prespecify an acceptance target, such as at least 95% detections and
at most 1% idle frame positives, but also evaluate trial-to-trial variation, event duration,
false activations during long idle periods and enough independent repeats for uncertainty.
Three planned repeats are an initial engineering screen, not statistical proof.

Physical-reference eligibility requires a manifest declaring physical input and all
held-out trials declaring an independent reference. Those declarations are not authenticated
by software. Synthetic/replay data remain explicitly labelled. The script never emits an
automatic continuous sensing-range or positional-accuracy claim, even when one distant
pose happens to succeed. Raw files, labels, metadata, reference uncertainty and failed
trials remain the evidence needed for a later qualified conclusion.

## Campaign exit package

Preserve firmware/build identity, actual wiring and geometry, environment and connection
topology, immutable raw and wire files with hashes, calibration epochs, independent labels,
analysis commands, reports and failure notes. State which hypotheses were supported,
contradicted or unresolved. Keep every unexecuted physical item NOT RUN. A result that
native sensing supports a useful direct-vector instrument but weak XYZ reconstruction is
a valid outcome of this campaign.
