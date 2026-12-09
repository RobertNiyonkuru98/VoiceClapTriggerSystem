/*
 * MTEAS portable core: clap detector + trigger state machine.
 *
 * Pure C99, no heap, no OS, no ESP-IDF: it builds on your laptop (tests) and
 * on the ESP32-S3 (firmware/esp32_clap) from the same source.
 * Mirrors mteas/clap_detector.py, so desktop and device behave the same.
 */
#ifndef MTEAS_CORE_H
#define MTEAS_CORE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ------------------------------------------------------------ detector */

/* Mean absolute amplitude of one block of signed 16-bit samples. */
float mc_block_energy(const int16_t *samples, size_t n);

/*
 * Count claps in a series of per-block energies (run/peak based).
 * A clap is one maximal run of (3-block moving-average) energy >= threshold;
 * runs closer than refractory_s are merged. Writes up to max_times clap times
 * (seconds, centre of the run) and returns the TOTAL clap count.
 * times may be NULL.
 */
int mc_detect_claps(const float *energy, size_t n, float block_s,
                    float threshold, float refractory_s,
                    float *times, size_t max_times);

/*
 * Threshold from ambient-noise blocks: 95th percentile * 3.5, clamped to
 * [300, 3000]. Uses at most MC_MAX_AMBIENT blocks (the first ones).
 */
#define MC_MAX_AMBIENT 256
int mc_suggest_threshold(const float *ambient, size_t n);

/* ------------------------------------------------------- state machine */

#define MC_MAX_WINDOW_BLOCKS 256

typedef enum { MC_IDLE = 0, MC_COLLECTING, MC_COUNTDOWN } mc_state_t;

typedef enum {
    MC_EV_NONE = 0,
    MC_EV_WINDOW_OPEN,      /* first clap heard: collecting more              */
    MC_EV_MISMATCH,         /* window closed with too few claps -> idle       */
    MC_EV_COUNTDOWN_START,  /* pattern accepted; claps/category/remaining set */
    MC_EV_COUNTDOWN_TICK,   /* remaining = seconds left                       */
    MC_EV_CANCELLED,        /* cancel pressed during countdown                */
    MC_EV_ALERT             /* countdown reached 0: dispatch now              */
} mc_event_t;

typedef enum { MC_CAT_GENERAL = 0, MC_CAT_HEALTH, MC_CAT_FIRE, MC_CAT_DANGER } mc_category_t;

/* Clap count -> category (2 health, 3 fire, 4 danger, anything else general). */
mc_category_t mc_category_for(int claps);
const char *mc_category_name(mc_category_t c);   /* "health", "fire", "danger", "general" */

typedef struct {
    /* config (set by mc_fsm_init) */
    float threshold;        /* from mc_suggest_threshold() */
    float block_s;          /* seconds per block, e.g. 512/16000 = 0.032 */
    float refractory_s;     /* 0.25 */
    float clap_window_s;    /* all claps must land inside this, e.g. 5.0 */
    int   min_claps;        /* e.g. 2 */
    int   countdown_s;      /* e.g. 8 */
    /* state */
    mc_state_t state;
    float energies[MC_MAX_WINDOW_BLOCKS];
    size_t n, window_blocks;
    float  tick_acc_s;
    /* outputs (valid after the matching event) */
    int           claps;
    mc_category_t category;
    int           remaining;
} mc_fsm_t;

void mc_fsm_init(mc_fsm_t *f, float threshold, float block_s, float clap_window_s,
                 int min_claps, int countdown_s);

/* Feed one block's energy. Returns at most one event per block. */
mc_event_t mc_fsm_push(mc_fsm_t *f, float energy);

/* CANCEL button. Returns MC_EV_CANCELLED if a countdown was running, else MC_EV_NONE. */
mc_event_t mc_fsm_cancel(mc_fsm_t *f);

#ifdef __cplusplus
}
#endif
#endif /* MTEAS_CORE_H */
