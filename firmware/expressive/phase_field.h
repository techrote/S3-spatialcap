/* Portable computational specimen, not a hardware sensing/audio qualification. */
#ifndef SC_PHASE_FIELD_H
#define SC_PHASE_FIELD_H
#include <stddef.h>
#include <stdint.h>
#define SC_PHASE_N 7
typedef struct {
  float fs, shape, alpha, motion, level, phase[SC_PHASE_N], w[SC_PHASE_N], target[SC_PHASE_N], previous_p[SC_PHASE_N], frequency[SC_PHASE_N];
  uint64_t timestamp_us;
  uint32_t since;
  uint8_t valid, previous_active, live, have_time;
} sc_phase;
int sc_phase_init(sc_phase *s, float fs, float shape);
void sc_phase_panic(sc_phase *s);
int sc_phase_control(sc_phase *s,const float values[SC_PHASE_N],uint8_t valid,uint64_t timestamp_us);
void sc_phase_sample(sc_phase *s,float *left,float *right);
#endif
