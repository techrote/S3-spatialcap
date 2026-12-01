#ifndef SPATIALCAP_CONTROL_H
#define SPATIALCAP_CONTROL_H

/* Optional independent C99 control specimen. No device, heap, USB or RTOS ownership.
 * Input is calibrated positive count deltas. Raw acquisition stays separate. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SC_MAX_CHANNELS 14u
typedef enum { SC_OK = 0, SC_BAD_ARGUMENT = -1, SC_TIME_ORDER = -2 } sc_status;

typedef struct {
    float strength;
    float proportions[SC_MAX_CHANNELS];
    float centroid[3];
    float spread;
    float entropy;
    float dominance;
    uint16_t valid_mask;
    uint8_t valid_count;
    uint8_t dominant_channel;
    bool active; /* centroid is unavailable unless active; never interpret idle as origin. */
} sc_features;

sc_status sc_extract_features(const float *signal, const float (*positions)[3],
                             size_t count, uint16_t valid_mask, float strength_floor,
                             sc_features *out);

typedef struct {
    float min_cutoff_hz;
    float beta;
    float derivative_cutoff_hz;
    uint32_t stale_us;
} sc_filter_config;

typedef struct {
    sc_filter_config config;
    float value[SC_MAX_CHANNELS];
    float previous_raw[SC_MAX_CHANNELS];
    float derivative[SC_MAX_CHANNELS];
    uint64_t last_us;
    uint16_t previous_valid;
    uint8_t count;
    bool initialized;
} sc_one_euro;

sc_status sc_one_euro_init(sc_one_euro *state, size_t count, sc_filter_config config);
sc_status sc_one_euro_update(sc_one_euro *state, const float *values, uint16_t valid_mask,
                            uint64_t t_us, float *out, uint16_t *out_valid_mask,
                            bool *was_reset);

typedef struct {
    float on_threshold;
    float off_threshold;
    uint32_t on_us;
    uint32_t off_us;
    uint32_t stale_us;
    uint64_t last_us;
    uint64_t crossing_us;
    bool active;
    bool initialized;
    bool pending;
} sc_presence_gate;

sc_status sc_presence_init(sc_presence_gate *state, float on_threshold, float off_threshold,
                          uint32_t on_us, uint32_t off_us, uint32_t stale_us);
sc_status sc_presence_update(sc_presence_gate *state, float strength, bool valid,
                            uint64_t t_us, bool *active);

#ifdef __cplusplus
}
#endif
#endif
