// Guardar como: test_ventilador.ino
const int pinVentilador = 7;
const int pinFeedbackVentilador = 8;

void setup() {
  Serial.begin(9600);
  pinMode(pinVentilador, OUTPUT);
  pinMode(pinFeedbackVentilador, INPUT_PULLUP);
  Serial.println("=== TEST UNITARIO VENTILADOR ===");
}

void loop() {
  Serial.println("Encendiendo ventilador (Pin 7 HIGH)...");
  digitalWrite(pinVentilador, HIGH);
  
  for (int i = 0; i < 4; i++) {
    delay(1000);
    if (digitalRead(pinFeedbackVentilador) == LOW) {
      Serial.println("-> ALERTA: Fallo detectado en feedback (Pin 8 en LOW)");
    } else {
      Serial.println("-> Estado feedback: OK");
    }
  }

  Serial.println("Apagando ventilador (Pin 7 LOW)...");
  digitalWrite(pinVentilador, LOW);
  delay(3000);
}

