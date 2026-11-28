# Research charter and roadmap

## Objective
Build a population of low-cost electric-field musical instruments from ESP32-S3 native touch sensing, exploring continuous proximity, direct contact, multidimensional gestures, field interactions and synthesis. The main scientific question is which observables are repeatable and useful over which play volumes, not whether every implementation can claim Cartesian tracking.

## Workstreams
| Lane | Implementation and outcome |
| --- | --- |
| ACQ-001 | Minimal native acquisition, timestamping, raw USB serial recording, reproducible build and physical diagnostic |
| FIELD-1 | One electrode, comparative shapes/sizes, range/noise/grounding baseline |
| FIELD-7 | Hexagonal planar array, seven-channel frame acquisition, direct field control and approximate XY |
| FIELD-3D | Non-coplanar rods and pads; compare volumetric sensitivity and conditioning |
| FIELD-DUAL | Two separated five-electrode clusters; test two-hand cross-coupling and ambiguity |
| FIELD-13 | Up to 13 electrodes plus driven shield; compare lower-channel-count and unshielded cases |
| COMPUTE | Synthetic modelling, sensitivity/Jacobian conditioning, calibration, replay, signal and gesture inference |
| FIELD-MUSIC | Standalone instruments and native USB MIDI; direct vector and coordinate mappings |
| FIELD-NET | Optional OSC/ESP-NOW control and distributed independent nodes |
| FIELD-ACTIVE | Optional comparison against dedicated active field sensing or guarded external circuitry; no native-range equivalence claim |

## Qualification milestones
- M0: repository, definitions, references, schema, test protocol.
- M1: pinned SDK builds; logger and replay work; one-channel physical traces accepted. No minimum range assertion.
- M2: physical FIELD-7 sweep; compare X/Y relative-position baseline and strength; characterize acquisition rate and jitter.
- M3: compare planar, volumetric, dual and dense geometries with the same evidence template. Document degeneracies and negative results.
- M4: at least two contrasting playable mappings, one not requiring position reconstruction; physical musical evaluation with recorded latency and false activation.
- M5: independent USB MIDI/DAW and optional wireless/standalone specimens; measure coexistence with audio/radio.
- M6: investigate external active-field methods only if useful, and compare with the native baseline.

M1 measurement gates M2 hardware claims, not parallel host-side research or instrument prototyping. M2 gates calibrated geometry comparisons. Later stages can run concurrently; no mandatory merged runtime. Default candidate targets (not proven): >=100 complete field frames/s, report p95 frame gap, <=30 ms p95 end-to-end gesture-to-control latency as a musical goal; report achievable performance even if targets fail. Initial near-field tests at contact, 10, 20, 50, 100 and 200 mm, extending only if measurable. Repeat at least three independent runs and held-out trajectories; quantify drift and uncertainty.

## Deliverables
Firmware specimens in firmware/<lane>/, independent host tools in host/, layouts and BOM under hardware/, immutable session manifests and small representative traces in evidence/ (large logs via artifacts), tests adjacent to code. Each specimen includes its own README and reproducible build/flash instructions. Use source revision + config hash for evidence; keep synthetic traces labelled. CI build + deterministic tests are required before software acceptance; physical owner tests required for hardware/feel acceptance.

## Research philosophy
Keep multiple replaceable and semi-interoperable implementations. Common interchange is an affordance, not a platform requirement. Compare raw field control, calibrated spatial control and gesture control. Prefer simple physical assembly and useful instruments over architectural generalisation.
