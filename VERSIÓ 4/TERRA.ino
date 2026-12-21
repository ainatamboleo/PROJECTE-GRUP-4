#include <SoftwareSerial.h>
SoftwareSerial mySerial(10, 11);

const int ledVerdeTierra = 13; //PIN del LED verde

const int ledErrorBlanco = 8;   // Alarma 1: Fallo sensor DHT11
const int ledErrorAzul = 7;     // Alarma Comunicación perdida
const int ledErrorAmarillo = 9; // Alarma 2: Fallo sensor distancia

unsigned long intervaloEnvio = 3000; //Intervalo entre envíos
unsigned long TiempoMaxSinDatos = 20000 + intervaloEnvio; //Tiempo máximo sin datos antes de saltar la alarma
unsigned long prevMillisLed = 0; //Instante en que se encendió el LED
unsigned long intervaloApagadoLed = 300; //Duración parpadeo

bool alarmaComEnviada = false; //===============================================
unsigned long ultimoTiempoDatos = 0; //Tiempo de la última trama recibida
bool sistemaIniciado = false; //Indica si la sesión está activa

String calcularChecksum(const String &msg) {
   uint8_t suma = 0; //Suma de 8 nits
   for (unsigned int i = 0; i < msg.length(); i++) { //Recorre cada carácter del texto
      suma += (uint8_t)msg[i]; //Suma el valor  de cada carácter
   }
   String hexStr = String(suma, HEX); //Convierte la suma a hexadecimal
   hexStr.toUpperCase(); //Pone las letras hexadecimales a mayúsculas
   if (hexStr.length() < 2) hexStr = "0" + hexStr; //Rellena con un "0" a la izquierda si tiene solo un dígito
   return hexStr; //Devuelve el checksum
}

void enviarSateliteConChecksum(const String &payload) { //Envía un mensaje al satélite con su checksum
   mySerial.println(payload + "*" + calcularChecksum(payload)); //Manda "payload*CS"
}

void enviarPythonConChecksum(const String &payload) { //Envía un mensaje a Pyhton con su checksum
   Serial.println(payload + "*" + calcularChecksum(payload)); //Manda "payload*CS"
}

String verificarYExtraer(const String &trama) {//Valida el checksum de una trama y devuelve el payload
   int posAsterisco = trama.lastIndexOf('*'); //Busca la posición del último "*"
   if (posAsterisco == -1) return ""; //Si no hay separador ("*") la trama no es válida
   String payload = trama.substring(0, posAsterisco); //Extrae el contenido antes del "*"
   String csRecibido = trama.substring(posAsterisco + 1);//Extrae el checksum recibido
   csRecibido.toUpperCase(); //Ponemos el checksum a mayúsculas
   if (calcularChecksum(payload) == csRecibido) { //Comparamos los checksum
      return payload; //Si coinciden, devoldemos el mensaje
   }
   return ""; //Si no coinciden, devoldemos vacío
}

void setup() { //Configuración inicial del arduino
   Serial.begin(9600);
   mySerial.begin(9600);
   pinMode(ledVerdeTierra, OUTPUT);
   pinMode(ledErrorBlanco, OUTPUT);
   pinMode(ledErrorAzul, OUTPUT);
   pinMode(ledErrorAmarillo, OUTPUT);
}

void loop() {
   // 1. Recepción de datos desde el Satélite
   if (mySerial.available() > 0) { //Si hay datos disponibles desde el satélite
      String rawDatos = mySerial.readStringUntil('\n'); //Leemos la línea hasta el salto de línea
      rawDatos.trim(); //Eliminamos espacios sobrantes

      String datos = verificarYExtraer(rawDatos); //Verificamos el checksum y extraemos el mensaje
      if (datos == "") { //Si el checksum falló
         enviarPythonConChecksum("88"); //Informamos a Python del error
         return;
      }
      alarmaComEnviada = false;
      ultimoTiempoDatos = millis(); //Actualizamos el reloj de última recepción
      digitalWrite(ledErrorAzul, LOW); //Apagamos el LED azul que indica la pérdida de comunicación

      if (datos == "9") { //Si es un latido
         // Heartbeat recibido del satélite: se reenvía a Python
         enviarPythonConChecksum("9"); //Reenviamos a Python con su checksum
      }
      else if (datos == "Alarma1") { //Si hay fallo en el sensor de T/H
         digitalWrite(ledErrorBlanco, HIGH); //Encendemos el LED blanco
         enviarPythonConChecksum("3"); // Código 3: Fallo sensor DHT11
      }
      else if (datos == "Alarma1OFF") { //Si se soluciona el error del sensor
         digitalWrite(ledErrorBlanco, LOW); //Apagamos el LED blanco
      }
      else if (datos == "Alarma2") { //Si hay un error en el sensor de distancia
         digitalWrite(ledErrorAmarillo, HIGH); //Encendemos el LED amarillo
         enviarPythonConChecksum("5"); // Código 5: Fallo sensor distancia
      }
      else if (datos == "Alarma2OFF") { //Si se soluciona el error del sensor de distancia
         digitalWrite(ledErrorAmarillo, LOW); //Apagamos el LED amarillo
      }
      else if (datos == "Alarma3") { //Si tenemos alerta por medias consecutivas altas
         enviarPythonConChecksum("6"); // enviamoe el código 6
      }
      else if (datos == "Alarma4") { //Si hay un fallo en el sistema de refrigeración
         enviarPythonConChecksum("12"); //enviamos el código 12
      }
      else if (datos == "Alarma4OFF") { //Si se soluciona el error del sistema de refrigeración
         enviarPythonConChecksum("120"); // enviamos código 120
      }
      else if (datos.startsWith("BB_TH:") || datos.startsWith("BB_T10:") || datos.startsWith("BB_RAD:")) {
         // Tramas de volcado de Caja Negra -> Reenvío directo validado a Python
         digitalWrite(ledVerdeTierra, HIGH); //Encendemos el LED verde para indicar la recepción
         prevMillisLed = millis(); //Guardamos el instante
         enviarPythonConChecksum(datos); //Reenviamos a Python
      }
      else if (datos != "Ok" && datos.length() > 0) { //Cualquier otra trama
         digitalWrite(ledErrorAzul, LOW); //Apagamos el LED azul, ya que se recibieron datos
         digitalWrite(ledVerdeTierra, HIGH); //Indicamos que se están recibiendo datos
         prevMillisLed = millis(); //Reiniciamos el temporizador

         // Reenvía 1:T:H, 2:Dist:Ang[:LOCK], 4:Med o 7:X:Y:Z
         enviarPythonConChecksum(datos); //Reenviamos a Python
      }

      // Confirmar recepción al satélite para evitar modo Caja Negra
      enviarSateliteConChecksum("Ok");
   }

   // Fallo de comunicación
   if ((sistemaIniciado == true) && (millis() - ultimoTiempoDatos > TiempoMaxSinDatos)) { //Si se supera el límite sin datos
      digitalWrite(ledErrorAzul, HIGH); //encendemos el LED azul
     if (!alarmaComEnviada) {
         alarmaComEnviada = true;
         enviarPythonConChecksum("99");
      } // Código 99: Pérdida de comunicación
   }

   // Apagado del LED verde tras la recepción de datos
   if (digitalRead(ledVerdeTierra) == HIGH && (millis() - prevMillisLed >= intervaloApagadoLed)) { //Si pasaron 300ms
      digitalWrite(ledVerdeTierra, LOW); //Apagamos el LED verde
   }

   // 2. Recepción de órdenes desde Python y envío al Satélite
   if (Serial.available() > 0) {//Comprobamos si hay datos por leer
      String rawData = Serial.readStringUntil('\n'); //Leemos hasta el salto de línea
      rawData.trim(); //Eliminamos espacios sobrantes

      String data = verificarYExtraer(rawData); //Validamos el checksum del mensaje
      if (data == "") return; //Si el checksum falló, salimos
      
      if (data.startsWith("1:")) { //Si recibimos el comando de cambio de periodo de recepción de T/H
         unsigned long ms = data.substring(2).toInt(); //Convertimos un nuevo periodo a un entero
         if (ms > 0) { //M
            intervaloEnvio = ms; //Fijamos el nuevo periodo
            TiempoMaxSinDatos = max(20000UL, intervaloEnvio * 3);
         }
         enviarSateliteConChecksum(data); 
      }
      else if (data == "Inicio" || data == "3:3") { //Si recibimos una orden de iniciar la sesión
         sistemaIniciado = true; //Activamos el sistema
         ultimoTiempoDatos = millis(); //Reiniciamos el contador
         enviarSateliteConChecksum(data);
      }
      else if (data == "Parar" || data == "3:2") { //Si recibimos la orden de parar el sistema
         sistemaIniciado = false; //Desactivamos el sistema
         digitalWrite(ledErrorAzul, LOW); //Apagamos la alarma azul para evitar que se encienda
         enviarSateliteConChecksum(data);
      }
      else {
         // Reenvía 2:AUTO, 2:TRACK, 2:<grados>, 4:0/1, 5:ms, 6:0/1, 7:ms, 8:0/1, 10:0/1, 11:0/1/AUTO, MaxTemp:X, Corromper, FalloFan
         enviarSateliteConChecksum(data);
      }
   }
}
