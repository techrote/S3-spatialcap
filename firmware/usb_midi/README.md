# Native FIELD-7 USB MIDI candidate

**Draft/HOLD.** Independent ESP32-S3 / ESP-IDF **v5.5.2** application. The managed
`espressif/esp_tinyusb` component is pinned to **2.0.1**. The checked-in dependency lock also pins its resolved
`espressif/tinyusb` dependency to **0.21.0~6**, with component hashes. Target cross-build results
belong in the mission qualification report and CI artifacts. No board was flashed;
enumeration, sensing, MIDI timing, grounding and musical feel are **NOT RUN**.

This is a direct electrode-vector MPE instrument. Seven raw channels feed a fixed
baseline, presence gate and one-euro filter. Four electrode groups become four MPE
voices. It does not reconstruct hand XYZ and does not assume a known sensing range.
The richer six-instrument foundry runs on the host; this target does not claim an
embedded audio synthesizer or a USB audio endpoint.

## Ports and build

The specimen uses native USB OTG for **MIDI only** and UART0 on GPIO43/44 at
**921600 baud** for immutable raw evidence. The acquisition-only USB Serial/JTAG
profile is a different application. Do not confuse the USB Serial/JTAG peripheral,
a board's external USB-UART bridge, and the native USB OTG port.

From an ESP-IDF v5.5.2 environment, in this directory:

```sh
idf.py -B build -D SDKCONFIG=build/sdkconfig -D IDF_TARGET=esp32s3 build
idf.py -B build size
python ../../tools/build_manifest.py --build build --profile native-usb-midi --out build/qualification.json
```

Build from a committed checkout. The manifest checks the effective target, SDK,
UART/MIDI Kconfig, Xtensa ELF, embedded source SHA and source cleanliness. CI retains
the generated dependency lock, ELF, flash images, effective configuration, logs and
hash manifest. Build success does not qualify USB descriptors on a real host.

The provisional wiring is centre electrode GPIO4, then six hexagon electrodes on
GPIO5–10 in the order in `s_positions`. The modeled radius is 70 mm; it is a fixture
coordinate, not an approved mechanical design. GPIO0 remains the board's BOOT
input; it is not an electrode. Verify the exact board's pinout, USB wiring, flash
size and access to UART0 before using the physical campaign. This profile specifies
8 MB flash and does not enable a driven shield.

## Explicit empty-field calibration

Startup is muted. After normal boot, hold BOOT for at least **300 ms**, then release.
Clear the intended sensing volume during the **3 second** countdown. The next 32
complete frames form per-channel medians and 1.4826 × median absolute deviations
(with a provisional 2-count noise floor). Collection restarts after an invalid
frame or a gap longer than 250 ms. The performer is responsible for the empty-field
condition: the firmware cannot prove that a stationary hand is absent.

A new BOOT press immediately mutes the field, cancels an old countdown or partial
collection, and releases local notes. A short press therefore acts as a mute; a
new long press and release is needed to calibrate again. Holding BOOT during reset
has the board's bootloader meaning; calibration is an action **after normal boot**.

The accepted baseline remains frozen until explicit recalibration. A stationary
performer is never slowly incorporated into it. The gate enters at a provisional
peak 5 sigma and exits below 3 sigma. These are algorithm settings to test, not
measured false-positive rates. Full validity is required for music. Invalid input,
nonmonotonic timestamps and stale input release voices.

UART `status` records with `kind: "calibration"` carry epoch, device timestamp,
state, baseline and noise sigma. Only `state: "ready"` declares a newly accepted
baseline; `unready` and `collecting` may retain the previous array. A static queue
decouples these records from music. `calibration_metadata_drops` makes overflow
visible. Raw v0.1 frames are never rewritten by calibration. Capture retains the
interleaved records in `transport.ndjson` and exact incoming bytes in `wire.bin`.

## Musical mapping and bounded execution

MIDI channel numbers below are human-facing, 1–16. Channel 1 manages a lower MPE
zone; channels 2–5 are members. Configuration emits MPE zone RPN 6 and a ±48-semitone
pitch-bend range for each member. Electrode index modulo four selects a voice;
base notes are 48, 55, 60 and 67. Group strength controls pressure, relative group
share controls pitch bend, and field entropy controls CC74. These are provisional
musical mappings in raw-count space. A receiver must support this MPE configuration
to interpret every dimension as intended.

| Path | Bound / behavior |
| --- | --- |
| Acquisition | Seven-channel one-shot scan; requested 10 ms period, 100 ms driver timeout; scan completion timestamp and span retained |
| Raw transport | Static 16-frame queue; cumulative dropped frames, sequence numbers and scan errors exposed |
| Control | Static latest-frame queue; overwritten intermediate controls counted as `control_skips` |
| Calibration | 32 × 14 maximum samples; fixed scratch arrays; four queued epoch records |
| Expression | At most 50 updates/s per member, coalesced when unchanged; raw scans are not MIDI events |
| USB | Static 256-packet pending ring; at most 32 reads and 32 writes per task iteration |
| Backpressure | Clear obsolete pending packets, offer panic and fresh configuration, then allow retrigger; count recovery events |
| Stale timeout | 250 ms in device timestamp space; note release still depends on a functioning USB transport |
| Memory | Fixed acquisition/control/calibration/MIDI task storage; SDK initialization may allocate internally |

`scan_span_us` covers the software scan/read interval. Channels are sequential,
not simultaneous. A requested period is not a measured sample rate, and a stale
timeout is not physical touch-to-sound latency. The music task uses a fresh clock
after receiving a frame so a higher-priority acquisition timestamp cannot be
mistaken for a clock reversal.

Disconnect discards local USB state; reconnect offers all-notes-off/all-sound-off,
zone setup and fresh expression before subsequent note activation. No software can
deliver a panic over a disconnected or stalled cable. Verify receiver behavior in
the later physical USB campaign.

## Software evidence and primary references

`tests/native_field_midi.c` exercises the same header-only calibration/MPE core with
the portable C feature/filter implementation. It checks explicit startup, frozen
holds, invalid channels, stale release, bounded legal USB MIDI event packets,
coalescing and calibration gaps under AddressSanitizer and UndefinedBehaviorSanitizer.
LeakSanitizer is disabled in the ptraced cloud harness; the tested core allocates
no heap memory.

- [ESP-IDF v5.5.2 MIDI example](https://github.com/espressif/esp-idf/tree/v5.5.2/examples/peripherals/usb/device/tusb_midi)
- [Pinned esp_tinyusb 2.0.1](https://components.espressif.com/components/espressif/esp_tinyusb/versions/2.0.1/readme)
- [ESP32-S3 touch driver](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-reference/peripherals/cap_touch_sens.html)
- [USB MIDI 1.0 specification](https://www.usb.org/sites/default/files/midi10.pdf)
- [MIDI Polyphonic Expression specification](https://midi.org/midi-polyphonic-expression-mpe-specification)

No implementation or qualification claim is inherited from an adjacent repository.
