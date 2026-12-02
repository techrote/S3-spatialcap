# Phase Field computational target preparation

Portable C99 single-precision phase network; seven fixed voices, no heap allocation in the numerical core, separate control and sample API, per-channel validity mask, monotonic timestamp, 250 ms watchdog. This specimen is a computational candidate only: no acquisition, USB, audio peripheral, task or GPIO integration, no flash image and no physical rate or latency claim.

The Linux host witness consumes the same synthetic FIELD-7 trace as the JavaScript gallery and emits stereo PCM. The package generator records state size, WAV hash, RMS comparison and source identity. C floating-point output is not expected to be bit-identical to JS Float64. Compare measured differences, do not declare target performance from host execution. A real S3 target benchmark must report cycles, block-time distribution, memory and competing acquisition load before deployment.
