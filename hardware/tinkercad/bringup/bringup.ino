// Wiring check: red, yellow, green, beep in turn; prints every button you hold.
const byte BUTTON_PIN[5] = { 2, 3, 4, 5, 6 };
const char* NAME[5] = { "HELP", "POLICE", "HEALTH", "FIRE", "STOP" };

void setup() {
  for (byte i = 0; i < 5; i++) pinMode(BUTTON_PIN[i], INPUT_PULLUP);
  pinMode(8, OUTPUT);   // red
  pinMode(9, OUTPUT);   // yellow
  pinMode(10, OUTPUT);  // green
  pinMode(11, OUTPUT);  // buzzer
  Serial.begin(9600);
  Serial.println("bring-up ready");
}

// Wait 500 ms while still watching the buttons.
void watch() {
  for (byte n = 0; n < 5; n++) {
    for (byte i = 0; i < 5; i++) {
      if (digitalRead(BUTTON_PIN[i]) == LOW) {
        Serial.print("pressed: ");
        Serial.println(NAME[i]);
      }
    }
    delay(100);
  }
}

void loop() {
  for (byte pin = 8; pin <= 10; pin++) {
    digitalWrite(pin, HIGH);
    watch();
    digitalWrite(pin, LOW);
  }
  tone(11, 1000, 200);
  watch();
}
