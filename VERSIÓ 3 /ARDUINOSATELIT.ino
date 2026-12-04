```C
#include <SoftwareSerial.h>
SoftwareSerial mySerial(10, 11);

unsigned long nextMillis = 500;
const int ledVerdeTierra = 13;

const int ledErrorBlanco = 8;   // Alarma 1: Fallo sensor DHT11
const int ledErrorAzul = 7;     // Alarma Comunicación perdida
const int ledErrorAmarillo = 9; // Alarma 2: Fallo sensor distancia

unsigned long intervaloEnvio = 3000;
unsigned long TiempoMaxSinDatos = 1000 + intervaloEnvio; //Margen antes de dar el aviso de desconexión
unsigned long prevMillisLed = 0; //Guarda cuando se encendió el LED verde
unsigned long intervaloApagadoLed = 300;

unsigned long ultimoTiempoDatos = 0; //Última vez que se recibio datos váklidos desde el satélite
bool sistemaIniciado = false;

String calcularChecksum(String msg) {
   uint8_t suma = 0; //Acumulador de 8 bits
   for (unsigned int i = 0; i < msg.length(); i++) { //Recorremos el mensaje
      suma += (uint8_t)msg[i]; //Sumamos el byte de cada letra
   }
   String hexStr = String(suma, HEX); //Pasamos la suma a hexadecimal
   hexStr.toUpperCase(); // Ponemos todo en mayúsculas para que coincida siempre
   if (hexStr.length() < 2) hexStr = "0" + hexStr; //Rellenamos con 0 si hace falta
   return hexStr; //Devolvemos el checksum de 2 dígitos
}

void enviarSateliteConChecksum(String payload) { //Manda un mensaje al satélite con su cheksum
   mySerial.println(payload + "*" + calcularChecksum(payload)); //Formato payload
}

void enviarPythonConChecksum(String payload) {//Manda un mensaje al Python con su cheksum
   Serial.println(payload + "*" + calcularChecksum(payload));//Formato payload
}

String verificarYExtraer(String trama) { //Comprueba que la trama no se corrompió
   int posAsterisco = trama.lastIndexOf('*'); //Buscamos el separador del checksum
   if (posAsterisco == -1) return ""; //Si no hay separador, un asterisco, lo descartamos
   String payload = trama.substring(0, posAsterisco); //Mensaje sin el checksum
   String csRecibido = trama.substring(posAsterisco + 1); //Checksum que llegó
   csRecibido.toUpperCase(); //Mayúsculas
   if (calcularChecksum(payload) == csRecibido) { //Comparamos lo calculado con lo recibido
      return payload; //Devolvemos el mensaje
   }
   return ""; //Si no cuadra, no devolvemos nada
}

void setup() { 
   Serial.begin(9600); // Serie por USB hacia Python 
   mySerial.begin(9600); // Serie por SoftwareSerial hacia el satélite
   pinMode(ledVerdeTierra, OUTPUT); // Pin del LED verde 
   pinMode(ledErrorBlanco, OUTPUT); // Pin del LED blanco 
   pinMode(ledErrorAzul, OUTPUT); // Pin del LED azul 
   pinMode(ledErrorAmarillo, OUTPUT); // Pin del LED amarillo 
}

void loop() {
   // 1. Recepción de datos desde el Satélite
   if (mySerial.available() > 0) { //Comprobamos que hayan datos disponibles para leer
      String rawDatos = mySerial.readStringUntil('\n'); // Lehemos todos los datos enviados por el Satélite
      rawDatos.trim(); //Quitamos espacios sobrantes y saltos de línea

      String datos = verificarYExtraer(rawDatos); //Validamos el checksum
      if (datos == "") { //Si el mensaje es erróneo
         enviarPythonConChecksum("88");//Avisamos a Python con el código de error 88
         return;
      }

      ultimoTiempoDatos = millis();
      digitalWrite(ledErrorAzul, LOW);

      if (datos == "9") {
         // Heartbeat recibido del satélite: se reenvía a Python para parpadear el indicador
         enviarPythonConChecksum("9");
      }
      else if (datos == "Alarma1") { // Si recibimos la alarma1 la transmitimos a Python y encendemos el LED blanco
         digitalWrite(ledErrorBlanco, HIGH);
         enviarPythonConChecksum("3"); // Código 3: Fallo sensor DHT11 // Código 3 a Python (Fallo del sensor de temperatura/humedad)
      }
      else if (datos == "Alarma1OFF") { // Apagamos el LED blanco si recibimos la orden de apagar la alarma1
         digitalWrite(ledErrorBlanco, LOW);
      }
      else if (datos == "Alarma2") { //Si recibimos la alarma2 la transmitimos a Python y encendemos el LED amarillo
         digitalWrite(ledErrorAmarillo, HIGH);
         enviarPythonConChecksum("5"); // Código 5: Fallo sensor distancia // Código 5 a Python (Fallo sensor distancia)
      }
      else if (datos == "Alarma2OFF") { // Apagamos el LED amarillo si recibimos la orden de apagar la alarma2
         digitalWrite(ledErrorAmarillo, LOW);
      }
      else if (datos == "Alarma3") { // Si recibimos la alarma3 la transmitimos a Python
         enviarPythonConChecksum("6"); // Código 6: 3 medias consecutivas altas // Código 6 a Python (3 medias consecutivas altas)
      }
      // Si el mensaje recibido son las lecturas del sensor (no es una alarma ni Ok)
      else if (datos != "Ok" && datos.length() > 0) {
         digitalWrite(ledErrorAzul, LOW);

         digitalWrite(ledVerdeTierra, HIGH); //encendemos el led verde para indicar que hemos recibido datos del satélite
         prevMillisLed = millis();

         enviarPythonConChecksum(datos); // Reenvía 1:T:H, 2:Dist:Ang, 4:Med o 7:X:Y:Z // Imprime los datos a Python (1:T:H, 2:Dist:Ang, 4:Med)
      }
      enviarSateliteConChecksum("Ok");
   }

   // Comprobación de fallo de comunicación
   if ((sistemaIniciado == true) && (millis() - ultimoTiempoDatos > TiempoMaxSinDatos)) {
      digitalWrite(ledErrorAzul, HIGH);
      enviarPythonConChecksum("99"); // Código 99: Pérdida de comunicación, avisa a Python del fallo de comunicación
   }

   //Apagado del LED verde tras la recepción de datos del satélite y pasado el tiempo de apagado
   if (digitalRead(ledVerdeTierra) == HIGH && (millis() - prevMillisLed >= intervaloApagadoLed)) {
      digitalWrite(ledVerdeTierra, LOW);
   }

   // 2. Recepción de órdenes desde Python y envío al Satélite
   if (Serial.available() > 0) { 
      String rawData = Serial.readStringUntil('\n'); //Leemos las órdenes enviadas desde Python
      rawData.trim();

      String data = verificarYExtraer(rawData);
      if (data == "") return;
      
      if (data.startsWith("1:")) {
         // Código 1: Cambiar periodo de envío en ms (Formato 1:ms)
         unsigned long ms = data.substring(2).toInt(); //Extraemos los milisegundos
         if (ms > 0) { //Si son validos
            intervaloEnvio = ms; //Actualizamos el intervalo de envío
            TiempoMaxSinDatos = intervaloEnvio + 1500; //Dejamos un margen
         }
         enviarSateliteConChecksum(data); //Reenviamos al satélite
      }
      else if (data == "Inicio" || data == "3:3") { //Si recibimos la orden de inicio, enviamos la orden al satélite e iniciamos el sistema 
         sistemaIniciado = true; //Activamos la vigilancia de conexión
         ultimoTiempoDatos = millis(); // Arrancamos el cronómetro de seguridad
         enviarSateliteConChecksum(data); 
      }
      else if (data == "Parar" || data == "3:2") { //Si recibimos la orden de parar, enviamos la orden al satélite y paramos el sistema
         sistemaIniciado = false;
         digitalWrite(ledErrorAzul, LOW); // Apagamos el LED azul de fallo de comunicación para evitar confusión con un problema de conexión
         enviarSateliteConChecksum(data);
      }
      else { // Si es otro tipo de orden, cambios en los grados del sensor o activación del modo de barrido, etc., se reenvía directamente al satélite
         // Reenvía directamente en estos formatos: 2:grados / 2:Barrido / 5:ms / MediaSatelite / MediaTierra / MaxTemp:X
         enviarSateliteConChecksum(data);
      }
   }
   ```
}
