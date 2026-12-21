#include <SoftwareSerial.h>
#include <DHT.h>

// ============================================================================
// DEFINICIÓN DE PINES Y HARDWARE
// ============================================================================
SoftwareSerial mySerial(10, 11); // RX al pin 10, TX al pin 11, comunica l'Arduino satèl·lit amb el de Terra / LoRa

#define DHTPIN 2 // El pin de dades del sensor DHT11 està conectat al pin 2
#define DHTTYPE DHT11 // Indiquem el model de sensor usat
DHT dht(DHTPIN, DHTTYPE); // Creem l'objecte 'DHT' (sensor de dades de temperatura i humitat)

const int trigPin = 3; // Pin TRIG del sensor de distància
const int echoPin = 4; // Pin ECHO del sensor de distància
const int ledVerdeSatelite = 5;
const int servoPin = 6;

const unsigned long PAUSA_RAFAGA_BB_MS = 1200;
int fallosDistanciaConsecutivos = 0;
const int MAX_FALLOS_DISTANCIA = 3;


// Sistema de Refrigeración Activa (Mejora 7)
const int pinVentilador = 7;        // Envia senyal HIGH/LOW per activar o desactivar el ventilador
const int pinFeedbackVentilador = 8; // Llegeix l'estat del ventilador: LOW = ventilador girant/OK, HIGH amb ordre ON = fallo

// ============================================================================
// CONTROL PWM DIRECTO POR SOFTWARE PARA SERVOMOTOR (Mejora 2)
// ============================================================================
unsigned long ultimoPulsoServoUs = 0; // Guarda l'últim pols enviat al servo
const unsigned long PERIODO_SERVO_US = 20000UL; // Un pols cada 20 ms (50 Hz)
int anguloServo = 90; // Angle inicial del servo

void actualizarPWMServo() {
   unsigned long ahoraUs = micros(); // Llegeix el temps passat des que arranca l'Arduino
   if (ahoraUs - ultimoPulsoServoUs >= PERIODO_SERVO_US) { // Si han passat 20 ms des de l'últim pols:
      ultimoPulsoServoUs = ahoraUs; // Actualitza l'instant de l'últim pols
      int anchoPulsoUs = map(constrain(anguloServo, 0, 180), 0, 180, 600, 2350); // Converteix l'angle (0º-180º) a l'amplada de pols en ms

      noInterrupts(); // Pausa les interrupcions perquè el pols sigui precís i no es deformi
      digitalWrite(servoPin, HIGH); // Puja el senyal del servo a 5V (inici del pols)
      delayMicroseconds(anchoPulsoUs); // Manté el senyal alt durant els ms corresponents
      digitalWrite(servoPin, LOW); // Baixa el senyal a 0V (fi del pols)
      interrupts(); // Reactiva les interrupcions
   }
}

// ============================================================================
// VARIABLES DE TIEMPO Y SUBSISTEMAS
// ============================================================================
unsigned long intervaloEnvio = 5000;
const unsigned long INTERVALO_TH_BLACKBOX = 7000; // En modo Capsa Negra (sense connexió), llegeix T i H cada 7 segons
unsigned long ultimoEnvio = 0;
bool enviandoTH = true; // Indica si l'enviament de T i H està true (activat) o false (desactivat)

unsigned long intervaloDistancia = 6000;
unsigned long ultimoEnvioDistancia = 0;
bool enviandoDistancia = true; // Indica si l'enviament de distància està true (activat) o false (desactivat)

// Modos del Radar: AUTO, MANUAL, TRACK (Mejora 4)
enum ModoRadar { RADAR_AUTO = 0, RADAR_MANUAL = 1, RADAR_TRACK = 2 }; // Defineix els 3 possibles modes del radar
ModoRadar modoRadar = RADAR_AUTO; // El mode incial és l'escombrat automàtic
int pasoServo = 15; // Graus que es mou el servo a cada pas

// Variables para Target Lock (2:TRACK)
const float UMBRAL_TRACK_CM = 10.0; // Distància límit per considerar que hi ha un objectiu a prop
bool objetivoBloqueado = false; // 'True' quan el radar ha detactat algun objecte a <10cm
int anguloCentroTrack = 90; // Angle on s'ha detectat l'objecte pròxim (per tal de fixar-s'hi i oscil·lar)
int pasoTrack = 4; // Quants graus es mou el servo per estar oscil·lant
int lecturasPerdidasTrack = 0; // Comptador de lectures seguides sense detectar l'objecte un cop blocat

// Simulación Orbital
const double G = 6.67430e-11; // Constant de gravitació universal
const double M = 5.97219e24; // Massa de la Terra
const double R_EARTH = 6371000.0; // Radi mitjà de la Terra
const double ALTITUDE = 400000.0; // Altitud de l'òrbita simulada sobre la superfície
const double TIME_COMPRESSION = 90.0; // Factor d'acceleració temporal (90x més ràpid que el temps real)
double r_orbita; // Radi orbital total (radi de la Terra + altitud)
double real_orbital_period; // Període orbital real en segons
unsigned long intervaloOrbita = 8000;
unsigned long ultimoEnvioOrbita = 0; // Últim instant en què es va enviar la posició orbital
unsigned long tiempoInicioOrbita = 0; // Instant en què es comença a comptar el temps de la simulació orbital
bool enviandoOrbita = true; // Indica si l'enviament de dades orbitals està en actiu

// Heartbeat y LED
const unsigned long intervaloHeartbeat = 3000;
unsigned long ultimoHeartbeat = 0; // Últim instant en què es va enviar un 'heartbeat'
unsigned long intervaloParpadeoLed = 100; // El LED es manté encés 100ms cada cop que parpadeja
unsigned long tiempoEncendidoLed = 0; // Instant en què s'encén el LED verd
bool ledEncendido = false; // Estat actual del LED (encés o apagat)

// ============================================================================
// CONTROL DE CONEXIÓN Y CAJA NEGRA EN RAM (Mejora 1)
// ============================================================================
unsigned long ultimoOkRecibido = 0; // Últim instant en què s'ha rebut una trama vàlida des de Terra
const unsigned long tiempoMaximoSinOk = 15000;
bool conectadoConTierra = false; // Indica si hi ha un enllaç actiu amb l'Arduino Terra
bool modoCajaNegra = false; // Indica si el satèl·lit està gravant dades en memòria perquè no hi ha connexió (mode capsa negra)
bool enviando = false; // Interruptor general del mode capsa negra

// Estructuras compactes en RAM para Caja Negra
struct ResumenTH_BB { // Estructura per resumir dades de T i H durant la desconnexió
   bool tieneDatos; // Indica si s'han llegit dades en mode capsa negra
   float tMax; // T màxima registrada durant la desconnexió
   float tMin; // T mínima registrada durant la desconnexió
   float tUltima; // Última temperatura registrada en capsa negra
   float hMax; // H màxima registrada durant la desconnexió
   float hMin; // H mínima registrada durant la desconnexió
   float hUltima; // Última humitat registrada en capsa negra
} bbTH = {false, -999.0, 999.0, 0.0, -999.0, 999.0, 0.0}; // Inicia 'bbTH' sense dades i amb extrems invertits per comparar

float bbT10[10]; // Buffer circular fins les últimes 10 temperatures durant el mode capsa negra
int bbT10Indice = 0; // Posició on s'escriurà la propera temperatura dins de 'bbTH'
int bbT10Total = 0; // Quantes temperatures hi ha guardades dins de 'bbTH' (màxim 10)

// Último barrido completo de 0° a 180° (paso 15° -> 13 posiciones: 0, 15, ..., 180)
const int MAX_PUNTOS_BARRIDO = 13; // Nombre màxim de punts en un escombrat de 0º a 180º (13)
int bbRadAngulos[MAX_PUNTOS_BARRIDO]; // Guarda els angles consolidats en l'últim escombrat complet en capsa negra
float bbRadDistancias[MAX_PUNTOS_BARRIDO]; // Guarda les distàncies corresponents a cada angle de 'bbRadAngulos'
int bbRadCount = 0; // Quants punts té l'últim escombrat complet guardat
int barridoTempAng[MAX_PUNTOS_BARRIDO]; // Buffer temporal per acumular angles mentres s'escombra
float barridoTempDist[MAX_PUNTOS_BARRIDO]; // Buffer temporal per acumular distàncies mentres s'escombra
int barridoTempCount = 0; // Quants punts s'han acomulat en l'escombrat temporal actual

// Máquina de estados para descarga en ráfaga no bloqueante al reconectar
int estadoDescargaBB = 0; // 0: inactiu, 1:BB_TH, 2: BB_T10, 3: BB_RAD
unsigned long ultimoEnvioBB = 0; // Últim instant en què s'ha enviat un paquet de la capsa negra

// ============================================================================
// MEDIA MÓVIL, ALARMAS Y REFRIGERACIÓN ACTIVA (Mejora 7)
// ============================================================================
float ultimasTemperaturas[10]; // Guarda les últimes 10 temperatures per calular la mitjana mòbil
int indiceTemp = 0; // Pròxima posició d'escriptura a 'ultimasTemperaturas'
int totalTemps = 0; // Quantes temperatures s'han acumulat fins ara (màxim 10)
bool MediaEnSatelite = false; // 'True' quan el satèl·lit calcula i envia mitjana, 'False' si ho calcula l'estació de Terra/Python

float tempMaximaLimite = 30.0; // Llindar de temperatura (30ºC) per activar refrigeració i controlar les alarmes de calor
int contadorMediasAltas = 0; // Compta quantes mitjanes  consecutives han superat 'tempMaximaLimite'
bool simularErrorChecksum = false; // Si és 'true', el pròxim missatges s'alterarà perquè falli el checksum

//======================
bool alarma1Activa = false;
unsigned long ultimoEnvioMedia = 0;
bool mediaPendiente = false;
float ultimaMediaPendiente = 0.0;
//==========================================0
// Estado del ventilador
bool ventiladorManual = false; // 'True' si el ventilador es controla manualment des de Terra, 'false' si va automàtic
bool ventiladorEncendido = false; // Indica si el ventilador està encés
bool falloVentiladorReportado = false; // Evita enviar repetidament l'alarma alertant d'un error en el ventilador si ja s'ha notificat
int contadorFalloVentilador = 0; // Compta els cicles seguits en què s'ha detectat un estat anòmal al pin de 'feedback' del ventilador

// ============================================================================
// FUNCIONES DE PROTOCOLO Y CHECKSUM
// ============================================================================
String calcularChecksum(const String &msg) { // Calcula un checksum sumant els codis ASCII de tots els caràcters
   uint8_t suma = 0; // Acumulador de 8 bits
   for (unsigned int i = 0; i < msg.length(); i++) { //Recorre cada caràcter del missatge
      suma += (uint8_t)msg[i]; // Suma el valor numèric de cada caràcter
   }
   String hexStr = String(suma, HEX); // Converteix la suma a text hexadecimal
   hexStr.toUpperCase(); // Passa les lletres hexadecimals a majúscules
   if (hexStr.length() < 2) hexStr = "0" + hexStr; // Si només té un dígit, hi afageix un '0' davant
   return hexStr; // Retorna el checksum de 2 caràcters hexadecimals
}

void enviarConChecksum(String payload) { // Afageix el checksum pel missatge i l'envia a l'Arduino Terra
   String cs = calcularChecksum(payload); // Calcula el checksum del missatge original
   if (simularErrorChecksum) { // Si s'activa la simulació d'un error amb el checksum...
      payload += "_ERR"; // ...afegeix '_ERR' al payload perquè el checksum ja no coincideixi en rebre'l
      simularErrorChecksum = false; // Desactiva la simulació
   }
   mySerial.println(payload + "*" + cs); // Envia la trama completa acabada amb un salt de línia
}

String verificarYExtraer(const String &trama) { // Comprova que una trama rebuda tingui el checkusm vàlid i retorna el contingut
   int posAsterisco = trama.lastIndexOf('*'); // Busca '*' ja que separa el missatge del checksum
   if (posAsterisco == -1) return ""; // Si no hi ha '*', la trama no  és vàlida i retorna una cadena buida
   String payload = trama.substring(0, posAsterisco); // Extreu la part del misstge abans de '*'
   String csRecibido = trama.substring(posAsterisco + 1); // Extreu el checksum rebut després de '*'
   csRecibido.toUpperCase(); // Normalitza a majúscules per comparar sense problemes
   if (calcularChecksum(payload) == csRecibido) { // Recalcula el checksum del payload i mira si coincideix amb el rebut
      return payload; // Si coincideix la trama és vàlida i retorna el missatge net
   }
   return ""; // Si no coincideix, les dades s'han corromput, retorna la cadena buida
}

// ============================================================================
// FUNCIONES AUXILIARES DE SENSORES Y CAJA NEGRA
// ============================================================================
float actualizarYCalcularMedia(float nuevaTemp) { // Afageix 'nuevaTemp' a la finestra de 10 lectures i retorna la mitjana
   ultimasTemperaturas[indiceTemp] = nuevaTemp; // Guarda la nova temperatura a la posició inicial
   indiceTemp = (indiceTemp + 1) % 10; // Avança l'índex circularment (0..9 i torna a 0)
   if (totalTemps < 10) { // Mentres no s'hagi fet 10 lectures...
      totalTemps++; // ...incrementa el nombre de dades vàlides acomulades
   }
   float suma = 0; // Variable per sumar les temperatures guardades
   for (int j = 0; j < totalTemps; j++) { // Suma només les 'totalTemps' lectures disponibles
      suma += ultimasTemperaturas[j];
   }
   return suma / totalTemps; // Retorna la mitjana aritmètica
}

void registrarTHenCajaNegra(float t, float h) { // Actualitza el resum i l'historial de T i H durant el mode capsa negra
   if (!bbTH.tieneDatos) { // Si és la primera lectura des que va començar la capsa negra...
      bbTH.tieneDatos = true; // ...marca que ja hi ha dades
      bbTH.tMax = t; // Inicialitza màxima de temperatura amb 't'
      bbTH.tMin = t; // Inicialitza mínima de temperatura amb 't'
      bbTH.hMax = h; // Inicialitza màxima d'humitat amb 'h'
      bbTH.hMin = h; // Inicialitza mínima d'humitat amb 'h'
   } else { // Si ja hi havia dades prèvies en la capsa negre...
      if (t > bbTH.tMax) bbTH.tMax = t; // Actualitza T màxima si 't' és més alta
      if (t < bbTH.tMin) bbTH.tMin = t; // Actualitza T mínima si 't' és més baixa
      if (h > bbTH.hMax) bbTH.hMax = h; // Actualitza H màxima si 'h' és més alta
      if (h < bbTH.hMin) bbTH.hMin = h; // Actualitza H mínima si 'h' és més baixa
   }
   bbTH.tUltima = t; // Guarda l'última T llegida
   bbTH.hUltima = h; // Guarda l'última H llegida

   bbT10[bbT10Indice] = t; // Guarda la T al buffer circular de les últimes 10 en capsa negre
   bbT10Indice = (bbT10Indice + 1) % 10; // Avança l'índex circular de 'bbT10'
   if (bbT10Total < 10) { // Incrementa el comptador fins a 10
      bbT10Total++;
   }
}

void registrarPuntoRadarCajaNegra(int ang, float dist) { // Guarda un punt (angle, distància) i consolida escombrats complets
   if (barridoTempCount < MAX_PUNTOS_BARRIDO) { // Si encara cap al buffer temporal...
      barridoTempAng[barridoTempCount] = ang; // Guarda l'angle actual
      barridoTempDist[barridoTempCount] = dist; // Guarda la distància mesurada en aquest angle
      barridoTempCount++; // Incrementa el nombre de punts del buffer temporal
   }
   // Al llegar a uno de los extremos (0° o 180°), consolidamos el barrido completo
   if ((ang == 0 || ang == 180) && barridoTempCount >= 2) { // Si s'ha arrivat a un extrem i hi ha mínim dos punts...
      bbRadCount = barridoTempCount; // Copia el nombre de punts consolidats
      for (int i = 0; i < bbRadCount; i++) { // Copia tots els angles i distàncies als arrays definitius de capsa negra
         bbRadAngulos[i] = barridoTempAng[i];
         bbRadDistancias[i] = barridoTempDist[i];
      }
      barridoTempCount = 0; // Reinicia el comptador temporal per a l'escombrat següent
   }
}

void consolidarRadarCajaNegraSiParcial() { // Salva un escombrat incomplet de radar si encara no n'hi ha cap de consolidat
   if (bbRadCount == 0 && barridoTempCount >= 2) { // Només actua si no hi ha cap barrido guardat i hi ha mínim 2 punts temporals
      bbRadCount = barridoTempCount; // Desa el nombre de punts del barrido parcial
      for (int i = 0; i < bbRadCount; i++) { // Copia angles i distàncies del buffer temporal als arrays definitius
         bbRadAngulos[i] = barridoTempAng[i];
         bbRadDistancias[i] = barridoTempDist[i];
      }
      barridoTempCount = 0; // Buida el comptador temporal per començar net el següent barrido
   }
}

void gestionarDescargaCajaNegra() { // Envia en 3 pasos (TH, T10, RAD) les dades guardades en capsa negra quan torna la connexió
   if (estadoDescargaBB == 0) return; // Si no hi ha cap descarrega pendent, no fa res
   if (millis() - ultimoEnvioBB < PAUSA_RAFAGA_BB_MS) return;

   ultimoEnvioBB = millis(); // Marca el moment d'aquest enviament

   if (estadoDescargaBB == 1) { // PAS 1: enviar resum de T i H
      if (bbTH.tieneDatos) { // Si hi ha dades guardades...
         String tramaTH = "BB_TH:" + String(bbTH.tMax, 1) + ":" + String(bbTH.tMin, 1) + ":" + String(bbTH.tUltima, 1) +
                          ":" + String(bbTH.hMax, 1) + ":" + String(bbTH.hMin, 1) + ":" + String(bbTH.hUltima, 1); // Constitueix la trama amb un decimal
         enviarConChecksum(tramaTH); // Envia el resum amb checksum
      } else {
         enviarConChecksum("BB_TH:NONE"); // Si no n'hi havia, indica NONE
      }
      estadoDescargaBB = 2; // Passa al següent estat de descàrrega
   }
   else if (estadoDescargaBB == 2) { // PAS 2: enviar les últimes T guardades en capsa negra
      if (bbT10Total > 0) { // Si hi ha T enregistrades...
         String tramaT10 = "BB_T10:"; // Capçalera de la trama
         int inicio = (bbT10Total < 10) ? 0 : bbT10Indice; // Si el buffer no s'ha omplert, comença a 0; si s'ha omplert, a l'element més antic
         for (int i = 0; i < bbT10Total; i++) { // Recorre els elements en ordre cronològic
            int idx = (inicio + i) % 10;
            tramaT10 += String(bbT10[idx], 1); // Afegeix la temperatura amb un decimal
            if (i < bbT10Total - 1) tramaT10 += ","; // Separa els valors amb comes excepte l'últim
         }
         enviarConChecksum(tramaT10); // Envia la llista de T amb checksum
      } else {
         enviarConChecksum("BB_T10:NONE"); // Si no hi ha dades, indica NONE
      }
      estadoDescargaBB = 3; // Passa al tercer estat de descàrrega
   }
   else if (estadoDescargaBB == 3) { // PAS 3: enviar l'últim escombrat complet del radar en capsa negra
      if (bbRadCount > 0) { // Si hi ha punts d'escombrat consolidats...
         String tramaRad = "BB_RAD:"; // Capçalera de la trama del radar
         for (int i = 0; i < bbRadCount; i++) { // Afegeix cada parella 'angle:distancia' separada per comes
            tramaRad += String(bbRadAngulos[i]) + ":" + String(bbRadDistancias[i], 1);
            if (i < bbRadCount - 1) tramaRad += ",";
         }
         enviarConChecksum(tramaRad); // Envia l'escombrat amb checksum
      } else {
         enviarConChecksum("BB_RAD:NONE"); // Si no hi havia cap escombrat complet, envia NONE
      }
      // Limpiamos solo el estado de ráfaga; conserva RAM si quieres reintentar con Volcar BB
      estadoDescargaBB = 0;
   }
}
   
float leerDistancia() { // Mesura la distància en cm amb el sensor ultrasònic
   digitalWrite(trigPin, LOW); // Assegura que TRIG està LOW abans d'enviar el pols
   delayMicroseconds(2); // Pausa breu de 2ms
   digitalWrite(trigPin, HIGH); // Activa TRIG durant 10ms per emetre l'ona ultrasònica
   delayMicroseconds(10);
   digitalWrite(trigPin, LOW); // Apaga TRIG

   long duracion = pulseIn(echoPin, HIGH, 30000); // Mesura quants ms triga ECHO a estar en HIGH (timeout màxim = 30ms)
   if (duracion == 0) { // Si 'pulseIn' expira i retorna 0 (no ha rebut l'eco a temps)...
      return -1.0; // ... retorna -1.0 per indicar lectura sense eco
   }
   return duracion * 0.0343 / 2.0; // Calcula dist en cm dividit per 2 (anada i tornada)
}

void enviarPosicionOrbital(unsigned long currentMillis) { // Calcula la posició (x,y,z) en òrbita circular i l'envia
   double time_s = ((currentMillis - tiempoInicioOrbita) / 1000.0) * TIME_COMPRESSION; // Calcula el temps transcorregut en s multiplicat per la compressió temporal (90x)
   double angle = 2.0 * PI * (time_s / real_orbital_period); // Angle orbital en rad (una volta completa = 2*PI rad)
   double x = r_orbita * cos(angle); // Coordenada X en m respecte el centre de la Terra
   double y = r_orbita * sin(angle); // Coordenada Y en m respecte el centre de la Terra
   double z = 0.0; // Coordenada Z = 0.0 (òrbita plana en el pla XY)

   String msg = "7:" + String(x, 1) + ":" + String(y, 1) + ":" + String(z, 1); // Prepara la trama '7:x:y:z' amb un decimal
   enviarConChecksum(msg); // Envia la posició orbital amb checksum
}

void controlarRefrigeracion(float mediaActual) { // Gestiona l'encesa/apagada del ventilador i detecta possibles fallades
   // En modo automático, encender si la media supera el límite de sobrecalentamiento
   if (!ventiladorManual) { // Només actua automàticament si no està en mode manual
      if (mediaActual > tempMaximaLimite) { // Si la mitjana de la T supera el límit...
         ventiladorEncendido = true; // ...activa el ventilador
      } else if (mediaActual <= (tempMaximaLimite - 0.5)) { // Desfasament de 0.5º per evitar que s'encengui i s'apagui contínuament a la vora del límit
         ventiladorEncendido = false; // Apaga el ventilador
      }
   }

   digitalWrite(pinVentilador, ventiladorEncendido ? HIGH : LOW); // Aplica físicament l'ordre de HIGH o LOW al pin del ventilador

   // Comprobación de fallo del ventilador:
   // Si se ordena encender pero el pin de feedback permanece HIGH (sin retorno a masa del tacómetro/relé),
   // o si se detecta un fallo simulado/eléctrico durante 3 ciclos seguidos.
   if (ventiladorEncendido) {
      // Nota: Si no hay sensor físico conectado al pin 8, INPUT_PULLUP mantiene HIGH.
      // Para evitar falsos positivos sin hardware conectado a pin 8, solo dispara fallo si
      // pinFeedbackVentilador se fuerza a LOW (corto/bloqueo de rotor) o si se envía "FalloFan".
      if (digitalRead(pinFeedbackVentilador) == LOW) { // Si el pin 8 baixa a LOW (indicador de fallada/bloqueig)...
         contadorFalloVentilador++; // ...suma 1 al comptador de fallades consecutives
         if (contadorFalloVentilador >= 3 && !falloVentiladorReportado) { // Si passa en 3 circuits seguits i encara no s'ha notificat...
            falloVentiladorReportado = true; // ...marca l'alarma com a notificada
            enviarConChecksum("Alarma4"); // Envia l'alarma 4 a l'Arduino Terra
         }
      } else { // Si el pin 8 no està en LOW...
         contadorFalloVentilador = 0; // ...reinicia el comptador de fallades
         if (falloVentiladorReportado) { // Si abans hi havia una alarma activa, ara s'ha recuperat
            falloVentiladorReportado = false;
            enviarConChecksum("Alarma4OFF"); // Notifica que l'alarma 4 s'ha desactivat
         }
      }
   } else { // Si el ventilador està apagat...
      contadorFalloVentilador = 0; // ...reincia el comptador de fallades
      if (falloVentiladorReportado) { // Si hi ha una alarma 4 activada prèviament, la cancel·la
         falloVentiladorReportado = false;
         enviarConChecksum("Alarma4OFF");
      }
   }
}

// ============================================================================
// SETUP
// ============================================================================
void setup() {
   mySerial.begin(9600); // Inicia la comunicació sèrie
   Serial.begin(9600);

   pinMode(ledVerdeSatelite, OUTPUT); // Configura el pin del LED verd com a sortida
   pinMode(trigPin, OUTPUT); // Configura TRIG com a sortida
   pinMode(echoPin, INPUT); // Configura ECHO com a entrada
   pinMode(servoPin, OUTPUT); // Configura el pin del servo motor com a sortida
   digitalWrite(servoPin, LOW); // Comença amb el senyal del servo a LOW

   pinMode(pinVentilador, OUTPUT); // COnfigura el pin del ventilador com a sortida
   digitalWrite(pinVentilador, LOW); // Comença el ventilador a LOW
   pinMode(pinFeedbackVentilador, INPUT_PULLUP); // Configura el pin 8 com a entrada amb resistència interna

   dht.begin(); // Inicia el sensor TH

   r_orbita = R_EARTH + ALTITUDE; // Calcula el radi orbital en m
   real_orbital_period = 2.0 * PI * sqrt(pow(r_orbita, 3) / (G * M)); // Calcula el període orbital segons la tercera llei de Kepler
   tiempoInicioOrbita = millis(); // Guarda l'instant d'inici de la simulació orbital
}

// ============================================================================
// LOOP PRINCIPAL
// ============================================================================
void loop() {
   // Mantener señal PWM limpia de 50 Hz para el servomotor en cada iteración
   actualizarPWMServo(); // Crida en cada volta del loop per mantenir la posició del servo

   // Gestionar descarga escalonada de Caja Negra si está activa
   gestionarDescargaCajaNegra(); // Si s'ha recorregut i hi ha dades en capsa negra, les va enviant poc a poc

   // 0. Envío continuo de Heartbeat (Código 9) cada 2 segundos
   if (millis() - ultimoHeartbeat >= intervaloHeartbeat) { // Si han passat 2 segons des de l'últim Heartbeat...
      ultimoHeartbeat = millis(); // Actualitza el temps de l'últim Heartbeat
      enviarConChecksum("9"); // Envia el codi '9' (Heartbeat) amb checksum a l'Arduino Terra
   }

   // 1. Escuchar órdenes de la Tierra con verificación de Checksum
   if (mySerial.available() > 0) { // Mira si ha arribat algún byte nou des de l'estació de Terra / LoRa
      String rawData = mySerial.readStringUntil('\n'); // Llegeix la línia completa fins a salt de línia
      rawData.trim(); // Elimina espais en blanc, salts sobrants als extrems,...

      String data = verificarYExtraer(rawData); // Comprova el checksum i extreu l'ordre si és vàlida
      if (data == "") { // Si 'data' està buit, el missatge era corrupte o mal format...
         Serial.print("Mensaje corrupto descartado -> "); // ...ho mostra pel monitor sèrie...
         Serial.println(rawData);
         return; // ...i surt d'aquesta iteració de loop() per ignorar-lo
      }

      Serial.print("Recibido válido de Tierra -> "); // Mostra per monitor sèrie l'ordre vàlida rebuda
      Serial.println(data);

      // Cualquier trama válida de Tierra confirma enlace activo
      ultimoOkRecibido = millis(); // Actualitza l'instant de l'última comunicació vàlida amb Terra
      if (!conectadoConTierra) { // Si abans no constava connectat amb Terra...
         conectadoConTierra = true; // ...ara ja està connectat
         if (modoCajaNegra) { // Si estava en mode capsa negra...
            modoCajaNegra = false; // ...ara ja no ho està
            consolidarRadarCajaNegraSiParcial();
            estadoDescargaBB = 1; // Iniciar ráfaga de descarga de Caja Negra
            ultimoEnvioBB = millis();
         }
      }

      // CÓDIGO 10: Cálculo de media (10:1 en Satélite | 10:0 en Tierra)
      if (data.startsWith("10:")) { // Si l'ordre rebuda comença per '10:'...
         MediaEnSatelite = (data.substring(3).toInt() == 1); // Si el valor és 1, la mitjana es calcula pel satèl·lit, si és 0 a Terra
         contadorMediasAltas = 0; // Reinicia el comptador de mitjanes elevades
      }
      // BOTONES INICIO / PARAR GENERAL / REANUDAR
      else if (data == "Inicio") { // Ordre d'inici des del programa Python
         enviando = true; // Activa l'enviament general de dades
         enviandoTH = true; // Activa T i H
         enviandoDistancia = true; // Activa dist
         enviandoOrbita = true; // Activa psoició orbital
         conectadoConTierra = true; // Marca connnexió amb Terra establerta
         modoCajaNegra = false; // Assegura que no comenci en capsa negra
         ultimoOkRecibido = millis(); // Reinicia el temporitzador de connexió
         unsigned long ahoraMs = millis();
         tiempoInicioOrbita = ahoraMs;
         ultimoEnvio = ahoraMs;
         ultimoEnvioDistancia = ahoraMs + 400;
         ultimoEnvioOrbita = ahoraMs + 900;
         indiceTemp = 0; // Reinicia el buffer de mitjana mòbil
         totalTemps = 0;
         contadorMediasAltas = 0; // Reinicia el comptador d'alarmes de T elevada
         ventiladorManual = false; // Torna el ventilador a control automàtic
         ventiladorEncendido = false; // Apaga el ventilador
         falloVentiladorReportado = false; // Reinicia l'estat d'alarma del ventilador
         digitalWrite(pinVentilador, LOW); // Assegura físicament que el ventilador està apagat
      }
      else if (data == "3:3") { // Ordre de ranudar/continuar enviaments
         enviando = true;
         enviandoTH = true;
         enviandoDistancia = true;
         enviandoOrbita = true;
         conectadoConTierra = true;
         modoCajaNegra = false;
         ultimoOkRecibido = millis();
         unsigned long ahoraMs = millis();
         ultimoEnvio = ahoraMs;
         ultimoEnvioDistancia = ahoraMs + 400;
         ultimoEnvioOrbita = ahoraMs + 900;
      }
      else if (data == "3:2" || data == "Parar") { // Ordre per aturar l'enviament general
         enviando = false; // Atura els enviaments periòdics dels subsistemes
         conectadoConTierra = false; // Marca que no està en comunicació activa
         digitalWrite(ledVerdeSatelite, LOW); // Apaga el LED verd del satèl·lit
      }
      // CÓDIGO 1: Cambiar periodo de envío de T y H
      else if (data.startsWith("1:")) { // Ordre per canviar l'interval de T i H
         unsigned long ms = data.substring(2).toInt(); // Converteix la part posterior a '1:' en un nombre de ms
         if (ms > 0) intervaloEnvio = ms; // Actualitza l'interval només si és un valor positiu
      }
      // CÓDIGO 2: Orientación del servo (2:AUTO, 2:TRACK o 2:<grados>)
      else if (data.startsWith("2:")) { // Ordre per controlar el moviement/angle del serveo del radar
         String valorStr = data.substring(2); // Agafa el que ve després de '2:'
         if (valorStr == "AUTO") { // Si és '2:AUTO', passa a escombrat automàtic 0º-180º
            modoRadar = RADAR_AUTO;
            objetivoBloqueado = false;
         } else if (valorStr == "TRACK") { // Si és '2:TRACK', passa a mode seguiment/bloqueig d'objectiu proper
            modoRadar = RADAR_TRACK;
            objetivoBloqueado = false;
            lecturasPerdidasTrack = 0;
         } else { // Si és un nombre, el posa en mode manual a aquell angle
            int orientacion = valorStr.toInt();
            if (orientacion >= 0 && orientacion <= 180) { // Valida que l'angle estigui dins del rang físic (0º-180º)
               // Prioridad de control: desactiva TRACK y AUTO inmediatamente
               modoRadar = RADAR_MANUAL;
               objetivoBloqueado = false;
               anguloServo = orientacion; // Assigna el nou angle objectiu al servo
            }
         }
      }
      // CÓDIGO 4: Parar/Reanudar envío de distancia (Radar)
      else if (data.startsWith("4:")) { // Ordre '4:1' per activar distància, '4:0' per aturar-la
         enviandoDistancia = (data.substring(2).toInt() == 1);
      }
      // CÓDIGO 5: Cambiar periodo de envío de distancia
      else if (data.startsWith("5:")) {
         unsigned long ms = data.substring(2).toInt();
         if (ms > 0) intervaloDistancia = ms;
      }
      // CÓDIGO 6: Parar/Reanudar envío de posición orbital
      else if (data.startsWith("6:")) {
         enviandoOrbita = (data.substring(2).toInt() == 1);
      }
      // CÓDIGO 7: Cambiar periodo de envío de posición orbital
      else if (data.startsWith("7:")) {
         unsigned long ms = data.substring(2).toInt();
         if (ms > 0) intervaloOrbita = ms;
      }
      // CÓDIGO 8: Parar/Reanudar envío de Temperatura y Humedad (8:0 / 8:1)
      else if (data.startsWith("8:")) {
         enviandoTH = (data.substring(2).toInt() == 1);
      }
      // CÓDIGO 11: Control manual/automático del ventilador (11:1 ON, 11:0 OFF, 11:AUTO)
      else if (data.startsWith("11:")) { // Ordre per controlar el ventilador de refrigeració
         String sub = data.substring(3); // Agafa el que va després de '11:'
         if (sub == "AUTO") { // Torna el ventilador a control automàtic per temperatura
            ventiladorManual = false;
         } else if (sub == "1") { // Força el ventilador a encés (ON)
            ventiladorManual = true;
            ventiladorEncendido = true;
            digitalWrite(pinVentilador, HIGH);
         } else if (sub == "0") { // Força el ventilador a apagat (OFF)
            ventiladorManual = true;
            ventiladorEncendido = false;
            digitalWrite(pinVentilador, LOW);
         }
      }

            else if (data == "DumpBB") { // Si s'ha rebut l'ordre "DumpBB" per forçar el bolcat de la capsa negra...
              consolidarRadarCajaNegraSiParcial(); // ...aprofita un escombrat parcial si encara no hi havia cap barrido consolidat
              estadoDescargaBB = 1; // Activa la màquina d'estats per començar la descàrrega des del PAS 1 (BB_TH)
              ultimoEnvioBB = millis(); // Guarda l'instant actual per respectar la pausa entre ràfegues
            }
      // Simular fallo de ventilador para pruebas desde Tierra
      else if (data == "FalloFan") { // Ordre de prova per simular una fallada del ventilador des de Terra
         falloVentiladorReportado = true;
         enviarConChecksum("Alarma4"); // Envia immediatament l'alarma 4
      }
      // Simular corrupción de checksum en el próximo envío
      else if (data == "Corromper") { // Ordre de prova perquè el proper missatge del satèl·lit tingui error de checksum
         simularErrorChecksum = true;
      }
      // Límite máximo de temperatura para alarma de medias y activación térmica
      else if (data.startsWith("MaxTemp:")) { // Ordre per canviar el límit de temperatura
         tempMaximaLimite = data.substring(8).toFloat(); // Convertexi el text posterior a 'MaxTemp' a decimal (float)
         contadorMediasAltas = 0; // Reinicia el comptador de mitjanes per sobre el límit
      }
      else if (data == "Ok") { // Confirmació/resposta periòdica de l'estació de Terra
         // Ya actualizado arriba
      }
   }
   

   // Detección de desconexión (> 5 s sin "Ok") -> Entrada en modo Caja Negra
   if ((enviando == true) && !modoCajaNegra && (millis() - ultimoOkRecibido > tiempoMaximoSinOk)) { // Si estem enviant dades, encara no estem en capsa negra i fa més de 5000ms que no arriba cap missatge vàlid de Terra...
      conectadoConTierra = false; // Es considera perduda la connexió amb Terra
      modoCajaNegra = true; // S'activa el mode capsa negra per guardar les dades en RAM
      barridoTempCount = 0; // Reinicia el comptador de l'escombrat temporal del radar
      ultimoEnvio = millis() - INTERVALO_TH_BLACKBOX; // Força que la primera lectura de T i H en capsa negra es faci immediatament a la següent iteració
   }

   // 2. Muestreo y envío periódico de Temperatura y Humedad
   unsigned long intervaloTHActual = modoCajaNegra ? INTERVALO_TH_BLACKBOX : intervaloEnvio; // Tria 7s en capsa negra o 'intervaloEnvio' en mode normal
   if ((enviando == true) && (enviandoTH == true) && (millis() - ultimoEnvio >= intervaloTHActual)) { // Si toca fer lectura/enviament de T i H...
      ultimoEnvio = millis(); // Actualitza l'instant de lectura/enviament

      float h = dht.readHumidity(); // Llegeix la humitat del sensor DHT i la guarda a 'h'
      float t = dht.readTemperature(); // Llegeix la temperatura del sensor DHT i la guarda a 't'
      if (isnan(h) || isnan(t)) { // Si alguna lectura ha fallat i retorna NaN (no és un número)
         delay(50); // Espera 50 ms per donar un marge al sensor
         h = dht.readHumidity(); // Torna a intentar llegir la humitat
         t = dht.readTemperature(); // Torna a intentar llegir la temperatura
      }
      Serial.print("DHT t="); // Escriu l'etiqueta de temperatura al monitor sèrie
      Serial.print(t); // Mostra el valor de temperatura llegit
      Serial.print(" h="); // Escriu l'etiqueta d'humitat al monitor sèrie
      Serial.println(h); // Mostra el valor d'humitat llegit i fa un salt de línia

      if (isnan(h) || isnan(t)) { // Si el sensor ha fallat i retorna NaN
         if (!modoCajaNegra) { // I hi ha connexió normal
            enviarConChecksum("Alarma1"); //Envia l'alarma 1 (error en el sensor DHT)
            
            alarma1Activa = true; // Marca que l'alarma 1 està activa per poder-la apagar quan es recuperi
         }
      }else { // Si la lectura de T i H és correcta
         float mediaCalculada = actualizarYCalcularMedia(t); // Actualitza la mitjana mòbil de les últimes 10 T
         controlarRefrigeracion(mediaCalculada); // Gestiona el ventilador i revisa si hi ha fallada

         if (modoCajaNegra) { // Si estem sense connexió (capsa negra)
            registrarTHenCajaNegra(t, h); // Guarda les dades en memòria en lloc d'enviar-les
         } else { // Si hi ha connexió amb Terra
            
            if (alarma1Activa) {
               enviarConChecksum("Alarma1OFF");
               alarma1Activa = false;
            }
            
            enviarConChecksum("1:" + String(t, 1) + ":" + String(h, 1)); // Envia dades de T i H

            if (MediaEnSatelite) { // Si la mitjana s'ha de calcular i enviar des del satèl·lit...
               ultimaMediaPendiente = mediaCalculada;
               ultimoEnvioMedia = millis();
               mediaPendiente = true;

               if (mediaCalculada > tempMaximaLimite) { // Comprova si la mitjana supera la T màxima permesa
                  contadorMediasAltas++; // Suma 1 a les mitjanes altes consecutives
                  if (contadorMediasAltas >= 3) { // Si supera el límit 3 vegades consecutives...
                     enviarConChecksum("Alarma3"); // ...envia l'alarma 3
                  }
               } else {
                  contadorMediasAltas = 0; // Si no supera el límit, posa el comptador a 0
               }
            }
         }
      }

      if (!modoCajaNegra && conectadoConTierra) { // Si s'ha enviat en mode desconectat...
         digitalWrite(ledVerdeSatelite, HIGH); // ...encen el LED verd per indicar activitat...
         tiempoEncendidoLed = millis(); // ...i guarda quan s'ha encés per apagar-lo després sense bloquejar el codi
         ledEncendido = true;
      }
   }
   
   if (!modoCajaNegra && mediaPendiente && (millis() - ultimoEnvioMedia >= 350)) {
      mediaPendiente = false;
      enviarConChecksum("4:" + String(ultimaMediaPendiente, 2));
   }

   // 3. Muestreo y envío periódico de Distancia y movimiento del Radar
   if ((enviando == true) && (enviandoDistancia == true) && (millis() - ultimoEnvioDistancia >= intervaloDistancia)) { // Si toca actualitzar el radar...
      ultimoEnvioDistancia = millis(); // Actualitza l'instant de l'última lectura de distància

      float dist = leerDistancia(); // Mesura la distància en cm

      // Lógica de movimiento según modo del Radar
      if (modoRadar == RADAR_AUTO) { // Mode automàtic: escombra de 0º a 180º i torna
         anguloServo += pasoServo; // Mou l'angle un pas (per defecte +15º/-15)
         if (anguloServo >= 180) { // Si arriba o passa de 180º...
            anguloServo = 180; // ...el fixe a 180º...
            pasoServo = -abs(pasoServo); // ...i inverteix el sentit perquè baixi cap a 0º
         } else if (anguloServo <= 0) { // Si arriva o baixa de 0º...
            anguloServo = 0; // ...el fixa a 0º...
            pasoServo = abs(pasoServo); // ...i inverteix el sentit perquè puugi cap a 180º
         }
      }
      else if (modoRadar == RADAR_TRACK) { // Mode seguiment (TRACK): busca i intenta fixar objectius a <10cm
         if (dist > 0.0 && dist < UMBRAL_TRACK_CM) { // Si la distància és vàlida (>0) i menor a 10cm...
            // Objetiu detectat a < 10cm
            if (!objetivoBloqueado) { // Si encara no estava blocat, marca l'angle actual com a centre de seguiment
               objetivoBloqueado = true;
               anguloCentroTrack = anguloServo;
            }
            lecturasPerdidasTrack = 0; // Reinicia el comptador de lectures perdudes perquè s'ha vist l'objectiu

            // Oscil·lar en arc estretde +-10° al voltant de l'àngulo de detecció
            anguloServo += pasoTrack; // Mou el servo un petit pas de seguiment
            int limSup = min(180, anguloCentroTrack + 10); // Límit superior de l'oscil·lació (màxim 180°)
            int limInf = max(0, anguloCentroTrack - 10); // Límit inferior de l'oscil·lació (mínim 0°)
            if (anguloServo >= limSup) { // Si arriba al límit superior de la petita oscil·lació...
               anguloServo = limSup;
               pasoTrack = -abs(pasoTrack); // ...inverteix el sentit cap avall
            } else if (anguloServo <= limInf) { // Si arriba al límit inferior...
               anguloServo = limInf;
               pasoTrack = abs(pasoTrack); // ...inverteix el sentit cap amunt
            }
         } else { // Si en aquesta lectura no es veu res a menys de 10 cm...
            // Sense detecció < 10 cm
            if (objetivoBloqueado) { // Si abans hi havia un objectiu blocat...
               lecturasPerdidasTrack++; // ...suma 1 lectura sense detecció
               if (lecturasPerdidasTrack >= 3) { // Si es perd durant 3 lectures seguides...
                  // Pèrdua confirmada després de 3 lecturas seguides -> reprendre escombrat complet
                  objetivoBloqueado = false; // ...es desbloqueja l'objectiu...
                  lecturasPerdidasTrack = 0;
               } else { // Si encara no s'ha arribat a 3 lectures perdudes...
                  // Mantindre búsqueda local dins de +-10° durant les 3 lectures de gràcia
                  anguloServo += pasoTrack; // ...continua oscil·lant prop de l'últim angle on es va veure
                  int limSup = min(180, anguloCentroTrack + 10);
                  int limInf = max(0, anguloCentroTrack - 10);
                  if (anguloServo >= limSup) {
                     anguloServo = limSup;
                     pasoTrack = -abs(pasoTrack);
                  } else if (anguloServo <= limInf) {
                     anguloServo = limInf;
                     pasoTrack = abs(pasoTrack);
                  }
               }
            }

            if (!objetivoBloqueado) { // Si no hi ha cap objectiu blocat (o ja s'ha perdut)...
               // Escombrat normal de búsqueda
               anguloServo += pasoServo; // ...torna a fer l'escombrat normal de 0° a 180°
               if (anguloServo >= 180) {
                  anguloServo = 180;
                  pasoServo = -abs(pasoServo);
               } else if (anguloServo <= 0) {
                  anguloServo = 0;
                  pasoServo = abs(pasoServo);
               }
            }
         }
      }
      // Si modoRadar == RADAR_MANUAL, anguloServo es manté fixe en la posició ordenada

      if (modoCajaNegra) { // Si no hi ha connexió amb Terra...
         // En mode Capsa Negra forcem emmagatzenatge de l'escombrat complet 0° a 180°
         registrarPuntoRadarCajaNegra(anguloServo, dist); // Guarda el punt en memòria
      } else { // Si hi ha connexió amb Terra...
        if (dist < 0) { // Si la lectura va fallar (-1.0)...
            fallosDistanciaConsecutivos++; // Suma 1 al comptador de fallades seguides del sensor de distància
            if (fallosDistanciaConsecutivos >= MAX_FALLOS_DISTANCIA) { // Si s'arriba al límit de fallades consecutives permeses...
               enviarConChecksum("Alarma2"); // ...envia l'alarma 2 per avisar de l'error del sensor
      }
         } else { // Si la distància és vàlida...
            if (fallosDistanciaConsecutivos >= MAX_FALLOS_DISTANCIA) { // Si abans s'havia disparat l'alarma 2...
               enviarConChecksum("Alarma2OFF"); // ...envia l'avís que el sensor s'ha recuperat i apaga l'alarma
            }
            fallosDistanciaConsecutivos = 0; // Reinicia el comptador de fallades consecutives
            String tramaRadar = "2:" + String(dist, 1) + ":" + String(anguloServo); // Prepara "2:distancia:angle"
            if (modoRadar == RADAR_TRACK && objetivoBloqueado) { // Si està seguint i té l'objectiu fixat...
               tramaRadar += ":LOCK"; // ...afegeix ":LOCK" al final de la trama
            }
            enviarConChecksum(tramaRadar); // Envia la dada del radar amb checksum
         }
      }
   }

   // 4. Envío periódico de posición orbital (solo cuando hay enlace activo)
   if ((enviando == true) && !modoCajaNegra && (enviandoOrbita == true) && (millis() - ultimoEnvioOrbita >= intervaloOrbita)) {
      ultimoEnvioOrbita = millis(); // Actualitza l'últim instant d'enviament orbital
      enviarPosicionOrbital(ultimoEnvioOrbita); // Calcula i envia les coordenades (x,y,z)
   }

   // 5. Apagado no bloqueante del LED verde del satélite
   if ((ledEncendido == true) && (millis() - tiempoEncendidoLed >= intervaloParpadeoLed)) { // Si el LED porta 100 ms encès...
      digitalWrite(ledVerdeSatelite, LOW); // ...l'apaga...
      ledEncendido = false; // ...i marca que ja està apagat
   }
}
