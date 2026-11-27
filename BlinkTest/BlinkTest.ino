// Blink the M5StickC built-in red LED once a second.
// M5StickC / StickC Plus: LED on GPIO10, active LOW.
// M5StickC Plus2: change to LED_PIN 19 and LED_ON HIGH.
#define LED_PIN 10
#define LED_ON  LOW

void setup() {
  pinMode(LED_PIN, OUTPUT);
}

void loop() {
  digitalWrite(LED_PIN, LED_ON);
  delay(500);
  digitalWrite(LED_PIN, !LED_ON);
  delay(500);
}
