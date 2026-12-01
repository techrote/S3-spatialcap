#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include "../firmware/common/field_core.h"

static void events_valid(const sc_events_t *events) {
    assert(events->count <= SC_EVENT_CAPACITY);
    for (unsigned i = 0; i < events->count; ++i) {
        const uint8_t *p = events->packet[i];
        assert(p[0] >= 8 && p[0] <= 14);
        assert(p[1] >= 0x80 && p[1] <= 0xef);
        assert(p[2] <= 127 && p[3] <= 127);
    }
}

static void large_count_precision(void) {
    /* Contract-domain regression, not a claim about physical S3 count limits. */
    const uint32_t offsets[] = {UINT32_C(16777216), UINT32_C(4000000000), UINT32_MAX - 64};
    const float position[1][3] = {{0, 0, 0}};
    const bool valid[1] = {true};
    for (unsigned case_no = 0; case_no < sizeof(offsets) / sizeof(offsets[0]); ++case_no) {
        sc_field_t field;
        assert(sc_field_init(&field, 1));
        sc_field_request_calibration(&field);
        uint32_t raw[1], base = offsets[case_no];
        uint64_t now = 0;
        for (unsigned i = 0; i < SC_CALIBRATION_FRAMES; ++i) {
            raw[0] = base + i % 2;
            now += 10000;
            assert(sc_field_update(&field, raw, valid, position, now));
        }
        assert(field.ready && field.baseline[0] == (double)base + 0.5);
        assert(field.noise[0] == 2.0f);
        char emitted[64], expected[64];
        snprintf(emitted, sizeof(emitted), "%.3f", field.baseline[0]);
        snprintf(expected, sizeof(expected), "%" PRIu32 ".500", base);
        assert(strcmp(emitted, expected) == 0);  /* Same format used by epoch metadata. */
        raw[0] = base + 11;
        now += 10000;
        assert(sc_field_update(&field, raw, valid, position, now));
        assert(field.features.active && field.signal[0] == 10.5f);
        assert(field.baseline[0] == (double)base + 0.5);
        raw[0] = base - 1;
        now += 10000;
        assert(sc_field_update(&field, raw, valid, position, now));
        assert(!field.features.active && field.signal[0] == 0);

        /* Preserve the small MAD too; a float conversion before subtraction
         * would collapse these values at the larger count offsets. */
        sc_field_request_calibration(&field);
        const int deviations[4] = {-3, -1, 1, 3};
        for (unsigned i = 0; i < SC_CALIBRATION_FRAMES; ++i) {
            raw[0] = (uint32_t)((int64_t)base + deviations[i % 4]);
            now += 10000;
            assert(sc_field_update(&field, raw, valid, position, now));
        }
        assert(field.baseline[0] == (double)base);
        assert(fabsf(field.noise[0] - 2.9652f) < 0.00001f);
        raw[0] = base + 20;
        now += 10000;
        assert(sc_field_update(&field, raw, valid, position, now));
        assert(field.features.active && field.signal[0] == 20.0f);
    }
}

int main(void) {
    large_count_precision();
    sc_field_t field;
    assert(!sc_field_init(&field, 0)); assert(!sc_field_init(&field, 15));
    assert(sc_field_init(&field, 7));
    uint32_t raw[7] = {50000, 50000, 50000, 50000, 50000, 50000, 50000};
    bool valid[7] = {true, true, true, true, true, true, true};
    const float positions[7][3] = {{0,0,0},{70,0,0},{35,60.622f,0},{-35,60.622f,0},
                                  {-70,0,0},{-35,-60.622f,0},{35,-60.622f,0}};
    uint64_t now = 10000;
    assert(sc_field_update(&field, raw, valid, positions, now));
    assert(!field.ready && !field.features.active);
    sc_field_request_calibration(&field);
    for (unsigned i = 0; i < 32; ++i) {
        for (unsigned j = 0; j < 7; ++j) raw[j] = 49999 + i % 3;
        now += 10000; assert(sc_field_update(&field, raw, valid, positions, now));
    }
    assert(field.ready && !field.calibrating);
    double baseline = field.baseline[0];
    for (unsigned j = 0; j < 7; ++j) raw[j] = 52000 + j * 80;
    sc_mpe_t mpe; sc_mpe_init(&mpe);
    unsigned note_ons = 0, pressure_messages = 0;
    for (unsigned i = 0; i < 1000; ++i) {
        now += 10000; assert(sc_field_update(&field, raw, valid, positions, now));
        sc_events_t events = {0}; sc_mpe_update(&mpe, &field, now, &events); events_valid(&events);
        for (unsigned j = 0; j < events.count; ++j) {
            note_ons += (events.packet[j][1] & 0xf0) == 0x90;
            pressure_messages += (events.packet[j][1] & 0xf0) == 0xd0;
        }
    }
    assert(field.features.active && field.baseline[0] == baseline);
    assert(note_ons == 4 && pressure_messages < 50); /* stable controls do not flood */
    assert(field.features.entropy > 0.9f && isfinite(field.features.spread));
    valid[3] = false; now += 10000;
    assert(!sc_field_update(&field, raw, valid, positions, now));
    assert(!field.features.active);
    sc_events_t release = {0}; sc_mpe_update(&mpe, &field, now, &release); events_valid(&release);
    unsigned offs = 0;
    for (unsigned i = 0; i < release.count; ++i) offs += (release.packet[i][1] & 0xf0) == 0x80;
    assert(offs == 4);
    valid[3] = true; now += 10000; sc_field_update(&field, raw, valid, positions, now);
    sc_events_t enter = {0}; sc_mpe_update(&mpe, &field, now + 20000, &enter); events_valid(&enter);
    sc_events_t stale = {0}; sc_mpe_tick(&mpe, now + 300001, &stale); events_valid(&stale);
    for (unsigned i = 0; i < 4; ++i) assert(!mpe.active[i]);
    sc_events_t reset = {0}; sc_mpe_panic(&mpe, &reset); sc_mpe_configure(&mpe, &reset); events_valid(&reset);
    assert(reset.count == 45);
    assert(!sc_field_update(&field, raw, valid, positions, now - 100));
    assert(!field.features.active);
    sc_field_request_calibration(&field);
    for (unsigned i = 0; i < 15; ++i) { now += 10000; sc_field_update(&field, raw, valid, positions, now); }
    assert(field.collected == 15);
    now += 300000; sc_field_update(&field, raw, valid, positions, now);
    assert(field.collected == 1 && !field.ready);
    puts("native calibration, hold, direct-vector MPE, faults and stale release PASS");
    return 0;
}
