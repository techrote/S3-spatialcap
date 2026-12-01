# FIELD-INSTRUMENT-RENAISSANCE-001 — qualification and research

**2026-12-01 · Draft/HOLD · Cloud execution only.**

SpatialCap now has a software path from raw vectors to six musical instruments, native S3 acquisition and USB MIDI candidates, competing inference, replay, comparative research and a prepared physical campaign. Coordinate reconstruction is optional throughout. Strong matched-model fits coexist with exact ambiguities and confidently wrong fits; direct vector control remains a deliberate instrument choice.

## Delivery and operation

Start with the [README](../README.md) for installation, browser play, synthetic capture, replay, WAV/MIDI generation and firmware build commands. The [instrument guide](INSTRUMENTS.md) defines six distinct musical structures: Vector Theremin, Field Resonator, Orbital Hand, Spatial Swarm, Gesture Memory and Direct Electrode. Direct Electrode's audio is tested to remain unchanged when coordinates/confidence change while its vector stays fixed. Field Resonator also consumes the vector directly.

The host includes eight geometries, calibration/fault handling, five filters, five inference families, interpretable gestures, MPE and strict immutable recording. Native targets use static queues/tasks, timestamps, validity and explicit drops. Sequential scans are never called simultaneous measurements. The native MIDI target uses USB OTG for MIDI only and UART0 for raw evidence, with explicit empty-field calibration, frozen baseline, bounded expression and stale/panic/reconnect behavior.

Browser and Python model/DSP implementations are deliberately separate. The [adjacent-project intake](ADJACENT-REPOSITORIES.md) records that boundary and read-only inspection of all five requested repositories at exact SHAs. None became a mandatory dependency.

## Qualification

**All eight jobs in [run 46552489864](https://github.com/techrote/S3-spatialcap/actions/runs/46552489864) passed** for published implementation `9faa97fac839a6e8d52cfed625c9d2e74d98a35f`, tree `400dc707fef1b144b7cbeb6c44a6cc6d86378456`. That tree exactly matches locally tested commit `99997999fb864646187cf3daa9252cd1586502b0`. The [qualification record](../evidence/renaissance-001/qualification.json) retains job IDs, source identities, hashes and effective configuration.

| Gate | Verified result |
| --- | --- |
| Local integrated Python | 278 passed; no skips |
| Hosted Linux Python | 278 passed |
| Hosted Windows Python | 277 passed; one platform-specific sanitizer gate skipped; it passed on Linux |
| Browser core | 17 checks passed |
| Chromium 141.0.7390.37 | UI, AudioWorklet, capture/replay, tamper rejection and mobile checks passed |
| Firefox 142.0.1 | Same checks passed using the virtual PulseAudio sink |
| FIELD-1 UART | ESP32-S3 cross-build passed; application binary 172,336 bytes |
| FIELD-7 UART | ESP32-S3 cross-build passed; application binary 172,352 bytes |
| FIELD-13 UART | ESP32-S3 cross-build passed; application binary 172,352 bytes |
| FIELD-7 USB Serial/JTAG | ESP32-S3 cross-build passed; application binary 172,032 bytes |
| Native USB MIDI | ESP32-S3 cross-build passed; application binary 222,416 bytes |
| End-to-end host witness | 300 synthetic raw frames, six finite nonzero stereo WAVs and 667 MIDI events |

All eight artifact ZIPs passed integrity and published-SHA256 checks. The raw browser capture hash was also verified. The source-controlled native dependency lock preserves the component graph actually compiled: ESP-IDF 5.5.2, esp_tinyusb 2.0.1 and tinyusb 0.21.0~6. The [host witness](../evidence/renaissance-001/host-witness.json) records audio/MIDI hashes and the final research aggregate comes from this published-source CI run.

Earlier checkpoints remain source-specific:

- [Run 46549315140](https://github.com/techrote/S3-spatialcap/actions/runs/46549315140): Linux/Windows host and four acquisition profiles passed at `c632ca6a8f84bd675cbfdd65b2c0fb0facbd2a4d`.
- [Run 46550721612](https://github.com/techrote/S3-spatialcap/actions/runs/46550721612): host, four acquisition profiles and native MIDI passed at `a04fc98c4b224318c55135e286ba19c9a6a9324f`. Native MIDI binary: 222,176 bytes at that revision.
- The second run's browser installation failed because Ubuntu latest had advanced beyond Playwright 1.56.1 support. Browser CI now pins Ubuntu 24.04 and still requires Chromium and Firefox. A virtual PulseAudio sink qualifies API execution only.

Build manifests verify effective SDK/Kconfig, target, Xtensa ELF and embedded source SHA. CI artifacts retain binaries, configuration, locks and hashes. Their names may use GitHub's merge SHA; internal manifests record the actual checked-out head. Portable C is tested with address/undefined-behavior sanitizers and host-equation parity. LeakSanitizer is disabled in the ptraced runtime; the core has no heap allocation.

**Every physical gate remains NOT RUN:** flashing, sensing/range/noise, sample rate, latency, grounding, shielding, XYZ accuracy, two-hand separation, USB enumeration/timing, acoustic output and musical feel.

## Inference results and retained failures

The [full synthetic aggregate](../evidence/renaissance-001/research-results.json) retains model settings, seed, source head, platform, coverage, residuals, errors and host runtimes. Reproduce with `python -m spatialcap evaluate OUTPUT`. Calibration uses 245 clean model rows, with 64 off-grid held-out positions per scenario. These are **model millimetres**, not physical accuracy. Host Python timings are not Xtensa estimates.

| Method | Matched-case accepted / 64 | Median accepted XYZ error | P95 accepted XYZ error |
| --- | ---: | ---: | ---: |
| LUT | 63 | 7.756 | 23.074 |
| Ridge | 60 | 21.432 | 51.513 |
| Nonlinear, fixed gain | 64 | 0.690 | 2.718 |
| Nonlinear, fitted gain | 64 | 1.578 | 8.579 |

Centroid is an electrode-space coordinate; a planar centroid has Z=0. Manifold output has no XYZ interpretation. Position error is not the right measure of their musical usefulness. Fitting gain improves the gain-shift fixture's accepted median model error from 25.902 to 1.152, while increasing flexibility to explain an unexpected source.

The original fitted-gain solver accepted all 64 out-of-volume responses. Convergence, boundary, rank, conditioning and calibration-domain checks reduce that to **6/64**. Those six still have **143.081 median / 162.625 P95 model-mm error**. LUT, ridge and fixed-gain nonlinear reject all 64 in this fixture. This remains incomplete rejection of model mismatch. The [audit](INFERENCE-AUDIT.md) preserves the original failures.

A second audit corrected apparent linear-array full rank from 18/27 to **0/27**: finite-difference truncation had invented a third dimension. Derivative refinement now records numerical discrepancy and applies an explicit rank cutoff. Exact aliases remain: planar above/below reflection, source-label permutation, and two colocated equal sources matching one source at twice the gain. Confidence is heuristic, never a probability of correct XYZ.

## Raw-vector and geometry decisions

With clean positive deltas before noise/thresholding, halving or doubling global gain leaves normalized proportions, centroid and entropy unchanged; strength changes by exactly 0.5 or 2. This supports separating a shape control from an intensity control. It does not establish physical gain immunity. Adding common mode at 25% of the channel mean changes the median normalized-vector L1 distance by 0.0698; declared per-channel gain changes produce 0.1900. Losing one channel produces 0.2354 and a median electrode-centroid shift of 9.799 model mm. Invalid channels therefore reset motion/gesture history instead of masquerading as a fast movement.

Unknown-gain local rank is full at all 27 tested points for FIELD-7, 3D, opposed, tetrahedral, DUAL and 13 layouts, but not FIELD-1 or the linear array. Full local rank is not global uniqueness. Non-coplanarity is not automatically better: FIELD-3D's median condition is 4.679 versus FIELD-7's 4.512 in this specific proxy and sampled volume.

FIELD-13 ablation discards channels from one fixed response, preserving its coupling model:

| Retained subset | Full rank / 27 | Median condition among full-rank points |
| --- | ---: | ---: |
| All 13 | 27 | 2.520 |
| Grid 12, no displaced reference | 27 | 2.766 |
| Distributed 7 | 27 | 4.168 |
| Four corners | 18 | 1724.851 |
| One channel | 0 | unavailable |

Seven distributed channels preserve local model observability here; the additional channels improve this conditioning statistic. That motivates measuring their benefit against scan, calibration, wiring and CPU costs. The reference pad remains an ordinary modeled sensor, never presumed body-immune.

DUAL modeled opposite-group response falls from about 21.4% to 10.9% to 5.9% at separations 150/240/350 model mm. These are not physical isolation values. Group strength, balance and coactivation remain useful control hypotheses even when source count or hand identity is unknowable.

## Calibration, filtering and time budgets

The stationary-hand fixture leaves baseline unchanged through 2,000 synthetic frames; late/early field strength is 1.00194. Startup without externally verified idle remains uncalibrated. An idle baseline step latches recalibration. These choices avoid absorbing a stationary performer but cannot distinguish every unknown environmental change from a body. The idle-drift fixture still produces 11 active frames out of 2,000: defaults do not guarantee a false-alarm rate. Stuck counts are marked suspicious, not diagnosed as proven hardware failure.

At a **synthetic 100 Hz input**, a 0→100 step plus sigma-2 Gaussian noise gives the following with each filter's documented default tuning. The observed stationary input standard deviation is 1.870 units.

| Filter | Stationary output standard deviation | 90% step-response delay | Peak overshoot |
| --- | ---: | ---: | ---: |
| EMA | 0.662 | 90 ms | 0.789 |
| Median | 0.932 | 20 ms | 1.227 |
| One-euro | 0.500 | 30 ms | 0.730 |
| Alpha-beta | 1.182 | 20 ms | 7.485 |
| Kalman | 0.471 | 410 ms | 20.242 |

These are fixture responses, not physical sensing or touch-to-sound latency. Retuning changes the ranking. The one-euro default offers a useful candidate tradeoff here; the constant-velocity trackers expose overshoot/lag that would matter musically. Four input rates are tested; irregular timestamps and invalid/stale reentry have separate regressions.

The 240 acquisition budgets sweep 1/7/10/13 channels, five assumed per-channel scan times, three assumed control costs and 25/50/100/200 Hz targets. At an assumed 500 microseconds/channel plus 500 microseconds control, seven channels require 4 ms before serialization. At 1,000 microseconds/channel, thirteen channels plus that control cost require 13.5 ms and cannot meet a 10 ms period in the no-overlap model. Neither assumption is an S3 measurement. The report separately accounts for 8N1 JSON UART demand and a theoretical audio cycle budget. Only physical timing can replace those inputs.

## Physical campaign and remaining gates

`python -m spatialcap.campaign plan OUTPUT` creates a new unexecuted kit. The [campaign document](PHYSICAL-CAMPAIGN.md) specifies every hypothesis's variable, measurement, outcomes and interpretation:

| Phase | Dependency and question |
| --- | --- |
| P0 FIELD-1 | Board audit, raw baseline/noise/drift, pad size, reference poses and complete power/ground topology |
| P1 FIELD-7 | Preserve sequential raw trajectories; test whether proportions add information beyond strength |
| P2 calibration | Independently labelled positions; separate training and validation sessions/poses; report errors with coverage and reference uncertainty |
| P3 music | Counterbalanced direct-vector/coordinate/trajectory instruments; sustained control, articulation, phrase and exploration tasks |
| P4 geometry | Change geometry, group separation or channel count to resolve a demonstrated deficit |

The analyzer verifies hashes and raw counts, reports robust variation/drift/losses, and optionally evaluates frozen detection thresholds on disjoint labelled trials. Label uncertainty trims trial edges; invalid frames abstain. It does not calculate physical XYZ accuracy or declare range from optional distance columns. Raw captures remain primary; calibration and derived controls are separate artifacts with provenance.

Driven shielding is a conceptual follow-up with explicit timing/load/stability and GPIO14 tradeoffs. ACTIVE must demonstrate extra information sufficient to justify excitation/interface complexity. NET is deferred except for a concrete separated-group experiment with independent clocks, drops and skew accounted for. See [FIELD-EXTENSIONS.md](FIELD-EXTENSIONS.md).

## Mission disposition

All requested implementation lanes have concrete specimens: real acquisition builds, reproducible simulation, FIELD-7 integration, competing inference, raw-vector controls, uncertainty, calibration/filter/gesture work, 3D/DUAL/13 comparisons, six instruments, MIDI/MPE, replay, preserved evidence and physical-test tools. Exactly three concurrent specialist agents worked with the principal on acquisition, inference and instruments. Coherent checkpoints were committed and published to the draft branch; main was not merged.

The remaining scientific answer belongs to hardware. The cloud mission establishes which models and musical mappings can be exercised, what they assume, where they fail and how to collect discriminating evidence. It establishes no physical sensing specification and no claim that a performer will prefer a particular instrument.
