# Native ESP32-S3 acquisition candidate

**Draft/HOLD. Physical boot, sensing, range, throughput and latency: NOT RUN.**

Candidate board: ESP32-S3-DevKitC-1, provisional GPIO4–10 for FIELD-7. The owner's exact
module and actual pin access remain to be recorded. SDK pin: **ESP-IDF v5.5.2**, commit
`30aaf64524299d3bde422ca9a2848090d1bc5d0f`. Source rejects a different SDK version until
qualification is updated. The pinned SDK's `tools/tools.json` defines toolchain versions.

## Build

Install the official ESP-IDF v5.5.2 environment for ESP32-S3 and activate its shell
(ESP-IDF PowerShell on Windows).

```bash
cd firmware/acquisition
idf.py set-target esp32s3
idf.py build
```

Default raw output uses **UART0 at 921600 baud** through the board USB-to-UART bridge,
leaving USB-OTG unclaimed. Bridge and native USB connectors differ; check the exact board.

Clean FIELD-1 build, with separate config and build directory:

```bash
idf.py -B build-field1 -D SDKCONFIG=sdkconfig.field1.generated -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.field1' build
```

Replace `field1` with `field13` for the experimental unshielded 13-channel profile. It uses
GPIO1,2,4..14; do not flash it before board audit and lower-channel measurements. Add
`sdkconfig.usb_serial_jtag` to a clean defaults list for native USB Serial/JTAG raw capture.
That is an alternative serial transport, **not USB-OTG MIDI or a composite-device claim**.

`idf.py menuconfig` → SpatialCap configures channel mask, requested period, charge cycles,
scan timeout, queue depth, board audit flag and GPIO3/shield reservation checks. The audit
flag records an operator assertion, not wiring certification. Default flash size is 8 MB;
check the actual module before flashing.

## Flash and recovery

After checking the board, power arrangement and insulated electrode wiring:

```bash
idf.py -p COM7 flash
```

Replace `COM7` with the real bridge port (Linux example `/dev/ttyUSB0`). Close capture and
monitor programs first. Open host capture, then reset the board so capture sees `device_info`.
If boot or the port fails, follow the board vendor's ROM-download sequence, normally hold
BOOT, tap RESET/EN, release BOOT, then use the ROM serial port. Disconnect electrodes if
they affect boot. Do not erase unrelated flash data as a routine step.

## Acquisition contract

SDK controller/channel allocations occur only at startup. Task stacks and bounded queue
storage are static. The acquisition task scans, reads raw counters and enqueues; a separate
logger serializes. Slow transport creates observable drops rather than blocking acquisition.
There are no application ISR callbacks or ISR logs.

Scanning is **sequential**. `t_us` is the device timestamp after the final read;
`scan_span_us` conservatively bounds entering the scan call through that read. Individual
channel completion instants are unknown. Channel order is ascending GPIO. Never label these
samples simultaneous. The SDK one-shot implementation yields scheduler ticks while waiting;
the default 1 kHz RTOS tick and requested 10 ms period are settings, not measured throughput.

Raw counters are used directly. Hardware filtering, proximity accumulation, Wi-Fi and driven
shielding are not enabled. Three warm-up scans initialize registers; they are not an idle
baseline. Host calibration requires separate hands-away authority. Counts are not farads.

The first structured record has `record_type: device_info`, schema `0.2`, source commit,
ELF SHA256, SDK, board profile/audit flag, channel order and acquisition settings. Raw records
obey `schemas/frame-v0.1.schema.json` unchanged. Tagged `status` records every 100 sequence
numbers retain deadline misses, scan errors, queue high-water and dropped totals. Boot
diagnostics are wire evidence, not raw frames.

`seq` advances for every attempted scan. Queue-full drops increment the next delivered
`dropped_total`; scan failures instead retain invalid raw values and count errors. Warm-up
failure aborts visibly. Overruns yield and resume without a busy catch-up loop. Queue loss,
invalid reads and deadline misses are distinct diagnostics.

## First smoke procedure

1. Record actual board/module, flash size, pin access, source/ELF identity and USB/power path.
2. Boot FIELD-1 bare-board and capture metadata, frame progression, validity, scan spans,
   queue and drop counters. This establishes boot/acquisition only.
3. Power off, connect one insulated electrode through the documented near-chip series
   resistor, secure cable/fixture and repeat. Preserve failures.
4. Capture verified hands-away idle, then contact and approach/recede. Determine actual
   polarity/noise from raw values; assume no range.
5. Only then compare FIELD-7 and its sequential scan timing under the same conditions.

See `docs/HARDWARE.md`, `docs/MEASUREMENT.md` and the mission campaign. Compilation does
not execute this procedure or qualify electrical behavior or musical feel.

## Primary sources

- [Pinned touch API](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-reference/peripherals/cap_touch_sens.html)
- [One-shot implementation](https://github.com/espressif/esp-idf/blob/v5.5.2/components/esp_driver_touch_sens/common/touch_sens_common.c)
- [V2 configuration definitions](https://github.com/espressif/esp-idf/blob/v5.5.2/components/esp_driver_touch_sens/hw_ver2/include/driver/touch_version_types.h)
- [DevKitC-1 v1.1 guide](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html)
- [Touch hardware checklist](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)
