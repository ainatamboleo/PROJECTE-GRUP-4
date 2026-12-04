#include <SoftwareSerial.h>
#include <DHT.h>
#include <Servo.h>

// Configuración del puerto serie para comunicación con Tierra (Cable o LoRa SX1276)
SoftwareSerial mySerial(10, 11);

#define DHTPIN 2
#define DHTTYPE DHT11
DHT dht(DHTPIN, DHTTYPE);

// Pines Sensor Ultrasonidos y Servomotor
const int trigPin = 3;
const int echoPin = 4;
const int servoPin = 6;
Servo radarServo;

// Pin del LED verde de confirmación de envío de datos al Arduino Tierra
const int ledVerdeSatelite = 5;

// Tiempos Temperatura y Humedad
unsigned long intervaloEnvio = 3000;
unsigned long ultimoEnvio = 0;
bool enviandoTH = true;

// Tiempos Distancia y Radar
unsigned long intervaloDistancia = 1000; //Guarda el instante del último envio del sensor
unsigned long ultimoEnvioDistancia = 0; //Guarda el instante del último envío del radar
bool enviandoDistancia = true; //Controla si el radar esta enviando los datos
bool modoBarrido = true; //Permite iniciar el modo barrido
int anguloServo = 90; //Ángulo del servomotor
int pasoServo = 15; // Incremento en grados por cada paso de barrido

// Simulación Orbital (Versión 3)
const double G = 6.67430e-11; // Constante gravitacional
const double M = 5.97219e24; // Masa de la Tierra en kg
const double R_EARTH = 6371000.0; // Radio medio terrestre en metros
const double ALTITUDE = 400000.0; // Altitud de órbita en metros
const double TIME_COMPRESSION = 90.0; // Factor para acelerar el tiempo orbital
double r_orbita; // Radio total de la órbita
double real_orbital_period; // Periodo orbital real calculado
unsigned long intervaloOrbita = 1000; // Cada cuánto enviamos posición orbital
unsigned long ultimoEnvioOrbita = 0; // Último envío de posición orbital
unsigned long tiempoInicioOrbita = 0; // Instante de inicio de la simulación
bool enviandoOrbita = true; // Activa o desactiva el envío orbital

// Heartbeat periódico hacia Tierra (cada 2 segundos)
const unsigned long intervaloHeartbeat = 2000;
unsigned long ultimoHeartbeat = 0;

// Tiempo de parpadeo LED
unsigned long intervaloParpadeoLed = 100;
unsigned long tiempoEncendidoLed = 0; //Cuándo encencimos el LED verde
bool ledEncendido = false; //Estado de parpadeo del LED

// Control de conexión con Tierra
unsigned long ultimoOkRecibido = 0;
const unsigned long tiempoMaximoSinOk = 5000;
bool conectadoConTierra = false; //Indica si hay conexión 

// Variable para controlar si el satélite está activo
bool enviando = false;

// Cola circular para las últimas 10 temperaturas
float ultimasTemperaturas[10];
int indiceTemp = 0; // Posición actual en la cola circular
int totalTemps = 0; // Cuántas temperaturas llevamos guardadas
bool MediaEnSatelite = false; // Si calculamos la media aquí o en Tierra

// Configuración de alarma por 3 medias consecutivas
float tempMaximaLimite = 30.0; // Límite de temperatura para la alarma
int contadorMediasAltas = 0; // Cuenta medias consecutivas por encima del límite

// Bandera para simular corrupción de mensaje (prueba de checksum V3)
bool simularErrorChecksum = false;

String calcularChecksum(String msg) { //Calcula el checksum
   uint8_t suma = 0; //Acumulador de 8 bits
   for (unsigned int i = 0; i < msg.length(); i++) { //Recorre cada carácter del mensaje
      suma += (uint8_t)msg[i];
   }
   String hexStr = String(suma, HEX); //Convierte la suma a hexadecimal
   hexStr.toUpperCase(); //Pone las letras en mayúsculas
   if (hexStr.length() < 2) hexStr = "0" + hexStr; //Añade ceros si hace falta
   return hexStr; //Devuelve el checksum
}

void enviarConChecksum(String payload) {
   String cs = calcularChecksum(payload); //Calculamos el checksum del payload
   if (simularErrorChecksum) { //Si activamos la prueba de error
      payload += "_ERR"; //Alteramos a propósito el mensaje
      simularErrorChecksum = false;
   }
   mySerial.println(payload + "*" + cs); //Enviamos por el puerto serie
}

String verificarYExtraer(String trama) { //Validamos el checksum y sacamos el mensaje
   int posAsterisco = trama.lastIndexOf('*'); //Buscamos dónde empieza el checksum
   if (posAsterisco == -1) return ""; //Si no hay asterisco, no es un mensaje válido
   String payload = trama.substring(0, posAsterisco); //Extraemos el contenido
   String csRecibido = trama.substring(posAsterisco + 1); //Extraemos el checksum recibido
   csRecibido.toUpperCase();//Mayúsculas
   if (calcularChecksum(payload) == csRecibido) { //Comprobamos si coincide el checksum calculado con el recibido
      return payload; //Devolvemos el mensaje
   }
   return ""; //Si no coincice, se descarta
}

float actualizarYCalcularMedia(float nuevaTemp) { // Mete temperatura y calcula media
   ultimasTemperaturas[indiceTemp] = nuevaTemp; // Guardamos la nueva lectura
   indiceTemp = (indiceTemp + 1) % 10; // Avanzamos de forma circular (0 a 9)
   if (totalTemps < 10) { // Hasta completar las 10 primeras muestras
      totalTemps++; // Sumamos una muestra válida más
   }
   float suma = 0; // Acumulador para el promedio
   for (int j = 0; j < totalTemps; j++) { // Recorremos las muestras guardadas
      suma += ultimasTemperaturas[j]; // Sumamos cada temperatura
   }
   return suma / totalTemps; // Devolvemos la media
}

float leerDistancia() { // Mide distancia en cm con el ultrasónico
   digitalWrite(trigPin, LOW); // Aseguramos trigger en bajo
   delayMicroseconds(2); // Breve pausa inicial
   digitalWrite(trigPin, HIGH); // Mandamos pulso de disparo
   delayMicroseconds(10); // Mantenemos 10 microsegundos en alto
   digitalWrite(trigPin, LOW); // Terminamos el pulso
   
   long duracion = pulseIn(echoPin, HIGH, 30000); // Medimos tiempo de eco con timeout de 30 ms
   if (duracion == 0) { // Si no llegó eco a tiempo
      return -1.0; // Indicamos error de lectura
   }
   return duracion * 0.0343 / 2.0; // Convertimos duración a centímetros
}

void enviarPosicionOrbital(unsigned long currentMillis) { //Calcula y manda las coordenadas orbitales
   double time_s = ((currentMillis - tiempoInicioOrbita) / 1000.0) * TIME_COMPRESSION; //Tiempo en segundos
   double angle = 2.0 * PI * (time_s / real_orbital_period); // Ángulo orbital actual en radianes
   double x = r_orbita * cos(angle); //Coordenada X de la órbita
   double y = r_orbita * sin(angle); //Coordenada Y de la órbita
   double z = 0.0; 

   String msg = "7:" + String(x, 1) + ":" + String(y, 1) + ":" + String(z, 1);
   enviarConChecksum(msg); //Enviamos la posición con checksum
}

void setup(){
   mySerial.begin(9600);
   Serial.begin(9600);
   pinMode(ledVerdeSatelite, OUTPUT); //LED verde
   pinMode(trigPin, OUTPUT); 
   pinMode(echoPin, INPUT);
   
   radarServo.attach(servoPin); //Conectamos el servo a su PIN
   radarServo.write(anguloServo); //Ponemos el servo a 90º al inicio
   dht.begin(); //Iniciamos el sensor de temperatura y humedad

   r_orbita = R_EARTH + ALTITUDE; //Calculamos el radio orbital
   real_orbital_period = 2.0 * PI * sqrt(pow(r_orbita, 3) / (G * M)); //Calculamos el periodo orbital
   tiempoInicioOrbita = millis(); //Guardamos el inicio de la órbita
} 

void loop() {
   // 0. Envío continuo de Heartbeat (Código 9) cada 2 segundos
   if (millis() - ultimoHeartbeat >= intervaloHeartbeat) {
      ultimoHeartbeat = millis(); // Actualizamos marca del heartbeat
      enviarConChecksum("9"); // Mandamos señal de vida a Tierra
   }

   // 1. Escuchar órdenes de la Tierra con verificación de Checksum
   if (mySerial.available() > 0) { // Si hay bytes esperando desde Tierra
      String rawData = mySerial.readStringUntil('\n'); // Leemos hasta salto de línea
      rawData.trim(); // Quitamos espacios o saltos de línea innecesarios

      String data = verificarYExtraer(rawData); // Validamos y sacamos el mensaje
      if (data == "") { // Si el checksum falló
         Serial.print("Mensaje corrupto descartado -> "); // Avisamos por consola
         Serial.println(rawData); // Mostramos la trama mala
         return; // Salimos para no ejecutar comandos corruptos
      }

      Serial.print("Recibido válido de Tierra -> ");
      Serial.println(data);

      // CÓDIGO 10: Cálculo de media (10:1 en Satélite | 10:0 en Tierra)
   if (data.startsWith("10:")) {
         MediaEnSatelite = (data.substring(3).toInt() == 1); // Activamos si viene 1, desactivamos si viene 0
         contadorMediasAltas = 0; // Reiniciamos contador al cambiar modo
      }
      // BOTONES INICIO / PARAR GENERAL / REANUDAR
      else if (data == "Inicio") {
         enviando = true; //Activamos el envío
         enviandoTH = true; // Activamos lecturas de T y H
         enviandoDistancia = true; // Activamos el radar
         enviandoOrbita = true; // Activamos la simulación orbital
         conectadoConTierra = true; // Conectado con la Tierra
         ultimoOkRecibido = millis(); // Reiniciamos temporizador de Ok
         tiempoInicioOrbita = millis(); // Reiniciamos el reloj orbital
         indiceTemp = 0; // Limpiamos índice de temperaturas
         totalTemps = 0; // Limpiamos cantidad de temperaturas
         contadorMediasAltas = 0; // Limpiamos contador de alarmas de media
      }
      else if (data == "3:3") { //Comando para reanudar
         enviando = true; // Reanudamos envíos
         enviandoTH = true; // Reactivamos T y H
         enviandoDistancia = true; // Reactivamos la distancia
         conectadoConTierra = true; // Confirmamos la conexión
         ultimoOkRecibido = millis(); // Actualizamos el último Ok
      }
      else if (data == "3:2" || data == "Parar") {//Comando para detener
         enviando = false; //Detenemos los envios
         conectadoConTierra = false; //Desconectamos con tierra
         digitalWrite(ledVerdeSatelite, LOW); //Apagamos el LED verde 
      }
      // CÓDIGO 1: Cambiar periodo de envío de T y H
      else if (data.startsWith("1:")) {
         unsigned long ms = data.substring(2).toInt(); //Leemos el nuevo periodo
         if (ms > 0) intervaloEnvio = ms; //>o aplicamos si es mayor a 0
      }
      // CÓDIGO 2: Orientación del servo (manual en grados o modo Barrido)
      else if (data.startsWith("2:")) {
         String valorStr = data.substring(2);
         if (valorStr == "AUTO") {
            modoBarrido = true;
         } else {
            int orientacion = valorStr.toInt();
            if (orientacion >= 0 && orientacion <= 180) {
               modoBarrido = false;
               anguloServo = orientacion;
               radarServo.write(anguloServo);
            }
         }
      }
      // CÓDIGO 4: Parar/Reanudar envío de distancia (Radar)
      else if (data.startsWith("4:")) {
         enviandoDistancia = (data.substring(2).toInt() == 1); // 1 para enviar, 0 para pausar
      }
      // CÓDIGO 5: Cambiar periodo de envío de distancia
      else if (data.startsWith("5:")) {
         unsigned long ms = data.substring(2).toInt(); // Sacamos el nuevo intervalo en ms
         if (ms > 0) intervaloDistancia = ms; // Actualizamos tiempo del radar
      }
      // CÓDIGO 6: Parar/Reanudar envío de posición orbital (V3)
      else if (data.startsWith("6:")) {
         enviandoOrbita = (data.substring(2).toInt() == 1); // 1 activa órbita, 0 la pausa
      }
      // CÓDIGO 7: Cambiar periodo de envío de posición orbital (V3)
      else if (data.startsWith("7:")) {
         unsigned long ms = data.substring(2).toInt(); // Sacamos nuevo intervalo orbital
         if (ms > 0) intervaloOrbita = ms; // Aplicamos si es válido
      }
      // CÓDIGO 8: Parar/Reanudar envío de Temperatura y Humedad (8:0 / 8:1)
      else if (data.startsWith("8:")) {
         enviandoTH = (data.substring(2).toInt() == 1); // 1 activa T/H, 0 lo detiene
      }
      // Simular corrupción de checksum en el próximo envío
      else if (data == "Corromper") {
         simularErrorChecksum = true; // Activamos el fallo simulado para el próximo mensaje
      }
      // Límite máximo de temperatura para alarma de medias
      else if (data.startsWith("MaxTemp:")) {
         tempMaximaLimite = data.substring(8).toFloat(); // Leemos el nuevo límite decimal
         contadorMediasAltas = 0; // Reiniciamos racha de medias altas
      }
      else if (data == "Ok") { // Llegó confirmación de Tierra
         ultimoOkRecibido = millis(); // Actualizamos reloj de último Ok
         conectadoConTierra = true; // Marcamos que hay conexión
      }
   }

   if ((enviando == true) && (millis() - ultimoOkRecibido > tiempoMaximoSinOk)) { //Si pasa el limite sin 'Ok'
      conectadoConTierra = false; //Marcamos que se perdió la conexión
   }

   // 2. Envío periódico de datos de Temperatura y Humedad
   if ((enviando == true) && (enviandoTH == true) && (millis() - ultimoEnvio >= intervaloEnvio)) {
      ultimoEnvio = millis();

      //Leemos la humedad y temperatura
      float h = dht.readHumidity(); 
      float t = dht.readTemperature();

      if (isnan(h) || isnan(t)) { //Si devuelve NaN el sensor
         enviarConChecksum("Alarma1"); //Activamos la alarma
      } else {
         enviarConChecksum("Alarma1OFF"); //Apagamos la alarma
         enviarConChecksum("1:" + String(t, 1) + ":" + String(h, 1)); //Mandamos T y H

         if (MediaEnSatelite) { //Si hay que calcular la media en el satélite
            float mediaSatelite = actualizarYCalcularMedia(t); //Calculamos la media
            enviarConChecksum("4:" + String(mediaSatelite, 2)); //Mandamos la media

            if (mediaSatelite > tempMaximaLimite) { //Si supera el umbral de temperatura establecido
               contadorMediasAltas++;
               if (contadorMediasAltas >= 3) { //Si el contador supera las tres temperaturas consecutivas mayores al umbral
                  enviarConChecksum("Alarma3"); //Activamos la alarma
               }
            } else {
               contadorMediasAltas = 0; //Reiniciamos el contador
            }
         }
      }

      if (conectadoConTierra == true) { // Si tenemos conexión activa con Tierra
         digitalWrite(ledVerdeSatelite, HIGH); // Encendemos LED de confirmación
         tiempoEncendidoLed = millis(); // Guardamos cuándo se encendió
         ledEncendido = true; // Marcamos que el LED está encendido
      }
   }

   // 3. Envío periódico de datos de Distancia y movimiento del Radar
   if ((enviando == true) && (enviandoDistancia == true) && (millis() - ultimoEnvioDistancia >= intervaloDistancia)) {
      ultimoEnvioDistancia = millis();

      if (modoBarrido) { // Si estamos barriendo automáticamente
         anguloServo += pasoServo; // Movemos el ángulo un paso
         if (anguloServo >= 180) { // Si llegamos al tope de 180°
            anguloServo = 180; // Fijamos en 180°
            pasoServo = -pasoServo; // Invertimos sentido del barrido
         } else if (anguloServo <= 0) { // Si llegamos al tope de 0°
            anguloServo = 0; // Fijamos en 0°
            pasoServo = -pasoServo; // Invertimos sentido del barrido
         }
         radarServo.write(anguloServo); // Aplicamos el nuevo ángulo al servo
      }

      float dist = leerDistancia(); // Leemos distancia del sensor
      if (dist < 0) { // Si hubo error de lectura (-1.0)
         enviarConChecksum("Alarma2"); // Mandamos alarma del sensor de distancia
      } else { // Si la distancia es válida
         enviarConChecksum("Alarma2OFF"); // Apagamos alarma de distancia
         enviarConChecksum("2:" + String(dist, 1) + ":" + String(anguloServo)); // Mandamos distancia y ángulo
      }
   }

   // 4. Envío periódico de posición orbital (Versión 3)
   if ((enviando == true) && (enviandoOrbita == true) && (millis() - ultimoEnvioOrbita >= intervaloOrbita)) {
      ultimoEnvioOrbita = millis(); // Guardamos momento del envío orbital
      enviarPosicionOrbital(ultimoEnvioOrbita); // Calculamos y enviamos posición
   }

   // 5. Apagado no bloqueante del LED verde del satélite
   if ((ledEncendido == true) && (millis() - tiempoEncendidoLed >= intervaloParpadeoLed)) {
      digitalWrite(ledVerdeSatelite, LOW); // Apagamos el LED verde
      ledEncendido = false; // Marcamos que ya está apagado
   }
}
