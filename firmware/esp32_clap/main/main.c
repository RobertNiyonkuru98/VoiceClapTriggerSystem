/*
 * MTEAS ESP32-S3 clap node, stage 1: microphone -> clap pattern -> countdown -> alert.
 *
 * Hardware (see docs/HARDWARE_TRACK.md, HW-2):
 *   INMP441  SCK->GPIO4  WS->GPIO5  SD->GPIO6  L/R->GND  VDD->3V3  GND->GND
 *   CANCEL button  GPIO7 -> GND (internal pull-up)
 *   Alert LED      GPIO8 -> 330R -> LED -> GND
 *
 * Behaviour: calibrate on boot (1 s of room noise), then
 *   clap N times within the window -> countdown (LED on) -> press CANCEL or alert.
 * Clap count picks the category: 2 health, 3 fire, 4 danger, else general.
 * Networking (POST /api/dispatch) is the next stage; the alert is logged for now.
 *
 * NOTE: CI builds this with ESP-IDF v5.3. It has not been run on a real board.
 *
 * Simulator build (CONFIG_MTEAS_SIM_BUTTON, see docs/WOKWI_GUIDE.md): Wokwi does
 * not simulate I2S on the ESP32-S3, so a CLAP button on GPIO9 -> GND stands in
 * for the microphone. Everything after "block energy" is the same code.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include "driver/gpio.h"
#include "driver/i2s_std.h"
#include "sdkconfig.h"
#include "esp_log.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "mteas_core.h"

static const char *TAG = "mteas";

/* ---- pins ---- */
#define PIN_I2S_BCLK  GPIO_NUM_4
#define PIN_I2S_WS    GPIO_NUM_5
#define PIN_I2S_DIN   GPIO_NUM_6
#define PIN_CANCEL    GPIO_NUM_7
#define PIN_LED       GPIO_NUM_8
#define PIN_SIM_CLAP  GPIO_NUM_9          /* simulator build only */

/* ---- audio / behaviour ---- */
#define SAMPLE_RATE_HZ   16000
#define BLOCK_SAMPLES    512                       /* 32 ms per block */
#define BLOCK_S          ((float)BLOCK_SAMPLES / SAMPLE_RATE_HZ)
#define CALIB_BLOCKS     31                        /* ~1 s of ambient noise */
#define CLAP_WINDOW_S    5.0f
#define MIN_CLAPS        2
#define COUNTDOWN_S      8
#define CALIB_MAX_FAILS  50                        /* consecutive read errors -> reboot */

#ifndef CONFIG_MTEAS_SIM_BUTTON
static i2s_chan_handle_t rx_chan;

static void i2s_init(void)
{
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_AUTO, I2S_ROLE_MASTER);
    ESP_ERROR_CHECK(i2s_new_channel(&chan_cfg, NULL, &rx_chan));

    i2s_std_config_t cfg = {
        .clk_cfg  = I2S_STD_CLK_DEFAULT_CONFIG(SAMPLE_RATE_HZ),
        /* INMP441 sends 24-bit data inside a 32-bit slot, left channel (L/R pin = GND) */
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = PIN_I2S_BCLK,
            .ws   = PIN_I2S_WS,
            .dout = I2S_GPIO_UNUSED,
            .din  = PIN_I2S_DIN,
            .invert_flags = { .mclk_inv = false, .bclk_inv = false, .ws_inv = false },
        },
    };
    cfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(rx_chan, &cfg));
    ESP_ERROR_CHECK(i2s_channel_enable(rx_chan));
}
#endif

static void gpio_init(void)
{
    gpio_config_t btn = {
        .pin_bit_mask = 1ULL << PIN_CANCEL,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&btn));
    gpio_config_t led = {
        .pin_bit_mask = 1ULL << PIN_LED,
        .mode = GPIO_MODE_OUTPUT,
    };
    ESP_ERROR_CHECK(gpio_config(&led));
    gpio_set_level(PIN_LED, 0);
#ifdef CONFIG_MTEAS_SIM_BUTTON
    btn.pin_bit_mask = 1ULL << PIN_SIM_CLAP;     /* same settings as CANCEL */
    ESP_ERROR_CHECK(gpio_config(&btn));
#endif
}

#ifdef CONFIG_MTEAS_SIM_BUTTON
/* Simulator: held CLAP button = loud block, released = quiet room. */
static float read_block_energy(void)
{
    vTaskDelay(pdMS_TO_TICKS(32));               /* pace like a real 32 ms block */
    return gpio_get_level(PIN_SIM_CLAP) == 0 ? 5000.0f : 100.0f;
}
#else
/* Read one block; returns its energy, or a negative value on I2S error. */
static float read_block_energy(void)
{
    static int32_t raw[BLOCK_SAMPLES];
    static int16_t pcm[BLOCK_SAMPLES];
    size_t got = 0;
    esp_err_t err = i2s_channel_read(rx_chan, raw, sizeof(raw), &got, pdMS_TO_TICKS(1000));
    if (err != ESP_OK || got != sizeof(raw)) {
        ESP_LOGW(TAG, "i2s read failed: %s (%u bytes)", esp_err_to_name(err), (unsigned)got);
        return -1.0f;
    }
    for (int i = 0; i < BLOCK_SAMPLES; i++) {
        pcm[i] = (int16_t)(raw[i] >> 16);   /* keep the top 16 of the 24 valid bits */
    }
    return mc_block_energy(pcm, BLOCK_SAMPLES);
}
#endif

static bool cancel_pressed(void)
{
    /* Active low. One block (32 ms) is a natural debounce: we only sample once per block. */
    return gpio_get_level(PIN_CANCEL) == 0;
}

static float calibrate(void)
{
    float ambient[CALIB_BLOCKS];
    int n = 0;
    int fails = 0;
    while (n < CALIB_BLOCKS) {
        float e = read_block_energy();
        if (e >= 0.0f) {
            ambient[n++] = e;
            fails = 0;
        } else if (++fails >= CALIB_MAX_FAILS) {
            /* dead / unplugged mic: do not hang forever, let the watchdog-style reboot retry */
            ESP_LOGE(TAG, "microphone not responding (%d read errors) - restarting", fails);
            esp_restart();
        } else {
            vTaskDelay(pdMS_TO_TICKS(32));         /* don't spin if the driver fails instantly */
        }
    }
    int thr = mc_suggest_threshold(ambient, CALIB_BLOCKS);
    ESP_LOGI(TAG, "calibrated: clap threshold = %d", thr);
    return (float)thr;
}

void app_main(void)
{
    gpio_init();
#ifdef CONFIG_MTEAS_SIM_BUTTON
    ESP_LOGW(TAG, "SIMULATOR build: no microphone, the CLAP button makes the sound");
#else
    i2s_init();
#endif
    ESP_LOGI(TAG, "MTEAS clap node starting - stay quiet for 1 s while calibrating");

    static mc_fsm_t fsm;                    /* about 1 KB: keep it off the task stack */
    mc_fsm_init(&fsm, calibrate(), BLOCK_S, CLAP_WINDOW_S, MIN_CLAPS, COUNTDOWN_S);
    ESP_LOGI(TAG, "ready: clap %d+ times (2 health, 3 fire, 4 danger)", MIN_CLAPS);

    int alert_led_blocks = 0;
    for (;;) {
        float e = read_block_energy();
        if (e < 0.0f) {
            /* Mic fault: keep the node alive. Feed a zero-energy block so a running
             * countdown still advances (alert still fires) and CANCEL below is still
             * polled. Timing is approximate while faulted: each failed read counts as
             * one 32 ms block (we pace with a delay), though a read that timed out
             * after 1 s makes the countdown run slower than real time. */
            e = 0.0f;
            vTaskDelay(pdMS_TO_TICKS(32));
        }

        mc_event_t ev = mc_fsm_push(&fsm, e);
        if (cancel_pressed()) {
            mc_event_t c = mc_fsm_cancel(&fsm);
            if (c != MC_EV_NONE) ev = c;
        }

        switch (ev) {
        case MC_EV_WINDOW_OPEN:
            ESP_LOGI(TAG, "clap heard - keep clapping (%.0f s window)", CLAP_WINDOW_S);
            break;
        case MC_EV_MISMATCH:
            ESP_LOGI(TAG, "only %d clap(s), need %d - back to idle", fsm.claps, MIN_CLAPS);
            break;
        case MC_EV_COUNTDOWN_START:
            ESP_LOGW(TAG, "%d claps -> %s emergency in %d s - press CANCEL to abort",
                     fsm.claps, mc_category_name(fsm.category), fsm.remaining);
            gpio_set_level(PIN_LED, 1);
            alert_led_blocks = 0;               /* cancel any pending "LED off" from a previous alert */
            break;
        case MC_EV_COUNTDOWN_TICK:
            ESP_LOGI(TAG, "%d...", fsm.remaining);
            break;
        case MC_EV_CANCELLED:
            ESP_LOGI(TAG, "CANCELLED");
            gpio_set_level(PIN_LED, 0);
            break;
        case MC_EV_ALERT:
            ESP_LOGE(TAG, "ALERT: %s (claps=%d)  <- stage 2 will POST this to /api/dispatch",
                     mc_category_name(fsm.category), fsm.claps);
            alert_led_blocks = (int)(3.0f / BLOCK_S);   /* LED stays on ~3 s */
            break;
        default:
            break;
        }

        /* LED-off timer: only while idle, so a new countdown's LED is never switched off */
        if (alert_led_blocks > 0 && --alert_led_blocks == 0 && fsm.state == MC_IDLE) {
            gpio_set_level(PIN_LED, 0);
        }
    }
}
