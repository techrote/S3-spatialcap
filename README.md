# S3 SpatialCap

**A software, simulation and ESP32-S3 firmware laboratory for contactless field instruments.**

SpatialCap asks how much expressive information a small array of ordinary self-capacitance electrodes can provide, and what music can emerge from it. The raw electrode vector stays primary. Centroids, gradients, uncertainty, gestures, calibrated model coordinates and coordinate-free synthesis are competing interpretations of that vector.

**Disposition: Draft/HOLD.** This implementation was developed entirely in the cloud. Firmware builds, synthetic tests, generated audio and browser execution are software results. Physical sensing, range, noise, grounding, scan rate, latency, XYZ accuracy, shielding, two-hand separation, real USB timing and instrument feel are **NOT RUN**.

[Mission draft PR](https://github.com/techrote/S3-spatialcap/pull/13) · [Qualification and research report](docs/FIELD-INSTRUMENT-001-FINAL.md) · [Physical campaign](docs/PHYSICAL-CAMPAIGN.md) · [CI runs](https://github.com/techrote/S3-spatialcap/actions/workflows/laboratory.yml)

## EXPRESSIVE-INSTRUMENTS-002

The stacked draft adds six coordinate-free instruments and a separate synthetic FIELD-7 workbench at **http://127.0.0.1:8765/expressive/** after starting the server below. See [the expressive instrument guide](docs/EXPRESSIVE-INSTRUMENTS-002.md). The predecessor and physical gates remain intact.

## Play the host laboratory

Use Python 3.11 or newer from a checkout of this branch:

```sh
git clone --branch renaissance/field-instrument-001 --single-branch https://github.com/techrote/S3-spatialcap.git
cd S3-spatialcap
python -m pip install -e ".[test,capture]"
python -m spatialcap serve --port 8765
```

Open **http://127.0.0.1:8765/** on the machine running the command. Press **Enable sound**, choose an instrument, and move the synthetic hand with the pointer or arrow keys. The height slider changes a model coordinate. Space toggles presence; Escape/Panic releases sound. Autopilot and a second proxy support repeatable exploration. The page shows raw counts, normalized proportions, baseline, trajectory, field observables and a labelled quality heuristic. Capture/import preserves raw recordings and verifies their SHA256 before replay. Audio starts only after a user action.

| Instrument | Musical structure | Principal controls |
| --- | --- | --- |
| **Vector Theremin** | Continuous multidimensional voice | Direction, strength, speed, spread, trajectory and quality |
| **Field Resonator** | Bank of coupled resonant elements | Individual electrode excitation and the field distribution |
| **Orbital Hand** | Persistent virtual orbiters create rhythm and pitch | Movement, direction and field energy |
| **Spatial Swarm** | Bounded interacting agents produce a moving chord | Field attraction, spread, strength and motion |
| **Gesture Memory** | Record, replay, mutate and layer bounded trajectories | Live field plus stored control movement |
| **Direct Electrode** | Coupled oscillator voices follow the vector | Electrode identity, proportion and total strength; no XYZ |

Six portable Python instruments also render stereo WAVs without a DAW. The browser and Python are independent implementations with documented differences; browser-model output is not interchangeable with the quantitative Python forward-model experiments. See the [instrument guide](docs/INSTRUMENTS.md) and [comparison](docs/ADJACENT-REPOSITORIES.md).

## Reproduce the complete FIELD-7 path

Outputs are new directories/files. Commands refuse to overwrite immutable raw sessions. The following uses only synthetic data:

```sh
python -m spatialcap simulate artifacts/field7-raw --geometry field7 --motion circle --seconds 8 --seed 20261201
python -m spatialcap inspect artifacts/field7-raw
python -m spatialcap replay artifacts/field7-raw artifacts/field7-controls --method centroid --filter one_euro
python -m spatialcap render-audio artifacts/field7-controls/controls.ndjson artifacts/direct-electrode.wav --instrument direct-electrode
python -m spatialcap render-midi artifacts/field7-controls/controls.ndjson artifacts/field-expression.mid
python -m spatialcap evaluate artifacts/research
```

`simulate` supports eight geometries, eight movement fixtures and explicit drift, shifts, invalid/stuck channels, drops, gain/shape mismatch and scan skew. The model uses a bounded softened distance kernel, extended-body proxies and declared nuisance parameters. It is a controlled inference problem, not a validated electrostatic or S3 counter model. Synthetic truth is saved separately and never supplied to an estimator.

`replay` compares centroid, LUT, ridge, nonlinear-model and manifold control paths and five temporal filters. Physical replay requires a supplied calibration; fitted physical coordinate methods need labelled calibration data. The bundled synthetic nonlinear kernel is not accepted as a physical transfer function. Estimates expose rejection reasons and heuristic confidence; abstention remains visible.

`evaluate` writes a reproducible comparison of matched/mismatched inference, geometry observability, dual-group interference, raw-vector nuisance sensitivity, FIELD-13 channel ablation, filter tradeoffs, baseline/fault cases and assumed acquisition budgets. Read coverage beside accepted-only error. The [inference audit](docs/INFERENCE-AUDIT.md) retains failures, exact aliases and confidently wrong model fits.

## Firmware specimens

| Specimen | Purpose | Transport and evidence |
| --- | --- | --- |
| [Native acquisition](firmware/acquisition/README.md) | FIELD-1, FIELD-7 and unshielded FIELD-13 raw capture | UART0 at 921600 baud; separate FIELD-7 USB Serial/JTAG profile; four cross-builds qualified |
| [Native USB MIDI](firmware/usb_midi/README.md) | FIELD-7 direct-vector MPE, explicit empty-field calibration | MIDI-only USB OTG plus independent UART raw recording; cross-build qualified; USB enumeration/timing NOT RUN |
| [Portable C control](firmware/control/README.md) | Features, one-euro filtering and presence | Bounded no-heap C99 core with host parity tests |

ESP-IDF is pinned to **v5.5.2**; native MIDI pins `esp_tinyusb` **2.0.1**. Static queues separate acquisition, logging and control, with timestamps and explicit losses. Requested periods are engineering inputs, not measured sample rates. CI checks actual Kconfig, source identity and Xtensa ELF output and retains binaries as artifacts. No firmware has been physically flashed in this mission.

The primary provisional GPIO order is 4–10. Chip capability does not approve a board's wiring. GPIO3 remains a strapping concern; GPIO14 is sensing in the unshielded 13-channel profile and cannot simultaneously be a driven shield. Geometry files and the [FIELD-7 printable template](hardware/field7-template.svg) are proposed fixtures.

## Prepare the first physical campaign

```sh
python -m spatialcap.campaign plan campaign-not-run
```

This creates dependency-ordered P0–P4 hypotheses, 117 proposed runs, eight incomplete manifest templates, a label contract and separate training/validation grid poses. Every run starts **NOT RUN**. First verify the actual board and FIELD-1 raw behavior, then capture the FIELD-7 vector, obtain independent calibration labels, compare musical mappings and only then change geometry. The [campaign guide](docs/PHYSICAL-CAMPAIGN.md) states hypotheses, independent variables, measurements, possible outcomes and interpretation.

When hardware exists, `spatialcap capture` preserves exact wire bytes, raw v0.1 NDJSON, metadata and a v0.2 session manifest. `python -m spatialcap.campaign analyze SESSION` verifies evidence and reports variation, drift and losses. Optional independently labelled trials support a frozen-threshold detection experiment without inventing range or positional accuracy. The [recording contract](docs/RECORDING.md) explains identity, calibration and replay boundaries.

## Development and qualification

```sh
python -m pytest -q
node host/web/test.mjs
python tools/qualify_host.py --out artifacts/host-witness
```

The host witness generates raw data, derived controls, six WAVs and an MPE MIDI file. All eight jobs in [the integrated CI run](https://github.com/techrote/S3-spatialcap/actions/runs/46552489864) passed: Linux and Windows host paths, four acquisition profiles, native USB MIDI, and Chromium/Firefox UI and AudioWorklet behavior. Read each job's result at its recorded source revision; a green build never implies hardware qualification.

## Research map

| Area | Documentation |
| --- | --- |
| Mission intake, contracts and ownership | [RENAISSANCE-001](docs/RENAISSANCE-001.md) |
| Quantitative results and remaining gates | [Mission report](docs/FIELD-INSTRUMENT-001-FINAL.md) |
| Synthetic geometry, nuisance model and baseline policy | [Synthetic model](docs/SYNTHETIC-MODEL.md) |
| Competing inference, uncertainty, filters and gestures | [Inference](docs/INFERENCE.md), [audit](docs/INFERENCE-AUDIT.md) |
| Musical mappings, bounded DSP and MIDI | [Instruments](docs/INSTRUMENTS.md) |
| Firmware acquisition and cross-build evidence | [Acquisition](docs/ACQUISITION.md) |
| Raw data, metadata and replay | [Recording](docs/RECORDING.md) |
| Hypothesis-led P0–P4 experiments | [Physical campaign](docs/PHYSICAL-CAMPAIGN.md) |
| Shield, active-field and optional networking | [Extensions](docs/FIELD-EXTENSIONS.md) |
| Read-only adjacent project intake | [Adjacent repositories](docs/ADJACENT-REPOSITORIES.md) |
| Original programme and references | [Roadmap](docs/ROADMAP.md), [hardware](docs/HARDWARE.md), [measurement](docs/MEASUREMENT.md), [algorithms](docs/ALGORITHMS.md), [references](docs/REFERENCES.md) |

Standalone S3 remains primary. Adjacent repositories are research references, not mandatory runtime dependencies. No distributed sensing system or active electronics were added to the native baseline. Follow [AGENTS.md](AGENTS.md) when extending the lab.
