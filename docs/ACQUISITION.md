# Acquisition candidate and cloud qualification

**Draft/HOLD.** Physical acquisition, sensing range, noise, grounding, scan throughput
and latency remain **NOT RUN**.

The implemented specimen is [`firmware/acquisition`](../firmware/acquisition/README.md).
SDK: ESP-IDF v5.5.2 (`30aaf64524299d3bde422ca9a2848090d1bc5d0f`). Hosted builds used
Xtensa GCC 14.2.0, Espressif release `esp-14.2.0_20251107`.

## Qualified compilation profiles

| Profile | Effective sensing GPIOs | Transport | Requested period | Build |
| --- | --- | --- | --- | --- |
| FIELD-1 | 4 | UART0 921600, GPIO43/44 | 10 ms | PASS |
| FIELD-7 | 4–10 | UART0 921600, GPIO43/44 | 10 ms | PASS |
| FIELD-13 unshielded | 1,2,4–14 | UART0 921600, GPIO43/44 | 20 ms | PASS |
| FIELD-7 USB Serial/JTAG | 4–10 | Native USB Serial/JTAG | 10 ms | PASS |

Periods are configuration inputs, not measured sample rates. USB Serial/JTAG is not
USB-OTG MIDI. Independent musical USB candidates are qualified separately. No acquisition
profile drives a shield.

Configuration and artifact hashes are in
[`BUILD-EVIDENCE.json`](../firmware/acquisition/BUILD-EVIDENCE.json). Local source revisions
at configure time accompany the application source SHA256; later integration commits can
contain those same bytes. A build does not imply flashing or booting a board.

## Verification caught a configuration error

ESP-IDF's default UART console choice retained 115200 baud despite a defaults-file request
for 921600. The candidate now selects custom UART0, specifies GPIO43/44, and derives metadata
from effective compiled baud. All four profiles were rebuilt after correction.

The reusable check inspects generated configuration and ELF architecture:

```bash
cd firmware/acquisition
python verify_build.py build --profile field7
python verify_build.py build-field1 --profile field1
python verify_build.py build-field13 --profile field13
python verify_build.py build-usj --profile usb-serial-jtag
```

It checks ESP32-S3 target, 32-bit Xtensa ELF, channel mask, RTOS tick and actual transport
settings, then emits hashes and sizes of application, bootloader and partition artifacts.

## Timing and failure boundaries

One-shot acquisition creates a completed **sequence of measurements**, not simultaneous
array samples. No next scan starts before all raw registers are read. The scan/read interval
is a conservative timing bound; unknown per-channel instants are not invented. The pinned
driver yields scheduler ticks while waiting. Future rate studies must use captured timing.

Static stacks and a bounded static queue separate acquisition from serialization. Queue
loss increments a cumulative counter and leaves sequence gaps. Scan failures retain invalid
frames and a separate error count. `deadline_misses` counts scan/read attempts exceeding the
configured period; host timestamp-gap statistics reveal further scheduling/transport
effects. These counters do not measure end-to-end musical latency.

Firmware does not adapt baseline. Three warm-up scans initialize registers only. Verified
idle calibration belongs to the host and remains separate metadata, preserving raw evidence
for future algorithms.

## Physical entry point

Begin with FIELD-1 and actual board audit. Capture wire bytes, device metadata, invalid
frames and raw SHA256, then replay unchanged records. The [FIELD-7 printable template](../hardware/field7-template.svg)
is a proposed fixture: print at 100%, verify its 50 mm scale and insulate electrodes.
It does not establish range or positional accuracy. Flash/recovery references are in the
firmware README. Electrical and measurement contracts remain in
[HARDWARE.md](HARDWARE.md) and [MEASUREMENT.md](MEASUREMENT.md).
