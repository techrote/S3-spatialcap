# SpatialCap engineering instructions

Read README.md, docs/ROADMAP.md, docs/HARDWARE.md, docs/MEASUREMENT.md and the active mission issue before changing source.

- Discover current branches, open PRs and issues. Own a bounded experiment; avoid overlapping edits.
- Prefer independent buildable specimens over premature common frameworks. A small shared raw-data contract is useful; do not mandate a synthesis engine, classifier, transport or electrode geometry.
- Begin acquisition work with an exact board and SDK version, accessible GPIOs, strap/reserved-pin audit, explicit sampling schedule and observable raw counts. Never use a binary touch event as the only evidence.
- Distinguish simulated, host-replayed, hosted-build and physically measured results. Label unexecuted hardware checks NOT RUN; never substitute CI for physical qualification.
- Provide a pinned SDK/build path, flash and recovery instructions, pinout, BOM, raw capture, configuration and plots/summary. State sample rate, jitter, dropped frames, noise, range criterion, ground conditions, uncertainty and failures.
- Use unit tests, malformed input tests, deterministic replay and firmware build CI as appropriate. No credentials, generated binaries or unlabelled personal data in source.
- Open reviewable PRs. Keep hardware-dependent claims on HOLD pending owner measurements. Do not merge substantive firmware without appropriate tests and owner-authorized disposition.
- Preserve direct vector mapping alongside coordinate estimation. Do not imply that an uncalibrated centroid or total field amplitude is absolute 3D position.
- Use low-voltage insulated electrodes; no connection to mains, external driven signals on touch inputs, or uncontrolled exposed metal near energized equipment. Document protection and safe wiring.
