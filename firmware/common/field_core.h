/* Bounded portable calibration + direct-vector MPE. Physical tests NOT RUN. */
#ifndef SPATIALCAP_FIELD_CORE_H
#define SPATIALCAP_FIELD_CORE_H
#include "../control/spatialcap_control.h"
#include <string.h>
#include <math.h>
#include <float.h>

#if FLT_RADIX != 2 || DBL_MANT_DIG < 33
#error "Calibration requires exact uint32 counts and half-count medians in double"
#endif

#define SC_CALIBRATION_FRAMES 32
#define SC_MIDI_VOICES 4
#define SC_EVENT_CAPACITY 64

typedef struct {
    unsigned channels, collected;
    bool ready, calibrating, seen_time;
    uint64_t last_us;
    uint32_t startup[SC_CALIBRATION_FRAMES][SC_MAX_CHANNELS];
    double baseline[SC_MAX_CHANNELS];
    float noise[SC_MAX_CHANNELS], signal[SC_MAX_CHANNELS];
    sc_features features;
    sc_one_euro filter;
    bool presence;
} sc_field_t;

static inline float sc_clampf(float v, float lo, float hi) {
    return v < lo ? lo : v > hi ? hi : v;
}
static inline bool sc_field_init(sc_field_t *s, unsigned channels) {
    if (!s || channels < 1 || channels > SC_MAX_CHANNELS) return false;
    memset(s, 0, sizeof(*s)); s->channels = channels;
    sc_filter_config config = {1.5f, 0.025f, 1.0f, 250000};
    return sc_one_euro_init(&s->filter, channels, config) == SC_OK;
}
static inline void sc_field_silence(sc_field_t *s) {
    s->presence = false;
    memset(s->signal, 0, sizeof(s->signal)); memset(&s->features, 0, sizeof(s->features));
    s->filter.initialized = false;
}
static inline void sc_field_request_calibration(sc_field_t *s) {
    s->ready = false; s->calibrating = true; s->collected = 0; sc_field_silence(s);
}
/* Binary double preserves every uint32 input and the exact half-count median.
 * Scratch remains fixed-size; conversion to float happens only after centering. */
static inline double sc_median32(double *values) {
    for (unsigned i = 1; i < SC_CALIBRATION_FRAMES; ++i) {
        double v = values[i]; unsigned j = i;
        while (j && values[j - 1] > v) { values[j] = values[j - 1]; --j; }
        values[j] = v;
    }
    return 0.5 * (values[15] + values[16]);
}
static inline bool sc_field_update(sc_field_t *s, const uint32_t *raw,
                                   const bool *valid, const float (*positions)[3], uint64_t t_us) {
    if (!s || !raw || !valid || !positions || !s->channels || s->channels > SC_MAX_CHANNELS) return false;
    if (s->seen_time && t_us <= s->last_us) { sc_field_silence(s); return false; }
    uint64_t gap = s->seen_time ? t_us - s->last_us : 0;
    s->last_us = t_us; s->seen_time = true;
    if (s->calibrating && gap > 250000) s->collected = 0;
    bool complete = true;
    for (unsigned i = 0; i < s->channels; ++i)
        complete &= valid[i] && raw[i] > 0 && raw[i] < UINT32_MAX;
    if (!complete) { s->collected = 0; sc_field_silence(s); return false; }
    if (s->calibrating) {
        memcpy(s->startup[s->collected++], raw, s->channels * sizeof(uint32_t));
        if (s->collected == SC_CALIBRATION_FRAMES) {
            double scratch[SC_CALIBRATION_FRAMES];
            for (unsigned i = 0; i < s->channels; ++i) {
                for (unsigned j = 0; j < SC_CALIBRATION_FRAMES; ++j) scratch[j] = (double)s->startup[j][i];
                s->baseline[i] = sc_median32(scratch);
                for (unsigned j = 0; j < SC_CALIBRATION_FRAMES; ++j)
                    scratch[j] = fabs((double)s->startup[j][i] - s->baseline[i]);
                s->noise[i] = (float)fmax(2.0, 1.4826 * sc_median32(scratch));
            }
            s->ready = true; s->calibrating = false;
        }
        sc_field_silence(s); return true;
    }
    if (!s->ready || gap > 250000) { sc_field_silence(s); return true; }
    float peak_snr = 0, positive[SC_MAX_CHANNELS] = {0};
    for (unsigned i = 0; i < s->channels; ++i) {
        float delta = (float)((double)raw[i] - s->baseline[i]);
        peak_snr = fmaxf(peak_snr, delta / s->noise[i]);
        positive[i] = delta > 3 * s->noise[i] ? delta : 0;
    }
    if (peak_snr < (s->presence ? 3.0f : 5.0f)) { sc_field_silence(s); return true; }
    s->presence = true;
    uint16_t mask = (uint16_t)((1u << s->channels) - 1u), output_mask = 0;
    bool reset = false;
    if (sc_one_euro_update(&s->filter, positive, mask, t_us, s->signal, &output_mask, &reset) != SC_OK) {
        sc_field_silence(s); return false;
    }
    return sc_extract_features(s->signal, positions, s->channels, output_mask, 0.001f, &s->features) == SC_OK;
}

typedef struct { unsigned count; uint8_t packet[SC_EVENT_CAPACITY][4]; } sc_events_t;
typedef struct {
    bool active[SC_MIDI_VOICES], configured, seen_input;
    int pressure[SC_MIDI_VOICES], timbre[SC_MIDI_VOICES], bend[SC_MIDI_VOICES];
    uint64_t last_emit_us, last_input_us;
} sc_mpe_t;

static inline void sc_emit(sc_events_t *out, uint8_t status, uint8_t a, uint8_t b) {
    if (out->count >= SC_EVENT_CAPACITY) return;
    uint8_t *p = out->packet[out->count++];
    p[0] = status >> 4; p[1] = status; p[2] = a & 127; p[3] = b & 127;
}
static inline void sc_rpn(sc_events_t *out, unsigned ch, unsigned parameter, unsigned value) {
    sc_emit(out, 0xb0 | ch, 101, 0); sc_emit(out, 0xb0 | ch, 100, parameter);
    sc_emit(out, 0xb0 | ch, 6, value); sc_emit(out, 0xb0 | ch, 38, 0);
    sc_emit(out, 0xb0 | ch, 101, 127); sc_emit(out, 0xb0 | ch, 100, 127);
}
static inline void sc_mpe_init(sc_mpe_t *m) {
    memset(m, 0, sizeof(*m));
    for (unsigned i = 0; i < SC_MIDI_VOICES; ++i) m->pressure[i] = m->timbre[i] = m->bend[i] = -1;
}
static inline void sc_mpe_configure(sc_mpe_t *m, sc_events_t *out) {
    sc_rpn(out, 0, 6, SC_MIDI_VOICES);
    for (unsigned i = 0; i < SC_MIDI_VOICES; ++i) sc_rpn(out, i + 1, 0, 48);
    m->configured = true;
}
static const uint8_t sc_notes[SC_MIDI_VOICES] = {48, 55, 60, 67};
static inline void sc_mpe_release(sc_mpe_t *m, sc_events_t *out) {
    for (unsigned i = 0; i < SC_MIDI_VOICES; ++i) {
        if (m->active[i]) {
            sc_emit(out, 0x80 | (i + 1), sc_notes[i], 0);
            sc_emit(out, 0xd0 | (i + 1), 0, 0); sc_emit(out, 0xe0 | (i + 1), 0, 64);
        }
        m->active[i] = false; m->pressure[i] = m->timbre[i] = m->bend[i] = -1;
    }
}
static inline void sc_mpe_panic(sc_mpe_t *m, sc_events_t *out) {
    sc_mpe_release(m, out);
    for (unsigned ch = 0; ch <= SC_MIDI_VOICES; ++ch) {
        sc_emit(out, 0xb0 | ch, 64, 0); sc_emit(out, 0xb0 | ch, 123, 0); sc_emit(out, 0xb0 | ch, 120, 0);
    }
}
static inline void sc_mpe_tick(sc_mpe_t *m, uint64_t now_us, sc_events_t *out) {
    if (m->seen_input && (now_us < m->last_input_us || now_us - m->last_input_us > 250000)) sc_mpe_release(m, out);
}
static inline void sc_mpe_update(sc_mpe_t *m, const sc_field_t *field, uint64_t t_us, sc_events_t *out) {
    if (m->seen_input && t_us <= m->last_input_us) { sc_mpe_release(m, out); return; }
    m->last_input_us = t_us; m->seen_input = true;
    if (!m->configured) sc_mpe_configure(m, out);
    if (!field->features.active) { sc_mpe_release(m, out); return; }
    if (t_us - m->last_emit_us < 20000) return;
    m->last_emit_us = t_us;
    float groups[SC_MIDI_VOICES] = {0};
    for (unsigned i = 0; i < field->channels; ++i) groups[i % SC_MIDI_VOICES] += field->signal[i];
    for (unsigned i = 0; i < SC_MIDI_VOICES; ++i) {
        unsigned ch = i + 1;
        bool present = groups[i] > field->features.strength * 0.06f;
        if (!present) {
            if (m->active[i]) {
                sc_emit(out, 0x80 | ch, sc_notes[i], 0);
                sc_emit(out, 0xd0 | ch, 0, 0); sc_emit(out, 0xe0 | ch, 0, 64);
            }
            m->active[i] = false; m->pressure[i] = m->timbre[i] = m->bend[i] = -1; continue;
        }
        int pressure = (int)sc_clampf(127.0f * groups[i] / (groups[i] + 1200.0f), 1, 127);
        int timbre = (int)sc_clampf(127 * field->features.entropy, 0, 127);
        int bend = (int)sc_clampf(8192 + 2048 * (4 * groups[i] / field->features.strength - 1), 0, 16383);
        if (bend != m->bend[i]) sc_emit(out, 0xe0 | ch, bend & 127, bend >> 7);
        if (pressure != m->pressure[i]) sc_emit(out, 0xd0 | ch, pressure, 0);
        if (timbre != m->timbre[i]) sc_emit(out, 0xb0 | ch, 74, timbre);
        if (!m->active[i]) sc_emit(out, 0x90 | ch, sc_notes[i], 96);
        m->active[i] = true; m->bend[i] = bend; m->pressure[i] = pressure; m->timbre[i] = timbre;
    }
}
#endif
