# Field instrument foundry

**Disposition: Draft/HOLD.** These instruments run in a local browser and in a
portable Python reference renderer. Their control sources are synthetic or raw
recording replay. No acoustic, sensing-range, physical latency, USB scheduling,
owner listening, or instrument-feel result is claimed.

## Play the laboratory

From the repository root:

```sh
python -m http.server 8000 --bind 127.0.0.1
```

Open `http://127.0.0.1:8000/host/web/`. Use **Enable sound** to create the audio
context; the initial master level is 24%. Select an instrument, drag the model
hand, and change **Model height**. Autopilot supplies a continuous example
trajectory. Arrow keys move the hand when the field has keyboard focus; Space
toggles presence. **Second proxy** adds an interfering source without asserting
that two hands can be separately localized. Escape or **Panic** clears persistent
voices, mutes output, and stops presence. Explicitly enable sound again to resume.

This is a local static application with no CDN, telemetry, DAW, microphone,
external service, account, package install, or physical device requirement.
AudioWorklet needs a supported browser on localhost or HTTPS; opening the page
directly with `file://` is not the supported route. Hiding the tab mutes audio and
ends a synthetic take. A headless browser's API success is not proof of acoustic
output or the owner's Firefox audio configuration.

## Six different musical structures

| Instrument | State and synthesis | Field mapping | Bounded state |
| --- | --- | --- | --- |
| Vector Theremin | Continuous fundamental plus second/third partials, motion phase modulation, uncertainty-dependent breath | Relative centroid X sets pitch; direction sets stereo; spread and entropy shape partials | 3 oscillators |
| Field Resonator | A bank of damped complex resonators with weak nearest-neighbour coupling | Positive changes in electrode contribution excite the bank; proportions sustain a small noise excitation | 1 resonator per electrode, at most 14 |
| Orbital Hand | Persistent virtual orbiters trigger short tones at meridian crossings | Motion spawns an orbiter, speed/spread affect rate, dominant channel picks pentatonic pitch | 8 orbiters; at most one spawn per 160 ms |
| Spatial Swarm | Attraction and mutual separation evolve a small virtual cloud; particle Y detunes a chord and X pans it | Centroid is an attractor and field strength changes attraction | 8 particles and voices |
| Gesture Memory | Record/loop a trajectory, add sinusoidal pitch mutation, and attract remembered control toward live movement | Pitch, timbre, pan, intensity and field descriptors are retained | 512 controls; 3 synthesis voices |
| Direct Electrode | A coupled pentatonic oscillator bank | Each normalized electrode contribution controls voice amplitude; neighbouring contributions modulate phase | 1 oscillator per channel, at most 14 |

Direct Electrode is the explicit coordinate-free control experiment. Changing
centroid or position confidence while preserving its field vector produces the
same audio. Field Resonator also consumes the electrode vector directly.
Centroid-based instruments use electrode-space features as relative musical
controls; a planar centroid has no reconstructed height. The UI's **quality
heuristic** only combines signal visibility and valid-channel fraction. It is not
a calibrated probability of position correctness.

### Persistence, memory and release

Orbital energy decays over time. Resonator poles remain inside the unit circle,
with coupling smaller than the available damping margin. Persistent modes may
continue after an explicit, fresh no-hand frame, but a missing control heartbeat
for 250 ms releases the master envelope. Panic also clears resonators, orbital
envelopes and memory playback. These values are software choices, not observed
sensor latency.

An explicit `stale: true` control report clears persistent state immediately and
does not refresh the audio heartbeat. Repeated stale reports cannot restart
Gesture Memory or sustain orbiters. A deliberate, fresh no-hand frame remains a
different musical event and may leave a decaying tail.

Gesture Memory offers **Record**, **Loop**, **Layer** and **Clear**. The browser
plays its bounded control tape at a nominal 60-control/s interpretation; it does
not claim to preserve the original gesture timing. The Python implementation
interpolates the retained device timestamps. Layering combines remembered and
live control; it does not grow the voice population. Both implementations are
reference specimens with similar identities, not bit-identical DSP ports.

## Raw capture and replay

**Record simulation** captures up to 60 seconds or 6,000 frames. Its cadence is
the browser animation clock, not an ESP32 scan-rate measurement. Download:

- `raw.ndjson`: unfiltered v0.1 unsigned-count frames, timestamps, validity and
  drop counters in channel order.
- `manifest.json`: v0.2 provenance, geometry, calibration baseline, model
  configuration, source-file SHA256 hashes and raw-file SHA256.
- `truth.ndjson`: separate model hand inputs keyed by frame sequence/timestamp;
  these are synthetic generating inputs, not measured hand positions.

The manifest records the xorshift state before the first recorded frame. Together
with the separate truth inputs, exact model source and timestamps, the browser
take can be regenerated. Raw replay itself does not need the truth sidecar.

**Replay files** accepts a manifest and the named raw file, checks the raw SHA256,
then validates frame shape, ordered channels, finite numeric values, nonnegative
counts, validity booleans, sequence/time monotonicity and non-decreasing drop
counters. Duplicate JSON keys are rejected. Inputs are bounded to 20 MiB and
100,000 frames; JavaScript-safe integer timestamps/counters are required.
Seeking or pausing clears musical state. Replay leaves original byte buffers and
raw arrays unchanged. The imported evidence class stays visible. A missing
calibration baseline permits raw viewing but disables derived musical output;
the first frame is never silently assumed to be idle.

The browser replay interpolates neither raw counts nor coordinates. It selects
the last source frame at the current playback time, and marks an interval stale
when that frame is older than 250 ms. The Python pipeline is the appropriate
route for full-rate quantitative inference and comparisons.

### Deliberately separate browser model

The browser uses `browser-illustrative-001`, a small proxy model distinct from
the quantitative Python model:

\[
s_i = \sum_h \frac{900}{(1 + \|p_i-h\|^2/2500)^{1.25}}.
\]

Positions are model millimetres. Each channel mixes 92% of its own response and
8% of the channel mean. Baseline starts at 10,000 arbitrary counts. Seeded bounded
uniform noise has a small common component; default linear drift is 0.15
counts/s with a small channel-dependent scale. Raw counts are rounded and clipped
to uint32. Baseline remains frozen. Consequently long idle runs can expose false
presence under drift; the UI is not a validated baseline estimator. Use Python's
calibration experiments for controlled drift comparisons.

The kernel is a controlled inference problem, not an electrostatic field solver
or a calibrated ESP32-S3 response. Displayed model height is an input to this
kernel. It cannot establish native sensing distance, capacitance, ground
coupling, shielding effectiveness, or real XYZ observability.

## Python rendering API

```python
from spatialcap.instruments import InstrumentEngine, render_session

engine = InstrumentEngine("direct-electrode", sample_rate=24000, channels=7)
engine.update({
    "t_us": 0, "active": True, "strength": 1000,
    "proportions": [0.1, 0.1, 0.2, 0.2, 0.1, 0.2, 0.1],
    "centroid": None, "confidence": 0.0,
})
stereo = engine.render(256)  # shape (256, 2), float32
engine.panic()

# Timestamped pipeline controls can be rendered without an audio device:
# stereo = render_session(controls, "field-resonator", sample_rate=24000)
```

The API accepts 1–14 channels and 8–96 kHz sample rates. Rendering is bounded to
8,192 frames per call. `render_session` permits at most 120,000 controls and a
ten-minute span; it starts at the first source timestamp and appends an explicit
release tail. State and controls reject non-finite inputs. The host renderer uses
NumPy and allocates output blocks; it is not the native S3 acquisition task or a
hard real-time embedded implementation. Reference output is stereo float32 with
a 0.65 soft-limit bound. This bound does not establish acoustic loudness.

## MIDI and MPE protocol specimen

`host/spatialcap/midi.py` generates MIDI 1.0 messages without opening a device.
It supports direct-vector pentatonic voices, a continuous relative-centroid
theremin mode, or up to 14 explicit `{id, note, pressure, timbre}` requests.

```python
from spatialcap.midi import MPEController, write_midi

controller = MPEController(member_channels=(1, 2, 3, 4), rate_hz=100)
events = controller.update({
    "t_us": 0, "active": True,
    "voices": [{"id": "field", "note": 60.5, "pressure": 0.6, "timbre": 0.4}],
})
events += controller.tick(300_000)  # stale input causes release
write_midi("example.mid", events)  # exclusive output; never overwrites a file
```

Channel numbers in this API are zero-based. Channel 0 is the lower-zone manager;
the default four members are musical MIDI channels 2–5. RPN 6 configures zone
size; RPN 0 sets manager bend sensitivity to ±2 semitones and each member to
±48 by default. Member pitch bend, channel pressure and CC74 are emitted before
Note On. Voice identities retain their channel until release; a replacement
receives Note Off before channel reuse. This follows the MIDI Association's
[MPE specification](https://midi.org/mpe-midi-polyphonic-expression), whose
[overview](https://midi.org/midi-polyphonic-expression-mpe-specification-adopted)
explains per-note channel allocation and zone management.

Expression updates are coalesced to a configurable 1–200 Hz control cadence;
unchanged values are omitted. Releases bypass throttling. The default is four
members, so a steady-state tick emits at most twelve changed expression messages.
Note transitions and initial RPN setup are bounded additional bursts. `tick`
must be called when no frames arrive so the 250 ms stale timeout can act. Panic
sends explicit note-offs and defensive channel reset messages. Reconnect resets
the sink and zone without replaying held notes. `MidiEvent.usb_packet()` serializes
four-byte USB MIDI 1.0 event packets; USB descriptors, endpoint buffering,
enumeration, host compatibility and timing are separate firmware/physical gates.

The MIDI file writer emits type-0 SMF at 1 ms/tick and rejects regressing
timestamps and more than one million events. Raw controls must be normalized to
a suitable session origin for musical timing. No MPE-aware receiver, USB host,
DAW or physical controller has been tested by generating this file.

## Qualification and provenance

Reproduce portable checks with:

```sh
python -m pytest -q tests/test_instruments.py tests/test_midi.py
node host/web/test.mjs
```

The browser-core suite checks deterministic synthetic fields, no-hand semantics,
all six finite, nonzero reference DSP modes, stale release, distinct waveforms,
coordinate-free behavior, block-size independence, bounded memory and malformed
replay. Python checks additionally cover MIDI coalescing, channel reuse,
configuration messages, reconnect and exclusive file output.

For UI/API checks, install Playwright with matching Chromium and Firefox builds,
then run `node host/web/browser-smoke.mjs`. With no URL argument the runner serves
the repository on loopback for the test and closes the server afterward. It
checks six instruments/geometries, AudioWorklet creation after a user click,
pointer/keyboard input, raw capture, verified replay, hash-tamper rejection,
mobile overflow and Panic. A Linux headless runner must provide an audio backend,
such as a PulseAudio virtual null sink, for Firefox's real-time AudioContext.
The runner leaves the browser's normal backend selection intact. A virtual sink
qualifies API execution only. Optional
`SPATIALCAP_PLAYWRIGHT`, `SPATIALCAP_CHROMIUM` and `SPATIALCAP_FIREFOX` environment
variables select installed matching test tools. Browser results and screenshots
are generated under ignored `artifacts/browser-smoke/`; they are software
qualification evidence only.

`SPATIALCAP_BROWSERS=chromium` or `firefox` limits a diagnostic run to one browser.
`SPATIALCAP_AUDIO_SINK` can record the runner's configured sink name in its result.

The browser uses the standard
[Web Audio API](https://www.w3.org/TR/webaudio-1.0/), with a bounded AudioWorklet
processor and an explicit user action to start output. No third-party synthesis
source was copied. Read-only inspection of
[USBaudio-ESP32S3](https://github.com/techrote/USBaudio-ESP32S3/blob/main/README.md)
(README blob `b5e31eb6a68b1379df8de06f5d9f731b7161c1cb`) and
[FM-1-VIBEWARE](https://github.com/techrote/FM-1-VIBEWARE/blob/main/README.md)
(README blob `20e37dbc8e3889708bf2706b4d293d6832fc28f1`) informed the independent
specimen delivery, bounded DSP and evidence distinctions. Neither repository is
a runtime dependency or evidence of SpatialCap hardware behavior.
