# S3 SpatialCap

**Multidimensional electric-field musical instruments using the ESP32-S3.**

SpatialCap explores how arrays of native capacitive sensing electrodes can provide continuous, contactless, spatially expressive control: a programmable extension of the theremin concept. It is a laboratory for multiple working hardware and firmware interpretations, not a mandate to build one universal platform.

## Programme

| Lane | Experiment |
| --- | --- |
| FIELD-1 | Single-electrode range, noise, latency and grounding characterisation |
| FIELD-7 | Seven-electrode planar hexagon with centre electrode |
| FIELD-3D | Rods, plates and non-coplanar geometries defining a play volume |
| FIELD-DUAL | Separate left/right-hand fields; compare isolation and coupling |
| FIELD-13 | High-channel-count spatial field imaging with optional driven shield |
| FIELD-ACTIVE | Comparative active-field or specialist front-end experiments, only after native baseline |
| FIELD-MUSIC | Direct field synthesis, USB MIDI/MPE, and independent DAW/standalone instruments |
| FIELD-NET | Optional OSC, ESP-NOW and distributed electrodes; not required for standalone operation |

## First physical build

One ESP32-S3 board with seven accessible touch-capable GPIOs (provisional GPIO4–10), seven separate insulated foil electrodes, and one 510-ohm series resistor per channel near the chip. A single electrode is sufficient for the first measurement. Begin with small pads and compare larger 30–50 mm experimental electrodes at 60–80 mm spacing. Record the actual board pinout before wiring. Never drive a sensing electrode from an external voltage source.

The S3 exposes TOUCH1–14 on GPIO1–14 at chip level; actual board access varies. GPIO14 can be allocated to a driven shield instead of sensing; GPIO3 is a strapping pin and needs explicit boot-state consideration. This is self-capacitance sensing, not a conventional RF antenna array or a guaranteed absolute hand tracker.

## Development principles

- Preserve raw, timestamped measurements and exact acquisition configuration before filtering or mapping.
- Compare geometry, acquisition, signal processing and musical mapping separately; retain negative results.
- Treat X/Y centroids, field strength, gradients, dispersion and motion as expressive observables. Calibrated Z, orientation and multiple hands are experimental inference, not guaranteed outputs.
- Native S3 sensing first. Optional external electronics, wireless clusters and cross-project integration are independent branches of inquiry.
- Keep host replay and synthetic fixtures distinct from physical evidence. Builds and synthetic tests never prove sensing range or hardware latency.
- Develop several playable instruments, including direct electrode-vector synthesis without coordinate reconstruction.
- Publish reproducible firmware, wiring, host tools, session evidence, and explicit qualification dispositions.

## Project documentation

- [Research charter and roadmap](docs/ROADMAP.md)
- [Electrode experiments and wiring](docs/HARDWARE.md)
- [Acquisition, calibration and evidence contract](docs/MEASUREMENT.md)
- [Spatial inference and musical instruments](docs/ALGORITHMS.md)
- [Technical reference register](docs/REFERENCES.md)
- [Development instructions](AGENTS.md)
- [Implementation backlog](https://github.com/techrote/S3-spatialcap/issues)

## Starting status

Programme setup only. No physical range, positioning accuracy, frame rate, firmware build or musical usability has yet been established. Initial numerical values are test points or engineering targets, not measured specifications.

## Adjacent projects

[USBaudio-ESP32S3](https://github.com/techrote/USBaudio-ESP32S3), [FM-1-VIBEWARE](https://github.com/techrote/FM-1-VIBEWARE), [cyd-SYNTH-VIBEWARE](https://github.com/techrote/cyd-SYNTH-VIBEWARE), [FM-1-CYDaux](https://github.com/techrote/FM-1-CYDaux), [MachineHumanAudioCybersemiotics](https://github.com/techrote/MachineHumanAudioCybersemiotics). Reuse useful evidence and interoperable control formats, without requiring those projects as dependencies.
