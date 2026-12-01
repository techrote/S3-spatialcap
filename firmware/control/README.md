# Portable field control specimen

This independent C99 specimen makes a small useful part of the host laboratory
available to embedded control loops. It has no heap allocation, device I/O, interrupts,
RTOS, MIDI or geometry dependency. Call it from an ordinary task after acquisition and
calibration; preserve raw records separately. No firmware specimen is required to use it.

Implemented functions:

- `sc_extract_features`: nonnegative strength, normalized vector, electrode centroid,
  RMS spread, normalized entropy, dominance and validity for at most 14 electrodes.
- `sc_one_euro_update`: timestamped adaptive low-pass control filtering with stale reset,
  per-channel invalid/re-entry behavior and no dynamic allocation.
- `sc_presence_update`: activation/release hysteresis and dwell with stale release.

`active == false` makes the centroid **unavailable**, even though the cleared C storage
contains zeros. The vector is not an absolute XYZ measurement. Invalid channels retain
an explicit mask. Callers must check return status before using output. Timestamp errors
do not silently update state. Position arrays and signal values must remain finite.

The caller owns all arrays and structs. State sizes are compiler-dependent and can be
recorded with `sizeof(sc_features)`, `sizeof(sc_one_euro)` and `sizeof(sc_presence_gate)`.
Each update does bounded O(N) work, N <= 14; logarithm/square-root costs and platform
floating-point costs remain part of the eventual target benchmark. No device CPU-time,
frame-rate or latency claim follows from this implementation.

## Hosted validation

```sh
cc -std=c99 -Wall -Wextra -Werror -pedantic -c firmware/control/spatialcap_control.c -o /tmp/spatialcap_control.o
python -m pytest -q tests/test_portable_control.py
```

The Python test harness compiles the real C source as a shared library and compares
its results against host equations across FIELD-1/7/3D/DUAL/13, channel faults,
nonfinite samples, missing intervals, stale frames and presence transitions. It checks
finite-precision tolerances, not bit identity. A missing C compiler yields an explicit
skipped test, not a build claim.

This specimen is **host-compiled** and is incorporated in the separately cross-built
[native USB MIDI candidate](../usb_midi/README.md). Physical device timing remains NOT RUN.
The portable core itself does not own acquisition GPIOs, USB descriptors or consoles. Nonlinear solvers, calibration, gestures and instruments remain separately
replaceable experiments; the C core is deliberately small.
