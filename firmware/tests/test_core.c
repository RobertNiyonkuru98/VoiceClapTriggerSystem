/* Plain-C tests for mteas_core (no framework needed):  make -C firmware test */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "../core/mteas_core.h"

static int failures = 0, checks = 0;
#define CHECK(cond) do { checks++; if (!(cond)) { failures++; \
    printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond); } } while (0)
#define CHECK_NEAR(a, b, tol) CHECK(fabsf((float)(a) - (float)(b)) <= (tol))

#define BS 0.032f   /* 512 samples @ 16 kHz */

/* ---- helpers: build energy series ---- */
static void fill(float *e, size_t n, float v) { for (size_t i = 0; i < n; i++) e[i] = v; }
static void clap(float *e, size_t at, size_t width, float v) { for (size_t i = 0; i < width; i++) e[at + i] = v; }

static void test_block_energy(void)
{
    int16_t a[] = { 100, -100, 200, -200 };
    CHECK_NEAR(mc_block_energy(a, 4), 150.0f, 1e-3f);
    CHECK_NEAR(mc_block_energy(a, 0), 0.0f, 0.0f);
    CHECK_NEAR(mc_block_energy(NULL, 4), 0.0f, 0.0f);
    int16_t m[] = { INT16_MIN, INT16_MIN };
    CHECK_NEAR(mc_block_energy(m, 2), 32768.0f, 1e-3f);        /* abs(-32768) must not overflow */
}

static void test_detect_claps(void)
{
    float e[100], t[8];
    fill(e, 100, 50.0f);
    CHECK(mc_detect_claps(e, 100, BS, 1000.0f, 0.25f, NULL, 0) == 0);          /* silence */

    clap(e, 20, 3, 5000.0f); clap(e, 40, 3, 5000.0f);                          /* 2 separate claps */
    CHECK(mc_detect_claps(e, 100, BS, 1000.0f, 0.25f, t, 8) == 2);
    CHECK_NEAR(t[0], 21 * BS, 0.04f);
    CHECK_NEAR(t[1], 41 * BS, 0.04f);

    fill(e, 100, 50.0f); clap(e, 20, 3, 5000.0f); clap(e, 24, 3, 5000.0f);     /* double transient < 0.25 s */
    CHECK(mc_detect_claps(e, 100, BS, 1000.0f, 0.25f, NULL, 0) == 1);

    fill(e, 100, 3000.0f);                                                     /* loud room: one long run */
    CHECK(mc_detect_claps(e, 100, BS, 1000.0f, 0.25f, NULL, 0) == 1);

    fill(e, 100, 50.0f); clap(e, 95, 5, 5000.0f);                              /* run touching the end */
    CHECK(mc_detect_claps(e, 100, BS, 1000.0f, 0.25f, NULL, 0) == 1);

    fill(e, 100, 50.0f);                                                       /* times buffer smaller than count */
    for (int k = 0; k < 4; k++) clap(e, 10 + k * 20, 3, 5000.0f);
    CHECK(mc_detect_claps(e, 100, BS, 1000.0f, 0.25f, t, 2) == 4);
    CHECK(mc_detect_claps(e, 0, BS, 1000.0f, 0.25f, NULL, 0) == 0);            /* empty */

    /* exact 3-block smoothing: one spike of 3000 smooths to 1000 over blocks 1..3 */
    float s5[5] = { 0, 0, 3000, 0, 0 };
    CHECK(mc_detect_claps(s5, 5, BS, 1000.0f, 0.25f, t, 8) == 1);
    CHECK_NEAR(t[0], 2.0f * BS, 1e-4f);                                        /* run 1..3, centre 2 */
    CHECK(mc_detect_claps(s5, 5, BS, 1001.0f, 0.25f, NULL, 0) == 0);          /* 1000 < 1001 */
    float edge[3] = { 3000, 0, 0 };                                            /* edge block averages 2 values */
    CHECK(mc_detect_claps(edge, 3, BS, 1500.0f, 0.25f, NULL, 0) == 1);         /* (3000+0)/2 = 1500 */
}

static void test_suggest_threshold(void)
{
    float a[40];
    CHECK(mc_suggest_threshold(NULL, 0) == 300);
    fill(a, 40, 10.0f);   CHECK(mc_suggest_threshold(a, 40) == 300);           /* quiet room -> floor */
    fill(a, 40, 200.0f);  CHECK(mc_suggest_threshold(a, 40) == 700);           /* 200 * 3.5 */
    fill(a, 40, 1000.0f); CHECK(mc_suggest_threshold(a, 40) == 3000);          /* clamped */
    fill(a, 40, 100.0f); a[3] = 90000.0f;                                      /* one bump: p95 ignores it */
    CHECK(mc_suggest_threshold(a, 40) == 350);
}

/* ---- state machine ---- */
typedef struct { mc_event_t ev; } rec_t;

/* feed `n` quiet blocks; returns first non-NONE event or NONE */
static mc_event_t feed(mc_fsm_t *f, size_t n, float v, int *ticks)
{
    for (size_t i = 0; i < n; i++) {
        mc_event_t ev = mc_fsm_push(f, v);
        if (ev == MC_EV_COUNTDOWN_TICK && ticks) (*ticks)++;
        if (ev != MC_EV_NONE && ev != MC_EV_COUNTDOWN_TICK) return ev;
    }
    return MC_EV_NONE;
}

/* play claps (each 3 loud blocks) at given block offsets, then quiet until the window closes */
static mc_event_t play_claps(mc_fsm_t *f, const size_t *at, int nclaps)
{
    size_t total = f->window_blocks + 5, next = 0;
    mc_event_t result = MC_EV_NONE;
    for (size_t i = 0; i < total; i++) {
        float v = 50.0f;
        for (int k = 0; k < nclaps; k++) if (i >= at[k] && i < at[k] + 3) v = 5000.0f;
        mc_event_t ev = mc_fsm_push(f, v);
        if (ev == MC_EV_COUNTDOWN_START || ev == MC_EV_MISMATCH) { result = ev; break; }
        (void)next;
    }
    return result;
}

static void test_fsm_full_flow(void)
{
    mc_fsm_t f;
    mc_fsm_init(&f, 1000.0f, BS, 5.0f, 2, 3);
    CHECK(f.window_blocks == 156);
    CHECK(feed(&f, 200, 50.0f, NULL) == MC_EV_NONE);         /* silence: stays idle */
    CHECK(f.state == MC_IDLE);

    size_t at[] = { 0, 16 };                                 /* 2 claps, 0.5 s apart */
    CHECK(mc_fsm_push(&f, 5000.0f) == MC_EV_WINDOW_OPEN);    /* first clap block opens window */
    /* replay: the first loud block was already pushed; emulate remaining blocks of the pattern */
    mc_event_t ev = MC_EV_NONE;
    for (size_t i = 1; i < f.window_blocks + 5 && ev != MC_EV_COUNTDOWN_START; i++) {
        float v = 50.0f;
        for (int k = 0; k < 2; k++) if (i >= at[k] && i < at[k] + 3) v = 5000.0f;
        ev = mc_fsm_push(&f, v);
    }
    CHECK(ev == MC_EV_COUNTDOWN_START);
    CHECK(f.claps == 2);
    CHECK(f.category == MC_CAT_HEALTH);
    CHECK(strcmp(mc_category_name(f.category), "health") == 0);
    CHECK(f.remaining == 3 && f.state == MC_COUNTDOWN);

    int ticks = 0, blocks = 0;
    mc_event_t last = MC_EV_NONE;
    while (blocks < 400 && last != MC_EV_ALERT) {            /* countdown runs to the alert */
        last = mc_fsm_push(&f, 50.0f);
        blocks++;
        if (last == MC_EV_COUNTDOWN_TICK) ticks++;
    }
    CHECK(last == MC_EV_ALERT);
    CHECK(ticks == 2);                                       /* 3 -> 2 -> 1 ticks, then alert at 0 */
    CHECK(blocks >= 93 && blocks <= 95);                     /* 3.0 s / 0.032 s = 93.75 blocks */
    CHECK(f.state == MC_IDLE);
}

static void test_fsm_mismatch_and_categories(void)
{
    mc_fsm_t f;
    mc_fsm_init(&f, 1000.0f, BS, 5.0f, 2, 3);
    size_t one[] = { 0 };
    CHECK(mc_fsm_push(&f, 5000.0f) == MC_EV_WINDOW_OPEN);
    mc_event_t ev = MC_EV_NONE;
    for (size_t i = 1; i < f.window_blocks + 5 && ev == MC_EV_NONE; i++)
        ev = mc_fsm_push(&f, (i < 3 && one[0] == 0) ? 5000.0f : 50.0f);
    CHECK(ev == MC_EV_MISMATCH);                             /* only 1 clap */
    CHECK(f.state == MC_IDLE);

    CHECK(mc_category_for(2) == MC_CAT_HEALTH);
    CHECK(mc_category_for(3) == MC_CAT_FIRE);
    CHECK(mc_category_for(4) == MC_CAT_DANGER);
    CHECK(mc_category_for(7) == MC_CAT_GENERAL);
    CHECK(mc_category_for(0) == MC_CAT_GENERAL);
}

static void test_fsm_cancel(void)
{
    mc_fsm_t f;
    mc_fsm_init(&f, 1000.0f, BS, 5.0f, 2, 8);
    CHECK(mc_fsm_cancel(&f) == MC_EV_NONE);                  /* nothing to cancel when idle */

    size_t at[] = { 0, 16, 32 };                             /* 3 claps -> fire */
    CHECK(mc_fsm_push(&f, 5000.0f) == MC_EV_WINDOW_OPEN);
    mc_event_t ev = MC_EV_NONE;
    for (size_t i = 1; i < f.window_blocks + 5 && ev != MC_EV_COUNTDOWN_START; i++) {
        float v = 50.0f;
        for (int k = 0; k < 3; k++) if (i >= at[k] && i < at[k] + 3) v = 5000.0f;
        ev = mc_fsm_push(&f, v);
    }
    CHECK(ev == MC_EV_COUNTDOWN_START && f.category == MC_CAT_FIRE);
    feed(&f, 40, 50.0f, NULL);                               /* ~1.3 s into the countdown */
    CHECK(f.state == MC_COUNTDOWN);
    CHECK(mc_fsm_cancel(&f) == MC_EV_CANCELLED);
    CHECK(f.state == MC_IDLE);
    CHECK(feed(&f, 400, 50.0f, NULL) == MC_EV_NONE);         /* no alert after cancel */
    CHECK(mc_fsm_cancel(&f) == MC_EV_NONE);                  /* second cancel is a no-op */

    /* the machine is reusable after a cancel */
    CHECK(mc_fsm_push(&f, 5000.0f) == MC_EV_WINDOW_OPEN);
}

static void test_fsm_window_size_is_clamped(void)
{
    mc_fsm_t f;
    mc_fsm_init(&f, 1000.0f, 0.001f, 60.0f, 2, 3);           /* would be 60000 blocks */
    CHECK(f.window_blocks == MC_MAX_WINDOW_BLOCKS);          /* must never overflow energies[] */
    mc_fsm_init(&f, 1000.0f, 1.0f, 0.0f, 2, 3);
    CHECK(f.window_blocks == 1);
}

static void test_fsm_init_guards_bad_block_s(void)
{
    mc_fsm_t f;
    const float bad[] = { 0.0f, -1.0f, 0.0f / 0.0f };
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        mc_fsm_init(&f, 1000.0f, bad[i], 5.0f, 2, 1);
        CHECK(f.block_s > 0.0f);
        CHECK(f.window_blocks >= 1 && f.window_blocks <= MC_MAX_WINDOW_BLOCKS);
        /* the countdown must still advance and fire (it used to freeze forever) */
        f.state = MC_COUNTDOWN;
        f.remaining = 1;
        f.tick_acc_s = 0.0f;
        int fired = 0;
        for (int k = 0; k < 2000 && !fired; k++) fired = (mc_fsm_push(&f, 0.0f) == MC_EV_ALERT);
        CHECK(fired);
    }
    mc_fsm_init(&f, 1000.0f, 0.032f, 1e30f, 2, 3);           /* huge window: clamp, no UB cast */
    CHECK(f.window_blocks == MC_MAX_WINDOW_BLOCKS);
}

int main(void)
{
    (void)play_claps; (void)clap;
    test_block_energy();
    test_detect_claps();
    test_suggest_threshold();
    test_fsm_full_flow();
    test_fsm_mismatch_and_categories();
    test_fsm_cancel();
    test_fsm_window_size_is_clamped();
    test_fsm_init_guards_bad_block_s();
    printf("%d checks, %d failed\n", checks, failures);
    return failures ? 1 : 0;
}
