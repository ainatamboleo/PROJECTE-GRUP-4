# VERSIÓ 3 GRUP 4
En aquesta versió hem hagut de fer millores respecte la versió 2. En primer lloc, hem configurat dos botons diferents, un per si volem parar l'enviament i rebuda de temperatures i l'altre per si l'usuari vol parar l'enviament de dades del radar. A més a més també hem arreglat la interfaz perquè sigui més fàcil d'usar, fent que per canviar el període d'enviament de dades, els graus del radar,..., sigui tan fàcil com introduïr un valor i donar-li al botó situat al cantó.
A part, hem hagut d'introduïr diverses noves funcions que eren requisits de la versió 3, els quals explicarem a continuació.

## Detecció d'errors en la comunicació
Per evitar acceptar missatges que hagin arribat fets malbé o amb dades canviades des del satèl·lit, hem afegit un sistema de comprovació. Consisteix en què abans d'enviar el missatge, el satèl·lit suma totes les seves dades per treure un número (byte) i l'afegeix al final. Quan l'arduino terra rep el missatge, torna a fer aquesta suma pel seu compte. Si el resultat coincideix amb el número que venia al final, el missatge és bo i l'accepta; si no coincideix, vol dir que hi ha hagut un error pel camí i el descarta. Per comprovar que funcionava, vam modificar un missatge expressament al satèl·lit just abans d'enviar-lo i vam verificar que l'estació de terra el rebutjava correctament.

## Posició del satèl·lit
Per simular el moviment d'un satèl·lit en òrbita i veure'l en un gràfic, hem programat l'Arduino el Python. Primer, hem fet que l'Arduino calculi la posició del satèl·lit en una òrbita circular a 400 km d'altura i l'enviï pel port sèrie. Per anar més ràpid i no esperar 90 minuts per volta, hem accelerat el temps 90 vegades. Després, hem fet un programa en Python que llegeix aquestes dades per USB i dibuixa en temps real la Terra, el camí de l'òrbita i la posició actual del satèl·lit.

## Comunicació inalàmbrica 
Per passar de la comunicació per cable a la comunicació sense fils entre el satèl·lit i l'estació de terra, hem incorporat mòduls LoRa a l'Arduino, aprofitant que gasten poca energia i tenen molt d'abast. Com que LoRa també funciona per comunicació sèrie, no hem hagut de canviar el codi dels programes i hem pogut fer servir la mateixa llibreria `SoftwareSerial`. A nivell de muntatge, hem connectat el TXD del LoRa al pin 10 de l'Arduino i el RXD al pin 11 passant per un divisor de tensió per baixar els 5V de l'Arduino als 3,3V que necessita el mòdul LoRa i no fer-lo malbé. També hem vist com evitar interferències quan hi ha diversos grups provant alhora: posant una etiqueta al missatge o bé canviant la freqüència de transmissió de cada grup.

## Registre d'events
Per portar un control de tot el que passa, hem afegit un registre d'esdeveniments a la interfaz que guarda les dades en un fitxer de text perquè no es perdin en tancar el programa. Cada anotació guarda la data i l'hora, el tipus i una descripció, i distingim almenys tres tipus: ordres enviades al satèl·lit, alarmes i notes que l'usuari pot escriure directament a la pantalla. A més, hem fet que es puguin consultar i filtrar fàcilment per data/hora i per tipus d'esdeveniment.

## Utilització de la IA dins la versió 3
Tot i que bona part del codi es basa en el que s'ha vist a classe i en la guia del projecte, hem fet servir Gemini per resoldre dubtes i treure errors quan ens quedàvem encallats. Sobretot ens ha servit amb la interfaz en Python, ja que al tenir un codi tant extens referit a la interfaz, es difícil modificar algun element d'aquesta. Per tant, la IA (en concret Gemini) ens ha ajudat força a saber com incorporar els botons perquè l'usuari triï el període d'enviament de dades, l'angle del radar,..., entre d'altres.

## CODIS UNITARIS
Aquí es poden trobar els codis que necessitem per la versió 3:

**CODI UNITARI CHECKSUM**
```C
// Test Unitario: Protocolo Checksum (Versión 3)
String calcularChecksum(String msg) { // Calcula el checksum 
   uint8_t suma = 0; // Suma de 8 bits 
   for (unsigned int i = 0; i < msg.length(); i++) { // Recorremos todo el texto
      suma += (uint8_t)msg[i]; // Sumamos el byte de cada carácter
   }
   String hexStr = String(suma, HEX); // Pasamos la suma a hexadecimal
   hexStr.toUpperCase(); // En mayúsculas para comparar igual siempre
   if (hexStr.length() < 2) hexStr = "0" + hexStr; // Ponemos cero delante si es necesario
   return hexStr; // Devolvemos el checksum 
}

String verificarYExtraer(String trama) { // Comprueba el checksum y devuelve el mensaje
   int posAsterisco = trama.lastIndexOf('*'); // Buscamos el asterisco que separa mensaje y checksum
   if (posAsterisco == -1) return ""; // Si no hay '*', no es válida
   String payload = trama.substring(0, posAsterisco); // Sacamos el mensaje sin el checksum
   String csRecibido = trama.substring(posAsterisco + 1); // Sacamos el checksum que venía en la trama
   csRecibido.toUpperCase(); // Lo pasamos a mayúsculas por si acaso
   if (calcularChecksum(payload) == csRecibido) { // Vemos si coincide con el calculado aquí
      return payload; // Si cuadra, devolvemos el mensaje
   }
   return ""; // Si no coincide, devolvemos vacío
}

void setup() {
   Serial.begin(9600);
   while (!Serial);

   Serial.println("=== INICIANDO TEST UNITARIO DE CHECKSUM (ARDUINO) ===");
   int pasados = 0;

   // Caso 1: Mensaje válido de temperatura y humedad
   String msg1 = "1:24.5:50.0";
   String trama1 = msg1 + "*" + calcularChecksum(msg1);
   if (verificarYExtraer(trama1) == msg1) { // Le pegamos su checksum correcto
      Serial.println("[PASS] Caso 1: Trama valida aceptada (" + trama1 + ")"); // Comprobamos que lo acepte y devuelva igual
      pasados++; // Sumamos uno al contador
   } else {
      Serial.println("[FAIL] Caso 1: Fallo al validar trama correcta");
   }

   // Caso 2: Mensaje corrupto (un digito cambiado tras calcular CS)
   String tramaCorrupta = "1:94.5:50.0*" + calcularChecksum(msg1); // Cambiamos el 24.5 a 94.5
   if (verificarYExtraer(tramaCorrupta) == "") { //Se debería rechazar y debolver ""
      Serial.println("[PASS] Caso 2: Trama corrupta rechazada correctamente"); // Pasó el caso 2
      pasados++; // Sumamos uno más
   } else {
      Serial.println("[FAIL] Caso 2: Se acepto una trama corrupta"); // Falló el caso 2
   }

   // Caso 3: Trama sin delimitador '*'
   if (verificarYExtraer("1:24.5:50.0") == "") { // Probamos una trama sin '*' ni checksum
      Serial.println("[PASS] Caso 3: Trama sin checksum rechazada"); // Pasó el caso 3
      pasados++; // Sumamos el último acierto
   } else {
      Serial.println("[FAIL] Caso 3: Se acepto trama sin '*'"); // Falló el caso 3
   }

   Serial.print("Resultado final: "); Serial.print(pasados); Serial.println("/3 tests superados.");
}

void loop() {}
```

**CODI UNITARI SIMULACIÓ ORBITAL**
```C
// Test Unitario: Simulación Orbital 
const double G = 6.67430e-11; // Constante de gravitación universal
const double M = 5.97219e24; // Masa de la Tierra en kg
const double R_EARTH = 6371000.0; // Radio terrestre en metros
const double ALTITUDE = 400000.0; // Altitud de la órbita en metros
const double TIME_COMPRESSION = 90.0; 

double r_orbita; // Radio total desde el centro de la Tierra hasta el satélite
double real_orbital_period; // Periodo orbital

void verificarPuntoOrbita(unsigned long millisSimulados, double &x, double &y, double &z) { // Calcula x, y, z para un tiempo dado
   double time_s = (millisSimulados / 1000.0) * TIME_COMPRESSION; // Pasamos ms a segundos y aplicamos aceleración
   double angle = 2.0 * PI * (time_s / real_orbital_period); // Ángulo recorrido en radianes
   x = r_orbita * cos(angle); // Coordenada X en la órbita
   y = r_orbita * sin(angle); // Coordenada Y en la órbita
   z = 0.0; // Órbita en el plano XY
}

void setup() {
   Serial.begin(9600);
   while (!Serial); //Esperamos a que se abra el puerto serie

   r_orbita = R_EARTH + ALTITUDE; // Sumamos radio de la Tierra y altitud
   real_orbital_period = 2.0 * PI * sqrt(pow(r_orbita, 3) / (G * M)); // Fórmula para calcular el periodo

   Serial.println("=== INICIANDO TEST UNITARIO DE ORBITA ==="); 
   Serial.print("Radio orbital esperado (m): "); 
   Serial.println(r_orbita, 1); // Imprimimos el radio 
   Serial.print("Periodo orbital real (s): "); 
   Serial.println(real_orbital_period, 2); // Imprimimos el periodo

   bool todosOk = true;
   unsigned long tiemposPrueba[] = {0, 15000, 30000, 45000, 61000}; // ms reales

   for (int i = 0; i < 5; i++) {
      double x, y, z; // Variables donde guardaremos las coordenadas
      verificarPuntoOrbita(tiemposPrueba[i], x, y, z); // Calculamos posición para ese instante
      double radioCalculado = sqrt(x * x + y * y + z * z); // Comprobamos la distancia al centro
      double error = abs(radioCalculado - r_orbita); // Diferencia respecto al radio teórico

      Serial.print("t="); Serial.print(tiemposPrueba[i]); Serial.print("ms -> "); // Mostramos el tiempo probado
      Serial.print("7:"); Serial.print(x, 1); Serial.print(":"); Serial.print(y, 1); Serial.print(":"); Serial.print(z, 1); // Formato 7:X:Y:Z
      Serial.print(" | Error radio: "); Serial.print(error, 4); Serial.println(" m"); // Mostramos el error

      if (error > 1.0) todosOk = false; // Tolerancia de 1 metro
   }

   if (todosOk) { // Si todos los puntos quedaron dentro de la tolerancia
      Serial.println("[PASS] Todas las posiciones orbitales son fisicamente exactas.");
   } else { // Si algún punto se desvío más de lo permitido
      Serial.println("[FAIL] Se detecto desviacion en el radio orbital.");
   }
}

void loop() {}
```

## VÍDEO
Aquí us adjuntem el nostre vídeo de la VERSIÓ 3:
https://drive.google.com/file/d/1sVoawB4cginyh86RxwJZWZGkDgwW3OxT/view?usp=drivesdk
