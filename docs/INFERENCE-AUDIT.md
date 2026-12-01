# Inference audit: preserve failures, reject unsupported precision

**2026-12-01 · Synthetic model results only · Physical gates NOT RUN · Draft/HOLD.**

This audit records why the initial inverse solver was tightened. Original and audited
aggregates are retained in
[original-summary.json](../evidence/inference-audit-001/original-summary.json) and
[audited-summary.json](../evidence/inference-audit-001/audited-summary.json).
Both runs used seed `20261201`, NumPy `2.3.5`, 245 clean calibration rows and 64 held-out
points per scenario. Errors use surrogate model millimetres. They do not describe
ESP32-S3 sensing performance.

## The important failure

Fitting an unknown global response gain improved the matched-model inverse but also
let the initial solver return plausible coordinates for every tested out-of-volume
sample. Its accepted median error was **168.245 model mm**, even though median relative
fitting residual was only **0.0576**. Forty-nine of those 64 candidates already touched
the search boundary. A good residual alone was insufficient evidence for a position.

The corrected solver checks numerical convergence, search and gain boundaries, local
rank, conditioning and model residual before emitting a coordinate. Its diagnostics
retain those checks individually. LUT/ridge also reject total response strength outside
explicit calibration support. Direct-vector and manifold control remain available;
they do not inherit an XYZ claim from coordinate inference.

| Out-of-volume case | Original accepted | Audited accepted |
| --- | ---: | ---: |
| Lookup | 5/64 | 0/64 |
| Ridge | 0/64 | 0/64 |
| Nonlinear, fixed gain | 2/64 | 0/64 |
| Nonlinear, fitted gain | 64/64 | **6/64** |

**The six remaining fitted-gain false acceptances are retained as negative evidence.**
Their accepted median error is **143.081 model mm**, P95 **162.625 model mm**. This audit
does not establish complete out-of-distribution detection. A model can still fit an
unexpected source with a numerically converged, internally consistent answer.

Matched-model coverage remained 64/64 for both nonlinear variants. Fixed-gain median/P95
errors remained 0.690/2.718 model mm; fitted gain remained 1.578/8.579 model mm. These results
qualify the numerical solver under its assumptions, not physical accuracy.

## Numerical derivatives must not invent dimensions

The initial geometry report counted 18/27 linear-array points as full rank. For the radial
surrogate and collinear electrodes, Y and Z appear through their radial combination; the
model cannot independently resolve both.

At model point `[50, 50, 70]`, the apparent third singular value fell from about `8.95e-8`
at a 1 mm finite-difference step to `8.95e-10` at 0.1 mm and `8.95e-12` at 0.01 mm. It was
a truncation artifact. The implementation now computes differences at two steps, applies
Richardson refinement, and requires resolved singular values to exceed the observed
derivative discrepancy. It records the steps, discrepancy and rank cutoff. Regression
tests vary the step rather than validating one favorable setting.

The audited linear-array result is **0/27 full-rank points**, for both known and unknown
gain. Full rank in another geometry still establishes neither global uniqueness nor
physical sensitivity; geometry, nuisance parameters and numerical scaling must accompany
the comparison.

## Exact aliases cannot be fixed by confidence scoring

Tests retain planar above/below reflection, two-source label permutation and coincident
source rank collapse. In the additive model, two colocated unit-gain sources equal one
source at gain two. The fitted-gain solver can correctly fit that vector while its
single-source interpretation is wrong. Every nonlinear result therefore states its
source-count, forward-model, search-volume and gain assumptions.

Confidence remains a heuristic quality score. The residual-derived local sensitivity
scale is neither a physical error bar nor a model-bias bound. An instrument can use it
for timbral diffusion, but must not present it as a probability of correct XYZ.

## Provenance and verification

The original report recorded git head `d4be9c187cceb5c023d0bb7bdc047154828cf633`; the
audited report recorded `fe7627d6968fb83652f674e00a9b7d76da6c4ceb`. Both completed before
a temporary execution-environment interruption. Original artifact SHA256 digests and
runtime metadata are retained in the summaries. A shared working tree was active, so
recorded heads do not replace final integrated-tree qualification.

All late source commits and both reports survived the interruption. Connector-based
reconstruction was prepared but stopped when the actual workspace returned; **no
reconstructed source was substituted**. Documentation affected by a prior disk-full write
was restored, completed and committed before the interruption.

After restoration, **166 aggregate tests passed**, excluding the then-unfinished native
USB-MIDI harness, using NumPy 2.5.5 and pytest 9.2.0. A first retry failed because the
temporary filesystem was full; redirecting temporary files produced the passing run.
This is separate from the earlier synthetic report runtime. Final firmware, browser and
complete integrated-suite dispositions belong in the mission qualification report.
