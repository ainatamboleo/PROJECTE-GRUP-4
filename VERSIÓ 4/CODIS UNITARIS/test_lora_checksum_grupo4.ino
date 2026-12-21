// Guardar como: test_com_satelite.ino
#include <SoftwareSerial.h>
SoftwareSerial link(10, 11); // RX, TX
unsigned long tEnvio = 0;

String calcCS(String txt) {
  uint8_t s = 0;
  for (unsigned int i = 0; i < txt.length(); i++) s += (uint8_t)txt[i];
  String h = String(s, HEX);
  h.toUpperCase();
  return (h.length() < 2) ? "0" + h : h;
}

void setup() {
  Serial.begin(9600);
  link.begin(9600);
}

void loop() {
  if (millis() - tEnvio >= 3000) {
    tEnvio = millis();
    String msg = "PING_SAT";
    link.println(msg + "*" + calcCS(msg));
  }
  if (link.available() > 0) {
    String rx = link.readStringUntil('\n');
    rx.trim();
    Serial.println("Orden recibida: " + rx);
  }
}

