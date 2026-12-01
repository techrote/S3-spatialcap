# Recording, calibration and replay contract

Raw electrode counts are the primary evidence. Preserve them with their timestamps,
channel order and acquisition identity so later algorithms can revisit the same input.
Filtered coordinates, gesture labels, MIDI and sound are derived products. This mission's
recordings are synthetic fixtures: physical acquisition and instrument qualification
remain **NOT RUN**.

## Versions and files

The versions describe different objects; they do not authorize substituting one for another.

| Object | Version | Contract |
| --- | --- | --- |
| Raw NDJSON frame | `0.1` | [Unchanged frame schema](../schemas/frame-v0.1.schema.json); counts, timestamps, validity and drops |
| Raw session `manifest.json` | `0.2` | [Session schema](../schemas/session-manifest-v0.2.schema.json); identity, ordered geometry, metadata and raw hash |
| Derived `replay.json` | `0.2` | Processing report with source provenance, method, calibration and controls hash; **not** a raw session manifest |

A finalized session contains `manifest.json` and the sibling named by `raw_file`, normally
`raw.ndjson`. Other files depend on the producer:

| File | Contents and preservation rule |
| --- | --- |
| `raw.ndjson` | One accepted raw frame per line. Serial capture preserves each accepted line's original bytes; simulation writes canonical JSON. Never replace this file with filtered data. |
| `wire.bin` | Serial bytes consumed before capture ends, including console output and an offending record that terminates capture. It does not contain unread bytes arriving afterward. |
| `transport.ndjson` | Device/status metadata and console records, with offsets into the wire file; console bytes are preserved as base64. |
| `truth.ndjson` | Optional simulator state and injected faults, separate from the raw observations. Join by `seq`/`t_us`, not row number: injected drops can leave truth without a corresponding raw frame. |

Session creation requires a new destination. Replay, calibration and analysis require
new outputs outside their source session. These are workflow protections, not filesystem
write protection: copying, editing or losing the files is still possible. Retain the
original directory and its manifest together. Put corrections, labels and reanalyses in
separate, provenance-linked outputs instead of silently repairing the evidence.

## Raw frame invariants

Each frame has `version`, `seq`, `t_us`, `raw`, `valid` and `dropped_total`;
`scan_span_us` is optional. Other frame keys are rejected. `raw` contains 1–14 unsigned
32-bit integer counts and `valid` contains the same number of JSON booleans. A count at
an invalid channel is still preserved; consumers use the validity flag rather than
interpreting it as a trustworthy measurement. Counts are not absolute capacitance.

The runtime requires integer tokens, not booleans or floating-point tokens, for counts
and counters. Sequence, timestamp, drop and scan-span counters are bounded to
`0..2^63-1`. Sequence and device timestamps must increase strictly; cumulative device
drops must not decrease. A device reset, repeated sequence or backward timestamp starts
a new session. Missing sequence numbers and device-reported losses are tracked
separately because they need not describe the same loss mechanism.

`t_us` is device-monotonic microseconds. Acquisition firmware records scan-read
completion and describes `scan_span_us` as an upper bound from the start call to the
last read. Channels are not claimed to be simultaneous, and the span is not a set of
per-channel timestamps. Synthetic clocks and injected skew have their own model meaning.
Source-time frame rates and gaps do not measure physical sensing-to-sound latency.

The strict reader rejects duplicate JSON keys, non-finite numbers, malformed JSON,
unterminated/oversized raw lines and undecodable JSON input. Limits are 16,384 bytes per record and
262,144 bytes per manifest. Summary rate uses all accepted frames; gap and scan-span
quantiles use the most recent 16,384 intervals/scans. See
[`session.py`](../host/spatialcap/session.py) for the executable contract.

## Manifest metadata and channel order

Required template fields are `version`, a nonempty `session_id` of at most 128 characters,
`evidence_class`, `firmware`, `acquisition`, `geometry` and `channels`. Finalization adds
`raw_file`, lowercase `raw_sha256` and `frame_count`. A finalized manifest can validly
describe an **incomplete** capture, including zero frames. Finalization means the files
and their hashes were recorded; it does not mean a sensing hypothesis passed.

`channels` is the authoritative ordered transport mapping. Channel IDs must be unique,
and `geometry.electrodes` must have the same IDs in exactly that order. The geometry
needs a nonempty `geometry_id`, `units: "mm"` and three finite `position_mm` coordinates
per electrode. Keep measured dimensions, radius/shape, group and mechanical notes as
metadata. Model coordinates and nominal layouts are not measurements of a built object.

Channel `polarity` defaults to `+1`; optional `gain` defaults to `1` and must be positive.
The current host pipeline requires a common polarity across channels. Gain normalizes
the derived signal and never rewrites raw counts. GPIO metadata may be null; the format
permits integer GPIOs from 0 to 48. This broad format check is **not** approval to connect
an ESP32-S3 touch input to any such pin. Actual board routing and conflicting peripherals
must be checked; the capture path additionally compares the complete ordered GPIO list
against the device's boot record.

`firmware.git_sha` records source identity. For an actual run, retain the build/ELF
identity, SDK, board, acquisition mode, charge settings, requested period, scan timeout,
queue depth, hardware filter/proximity/shield settings, transport and software revision.
Record wire lengths, insulation, surface/support, power and host connections, nearby
electronics and the independent reference method. Metadata remains extensible so future
experiments can record these details without changing raw frame v0.1.

## Formal schema and runtime validation

The session schema uses the standard
[JSON Schema Draft 2020-12 validation vocabulary](https://json-schema.org/draft/2020-12/json-schema-validation).
Its root validates finalized manifests. To validate a pre-capture template, retain the
schema document and replace its root `$ref` with `#/$defs/template`:

```python
import json
from pathlib import Path
from jsonschema import Draft202012Validator
from spatialcap.session import MAX_MANIFEST_BYTES, loads_strict, validate_manifest

schema = json.loads(Path("schemas/session-manifest-v0.2.schema.json").read_text())
template_schema = {**schema, "$ref": "#/$defs/template"}
template = loads_strict(Path("run-template.json").read_bytes(), MAX_MANIFEST_BYTES)
Draft202012Validator(template_schema).validate(template)
validate_manifest(template, complete=False)
```

The schema checks structure, numerical ranges, evidence classes and matching vector
lengths for all 1–14 supported channel counts. Extensions are allowed. Runtime validation
also checks unique channel IDs, ordered electrode identity, finite JSON and strict token
types. JSON Schema's mathematical integer type accepts `1.0` as well as `1`; the runtime
intentionally requires an integer token for counters and pin numbers. See the official
[numeric type explanation](https://json-schema.org/understanding-json-schema/reference/numeric).

A schema cannot verify neighboring file contents, source identity, cross-frame order or
independently observed ground truth. Use `spatialcap inspect SESSION` for raw hash,
frame/count and cross-frame validation. The reader requires a regular sibling raw file,
rejects symlinks, and checks SHA256 by default. It currently verifies the **raw** hash;
recorded wire, transport and truth hashes must be verified separately when those files
are used. SHA256 detects byte changes relative to the supplied manifest, not the truth
of a measurement or the authenticity of an independently replaced manifest.

Parity and boundary tests live in
[`test_manifest_schema.py`](../tests/test_manifest_schema.py). They include finalized
incomplete captures and deliberately distinguish schema-only, parser and semantic gates.

## Calibration without overwriting evidence

`calibration` may be absent, null or an object. Absent/null means no established baseline;
replay remains uncalibrated and silent until an explicit baseline is supplied. It does
not estimate an idle state merely because a hand stops moving. A baseline or noise
vector must match channel order and count:

| Field | Meaning | Format constraint |
| --- | --- | --- |
| `baseline` | Per-channel raw-count baseline | Finite, nonnegative |
| `noise_mad` | Median absolute deviation in raw-count units | Finite, nonnegative |
| `noise_sigma` | Chosen noise scale in raw-count units | Finite, strictly positive |
| `noise` | Compatibility alias for `noise_sigma` | Finite, strictly positive |

Replay chooses `noise_sigma`, then `noise`, then `max(1, 1.4826 * noise_mad)`. If both
aliases are present, `noise_sigma` takes precedence; use matching values when exporting
both. Algorithm constructors apply additional bounded operating limits. A valid format
does not guarantee calibration suitability for another setup.

For a future recording with a verified empty interval at device times 2–7 seconds:

```bash
spatialcap calibrate captures/p0-run-001 calibrations/p0-run-001.json --idle-start 2 --idle-end 7
spatialcap replay captures/p0-run-001 derived/p0-run-001 --calibration calibrations/p0-run-001.json
```

These limits refer to recorded `t_us`, not elapsed host capture time or seconds since
the first retained frame. Calibration requires 32–100,000 all-valid selected frames,
computes median/MAD and records the source raw hash, interval and sample count. The
operator asserts the field was empty; software cannot prove that from quiet counts.

`replay.json.calibration_input` records whether the selected data came from a supplied
calibration object or the session manifest, whether it contains a baseline, its declared
`source_raw_sha256`, and `canonical_data_sha256`. The latter hashes the selected object
serialized as sorted compact UTF-8 JSON; it is explicitly **not a calibration file-byte
hash**. `calibration_final` records the resulting state. A separate idle session can
legitimately provide a baseline, so its declared source hash is retained without
requiring equality to the performance session's hash. The operator remains responsible
for matching channel order and experimental conditions and retaining that calibration
artifact. See [`test_recording.py`](../tests/test_recording.py).

## Reproducible synthetic replay and sound

From a source checkout, the following commands create separate new outputs:

```bash
python -m pip install -e '.[test,capture]'
spatialcap simulate sessions/field7-demo --geometry field7 --motion circle --seconds 8 --rate 100 --seed 1
spatialcap inspect sessions/field7-demo
spatialcap replay sessions/field7-demo derived/field7-demo --method centroid --filter one_euro
spatialcap render-audio derived/field7-demo/controls.ndjson renders/direct-electrode.wav --instrument direct-electrode
spatialcap render-midi derived/field7-demo/controls.ndjson renders/field7-demo.mid
```

The generator records its seed, model, noise parameters, software version and nominal
geometry. Requested synthetic rate is a simulation input. Replay validates the complete
raw stream before processing and never reads `truth.ndjson`. It records source evidence
class, session ID, raw hash, algorithm, filter, software revision and output controls hash.
Changing or removing synthetic truth does not change the inferred controls.

Direct-vector/centroid processing is available for future physical recordings. The
lookup, ridge and manifold paths require an explicit matching calibration grid for
non-synthetic input. The bundled nonlinear forward model is synthetic-only. Current
outputs retain `position_is_physical: false`; a successful numerical fit does not turn
model coordinates into validated physical XYZ. Generated WAV and MIDI files establish
offline software behavior, not USB timing, sensing latency or instrumental feel.

## Future physical capture

Generate the unexecuted kit with `python -m spatialcap.campaign plan campaign-not-run`.
The [physical campaign](PHYSICAL-CAMPAIGN.md) explains P0–P4 dependencies and hypotheses.
Copy its relevant template to a run-specific file, fill actual geometry/board/wiring and
conditions, replace placeholder identity, and remove planning-only `template_only` and
top-level `status` fields from the run copy. Preserve the original plan as NOT RUN.

The serial recorder requires `evidence_class: "physical"` and one `device_info` record
before raw frames. Use the raw acquisition console, not the USB-MIDI endpoint; the
native MIDI specimen provides its raw console independently. Start capture before the
appropriate device restart so boot identity is included. Port behavior and USB
reenumeration still require physical verification. A future command could be:

```bash
spatialcap capture captures/p0-run-001 --manifest run-template.json --port COM7 --seconds 30 --baud 921600
spatialcap inspect captures/p0-run-001
python -m spatialcap.campaign analyze captures/p0-run-001 --output reports/p0-run-001.json
```

Capture checks device GPIO order and expected firmware SHA. An explicitly selected
`await-device-info` or `unavailable` SHA accepts and records the boot-reported identity;
a template's arbitrary `REPLACE...` placeholder does not. Other acquisition fields are
merged from the device and replace template values, so inspect actual recorded settings.
The envelope uses `counts` and `device_monotonic_us` while retaining the original boot
record, including its more specific count/timestamp descriptions.

Malformed records, missing identity, a reset/reconfiguration or no accepted frames
produce `capture.status: "incomplete"` when finalization succeeds; the CLI returns 2.
Accepted raw lines and received wire bytes remain available. Start a new directory after
fixing the condition. Process termination or a disk failure can prevent finalization
entirely; never treat a leftover directory as a completed capture. A transport-complete
capture still requires review of validity, losses, physical setup and experimental
outcomes before supporting any sensing claim.

## Evidence and ground-truth boundary

`synthetic` identifies controlled generated observations. `physical` identifies a
declared capture source, not qualified range/noise/accuracy. A raw manifest marked
`replay` requires a `source` object; include original evidence class, session ID, raw
hash and transformation details. Ordinary derived CLI replay instead writes its separate
`replay.json` report and does not create a new raw session.

Synthetic truth is generator state. Future physical reference labels need an independent
measurement method, pose and timing uncertainty, and a source raw hash. Keep them
separate from training, inferred positions and live control. The campaign's label CSV
provides this association. Neither a simulator's nominal hand location, a requested
pose nor an estimator's answer is automatically physical ground truth. Preserve failed
trials and ambiguity: raw recordings must remain useful when the next model disagrees.
