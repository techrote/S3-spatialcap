# Adjacent repository intake

**Mission:** FIELD-INSTRUMENT-RENAISSANCE-001. **Inspected:** 2026-12-01.
**Disposition:** read-only references; S3-spatialcap remains Draft/HOLD.

This note records the exact revisions and targeted files inspected for the
instrument laboratory. It distinguishes executable source from architectural
intent and an unmerged candidate from the default branch. It is a source review,
not a fresh build, execution, independent audit or physical qualification of the
adjacent projects. The inspection introduced no copied source, cross-repository
runtime dependency, firmware installation or upstream modification.

## Revision ledger

| Repository | Default-branch revision inspected | Additional candidate inspected |
| --- | --- | --- |
| USBaudio-ESP32S3 | [768c0af7e81d6bbd490b41e8b4c214626e1087ec](https://github.com/techrote/USBaudio-ESP32S3/tree/768c0af7e81d6bbd490b41e8b4c214626e1087ec) | None |
| cyd-diviner | [7b1b37eec6ac126f334a0b008d91135071ea60fa](https://github.com/techrote/cyd-diviner/tree/7b1b37eec6ac126f334a0b008d91135071ea60fa) | None; the profiling work referenced by other repositories was not independently replayed here |
| cyd-SYNTH-VIBEWARE | [bf08fb5a38a7fa692026af3bfb08943fb72506ef](https://github.com/techrote/cyd-SYNTH-VIBEWARE/tree/bf08fb5a38a7fa692026af3bfb08943fb72506ef) | None |
| FM-1-VIBEWARE | [805a64b215c50b94634925dc25afe245338a6e1b](https://github.com/techrote/FM-1-VIBEWARE/tree/805a64b215c50b94634925dc25afe245338a6e1b) | None |
| FM-1-CYDaux | [e65a0b880b5c13c9aa3ce734c6e3eaa4b11fc969](https://github.com/techrote/FM-1-CYDaux/tree/e65a0b880b5c13c9aa3ce734c6e3eaa4b11fc969) | [6540bac817c78618f2d3a666e70d684b7f6216a9](https://github.com/techrote/FM-1-CYDaux/tree/6540bac817c78618f2d3a666e70d684b7f6216a9), head of [PR #1](https://github.com/techrote/FM-1-CYDaux/pull/1), observed open, draft and unmerged |

The default trees of both VIBEWARE repositories contain project charters and
documentation at these revisions. Their unmerged implementation branches are
outside this intake. CYDaux's default tree contains its README; the separate
candidate revision is required for the implementation observations below.

## USBaudio-ESP32S3: bounded DSP and honest computational evidence

Inspected files at the pinned default revision:

- [DSP-03 specimen README](https://github.com/techrote/USBaudio-ESP32S3/blob/768c0af7e81d6bbd490b41e8b4c214626e1087ec/specimens/dsp/DSP-03-rag-s3-accel-001/README.md).
- [DSP-03 kernels.hpp](https://github.com/techrote/USBaudio-ESP32S3/blob/768c0af7e81d6bbd490b41e8b4c214626e1087ec/specimens/dsp/DSP-03-rag-s3-accel-001/kernels.hpp).

**Observed source.** DSP-03 is an independent computational specimen. Its header
defines caller-owned state and allocation-free kernels with explicit input
contracts. The examples include interpolated table oscillators, several biquad
forms, a topology-preserving state-variable filter, modal banks, bounded phase
modulation, FIR/FFT operations, fractional delay, envelope tracking and output
nonlinearities. The modal variants expose alternative array layouts rather than
hiding their state behind an instrument framework. The README describes
deterministic stimuli, numerical witnesses, raw paired timing observations,
separate target-build receipts and later physical workload qualification. It
explicitly excludes a streaming USB Audio Class device from this specimen's
scope.

**Application here.** [The Python instrument engine](../host/spatialcap/instruments.py)
and [browser DSP](../host/web/dsp.js) use bounded oscillator, resonator, orbiter,
particle and trajectory state. Their deterministic tests check finite output,
state continuity across block partitions and release behavior. Field Resonator
uses independently written damped complex states with weak coupling; it is not
a port of DSP-03's modal recurrence. Per-channel excitation gives the raw vector
a musical role before position inference is available.

**Not adopted.** S3-spatialcap does not import ESP-DSP, DSP-03 kernels, vendor
assembly or USB audio infrastructure from this reference. No DSP-03 throughput,
SIMD benefit, audio deadline, sample rate or memory margin is assigned to the
field instrument. An isolated kernel benchmark cannot determine an acquisition
plus inference plus USB workload's worst-case schedule. The Python renderer
allocates output blocks and is a host reference, not an allocation-free embedded
audio implementation.

## cyd-diviner: executable instruments and native witnesses

Inspected files at the pinned default revision:

- [src/dsp.h](https://github.com/techrote/cyd-diviner/blob/7b1b37eec6ac126f334a0b008d91135071ea60fa/src/dsp.h).
- [src/hal_native.cpp](https://github.com/techrote/cyd-diviner/blob/7b1b37eec6ac126f334a0b008d91135071ea60fa/src/hal_native.cpp).

**Observed source.** The compact DSP header contains a 1,024-entry interpolated
sine table, phase accumulators, xorshift noise, decay envelopes, a Chamberlin
state-variable filter with a coefficient bound, fixed-capacity delay storage,
output soft clipping and a scope ring. The native HAL implements keyboard
interaction, scripted actions and image captures, and routes the same application
audio callback to SDL or a WAV writer. These are concrete implementation paths,
not solely a proposal for a host evaluator.

**Application here.** Playable simulation, deterministic control sequences,
bounded seeded synthesis and independently saved WAVs are first-class research
outputs. The browser has visible control state, a reachable Panic control and
explicit user-gesture audio startup. The portable Python engine can produce
audio without a browser, DAW or physical instrument. These choices let musical
structures be compared while sensor data is still synthetic.

**Not adopted.** The Diviner HAL, display framework, oscillator/filter code and
threading model are not dependencies. A scope image or WAV confirms a particular
software rendering path; it does not establish physical output, latency or
subjective musical quality. Diviner's board, rate and task configuration are not
defaults for S3 native touch acquisition. The externally referenced Diviner
profiling candidate and its physical corpus were not independently reproduced
by this intake.

## cyd-SYNTH-VIBEWARE: lifecycle, clock ownership and optional distribution

Inspected files at the pinned default revision:

- [docs/ARCHITECTURE.md](https://github.com/techrote/cyd-SYNTH-VIBEWARE/blob/bf08fb5a38a7fa692026af3bfb08943fb72506ef/docs/ARCHITECTURE.md).
- [docs/PERFORMANCE.md](https://github.com/techrote/cyd-SYNTH-VIBEWARE/blob/bf08fb5a38a7fa692026af3bfb08943fb72506ef/docs/PERFORMANCE.md).

**Observed design guidance.** The architecture proposes independently playable
applications with explicit initialization, reset and mute; bounded queues and
simulation catch-up; monotonic event timing; coherent state exchange; and
separate visual and audio cadences. It places network work outside the audio
callback and retains a useful local fallback. Its preferred desktop route
executes the actual portable core. The performance document calls for source-
identified raw captures, repeated workloads, measurement overhead and separate
host, target-build and physical evidence. These documents are requirements and
research plans, not proof that a particular target budget has been met.

**Application here.** The field laboratory separates raw acquisition records,
derived controls and synthesis state. It caps frame, channel, memory and voice
counts, tests stale-control release and exposes a reset path. The browser audio
worklet advances sound while the UI supplies bounded control updates. A lost
control heartbeat and a deliberate fresh no-hand frame have different semantics:
the first releases output; the second can leave an intended decaying musical
tail. Offline rendering and raw replay remain useful without networking.

**Not adopted.** There is no distributed worker runtime, launcher framework or
mandatory CYD display. The browser and Python instruments are distinct reference
implementations, so the preferred same-core native/target equivalence in this
charter is not claimed for them. Their deliberate differences are listed below.
No CYD performance estimate is used as a measured S3 scan or audio budget.

## FM-1-VIBEWARE: instrument identity and independent qualification gates

Inspected files at the pinned default revision:

- [docs/ARCHITECTURE.md](https://github.com/techrote/FM-1-VIBEWARE/blob/805a64b215c50b94634925dc25afe245338a6e1b/docs/ARCHITECTURE.md).
- [docs/QUALIFICATION.md](https://github.com/techrote/FM-1-VIBEWARE/blob/805a64b215c50b94634925dc25afe245338a6e1b/docs/QUALIFICATION.md).

**Observed design guidance.** The architecture requires isolated instrument
state, lifecycle/reset, bounded events, separated control and render paths,
stable feedback and explicit route differences. It keeps companion support
optional and distinguishes model/demo visual state from device telemetry.
Qualification separates host execution, target compilation, virtual target,
package reproduction and physical owner evaluation. The document also states
that numerical waveform checks do not constitute listening.

**Application here.** The six instruments have different state and musical
mechanisms: continuous multidimensional voice, excited resonators, persistent
orbiters, interacting swarm, bounded gesture memory and direct electrode bank.
The direct bank is a control experiment whose audio is invariant to coordinate
changes when its electrode vector is held fixed. [Instrument documentation](INSTRUMENTS.md)
records their controls, limits and software evidence. MIDI generation, native
firmware builds, browser execution and future physical use remain separate
claims. Synthetic evidence is visibly identified and raw records stay primary.

**Not adopted.** No FM-1 plugin ABI, emulator, firmware, companion profile or
installation format is required. FM-1 instrument proposals do not become S3
hardware capability claims. Successful generated PCM, protocol bytes or browser
API calls are not owner audition, USB receiver interoperability or a measured
contactless playing experience.

## FM-1-CYDaux: provenance and musical-event lifecycle

The default [README](https://github.com/techrote/FM-1-CYDaux/blob/e65a0b880b5c13c9aa3ce734c6e3eaa4b11fc969/README.md)
describes a CYD companion and explicitly leaves physical validation pending.
Implementation observations use **the separately pinned, unmerged PR #1 head**:

- [docs/architecture.md](https://github.com/techrote/FM-1-CYDaux/blob/6540bac817c78618f2d3a666e70d684b7f6216a9/docs/architecture.md).
- [include/fm1/controller.hpp](https://github.com/techrote/FM-1-CYDaux/blob/6540bac817c78618f2d3a666e70d684b7f6216a9/include/fm1/controller.hpp).
- [src/controller.cpp](https://github.com/techrote/FM-1-CYDaux/blob/6540bac817c78618f2d3a666e70d684b7f6216a9/src/controller.cpp).

**Observed source.** The portable controller declares a 40-message ring. Its
enqueue path replaces an unsent CC with the newest value for the same channel
and controller number. On overflow, release-class messages trigger a channel
release path rather than being silently lost. The release path clears pending
commands and requests sustain-off/all-notes-off on affected channels. A connection
change clears queued messages and pending musical state. Values distinguish
unknown, pending, sent, device and demo provenance. The architecture additionally
documents transport generations and delivery epochs; those transport mechanisms
were read as design documentation, not independently exercised in this intake.

**Application here.** [The MPE prototype](../host/spatialcap/midi.py) independently
tracks member-channel and note ownership, coalesces ordinary expression updates,
allows releases through rate limiting, clears old voices during reconfiguration
and reconnect, and provides explicit stale/panic paths. Its tests examine emitted
message order and lifecycle. The visualizer similarly distinguishes generated
model controls, imported evidence and unavailable calibration; a generated or
queued value is not presented as observed device feedback.

**Not adopted.** S3-spatialcap imports no CYDaux controller, BLE implementation,
Wi-Fi bridge, authentication setup or FM-1-specific protocol. This mission does
not turn NET into a required dependency. MIDI byte generation and software
lifecycle tests cannot guarantee that an absent, disconnected or physically
untested receiver actually released a note. CYDaux's own reported test results
are not rerun results for S3-spatialcap.

## Deliberate differences within this laboratory

These boundaries matter when applying the adjacent projects' same-core and
reproducibility guidance:

| Area | Python laboratory | Browser laboratory | Valid comparison |
| --- | --- | --- | --- |
| Field model | [model.py](../host/spatialcap/model.py): configurable softened distance kernel, electrode/hand scaling, coupling and noise/drift/fault fixtures | [field.js](../host/web/field.js): `browser-illustrative-001`, a separate softened power kernel, mean coupling, seeded bounded noise and frozen baseline | Each defines a controlled synthetic problem. Their counts and errors are not interchangeable or calibrated electrostatics. |
| Inference and baseline | Quantitative calibration, competing inference, filtering and gesture experiments in the Python pipeline | Lightweight vector/centroid descriptors and motion heuristics; missing replay baseline disables musical derivation | Browser quality is a signal/validity heuristic, not positional confidence from the Python solvers. |
| Synthesis | NumPy reference renderer driven by timestamped controls | JavaScript DSP in an AudioWorklet with interactive control messages | Six related instrument identities, separately tested; no bit-identical or target-execution equivalence. |
| Gesture memory | Interpolates retained control timestamps | Bounded tape interpreted at nominal 60 controls/s | Musical memory experiments; browser replay does not preserve original gesture timing. |
| Audio clock | Requested sample count/rate defines offline time | Browser AudioContext advances audio independently of animation-frame capture | Neither establishes ESP32 acquisition rate, physical latency or acoustic output. |
| Raw evidence | Versioned raw records, manifest/hash validation and separate derived processing | Original imported raw bytes retained; synthetic capture exports raw, manifest and separate truth inputs | Reanalysis can preserve source evidence without treating synthetic truth as a physical measurement. |

See [INSTRUMENTS.md](INSTRUMENTS.md) for exact browser model parameters, bounds,
control mappings and reproduction commands. A useful next engineering step, if
portable target synthesis is selected, is to converge one instrument onto a
shared native DSP core and compare host and target numerical witnesses. That
future convergence is not implied by the current two-language prototypes.

## Rights, dependencies and evidence boundary

The links above identify review inputs, not licensed source transfers. This
intake establishes no permission to copy code and introduces no adjacent-repo
dependency. Any future reuse needs a separate file-level rights and provenance
review and an explicit consumer. References to board configurations, tests or
measurements remain attached to their original workload and revision.

None of these sources supplies measurements of this instrument's electrodes,
noise, drift, coupling, grounding, shielding, sensing distance, sample cadence,
XYZ accuracy, multi-hand separation, USB MIDI timing or physical musical feel.
Those questions require the hypothesis-driven physical campaign. The present
laboratory supplies executable experiments and preserves the evidence needed to
evaluate those hypotheses when raw measurements become available.
