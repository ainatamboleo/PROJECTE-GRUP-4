// Guardar como: test_caja_negra.ino
unsigned long ultimoOk = 0;
bool cajaNegra = false;
float bufferTemp[10];
int idx = 0, total = 0;
unsigned long tMuestra = 0;

void setup() {
  Serial.begin(9600);
  ultimoOk = millis();
  Serial.println("=== TEST CAJA NEGRA (Escribe 'Ok' para simular reconexion) ===");
}

void loop() {
  if (Serial.available() > 0) {
    String in = Serial.readStringUntil('\n');
    in.trim();
    if (in == "Ok") {
      ultimoOk = millis();
      if (cajaNegra) {
        cajaNegra = false;
        Serial.print("RECONECTADO -> Volcando Caja Negra: ");
        for (int i = 0; i < total; i++) {
          Serial.print(bufferTemp[i]);
          Serial.print(" ");
        }
        Serial.println();
        total = 0; idx = 0;
      } else {
        Serial.println("Enlace OK recibido.");
      }
    }
  }

  if (!cajaNegra && millis() - ultimoOk > 15000) {
    cajaNegra = true;
    Serial.println("ALERTA: >15s sin Ok -> Entrando en MODO CAJA NEGRA...");
  }

  if (cajaNegra && millis() - tMuestra >= 2000) {
    tMuestra = millis();
    float tempSim = random(220, 290) / 10.0;
    bufferTemp[idx] = tempSim;
    idx = (idx + 1) % 10;
    if (total < 10) total++;
    Serial.print("Guardado en RAM [");
    Serial.print(total);
    Serial.print("/10]: ");
    Serial.println(tempSim);
  }
}

