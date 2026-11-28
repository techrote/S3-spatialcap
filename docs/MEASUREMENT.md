# Acquisition and evidence

## Acquisition baseline
Start with ESP-IDF v5.5-family new capacitive-touch driver (pin an exact supported patch and toolchain in the first firmware PR; other SDKs may be compared). Read raw channel measurements, optionally smooth/benchmark data, and independently compare hardware proximity accumulation (limited channels; verify SDK/SoC constraints) with software accumulation. Native S3 touch values generally increase with touch; verify actual response polarity/configuration. Do not equate raw counts, proximity-accumulated counts and capacitance in farads. A sequential scan is not simultaneous. Use scan completion or one-shot semantics to avoid mixing frames; capture scan time/skew where possible, and flag if coherence cannot be established. Avoid logging in ISR; bounded queues and explicit drop counters. Capture device monotonic time, not host receipt alone.

## Interchange v0.1
Proposed newline-delimited JSON over serial, plus a sidecar session manifest. Transport and firmware internal implementation remain independent. Schema: schemas/frame-v0.1.schema.json. A session defines ordered channels and physical geometry; frames carry seq, t_us, raw (unsigned counts in manifest order), valid flags, optional scan span, cumulative drop count and optional separately typed smoothed/benchmark/proximity data in later schema revisions. No fake simultaneous sample times. Strict host tools check length, monotonic sequence/time, validity, gaps and version. Capture wire format may be binary for speed, but include a reproducible conversion and provenance. Do not discard invalid frames silently.

Session manifest: session_id, evidence_class (physical/synthetic/replay), firmware SHA, SDK/toolchain, board/module, pin map, electrode dimensions/coordinates/wires/resistors, shield and power/ground topology, scan and filter settings, units/timebase, environment, operator/phantom descriptor (non-identifying), calibration ID, raw file SHA256 and ground-truth method. Preserve configuration changes as new sessions. Synthetic data must not be labelled measured. Coordinates use millimetres, right-handed x/y with +z above the plane. Record labels separately with their timing uncertainty.

## Protocol
1. Record board, electrode, electrical and acquisition configuration. Verify actual pin safety and stable boot.
2. Record >=30 s idle, then repeat with USB/radio/audio activity; also record >=5 min idle drift where practical.
3. Record contact, 10/20/50/100/200 mm distance points (as practical, no assumed detectability), 5 s dwell, at least 3 approaches and recedes per point; log position/orientation, power and reference conditions.
4. Use a grid across the array at multiple heights and trajectories (sweep, diagonal, circle, hover, exit); reserve complete sessions/trajectories for validation.
5. For each geometry repeat representative cases with different hands and ground coupling; compare phantom separately. For two hands hold one still while moving the other and vice versa.
6. Report raw counts and distributions, idle median/MAD, signed delta, robust SNR (define formula and treatment of zero noise), clipping, drift, repeatability/hysteresis, cross-channel covariance, frame rates/gaps and dropped frames. For latency distinguish scan/processing/transport from end-to-end measured with an independent timing reference. Report uncertainty and misses.
7. Define detection threshold from separate idle data, then report held-out false alarms, detection probability and range at that criterion. Example target: >=95% detections with <=1% idle frames above threshold; report correlated events/durations separately. No distance claim without test method and confidence.
8. Report estimator errors by axis, P50/P95 Euclidean error, coverage, abstention, calibration burden and out-of-distribution failures. Use independent ground truth; do not infer accuracy from smoothness.

## Acceptance evidence
Build/test logs and firmware SHA, schematic/pin table, actual configuration, raw+manifest, replay command, plots and limitations. Physical missing = NOT RUN. A failed target is valid research. Keep baseline and adverse cases, not only successful demonstrations.
