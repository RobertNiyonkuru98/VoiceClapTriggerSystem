// MTEAS clap node for the Wokwi web simulator (ESP32-S3). Guide: docs/WOKWI_GUIDE.md
//
// Wokwi does not simulate the INMP441 microphone on the ESP32-S3, so the CLAP button
// stands in for it. The detector and state machine are the real ones: add
// mteas_core.h and mteas_core.c from firmware/core/ to the same Wokwi project.
// The behaviour mirrors firmware/esp32_clap/main/main.c (which is the real firmware).

#include "mteas_core.h"

const int PIN_STOP = 7;   // STOP (cancel) button -> GND
const int PIN_LED  = 8;   // red LED through 220 ohm -> GND
const int PIN_CLAP = 9;   // CLAP button -> GND (simulator only)

const unsigned long BLOCK_MS = 32;
const float BLOCK_S = BLOCK_MS / 1000.0f;
const float CLAP_WINDOW_S = 5.0f;
const int MIN_CLAPS = 2;
const int COUNTDOWN_S = 8;

mc_fsm_t fsm;
unsigned long nextBlock = 0;
int ledBlocks = 0;        // how long the LED stays on after an alert

// One "block of audio": loud while CLAP is held, a quiet room otherwise.
float readBlockEnergy() {
  return digitalRead(PIN_CLAP) == LOW ? 5000.0f : 100.0f;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_STOP, INPUT_PULLUP);
  pinMode(PIN_CLAP, INPUT_PULLUP);
  pinMode(PIN_LED, OUTPUT);

  const float quiet[31] = {100.0f};   // the real board records 1 s of room noise here
  mc_fsm_init(&fsm, mc_suggest_threshold(quiet, 31), BLOCK_S, CLAP_WINDOW_S,
              MIN_CLAPS, COUNTDOWN_S);
  Serial.println("ready: press CLAP 2+ times (2 health, 3 fire, 4 danger)");
  nextBlock = millis();
}

void loop() {
  if ((long)(millis() - nextBlock) < 0) return;   // wait for the next 32 ms block
  nextBlock += BLOCK_MS;

  mc_event_t ev = mc_fsm_push(&fsm, readBlockEnergy());
  if (digitalRead(PIN_STOP) == LOW) {
    mc_event_t stopped = mc_fsm_cancel(&fsm);
    if (stopped != MC_EV_NONE) ev = stopped;
  }

  switch (ev) {
    case MC_EV_WINDOW_OPEN:
      Serial.println("clap heard - keep clapping (5 s window)");
      break;
    case MC_EV_MISMATCH:
      Serial.printf("only %d clap(s), need %d - back to idle\n", fsm.claps, MIN_CLAPS);
      break;
    case MC_EV_COUNTDOWN_START:
      Serial.printf("%d claps -> %s emergency in %d s - press STOP to abort\n",
                    fsm.claps, mc_category_name(fsm.category), fsm.remaining);
      digitalWrite(PIN_LED, HIGH);
      ledBlocks = 0;
      break;
    case MC_EV_COUNTDOWN_TICK:
      Serial.printf("%d...\n", fsm.remaining);
      break;
    case MC_EV_CANCELLED:
      Serial.println("CANCELLED");
      digitalWrite(PIN_LED, LOW);
      break;
    case MC_EV_ALERT:
      Serial.printf("ALERT: %s (claps=%d) - nothing is sent from the simulator\n",
                    mc_category_name(fsm.category), fsm.claps);
      ledBlocks = 3000 / BLOCK_MS;
      break;
    default:
      break;
  }

  if (ledBlocks > 0 && --ledBlocks == 0 && fsm.state == MC_IDLE) digitalWrite(PIN_LED, LOW);
}
