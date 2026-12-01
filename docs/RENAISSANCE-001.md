# FIELD-INSTRUMENT-RENAISSANCE-001

Disposition: **Draft/HOLD — cloud software qualification only.**

Intake: 2026-12-01. Source foundation `3635ef52a52cd68327c8ec8163f450d2bfd9c354`.
Issues #1–#11 were read. No prior implementation PR or non-main branch existed at intake.
No physical ESP32-S3, electrodes, USB MIDI host timing or acoustic evaluation is available.

## Delivery plan

Build a native S3 raw acquisition candidate; deterministic synthetic geometry laboratory;
calibration, competing inference and interpretable gestures; independent playable host
instruments; strict capture/replay; reproducible comparisons; and a hypothesis-led physical
campaign. Preserve existing raw v0.1 records. New session metadata carries firmware/configuration
identity, acquisition order, baseline and evidence class. Never replace raw counts with coordinates.

## Concurrent ownership

| Owner | Paths and responsibility |
| --- | --- |
| Principal | session/recording/CLI, integration pipeline, CI, qualification, campaign and synthesis |
| A | `firmware/acquisition/`, `host/spatialcap/geometry.py`, `model.py`, `calibration.py`, related tests/docs/layouts |
| B | `host/spatialcap/features.py`, `inference.py`, `filters.py`, `gestures.py`, related tests/docs |
| C | `host/web/`, `host/spatialcap/instruments.py`, `midi.py`, related tests/docs |

All work stays on `renaissance/field-instrument-001`; no mid-mission branches. Agents stage only
their owned paths and commit coherent milestones. No automatic mainline merge.

## Small host interchange

Host package: `host/spatialcap/`, Python 3.11+, NumPy; tests under `tests/`.
Geometry objects expose `geometry_id`, ordered `electrodes`, `positions` (N×3 millimetres),
and channel count. Electrode position is a model input, never a claim of hand location.
Synthetic forward model accepts geometry, one or more body proxies, and explicit nuisance
parameters; seeded sequences emit raw frames and separate truth labels.

The integration pipeline passes nonnegative calibrated `signal` (NumPy N-vector), `valid`
(boolean N-vector), geometry `positions` and monotonic `t_us` into feature extraction.
Feature dictionaries use `strength`, `proportions`, `centroid`, `spread`, `anisotropy`, `entropy`,
`dominance`, `gradient`, `valid_fraction`, `active`. Inactive centroids are `None`.
Inference adds `position` or `None`, `confidence` in [0,1], `residual`, `method`, `reason`.
Instrument control dictionaries add `t_us`, `signal`, `velocity`, `gesture`, and retain the
feature/inference fields. Coordinate-free instruments consume signal/proportions directly.
No module import may open devices, play audio, start servers or mutate recordings.

The small interchange is optional outside this specimen; no external repository is a runtime
dependency. Immutable raw files and separate derived outputs remain the replay boundary.

## Qualification boundary

Hosted build, deterministic synthetic tests, browser/audio rendering and generated MIDI are
software evidence. Range, physical noise, scan rate, latency, grounding, shielding, XYZ accuracy,
multi-hand separation and musical feel remain **NOT RUN** until a documented physical campaign.

## Delivery checkpoint

The implementation, comparative research and prepared physical campaign are described in
[FIELD-INSTRUMENT-001-FINAL.md](FIELD-INSTRUMENT-001-FINAL.md). Published work remains
on the mission branch in [draft PR #13](https://github.com/techrote/S3-spatialcap/pull/13).
[Issue #12](https://github.com/techrote/S3-spatialcap/issues/12) tracks this mission.
All hardware-related issues remain open until their physical evidence exists.
