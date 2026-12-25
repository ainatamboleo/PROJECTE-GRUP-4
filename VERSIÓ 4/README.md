# VERSIÓ 4 GRUP 4
<br> ⋆｡°✩ ───────── ✩°｡⋆
<br> Us presentem la nostra versió 4 del projecte. En aquesta versió hem incorporat 11 funcions noves respecte a les que hi havia implementades a la versió 3. A part, hem corregit els errors detectats en la versió 3 i l'hem millorat notablement. En aquesta presentació de la versió 4 del projecte us explicarem cada millora implementeda i la seva funció dins dels diferents subsistemes del satèl·lit. A més a més, en aquest repositori s'ha poden trobar els codis unitaris de cada subsistema, una presentació del nostre grup i el vídeo definitiu per presentar el nostre projecte. També, dins d'aquesta carpeta s'hi poden trobar els codis definitius, tant de l'Arduino satèl·lit, com de l'Arduino Terra, i el codi en Python.
<br> ⋆｡°✩ ───────── ✩°｡⋆
<img width="1448" height="1086" alt="image" src="https://github.com/user-attachments/assets/3b60c387-4a02-4398-9bca-b5a7a1ce3a7a" />
## MILLORES
### Capsa Negra en el satèl·lit (Buffer offline operatiu) 
Aquest subsistema es basa en l'emmagatzematge i recopil·lació de dades quan es perd la connexió entre l'Arduino satèl·lit (és a dir quan es deixen d'enviar confirmacions OK durant el temps predeterminat). Quan això succeeix, el satèl·lit entra automàticament en mode Capsa Negra. Aquest recurs el que fa és que poguem recuperar les dades enregistrades en el mode Capsa Negra per tal de mantenir un seguiment de les dades que no ens apareixien en pantalla quan s'ha perdut la connexió. Tot i això, està limitada per la capacitat de la memòria del satèl·lit enfocada cap aquest recus (per exemple, en el nostre cas, el mode capsa negra podria guardar fins a 10 dades de temperatura i humitat, si fossin 15, començaria a eliminar de la seva memòria les més antigues).
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Correcció del funcionament del radar
Malgrat que aquesta millora no consistia en implementar un substistema nou, sí que ha resultat en un avanç important dins del nostre projecte. Com vam detectar en versions anteriors, el radar no es quedava fixe en un punt sunó que feia petites oscil·lacions que dificultaven definir amb certesa un angle concret, ja que el radar estava contínuament en moviment. Per tal de solucionar aquest problema vam substituir el servo.h per una generació directa de pulsacions PWM (Pulse Width Modulation) de 20ms.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Botons alternables 
Aquesta millora l'hem implementat per millorar la comoditat de l'usuari i també perquè la nostra gràfica sigui visualment més agradable. Es tracta del canvi de color entre el botons de Parar T/H (botó que paralitza l'enviament de dades de temperatura i humitat) o Parar Radar (botó que paralitza l'enviament de dades de distància), els quals sortiran de color vermell i els de Reanudar T/H (botó que autoritzarà de nou l'enviament de dades de temperatura i humitat) o Reanudar Radar (botó que autoritzarà de nou l'enviament de dades de distància), els quals sortiran de color verd.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Mode seguiment d'un objectiu (TRACK)
Aquesta és una millora que hem implementat dins del radar. Dins de l'interfaz si mostrarà un botó amb les lletres Track. Aquest el que farà és obligar al radar a que es mogui fins a trobar un objecte en una distància pròxima (definida a <10cm) i seguir-la fins que confirmi que l'objecte ja no es trobi a aquesta distància. Quan això passi, el radar seguirà la seva trajectòria habitual en mode barrido; fins que això no passi, el radar mantindà al punt de mira l'objecte localitzat. Sí que és important destacar que hi ha una prioritat de control, i és que si l'usuari fixe un angle manualment el mode track es desativarà i preserverà l'angle indicat.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Control manual directe en el radar
Aquesta millora està basada també en facilitar l'experiència de l'usuari. El que hem implementat és que en comptes d'haver de seleccionar un angle en el requadre de text dins la interfaz, pots directament anar a la gràfica on surten les distàncies i clicar sobre l'angle que vulguis definir com a fixe, i el satèl·lit es dirigirà cap aquest per tal d'adaptar-se a la nova posició.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Etiquetes de valors en les GRÀFIQUES
Aquí, per facilitar el mostratge de les diferents dades de temperatura i humitat el que hem fet és afegir-hi unes etiquetes que categoritzen la dada (tant de T/H com de distància que ens ha arribat). La llegenda és la següent: dins de temperatura i humitat, si l'etiqueta sobre la dada és vermella es tracta d'una màxima, si és verda d'una mínima i si es groga es tracta de l'última lectura; dins del radar si la dada és vermella es tracta de la distància més pròxima i si és groga es tracta de l'última distància enregistrada.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Model orbital 3D amb textura terrestre
En aquesta millora simplement hem afegit al seguiment de la simulació de l'òrbita una representació tridimensional de la Terra amb textura i alineada amb el meridià 0º i les coordenades (X,Y,Z) del satèl·lit. En la interfaz la camarà 3D realitza un seguiment automàtic centrat sobre la posició del satèl·lit, un cop hi cliquis damunt i la puguis veure ampliada la podràs girar a gust amb el ratolí.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Finestres ampliades (GRÀFIQUES)
Això el que fa és que l'usuari tingui la opció de ampliar una de les gràfiques per tal de millorar la seva visualització. Les gràfiques ampliables en el nostre cas són la de T/H, la de les distàncies i la del seguiment orbital. En cada cas per tornar a visualitzar la interfaz completa cal clicar el botó de minimitzar.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Sistema de refigeració activa
Aquí hem afegit un subsistema per tal de controlar i regular la temperatura del nostre satèl·lit. La funcionalitat que hem afegit és un ventilador que es pot encendre o bé manualment o bé si detecta una alarma que indiqui que la mitjana de les temperatures està per sobre del nombre establert per l'usuaria mitjanes de temperatura (predeterminat com a 30º).
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Gestió d'usuaris, rols i seguretat
En primer lloc hem establert una pantalla d'accés principal on pots Iniciar Sessió, Registrar un nou usuari i, si fes falta, recuperar la contrasenya. També hem establert que els usuaris classificats com a administradors puguin veure dades que els usuaris corrents no podrien i puguin també eliminar usuaris creats. També hem implementat el botó de tancar sessió.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
### Registre d'events vinculats a Excel
En aquesta última millora hem incorporat que tots els comandos, observacions, inici de sessions,..., és a dir totes les modificacions que fem surtin reflexdes en l'excel. A part, dins la interfaz també podem trobar el botó de Eventos, en el qual hi apareixien totes les modificacions que hi fem i, a més a més, els podem filtrar com a tipus d'event (observació, comando,...); per data i hora i podem Limpiar Consola, el que farà que despareguin tots.
<br> ☾ ─── ⋆｡˚ ☄︎ ˚｡⋆ ─── ☽
## ÚS DE LA IA
### VERSIÓ 1
En aquesta versió vam utilitzar la IA simplement per resoldre alguns dubtes, sobretot teòrics, sobre certs conceptes que van apareixer que no teniem molt clars o que no haviem escoltat mai. Com els passos a seguir eren relativament fàcils, no vam necessistar que resolgués o ajudés a millorar els elements que anavem implementant, i per tant, no l'hi vam fer molt d'ús.
<br> ✦ ─────────────── ✦
### VERSIÓ 2
Malgrat que la majoria de codis estan fets i basats en codis explicats a classe o en el pròpia guia detallada del projecte, sí que hem usat la IA sobretot per detectar errors o ajudar-nos quan ens estancaven en algún pas. La IA que hem utilitzat és GEMINI ja que és de les més recomenades i fiables. La vam utlitzar principalment en el codi de Python de la interfaz, ja que ens estava costant molt que quan l'usuari cliqués el botó de reanudar, la interfaz deixes un espai en blanc des del moment de l'aturada. A part de l'ús de la IA també ens vam informar per eines com YouTube ja que no sabiem exactament com enganxar el radar amb el motor per tal d'efectuar el sensor de distància.
<br> ✦ ─────────────── ✦
### VERSIÓ 3
Tot i que bona part del codi es basa en el que s'ha vist a classe i en la guia del projecte, hem fet servir Gemini per resoldre dubtes i treure errors quan ens quedàvem encallats. Sobretot ens ha servit amb la interfaz en Python, ja que al tenir un codi tant extens referit a la interfaz, es difícil modificar algun element d'aquesta. Per tant, la IA (en concret Gemini) ens ha ajudat força a saber com incorporar els botons perquè l'usuari triï el període d'enviament de dades, l'angle del radar,..., entre d'altres.
<br> ✦ ─────────────── ✦
### VERSIÓ 4
En aquesta versió, la final, del nostre projecte, hem usat més la IA que a les altres, ja que hem hagut de fer servir eines més complexes i, sobretot en certes millores ens ha fet falta més per detectar errors que per una altra cosa. Malgrat que els codis unitaris ens hagis ajudat a l'hora de saber quin era l'element que estava fallant, a vegades, hem hagut d'utilitzar Gemini perquè ens indiqués exactament en què ens haviem de fixar per arreglar-ho, ja que el codi de Python començava a superar les dos-mil línies i era difícil ubicar-nos. Tot i això, en l'àmbit creatiu hem estat més independents, ja que les millores les hem extret o bé d'idees que sortien per la classe o bé pel nostre propi interés.
<br> ✦ ─────────────── ✦
## PROTOCOL D'APLICACIÓ
| COMANDO | FUNCIÓ | EXEMPLE |
|-----------|-----------|------------|
| 1 : IntervalTH | Canvia l'interval en el que s'envien dades de T i H | 1 : 1000 [ms] |
| 2 : AngleRadar | Fixa l'angle del radar | 2 : 90 [º] |
| 3 : 1 = Iniciar | Posa en marxa cada element de la interfaz |  |
| 3 : 2 = Parar | Paralitza cada element de la interfaz |  |
| 3 : 3 = Reanudar | Reanuda cada element de la interfaz |  |
| 4 : 0 | Paralitza la recepció de dades del radar |  |
| 4 : 1 | Reanuda la recepció de dades del radar |  |
| 5 : IntervalDist| Canvia l'interval en el que s'envien dades de distància | 5 : 1000 [ms] |
| 6 : 0 | Pausar l'òrbita dins la gràfica de la Terra |  |
| 6 : 1 | Reanudar l'òrbita dins la gràfica de la Terra |  |
| 7 : PeríodeÒrbita | Canviem el període de la nostra òrbita | 7 : 1000 [ms] |
| 8 : 0 | Paralitza la recepció de dades del sensor de T i H |  |
| 8 : 1 | Reanuda la recepció de dades del sensor de T i H |  |
| 9 : | HeartBeat |  |
| 10 : 0 | Ordenem que la mitjana de les dades de T i H s'efectui des de Terra |  |
| 10 : 1 | Ordenem que la mitjana de les dades de T i H s'efectui des del satèl·lit |  |
| 11 : 0 | Apaguem el ventilador manualment |  |
| 11 : 1 | Encenem el ventilador manualment |  |

## VÍDEO FINAL
https://drive.google.com/file/d/1FiP-GNqN35B9hqLDIfacMBhRJjz5lzRL/view?usp=drivesdk
