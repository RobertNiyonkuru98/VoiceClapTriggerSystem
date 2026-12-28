// MTEAS home device on an Arduino Uno (TinkerCAD): buttons, countdown, lights, buzzer.
// Wiring guide: ../GUIDE.md
// There is no backend here: you play it by typing letters in the Serial Monitor.

// ---------- pins ----------
const byte PIN_HELP = 2, PIN_POLICE = 3, PIN_HEALTH = 4, PIN_FIRE = 5, PIN_STOP = 6;
const byte PIN_RED = 8, PIN_YELLOW = 9, PIN_GREEN = 10, PIN_BUZZER = 11;

// ---------- timings (same defaults as the real device and backend) ----------
const unsigned long COUNTDOWN_S = 10;          // cancel window
const unsigned long ESCALATE_MS = 60000UL;     // nobody accepted for this long
const unsigned long CONFIRM_MS = 3000;         // second STOP press = false alarm
const unsigned long DEBOUNCE_MS = 30;

enum State { IDLE, COUNTDOWN, SENDING, WAITING, NO_ANSWER, COMING, NOT_CONNECTED, FAILED, CLOSED };

State state = IDLE;
State before = IDLE;              // what to go back to if a countdown is stopped
unsigned long stateStart = 0;     // when the current state began
unsigned long waitStart = 0;      // when the alert was received
unsigned long stopAsked = 0;      // first STOP press of a false alarm (0 = none)
long lastSlot = -1;               // so each beep starts only once

const char* service = "Police";   // of the alert that was sent
const char* chosen = "Police";    // of the alert that is counting down

// ---------- buttons ----------
const byte BUTTONS = 5;
const byte buttonPin[BUTTONS] = { PIN_HELP, PIN_POLICE, PIN_HEALTH, PIN_FIRE, PIN_STOP };
bool stable[BUTTONS];                    // debounced level (HIGH = not pressed)
bool raw[BUTTONS];
unsigned long changed[BUTTONS];

// True once, at the moment button i goes down.
bool pressed(byte i) {
  bool now = digitalRead(buttonPin[i]);
  if (now != raw[i]) {                   // moved: start waiting for it to settle
    raw[i] = now;
    changed[i] = millis();
  }
  if (now != stable[i] && millis() - changed[i] >= DEBOUNCE_MS) {
    stable[i] = now;
    return now == LOW;                   // LOW = pressed (INPUT_PULLUP)
  }
  return false;
}

// ---------- states ----------
void enter(State next) {
  state = next;
  stateStart = millis();
  stopAsked = 0;
  lastSlot = -1;
  noTone(PIN_BUZZER);

  switch (next) {
    case IDLE:          Serial.println(F("[ready]")); break;
    case COUNTDOWN:     Serial.print(chosen); Serial.println(F(": sending in 10 seconds. Press STOP.")); break;
    case SENDING:       Serial.println(F("Sending your alert.   (type r = received, q = no connection, x = refused)")); break;
    case WAITING:       Serial.println(F("Your alert was received. Waiting for a responder.   (a = accept)")); break;
    case NO_ANSWER:     Serial.println(F("No answer yet. We are still trying.")); break;
    case COMING:        Serial.print(F("A ")); Serial.print(service);
                        Serial.println(F(" responder accepted. Help is on the way.")); break;
    case NOT_CONNECTED: Serial.println(F("No connection. Your alert is saved and we keep trying. If you can, shout for someone nearby.")); break;
    case FAILED:        Serial.println(F("Your alert could not be sent. Shout for someone nearby.")); break;
    case CLOSED:        break;   // the caller prints why
  }
}

bool delivered() { return state == WAITING || state == NO_ANSWER || state == COMING; }

bool alertOpen(State s) {
  return s == SENDING || s == WAITING || s == NO_ANSWER || s == COMING || s == NOT_CONNECTED;
}

void startCountdown(const char* who) {
  if (state == COUNTDOWN) return;        // extra presses are ignored
  before = state;
  chosen = who;
  enter(COUNTDOWN);
}

void stopPressed() {
  if (state == COUNTDOWN) {
    Serial.println(F("Alert cancelled. No one was alerted."));
    if (alertOpen(before)) {             // an earlier alert is still open: show it again
      state = before;
      stateStart = millis();
      lastSlot = -1;
      noTone(PIN_BUZZER);
      Serial.println(F("Your earlier alert is still open."));
    } else {
      enter(IDLE);
    }
  } else if (delivered()) {
    if (stopAsked != 0 && millis() - stopAsked <= CONFIRM_MS) {
      enter(CLOSED);
      Serial.println(F("Marked as a false alarm."));
    } else {
      stopAsked = millis();
      Serial.println(F("Was it a mistake? Press STOP again within 3 seconds."));
    }
  } else if (state == FAILED || state == CLOSED) {
    enter(IDLE);
  } else if (state == SENDING || state == NOT_CONNECTED) {
    Serial.println(F("Too late to stop: the alert is already on its way."));
  }
}

// ---------- the Serial Monitor plays the backend ----------
void backend(char c) {
  if (c == '\n' || c == '\r' || c == ' ') return;
  if (c == 'r' && (state == SENDING || state == NOT_CONNECTED)) {
    waitStart = millis();
    enter(WAITING);
  } else if (c == 'q' && state == SENDING) {
    enter(NOT_CONNECTED);
  } else if (c == 'x' && (state == SENDING || state == NOT_CONNECTED)) {
    enter(FAILED);
  } else if (c == 'a' && (state == WAITING || state == NO_ANSWER)) {
    enter(COMING);
  } else if (c == 'e' && state == WAITING) {
    enter(NO_ANSWER);
  } else if (c == 'd' && delivered()) {
    enter(CLOSED);
    Serial.println(F("This alert is closed."));
  } else if (c == 'f' && delivered()) {
    enter(CLOSED);
    Serial.println(F("Marked as a false alarm."));
  } else {
    Serial.println(F("Not possible now. r=received q=no connection x=refused a=accept e=no answer d=done f=false alarm"));
  }
}

// ---------- lights and sound ----------
void lights(bool red, bool yellow, bool green) {
  digitalWrite(PIN_RED, red);
  digitalWrite(PIN_YELLOW, yellow);
  digitalWrite(PIN_GREEN, green);
}

// Beep once each time `slot` changes.
void beepOnce(long slot, unsigned int hz, unsigned long ms) {
  if (slot != lastSlot) {
    lastSlot = slot;
    tone(PIN_BUZZER, hz, ms);
  }
}

void show() {
  unsigned long t = millis() - stateStart;
  switch (state) {
    case IDLE:           // short green wink: "I am on"
      lights(0, 0, t % 3000 < 100);
      break;
    case COUNTDOWN: {    // red blink + beep every second, higher for the last 5
      lights(t % 1000 < 500, 0, 0);
      long second = t / 1000;
      beepOnce(second, second >= (long)COUNTDOWN_S - 5 ? 1500 : 1000, 150);
      break;
    }
    case SENDING:        // fast yellow
      lights(0, t % 200 < 100, 0);
      break;
    case WAITING:        // slow yellow, quiet
      lights(0, t % 1000 < 500, 0);
      break;
    case NO_ANSWER:      // yellow and red take turns, beep every 5 s
      lights(t % 1000 >= 500, t % 1000 < 500, 0);
      beepOnce(t / 5000, 800, 300);
      break;
    case COMING:         // steady green, two rising notes once
      lights(0, 0, 1);
      if (t < 200) beepOnce(0, 1000, 150);
      else if (t < 500) beepOnce(1, 1500, 250);
      break;
    case NOT_CONNECTED:  // two red flashes every 2 s, low beep every 5 s
      lights(t % 2000 < 150 || (t % 2000 >= 300 && t % 2000 < 450), 0, 0);
      beepOnce(t / 5000, 400, 300);
      break;
    case FAILED:         // steady red, one long low beep
      lights(1, 0, 0);
      beepOnce(0, 300, 1000);
      break;
    case CLOSED:         // slow green
      lights(0, 0, t % 2000 < 1000);
      break;
  }
}

// ---------- Arduino ----------
void setup() {
  for (byte i = 0; i < BUTTONS; i++) {
    pinMode(buttonPin[i], INPUT_PULLUP);
    stable[i] = raw[i] = HIGH;
  }
  pinMode(PIN_RED, OUTPUT);
  pinMode(PIN_YELLOW, OUTPUT);
  pinMode(PIN_GREEN, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  Serial.begin(9600);
  enter(IDLE);
}

void loop() {
  // Read every button every time, so no press is left over.
  bool help = pressed(0), police = pressed(1), health = pressed(2), fire = pressed(3), stop = pressed(4);

  if (stop) stopPressed();               // STOP wins over everything
  else if (help) startCountdown("Police");   // HELP goes to the police ("danger")
  else if (police) startCountdown("Police");
  else if (health) startCountdown("Health");
  else if (fire) startCountdown("Fire");

  while (Serial.available() > 0) {
    char c = Serial.read();
    if (state == COUNTDOWN) {
      if (c != '\n' && c != '\r') Serial.println(F("Wait: the countdown is running."));
    } else {
      backend(c);
    }
  }

  if (state == COUNTDOWN && millis() - stateStart >= COUNTDOWN_S * 1000UL) {
    service = chosen;
    enter(SENDING);
  }
  if (state == WAITING && millis() - waitStart >= ESCALATE_MS) enter(NO_ANSWER);

  show();
}
