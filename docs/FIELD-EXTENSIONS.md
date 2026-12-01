# Field extensions: shield, ACTIVE and NET

**Draft/HOLD; physical effects NOT RUN.** Native standalone S3 sensing remains the baseline.
These are bounded follow-up questions after [P0/P1](PHYSICAL-CAMPAIGN.md), with no new
firmware features or mandatory external dependencies.

## Driven shielding

Conceptually, a conductor following a sensing electrode's potential can change unwanted
coupling. It also changes the field seen by the hand; useful response may decrease.
The S3 V2 peripheral exposes shielding through its waterproof configuration. Espressif
documents synchronous charge/discharge, a fixed shield channel 14 and configurable drive
strength for its load. The optional immersion guard has different behaviour and can stop
ordinary scanning. Applicability to free-space musical control requires measurement.
[ESP-IDF v5.5.2 touch documentation][touch]

The current **unshielded FIELD-13 profile senses on GPIO1,2,4–14**, including GPIO14.
GPIO14 cannot retain that ordinary sensing role when assigned to shield drive. With GPIO3
still unaudited and excluded, reserving GPIO14 leaves at most **12 ordinary sensing pins**;
an additional guard role may reduce the musical array further. The silicon count of 13
non-shield channels includes GPIO3 and does not approve its use on a particular board.
See [the pin audit and wiring contract](HARDWARE.md).

Before any shield candidate, define its shape, spacing, wire/load, drive setting and
channel roles. Examine phase/settling relative to each channel, waveform loading, update
freshness and whether changing mode changes acquisition timing or thresholds. A large
conductive plane is an uncharacterized load. Keep configuration changes in separate raw
sessions and calibrate each condition independently. A future implementation must reserve
pins explicitly, configure the documented peripheral state and expose mode/fault metadata.

| Hypothesis | Independent variable | Required measurement | Outcome and interpretation |
| --- | --- | --- | --- |
| Shield geometry changes nuisance coupling more than useful response | None, passive board-ground shield, vendor-supported driven shield; matched shape | Idle raw variation, independently positioned hand deltas, held-out detection and wiring topology | Better repeatability supports that configuration; reduced signal or no gain argues against it |
| A shield load/drive choice preserves coherent measurement | Shield area/spacing and one documented drive setting at a time | Appropriate nonintrusive waveform observations, scan span, stale/invalid counts and repeatability | Phase/settling or update failures reject that setting; passing does not establish range |

The [synthetic model](SYNTHETIC-MODEL.md) offers explicit signal/noise multipliers for shield
sensitivity studies. Those chosen factors do not model drive circuits, phase, load or
stability and cannot predict a hardware benefit.

## SPATIALCAP-ACTIVE

Known external excitation and separate receivers could create additional observations:
responses indexed by electrode and excitation condition, rather than one self-capacitance
vector. The research question is whether those observations distinguish poses that native
sensing confuses. Greater amplitude alone does not establish extra spatial information.

A primary example of the architecture is Microchip's MGC3130 documentation: one transmitter,
five receivers, analog conditioning and a processing unit. This is an architectural
comparison only; none of that device's performance transfers to an S3 touch input.
[Microchip DS41685A, chapter 1][active]

An independent ACTIVE specimen would need a defined analog interface, voltage/input
protection, excitation scheduling, receive settling, demodulation or suitable conversion,
cross-channel leakage characterization and an explicit timing reference. Excitation
amplitude, orientation or frequency diversity is useful only if it survives nuisance
changes and improves held-out conditioning/error or direct musical control enough to
justify those costs. S3's documented V2 native driver supports one sampling-configuration
set; this proposal does not assume native frequency hopping. [ESP-IDF v5.5.2][touch]

**Experiment:** after identifying a native ambiguity, vary one independently characterized
excitation condition while holding geometry/pose fixed. Measure raw receive responses,
noise, cross-coupling, calibration effort and held-out discrimination under gain/orientation
changes. Improvement across independent trials supports another development step;
redundancy, interference or prohibitive complexity supports keeping native field control.
External signals must use an engineered interface; this proposal does not authorize
connecting a driven source directly to touch inputs.

## FIELD-NET only for a concrete separated-group experiment

A justified first question is whether two physically separated left/right groups work
better with short local electrode leads and one controller per group than with one
controller and longer leads. This compares complete electrical arrangements, including
power and grounding. Standalone operation is the reference condition.

Preserve a raw stream per device with device/boot identity, sequence, local monotonic time,
channel order, scan span, calibration epochs and cumulative drops. Cross-device fusion
needs an estimated clock offset **and drift**, synchronization residuals, packet age,
loss/duplicate/out-of-order counts and a stated maximum permitted inter-group skew.
An affine clock mapping is a candidate model; residuals must be measured. Local
`esp_timer_get_time()` reports time since initialization and resets after deep sleep; it
does not establish a shared clock. [ESP-IDF v5.5.2 ESP Timer][timer]

Record bounded buffering, late-frame rejection and stale-control release separately from
immutable source data. Host arrival order is not a simultaneous scan. If ESP-NOW is later
chosen, its successful send callback concerns MAC-layer delivery; application receipt
needs separate accounting, and callbacks should hand bounded work to a queue.
[ESP-IDF v5.5.2 ESP-NOW][network]

**Experiment:** vary group separation/lead arrangement and then controlled delay, loss and
clock skew, one factor at a time. Measure raw signal changes, clock-fit residuals, usable
paired-frame coverage and musical control discontinuities. If local acquisition improves
but fusion fails, retain independent left/right controls. If the added radio/clock burden
offers no useful improvement, stop the NET lane. No network stack, throughput, wireless
range, synchronization accuracy or physical latency is qualified by this mission.

[touch]: https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-reference/peripherals/cap_touch_sens.html
[timer]: https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-reference/system/esp_timer.html
[network]: https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32s3/api-reference/network/esp_now.html
[active]: https://www.microchip.com/content/dam/mchp/documents/OTH/ProductDocuments/UserGuides/41685A.pdf
