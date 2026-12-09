#include "mteas_core.h"

/* ------------------------------------------------------------ detector */

float mc_block_energy(const int16_t *s, size_t n)
{
    if (!s || n == 0) return 0.0f;
    int64_t sum = 0;
    for (size_t i = 0; i < n; i++) {
        int32_t v = s[i];
        sum += (v < 0) ? -v : v;
    }
    return (float)((double)sum / (double)n);
}

/* 3-block moving average, identical to mteas/clap_detector.py moving_average(x, 3). */
static float smoothed(const float *e, size_t n, size_t i)
{
    size_t lo = (i > 1) ? i - 1 : 0;
    size_t hi = (i + 2 < n) ? i + 2 : n;      /* exclusive */
    float sum = 0.0f;
    for (size_t k = lo; k < hi; k++) sum += e[k];
    return sum / (float)(hi - lo);
}

int mc_detect_claps(const float *energy, size_t n, float block_s,
                    float threshold, float refractory_s,
                    float *times, size_t max_times)
{
    int count = 0;
    int in_run = 0, have_last = 0;
    size_t start = 0, last_s = 0, last_e = 0;

#define FLUSH_LAST()                                                         \
    do {                                                                     \
        if (have_last) {                                                     \
            if (times && (size_t)count < max_times)                          \
                times[count] = ((float)(last_s + last_e) / 2.0f) * block_s;  \
            count++;                                                         \
        }                                                                    \
    } while (0)
#define END_RUN(s_, e_)                                                      \
    do {                                                                     \
        if (have_last && (float)((s_) - last_e) * block_s < refractory_s) {  \
            last_e = (e_);                       /* merge into previous */   \
        } else {                                                             \
            FLUSH_LAST();                                                    \
            last_s = (s_); last_e = (e_); have_last = 1;                     \
        }                                                                    \
    } while (0)

    for (size_t i = 0; i < n; i++) {
        float sm = smoothed(energy, n, i);
        if (sm >= threshold && !in_run) {
            in_run = 1;
            start = i;
        } else if (sm < threshold && in_run) {
            in_run = 0;
            END_RUN(start, i - 1);
        }
    }
    if (in_run) END_RUN(start, n - 1);
    FLUSH_LAST();
    return count;
#undef END_RUN
#undef FLUSH_LAST
}

int mc_suggest_threshold(const float *ambient, size_t n)
{
    const float min_t = 300.0f, max_t = 3000.0f, factor = 3.5f;
    if (!ambient || n == 0) return (int)min_t;
    if (n > MC_MAX_AMBIENT) n = MC_MAX_AMBIENT;

    float sorted[MC_MAX_AMBIENT];
    for (size_t i = 0; i < n; i++) {           /* insertion sort: n is small */
        float v = ambient[i];
        size_t j = i;
        while (j > 0 && sorted[j - 1] > v) { sorted[j] = sorted[j - 1]; j--; }
        sorted[j] = v;
    }
    size_t idx = (size_t)(0.95 * (double)n);
    if (idx > n - 1) idx = n - 1;
    float t = sorted[idx] * factor;
    if (t < min_t) t = min_t;
    if (t > max_t) t = max_t;
    return (int)t;
}

/* ------------------------------------------------------- state machine */

mc_category_t mc_category_for(int claps)
{
    switch (claps) {
    case 2:  return MC_CAT_HEALTH;
    case 3:  return MC_CAT_FIRE;
    case 4:  return MC_CAT_DANGER;
    default: return MC_CAT_GENERAL;
    }
}

const char *mc_category_name(mc_category_t c)
{
    switch (c) {
    case MC_CAT_HEALTH: return "health";
    case MC_CAT_FIRE:   return "fire";
    case MC_CAT_DANGER: return "danger";
    default:            return "general";
    }
}

void mc_fsm_init(mc_fsm_t *f, float threshold, float block_s, float clap_window_s,
                 int min_claps, int countdown_s)
{
    f->threshold = threshold;
    /* block_s <= 0 (or NaN) would divide by zero below and freeze the countdown */
    if (!(block_s >= 0.001f)) block_s = 0.001f;
    f->block_s = block_s;
    f->refractory_s = 0.25f;
    f->clap_window_s = clap_window_s;
    f->min_claps = min_claps;
    f->countdown_s = countdown_s;
    f->state = MC_IDLE;
    f->n = 0;
    float w = clap_window_s / block_s + 0.5f;     /* float first: avoids UB on huge/NaN casts */
    size_t wb;
    if (!(w >= 1.0f)) wb = 1;
    else if (w >= (float)MC_MAX_WINDOW_BLOCKS) wb = MC_MAX_WINDOW_BLOCKS;
    else wb = (size_t)w;
    f->window_blocks = wb;
    f->tick_acc_s = 0.0f;
    f->claps = 0;
    f->category = MC_CAT_GENERAL;
    f->remaining = 0;
}

mc_event_t mc_fsm_push(mc_fsm_t *f, float energy)
{
    switch (f->state) {
    case MC_IDLE:
        if (energy >= f->threshold) {          /* first clap opens the window */
            f->state = MC_COLLECTING;
            f->n = 0;
            f->energies[f->n++] = energy;
            return MC_EV_WINDOW_OPEN;
        }
        return MC_EV_NONE;

    case MC_COLLECTING:
        f->energies[f->n++] = energy;
        if (f->n < f->window_blocks) return MC_EV_NONE;
        f->claps = mc_detect_claps(f->energies, f->n, f->block_s, f->threshold,
                                   f->refractory_s, NULL, 0);
        if (f->claps >= f->min_claps) {
            f->category = mc_category_for(f->claps);
            f->remaining = f->countdown_s;
            f->tick_acc_s = 0.0f;
            f->state = MC_COUNTDOWN;
            return MC_EV_COUNTDOWN_START;
        }
        f->state = MC_IDLE;
        return MC_EV_MISMATCH;

    case MC_COUNTDOWN:
        f->tick_acc_s += f->block_s;
        if (f->tick_acc_s >= 1.0f) {
            f->tick_acc_s -= 1.0f;
            f->remaining--;
            if (f->remaining <= 0) {
                f->remaining = 0;
                f->state = MC_IDLE;
                return MC_EV_ALERT;
            }
            return MC_EV_COUNTDOWN_TICK;
        }
        return MC_EV_NONE;
    }
    return MC_EV_NONE;
}

mc_event_t mc_fsm_cancel(mc_fsm_t *f)
{
    if (f->state == MC_COUNTDOWN) {
        f->state = MC_IDLE;
        f->remaining = 0;
        return MC_EV_CANCELLED;
    }
    return MC_EV_NONE;
}
