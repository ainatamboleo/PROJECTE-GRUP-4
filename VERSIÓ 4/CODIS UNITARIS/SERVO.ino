const int pinTrig = 3;
const int pinEcho = 4;
const int pinMotor = 6;
int posGrados = 0;
int paso = 30;

void moverMotor(int grados) {
  int pulso = map(grados, 0, 180, 600, 2350);
  for (int i = 0; i < 15; i++) {
    digitalWrite(pinMotor, HIGH);
    delayMicroseconds(pulso);
    digitalWrite(pinMotor, LOW);
    delay(20);
  }
}

void setup() {
  Serial.begin(9600);
  pinMode(pinTrig, OUTPUT);
  pinMode(pinEcho, INPUT);
  pinMode(pinMotor, OUTPUT);
}

void loop() {
  moverMotor(posGrados);
  digitalWrite(pinTrig, LOW); delayMicroseconds(2);
  digitalWrite(pinTrig, HIGH); delayMicroseconds(10);
  digitalWrite(pinTrig, LOW);
  long eco = pulseIn(pinEcho, HIGH, 30000);
  float cm = (eco == 0) ? -1.0 : (eco * 0.0343 / 2.0);

  Serial.print("Angulo: "); Serial.print(posGrados);
  Serial.print(" | Dist: "); Serial.println(cm);

  posGrados += paso;
  if (posGrados >= 180 || posGrados <= 0) paso = -paso;
  delay(500);
}

