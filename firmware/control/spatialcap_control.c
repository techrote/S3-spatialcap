#include "spatialcap_control.h"
#include <float.h>
#include <math.h>
#include <string.h>

static uint16_t channel_bits(size_t count) {
    return (uint16_t)((1u << count) - 1u);
}

sc_status sc_extract_features(const float *signal, const float (*positions)[3],
                             size_t count, uint16_t valid_mask, float strength_floor,
                             sc_features *out) {
    if (!signal || !positions || !out || count == 0 || count > SC_MAX_CHANNELS ||
        !isfinite(strength_floor) || strength_floor < 0) return SC_BAD_ARGUMENT;
    memset(out, 0, sizeof(*out));
    out->dominant_channel = UINT8_MAX;
    valid_mask &= channel_bits(count);
    double total = 0.0;
    for (size_t i = 0; i < count; ++i) {
        for (size_t axis = 0; axis < 3; ++axis)
            if (!isfinite(positions[i][axis])) return SC_BAD_ARGUMENT;
        if (!isfinite(signal[i]) || signal[i] < 0) valid_mask &= (uint16_t)~(1u << i);
        if (valid_mask & (1u << i)) { total += signal[i]; ++out->valid_count; }
    }
    if (!isfinite(total) || total > FLT_MAX) return SC_BAD_ARGUMENT;
    out->strength = (float)total;
    out->valid_mask = valid_mask;
    out->active = total > strength_floor && out->valid_count > 0;
    if (!out->active) return SC_OK;
    for (size_t i = 0; i < count; ++i) {
        if (!(valid_mask & (1u << i))) continue;
        const float weight = (float)(signal[i] / total);
        out->proportions[i] = weight;
        for (size_t axis = 0; axis < 3; ++axis) out->centroid[axis] += weight * positions[i][axis];
        if (weight > out->dominance) { out->dominance = weight; out->dominant_channel = (uint8_t)i; }
        if (weight > 0) out->entropy -= weight * logf(weight);
    }
    double spread2 = 0;
    for (size_t i = 0; i < count; ++i)
        for (size_t axis = 0; axis < 3; ++axis) {
            const double delta = (double)positions[i][axis] - out->centroid[axis];
            spread2 += out->proportions[i] * delta * delta;
        }
    if (!isfinite(spread2) || spread2 > FLT_MAX) { out->active = false; return SC_BAD_ARGUMENT; }
    out->spread = sqrtf((float)spread2);
    out->entropy = out->valid_count > 1 ? out->entropy / logf((float)out->valid_count) : 0;
    return SC_OK;
}

sc_status sc_one_euro_init(sc_one_euro *state, size_t count, sc_filter_config config) {
    if (!state || count == 0 || count > SC_MAX_CHANNELS ||
        !isfinite(config.min_cutoff_hz) || config.min_cutoff_hz <= 0 ||
        !isfinite(config.derivative_cutoff_hz) || config.derivative_cutoff_hz <= 0 ||
        !isfinite(config.beta) || config.beta < 0 || config.stale_us == 0) return SC_BAD_ARGUMENT;
    memset(state, 0, sizeof(*state));
    state->config = config; state->count = (uint8_t)count;
    return SC_OK;
}

static float lowpass_alpha(float cutoff, float dt) {
    const float ratio = 6.283185307179586f * cutoff * dt;
    return isfinite(ratio) ? ratio / (1.0f + ratio) : 1.0f;
}

sc_status sc_one_euro_update(sc_one_euro *state, const float *values, uint16_t valid_mask,
                            uint64_t t_us, float *out, uint16_t *out_valid_mask, bool *was_reset) {
    if (!state || !values || !out || !out_valid_mask || !was_reset ||
        state->count == 0 || state->count > SC_MAX_CHANNELS) return SC_BAD_ARGUMENT;
    if (state->initialized && t_us <= state->last_us) return SC_TIME_ORDER;
    valid_mask &= channel_bits(state->count);
    const bool reset_all = !state->initialized || t_us - state->last_us > state->config.stale_us;
    const float dt = reset_all ? 0 : (float)(t_us - state->last_us) * 1e-6f;
    *was_reset = reset_all;
    for (size_t i = 0; i < state->count; ++i) {
        const uint16_t bit = (uint16_t)(1u << i);
        if (!isfinite(values[i])) valid_mask &= (uint16_t)~bit;
        if (!(valid_mask & bit)) { out[i] = 0; continue; }
        if (reset_all || !(state->previous_valid & bit)) {
            state->value[i] = state->previous_raw[i] = values[i];
            state->derivative[i] = 0; *was_reset = true;
        } else {
            const float raw_derivative = (values[i] - state->previous_raw[i]) / dt;
            const float da = lowpass_alpha(state->config.derivative_cutoff_hz, dt);
            state->derivative[i] += da * (raw_derivative - state->derivative[i]);
            const float cutoff = state->config.min_cutoff_hz + state->config.beta * fabsf(state->derivative[i]);
            state->value[i] += lowpass_alpha(cutoff, dt) * (values[i] - state->value[i]);
            state->previous_raw[i] = values[i];
            if (!isfinite(state->value[i]) || !isfinite(state->derivative[i])) {
                state->value[i] = state->previous_raw[i] = values[i];
                state->derivative[i] = 0; *was_reset = true;
            }
        }
        out[i] = state->value[i];
    }
    state->last_us = t_us; state->previous_valid = valid_mask; state->initialized = true;
    *out_valid_mask = valid_mask;
    return SC_OK;
}

sc_status sc_presence_init(sc_presence_gate *state, float on_threshold, float off_threshold,
                          uint32_t on_us, uint32_t off_us, uint32_t stale_us) {
    if (!state || !isfinite(on_threshold) || !isfinite(off_threshold) ||
        off_threshold < 0 || on_threshold <= off_threshold || stale_us == 0) return SC_BAD_ARGUMENT;
    memset(state, 0, sizeof(*state));
    state->on_threshold = on_threshold; state->off_threshold = off_threshold;
    state->on_us = on_us; state->off_us = off_us; state->stale_us = stale_us;
    return SC_OK;
}

sc_status sc_presence_update(sc_presence_gate *state, float strength, bool valid,
                            uint64_t t_us, bool *active) {
    if (!state || !active || state->stale_us == 0) return SC_BAD_ARGUMENT;
    if (state->initialized && t_us <= state->last_us) return SC_TIME_ORDER;
    const bool stale = state->initialized && t_us - state->last_us > state->stale_us;
    state->initialized = true; state->last_us = t_us;
    if (stale || !valid || !isfinite(strength)) {
        state->active = state->pending = false; *active = false; return SC_OK;
    }
    const bool crossing = state->active ? strength <= state->off_threshold : strength >= state->on_threshold;
    if (!crossing) state->pending = false;
    else {
        if (!state->pending) { state->pending = true; state->crossing_us = t_us; }
        const uint32_t dwell = state->active ? state->off_us : state->on_us;
        if (t_us - state->crossing_us >= dwell) { state->active = !state->active; state->pending = false; }
    }
    *active = state->active; return SC_OK;
}
