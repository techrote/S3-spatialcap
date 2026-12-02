# EXPRESSIVE-INSTRUMENTS-002 — synthetic musical specimen

Draft/HOLD. Stacked on FIELD-INSTRUMENT-001 at 97fa8d66813228378ec9e44dbe6ed0547987e43b. All acquisition, USB MIDI, recording and physical gates remain unchanged. This independent FIELD-7 browser specimen uses dimensionless baseline-subtracted synthetic responses, not acquisition counts or physically calibrated XYZ. The original lab remains accessible at the root.

## Play and compare

Open the original local server and navigate to /expressive/ (or serve host/web with Python's loopback HTTP server). Enable audio, choose a mode, and move the pointer over the electrode array. Select manual source A/B, height and presence, or the orbit/dual presets. The controls compare normalized vector, absolute response, relative contrast, centroid proxy and hybrid mapping. Missing electrodes remain marked invalid and contribute no mapped excitation. Quality is a heuristic, never a probability of correct position.

| Instrument | Mechanism | Character control |
|---|---|---|
| Field Choir | Electrode-associated additive spectral voices; adjacent activation shifts formant-like partials | Formant brightness |
| Spatial Resonator | Field onset excites a coupled damped complex-resonator bank | Decay |
| Phase Field | Synchronous phase updates with field-controlled neighbor coupling | Coupling |
| Gesture Loom | Bounded timestamped field tape, cyclic shifted electrode recall mixed with live field | Recall mix |
| Electrode Organism | Energy and finite recoverable resources feed neighboring acoustic entities | Recovery |
| Field Granular | Deterministic generated source grains, bounded 16-grain pool, density and selection derived from field | Grain duration |

Control-rate and audio-rate state are separated; fixed seven-voice arrays, fixed grain pool, 512 tape slots. Empty field gates excitation. Non-increasing timestamps, gaps above 250 ms, insufficient valid channels and malformed frames clear persistent state; lost input watchdog stops synthesis. Explicit panic clears tape, resonators, grains and organism. This gate also means gesture loops require valid heartbeat frames. Field replay uses observed time, and generated WAVs render deterministically from the stored field, not the live AudioContext stream. No physical musical feel or listening claim.

## Evidence

Run node host/web/expressive/test.mjs from the repository root. The gallery generator creates 12 24-kHz stereo PCM WAVs from the same two-source fixture: each instrument with vector and centroid proxy mappings. Its JSON records exact source, hashes, headroom, RMS and matched fault comparisons. The original note-oriented modes retain MIDI examples; these continuous engines have no new MIDI export because there is no unambiguous note identity. The offline browser workbench is not a hardware acquisition client.

Physical S3 sensing, grounding, range, accuracy, two-hand separation, latency, USB timing, acoustic output and listening remain NOT RUN. No flashing. No mainline merge. See the predecessor physical campaign and inference audit. 

## Packaging and embedded candidate

The existing host qualification invokes tools/package_expressive.py in CI, yielding SpatialCap-Expressive-Instruments-002.zip alongside the predecessor witness. Package generation verifies each file hash after extraction and runs both original and new browser-core checks from the extracted tree. Native Phase Field is a C99 float numerical specimen; on Linux the package builds a native host witness, renders the same field trace and compares PCM with the browser reference. Windows native compiler and ESP32-S3 target cross-build are not assumed. No SDK or board assignment changes.
