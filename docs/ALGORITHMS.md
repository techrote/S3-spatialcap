# Spatial inference and instrument research

## Observables
For electrode i, raw r_i, idle baseline b_i, verified polarity p_i (+1/-1), gain g_i > 0: s_i = max(0, g_i p_i (r_i - b_i)). Preserve signed delta separately. Estimate baselines during verified idle, freeze or slow adaptation during presence; test startup with a hand already present, long holds, thermal drift and unplug/reconnect. Compare median/MAD, low-pass, adaptive filters and hysteresis; report phase delay and saturation. Guard zero total strength and invalid channels. Treat an idle frame as no position, not origin.

Total strength P = sum(s_i); normalized vector w_i = s_i/P; centroid c = sum(w_i * electrode_position_i). Centroid is a weighted electrode location, not ground truth for a hand. For planar geometry c_z is identically zero. Height estimation may depend on amplitude and spatial dispersion, which are confounded by hand size, orientation, grounding and position. Estimate Z only from calibration plus held-out evaluation; report confidence and abstain when unsupported. Other features: weighted covariance, gradients, asymmetry, dominant channel, temporal derivatives with timestamp, energy and circular trajectory; evaluate whether useful under drift.

## Independent computational experiments
- Use synthetic point/extended-hand coupling models as hypotheses, not physical predictions. Vary common-mode coupling, sensor gains, baseline offsets, correlated noise, electrode geometry, distance, clipping, hand size and multiple sources. Compare geometry Jacobian rank, singular values and conditioning across a volume; identify ambiguous observations and adversarial cases.
- Compare direct-vector mapping, simple centroid/strength, calibrated lookup/interpolation, regularized nonlinear regression and optional compact ML. Keep train/validation sessions and participants disjoint where data allows; report MAE, P95, failure/abstention and runtime costs. Do not train solely on a toy inverse-square model and claim real tracking.
- Two hands are not generally identifiable from self-capacitance sums; evaluate spatial isolation, coupling and alternative models before offering separate coordinates.
- Use raw and derived control rates separately. Smooth control values at audio rate if synthesizing, with a safe stale-frame timeout and release behavior; never block audio on sensor I/O.

## Instrument candidates
| Specimen | Mapping |
| --- | --- |
| VECTOR-CHOIR | Electrode amplitudes excite individual oscillator/resonator voices; no coordinates |
| FIELD-THEREMIN | Relative X -> pitch, strength -> amplitude, relative Y -> timbre, explicit presence/release |
| FIELD-GRANULAR | Field distribution -> grain density/spread, velocity -> excitation, hand exit -> release |
| FIELD-MORPH | Normalized vector -> multi-axis spectral/parameter interpolation |
| DUAL-RESONATOR | Independent left/right field control if separable; otherwise one coupled field |
| USB-EXPRESSION | Native USB MIDI CC/pitch bend; MPE only with explicit channel/note lifecycle, mapping and host qualification |
| FIELD-OSC | Optional network control with timestamps, drop/stale behavior and interoperability documentation |

Standalone audio needs an identified output path (e.g. I2S DAC/amp); S3 has no built-in analog DAC. Keep USB CDC diagnostics and USB MIDI/audio descriptors explicit; distinguish USB Serial/JTAG from native USB-OTG device mode and check board routing. No assumption that every specimen supports USB audio, wireless or CYD. Compare interference with sensor acquisition while MIDI/audio/Wi-Fi run.

## Evaluation
Physical performance: jitter, latency, false triggers, control continuity, playable region, controllability and subjective performer observations. Test loss-of-signal and reconnect, held notes, MIDI all-notes-off/panic, clipping and unintended parameter jumps. Preserve negative results.
