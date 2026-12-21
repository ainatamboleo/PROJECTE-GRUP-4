// Guardar como: test_leds_tierra.ino
const int leds[] = {13, 8, 7, 9}; // Verde, Blanco (DHT), Azul (Com), Amarillo (Dist)

void setup() {
  Serial.begin(9600);
  for (int i = 0; i < 4; i++) pinMode(leds[i], OUTPUT);
  Serial.println("=== TEST LEDS TIERRA ===");
}

void loop() {
  for (int i = 0; i < 4; i++) {
    Serial.print("Encendiendo pin ");
    Serial.println(leds[i]);
    digitalWrite(leds[i], HIGH);
    delay(800);
    digitalWrite(leds[i], LOW);
  }
}

