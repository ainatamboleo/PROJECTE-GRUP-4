#include <DHT.h>

#define PIN_SENSOR 2
#define MODELO DHT11
DHT sensorTH(PIN_SENSOR, MODELO);

void setup() {
  Serial.begin(9600);
  sensorTH.begin();
}

void loop() {
  float hum = sensorTH.readHumidity();
  float temp = sensorTH.readTemperature();
  if (isnan(hum) || isnan(temp)) {
    Serial.println("FALLO DHT11");
  } else {
    Serial.print("T: "); Serial.print(temp);
    Serial.print(" C | H: "); Serial.print(hum); Serial.println(" %");
  }
  delay(2000);
}

