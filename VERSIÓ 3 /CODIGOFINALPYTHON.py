import tkinter as tk                                                # Interfaz gráfica principal
from tkinter import *                                               # Widgets básicos de Tkinter
from tkinter import messagebox, ttk                                 # Ventanas emergentes y desplegables
import serial                                                       # Comunicación por puerto serie con Arduino Tierra
import time                                                         # Control segundos transcurridos
from datetime import datetime                                       # Fecha y hora para el registro de eventos (V3)
import math                                                         # Funciones matemáticas
import os                                                           # Comprobación de ficheros (eventos e imagen Tierra)
import matplotlib.pyplot as plt                                       # Para el círculo/imagen de la Tierra en la órbita
from matplotlib.figure import Figure                                # Contenedor de gráficas de Matplotlib
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg 

# Configuramos el puerto serie:
device = 'COM5'
try:
    mySerial = serial.Serial(device, 9600) # Abre el puerto a 9600 baudios
except:
    mySerial = None # Si falla, se deja en None para que no pete todo

# Paleta de colores de la interfaz y estados
COLOR_FONDO = "#143833"
COLOR_GRAFICA_INTERIOR = "#1E293B"
COLOR_OK = "#16A34A"        # Verde: funcionando
COLOR_PAUSA = "#D97706"     # Amarillo: parado por elección del controlador
COLOR_FALLO = "#DC2626"     # Rojo: alarma o fallo
COLOR_NEUTRO = "#334155"    # Gris: en espera antes de iniciar

# Fichero de registro de eventos 
FICHERO_EVENTOS = "eventos_satelite.txt" # Aquí se guarda el historial

# Variables para almacenar datos y tiempo real (en segundos desde Inicio)
temperaturas = [] # Lista de temperaturas recibidas
humedad = [] # Lista de humedades recibidas
medias_temp = [] # Lista de medias calculadas
eje_x = [] # Tiempos de las lecturas T/H
eje_x_med = [] # Tiempos de las medias

# Variables para la órbita 2D del satélite 
R_EARTH = 6371000.0 # Radio de la Tierra (en metros)
orbita_x = [] # Coordenadas X del recorrido orbital
orbita_y = [] # Coordenadas Y del recorrido orbital

# Cola circular de 10 elementos en Tierra
cola_circular_tierra = [0.0] * 10 # Guarda las últimas 10 temps en Tierra
indice_cola = 0 # Posición actual donde toca escribir
total_en_cola = 0 # Cuántas muestras llevamos metidas 
calcular_en_satelite = False # Por defecto la media se calcula aquí en Tierra

# Variables para control independiente de subsistemas y alarmas
tiempo_inicio = None # Marca de tiempo cuando arranca el sistema
th_pausado = False # Indica si está pausada la lectura de T y H
radar_pausado = False # Indica si está pausado el radar
orbita_pausada = False # Indica si está pausada la órbita
sistema_pausado = False # Pausa general de todo
alarma_activa = False # Evita que salten muchas alarmas seguidas
contador_medias_altas_tierra = 0 # Cuenta cuántas medias seguidas pasan el umbral

# Datos para el radar
angulos_radar = []
distancias_radar = []

# FUNCIONES DEL CHECKSUM
def calcular_checksum(mensaje):
    """Calcula la suma de bytes del mensaje módulo 256 en hexadecimal de 2 dígitos."""
    suma = sum(mensaje.encode('utf-8')) & 0xFF # Sumamos bytes y nos quedamos con 8 bits
    return f"{suma:02X}" # Lo devolvemos en hex de 2 caracteres

def enviar_con_checksum(payload):
    """Envía un mensaje al Arduino Tierra añadiendo *CHECKSUM al final."""
    if mySerial and mySerial.is_open: # Comprobamos que el puerto esté abierto
        cs = calcular_checksum(payload) # Calculamos el checksum del mensaje
        trama = f"{payload}*{cs}\n" #Montamos la trama separado por un asterisco
        mySerial.write(trama.encode('utf-8')) # Mandamos la trama por serie
        return True # Avisamos de que salió bien
    else:
        mensaje_error = f"Error: El puerto serie no está abierto (intento de envío: '{payload}')" # Texto de error
        print(mensaje_error) # Lo sacamos por consola
        registrar_evento("Alarma", mensaje_error)
        tituloLabel.config(text="Error: El puerto serie no está abierto", fg="#F87171") # Avisamos arriba en rojo
        actualizar_indicador(lbl_estado_com, "Com: SIN PUERTO", COLOR_FALLO) # Ponemos el indicador en rojo
        return False # No se pudo enviar

def verificar_y_extraer(trama):
    """Verifica el checksum recibido. Devuelve el mensaje limpio o None si está corrupto."""
    if '*' not in trama: # Si ni siquiera tiene el separador '*'
        return None # Trama no válida
    payload, cs_recibido = trama.rsplit('*', 1) # Separamos mensaje y checksum recibido
    if calcular_checksum(payload) == cs_recibido.strip().upper(): # Comprobamos si cuadra
        return payload # Si todo bien, devolvemos el mensaje limpio
    return None # Si no coincide, está corrupto

#FUNCIONES DE INDICADORES DE ESTADO Y HEARTBEAT
def actualizar_indicador(etiqueta, texto, color_bg):
    etiqueta.config(text=texto, bg=color_bg)

def parpadear_heartbeat():
    """Enciende el indicador de latido en verde brillante durante 220 ms al recibir heartbeat."""
    lbl_heartbeat.config(text="♥ LATIDO", bg="#22C55E", fg="#052E16")
    window.after(220, lambda: lbl_heartbeat.config(text="♡ LATIDO", bg="#1E293B", fg="#94A3B8"))

# --- FUNCIONES DE REGISTRO DE EVENTOS (Versión 3) ---
def registrar_evento(tipo_evento, descripcion):
    """Guarda un evento (Comando, Alarma u Observación) con fecha y hora en el fichero."""
    fecha_hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S") # Sacamos fecha y hora actuales
    linea_log = f"{fecha_hora} | {tipo_evento} | {descripcion}\n" # Formato con barras para filtrarlo luego
    try:
        with open(FICHERO_EVENTOS, "a", encoding="utf-8") as f: # Abrimos en modo 'a' para no borrar nada
            f.write(linea_log) # Escribimos la línea
    except Exception as e:
        print(f"Error al guardar evento: {e}") # Por si hay algún problema escribiendo el archivo

def guardar_observacion():
    """Guarda una observación escrita por el usuario desde la interfaz."""
    texto = entrada_observacion.get().strip() # Cogemos lo que escribió el usuario sin espacios sobrantes
    if texto: # Solo si escribió algo
        registrar_evento("Observación", texto) # Guardamos la nota
        entrada_observacion.delete(0, tk.END) # Limpiamos la cajita de texto
        tituloLabel.config(text="Observación registrada en historial", fg="white") # Confirmamos en pantalla

def abrir_ventana_eventos():
    """Abre una ventana para consultar y filtrar los eventos por fecha/hora y tipo."""
    ventana_log = Toplevel(window) # Ventana secundaria encima de la principal
    ventana_log.title("Registro de Eventos del Sistema - Versión 3") # Título de la ventana
    ventana_log.geometry("750x450") # Tamaño de la ventana de logs
    ventana_log.configure(bg=COLOR_FONDO) # Mismo color de fondo

    frame_filtros = Frame(ventana_log, bg=COLOR_FONDO) # Contenedor para los filtros arriba
    frame_filtros.pack(fill=X, padx=10, pady=10) # Lo colocamos arriba estirado a lo ancho

    Label(frame_filtros, text="Tipo de Evento:", font=("Arial", 9, "bold"), bg=COLOR_FONDO, fg="white").pack(side=LEFT, padx=5)
    combo_tipo = ttk.Combobox(frame_filtros, values=["Todos", "Comando", "Alarma", "Observación"], state="readonly", width=15)
    combo_tipo.set("Todos")
    combo_tipo.pack(side=LEFT, padx=5)

    Label(frame_filtros, text="Filtrar Fecha/Hora (YYYY-MM-DD):", font=("Arial", 9, "bold"), bg=COLOR_FONDO, fg="white").pack(side=LEFT, padx=5)
    entrada_fecha = Entry(frame_filtros, width=18)
    entrada_fecha.pack(side=LEFT, padx=5)

    texto_eventos = Text(ventana_log, wrap=WORD, font=("Courier", 9), bg="#1E293B", fg="white")
    texto_eventos.pack(fill=BOTH, expand=True, padx=10, pady=(0, 10))

    def actualizar_lista():
        texto_eventos.delete("1.0", tk.END) # Borramos el contenido anterior antes de recargar
        tipo_sel = combo_tipo.get() # Tipo elegido en el combo
        fecha_sel = entrada_fecha.get().strip() # Texto de fecha introducido

        if not os.path.exists(FICHERO_EVENTOS): # Si aún no existe el archivo de eventos
            texto_eventos.insert(tk.END, "Todavía no hay eventos registrados.\n") # Avisamos
            return

        with open(FICHERO_EVENTOS, "r", encoding="utf-8") as f: # Leemos el fichero de eventos
            for linea in f: # Vamos línea por línea
                partes = [p.strip() for p in linea.split("|")] # Separamos fecha, tipo y descripción
                if len(partes) == 3: # Comprobamos que la línea tenga el formato esperado
                    fecha_ev, tipo_ev, desc_ev = partes # Desempaquetamos los 3 campo
                    coincide_tipo = (tipo_sel == "Todos" or tipo_ev == tipo_sel) # Miramos si pasa el filtro de tipo
                    coincide_fecha = (fecha_sel == "" or fecha_sel in fecha_ev) # Miramos si coincide con la fecha
                    if coincide_tipo and coincide_fecha: # Si cumple ambos filtros
                        texto_eventos.insert(tk.END, f"[{fecha_ev}] ({tipo_ev.upper()}) -> {desc_ev}\n") # Lo mostramos

    Button(frame_filtros, text="Filtrar / Actualizar", bg="#3B82F6", fg="white", font=("Arial", 9, "bold"), command=actualizar_lista).pack(side=LEFT, padx=5)
    actualizar_lista()

#FUNCIONES DE CÁLCULO Y ALARMAS
def calcular_media_tierra(nueva_temp):
    global indice_cola, total_en_cola 
    cola_circular_tierra[indice_cola] = nueva_temp # Metemos la temperatura nueva en su hueco
    indice_cola = (indice_cola + 1) % 10 # Avanzamos el índice y damos la vuelta al llegar a 10
    if total_en_cola < 10: # Mientras no tengamos 10 lecturas guardadas
        total_en_cola += 1 # Sumamos una más
    return sum(cola_circular_tierra[:total_en_cola]) / total_en_cola # Retornamos la media

def comprobar_alarma_temperatura(valor_media):
    global contador_medias_altas_tierra, alarma_activa # Variables de control de alarma
    try:
        limite = float(entrada_max_temp.get()) # Leemos el límite puesto en la interfaz
    except:
        limite = 30.0 # Si escribieron algo raro, usamos 30°C por defecto

    if valor_media > limite: # Si la media supera el límite
        contador_medias_altas_tierra += 1 # Sumamos una media alta seguida
        if contador_medias_altas_tierra >= 3: # Si ya son 3 consecutivas
            actualizar_indicador(lbl_estado_media, "Media: ALARMA", COLOR_FALLO) # Marcamos alarma en el indicador
            activar_parada_por_alarma(f"ALARMA 3 medias consecutivas > {limite}°C") # Paramos y avisamos
    else:
        contador_medias_altas_tierra = 0 # Si está normal, reiniciamos la racha
        actualizar_indicador(lbl_estado_media, "Media: OK", COLOR_OK)

def activar_parada_por_alarma(mensaje_alarma):
    global sistema_pausado, th_pausado, radar_pausado, orbita_pausada, alarma_activa
    if not alarma_activa: 
        alarma_activa = True # Marcamos que hay alarma activa
        sistema_pausado = True # Pausamos todo el sistema
        th_pausado = True # Pausamos T y H
        radar_pausado = True # Pausamos radar
        orbita_pausada = True # Pausamos órbita
        enviar_con_checksum("3:2") # Mandamos orden de parar al satélite
        registrar_evento("Alarma", mensaje_alarma) # Registramos la alarma en el historial
        tituloLabel.config(text=mensaje_alarma, fg="#F87171") # Mostramos el mensaje en la barra superior
        window.bell() # Sonido de aviso del sistema
        messagebox.showwarning("Alarma del Sistema", mensaje_alarma) # Ventana emergente de alerta

# Registrar si no hay conexión con Arduino Tierra al arrancar
if mySerial is None or not mySerial.is_open:
    registrar_evento("Alarma", f"Error: El puerto serie no está abierto ({device})")

# Leemos los datos del puerto serie y actualizamos las gráficas
def leer_datos():
    global tiempo_inicio
    if mySerial and mySerial.is_open: # Solo leemos si el puerto está abierto
        while mySerial.in_waiting > 0: # Leemos todos los mensajes pendientes
            raw_linea = mySerial.readline().decode('utf-8', errors='ignore').rstrip() # Leemos una línea y quitamos saltos o espacios
            if raw_linea: # Si la línea no está vacía
                linea = verificar_y_extraer(raw_linea) # Comprobamos checksum y sacamos el mensaje
                if linea is None: # Si el checksum falló
                    print(f"Mensaje corrupto descartado: {raw_linea}") # Avisamos por consola
                    registrar_evento("Alarma", f"Mensaje corrupto descartado por Checksum: {raw_linea}")
                    continue

                print(f"Dades rebudes vàlides: {linea}")
                try:
                    trozos = linea.split(':') # Separamos por ':' para leer código y valores
                    codigo = trozos[0] # El primer trozo indica el tipo de dato o alarma

                    # CÓDIGO 9: Heartbeat recibido del Satélite
                    if codigo == '9':
                        parpadear_heartbeat()
                        actualizar_indicador(lbl_estado_com, "Com: OK", COLOR_OK)
                        continue

                    # Cualquier otro mensaje válido también confirma comunicación 
                    if codigo not in ('88', '99'):
                        actualizar_indicador(lbl_estado_com, "Com: OK", COLOR_OK)

                    # CÓDIGO 1: Temperatura y Humedad -> "1:temp:hum"
                    if codigo == '1' and len(trozos) >= 3 and not sistema_pausado and not th_pausado:
                        if tiempo_inicio is None: # Si es el primer dato que llega
                            tiempo_inicio = time.time() # Fijamos el segundo 0
                        t_actual = round(time.time() - tiempo_inicio, 1) # Segundos transcurridos

                        temp_valor = float(trozos[1]) # Convertimos temperatura a float
                        hum_valor = float(trozos[2]) # Convertimos humedad a float

                        eje_x.append(t_actual) # Añadimos tiempo al eje X
                        temperaturas.append(temp_valor) # Añadimos temperatura
                        humedad.append(hum_valor) # Añadimos humedad
                        actualizar_indicador(lbl_estado_th, "T/H: OK", COLOR_OK)

                        if not calcular_en_satelite: # Si la media toca calcularla aquí en Tierra
                            media_val = calcular_media_tierra(temp_valor) # Calculamos nueva media
                            eje_x_med.append(t_actual) # Guardamos instante de la media
                            medias_temp.append(media_val) # Guardamos valor de la media
                            comprobar_alarma_temperatura(media_val) # Revisamos si supera el límite 3 veces seguidas

                        linea_temp.set_data(eje_x, temperaturas) # Actualizamos línea de temperatura
                        linea_hum.set_data(eje_x, humedad) # Actualizamos línea de humedad
                        linea_med.set_data(eje_x_med, medias_temp) # Actualizamos línea de media
                        ax.set_xlim(max(0, t_actual - 15), max(20, t_actual + 5)) # Ventana en funicón del tiempo en X
                        ax.set_ylim(0, 100) # Rango vertical fijo de 0 a 100
                        canvas.draw() # Redibujamos el canvas

                    # CÓDIGO 4: Media enviada desde el Satélite -> "4:media"
                    elif codigo == '4' and len(trozos) >= 2 and not sistema_pausado and not th_pausado:
                        if calcular_en_satelite: # Solo usamos este dato si estamos en modo media en satélite
                            if tiempo_inicio is None: # Inicializamos cronómetro si hacía falta
                                tiempo_inicio = time.time() # Guardamos inicio
                            t_actual = round(time.time() - tiempo_inicio, 1) # Tiempo en segundos
                            media_val = float(trozos[1]) # Media enviada por el satélite

                            eje_x_med.append(t_actual) # Añadimos tiempo de media
                            medias_temp.append(media_val) # Añadimos media a la gráfica
                            linea_med.set_data(eje_x_med, medias_temp) # Actualizamos curva de media
                            canvas.draw() # Refrescamos la figura

                    # CÓDIGO 2: Distancia y Ángulo para el Radar -> "2:dist:angulo"
                    elif codigo == '2' and len(trozos) >= 3 and not sistema_pausado and not radar_pausado:
                        dist_val = float(trozos[1]) # Distancia en cm
                        ang_grados = float(trozos[2]) # Ángulo en grados
                        ang_rad = math.radians(ang_grados) # Pasamos grados a radianes

                        angulos_radar.append(ang_rad) # Guardamos ángulo
                        distancias_radar.append(dist_val) # Guardamos distancia
                        if len(angulos_radar) > 15: # Limitamos a 15 puntos para que no se sature
                            angulos_radar.pop(0) # Quitamos el punto más viejo de ángulo
                            distancias_radar.pop(0) # Quitamos el punto más viejo de distancia
                        
                        actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK)
                        puntos_radar.set_data(angulos_radar, distancias_radar) # Dibujamos puntos detectados
                        linea_barrido.set_data([0, ang_rad], [0, max(100, dist_val)]) # Dibujamos aguja del radar
                        ax_radar.set_ylim(0, max(100, max(distancias_radar) + 10)) # Ajustamos radio máximo del radar
                        canvas.draw() # Redibujamos todo

                    # CÓDIGO 7: Posición Orbital -> "7:X:Y:Z" (Versión 3)
                    elif codigo == '7' and len(trozos) >= 4 and not sistema_pausado and not orbita_pausada:
                        x_pos = float(trozos[1]) # Coordenada X en metros
                        y_pos = float(trozos[2]) # Coordenada Y en metros

                        orbita_x.append(x_pos) # Añadimos X a la trayectoria
                        orbita_y.append(y_pos) # Añadimos Y a la trayectoria
                        actualizar_indicador(lbl_estado_orbita, "Órbita: OK", COLOR_OK)

                        linea_orbita.set_data(orbita_x, orbita_y) # Actualizamos rastro orbital
                        punto_satelite.set_data([x_pos], [y_pos]) # Movemos el puntito del satélite
                        canvas.draw() # Actualizamos la gráfica

                    # ALARMAS DESDE ARDUINO
                    elif codigo == '3':
                        actualizar_indicador(lbl_estado_th, "T/H: FALLO", COLOR_FALLO)
                        activar_parada_por_alarma("ALARMA: Fallo en sensor Temperatura/Humedad")
                    elif codigo == '5':
                        actualizar_indicador(lbl_estado_radar, "Radar: FALLO", COLOR_FALLO)
                        activar_parada_por_alarma("ALARMA: Fallo en sensor de Distancia")
                    elif codigo == '6':
                        actualizar_indicador(lbl_estado_media, "Media: ALARMA", COLOR_FALLO)
                        activar_parada_por_alarma("ALARMA SATÉLITE: 3 medias consecutivas excesivas")
                    elif codigo == '88':
                        registrar_evento("Alarma", "Arduino Tierra descartó un mensaje corrupto del Satélite")
                        tituloLabel.config(text="Aviso: Trama corrupta descartada en Tierra", fg="#FBBF24")
                    elif codigo == '99':
                        actualizar_indicador(lbl_estado_com, "Com: FALLO", COLOR_FALLO)
                        activar_parada_por_alarma("ALARMA: Pérdida de comunicación con el Satélite")

                except Exception as e:
                    print(f"Error al procesar la línea: {e}")

    window.after(200, leer_datos)

#FUNCIONES DE VALIDACIÓN Y CONTROL INDIVIDUAL
def leer_entero(casilla, nombre, minimo, maximo):
    texto = casilla.get().strip() # Leemos el texto de la casilla
    try:
        valor = int(texto) # Intentamos pasarlo a entero
    except ValueError:
        tituloLabel.config(text=f"Aviso {nombre}: '{texto}' no es entero", fg="#F87171")
        return None
    if valor < minimo or valor > maximo:
        tituloLabel.config(text=f"Aviso {nombre}: rango {minimo}-{maximo}", fg="#F87171")
        return None
    return valor

# BOTÓN INICIAR: Resetea completamente las gráficas y pone todos los indicadores en verde
def AClick():
    global temperaturas, humedad, medias_temp, eje_x, eje_x_med
    global angulos_radar, distancias_radar, orbita_x, orbita_y
    global tiempo_inicio, sistema_pausado, th_pausado, radar_pausado, orbita_pausada, alarma_activa
    global indice_cola, total_en_cola, contador_medias_altas_tierra

    temperaturas.clear() # Vaciamos temperaturas
    humedad.clear() # Vaciamos humedad
    medias_temp.clear() # Vaciamos medias
    eje_x.clear() # Vaciamos tiempos
    eje_x_med.clear() # Vaciamos tiempos de media
    angulos_radar.clear() # Vaciamos ángulos del radar
    distancias_radar.clear() # Vaciamos distancias del radar
    orbita_x.clear() # Vaciamos X de la órbita
    orbita_y.clear() # Vaciamos Y de la órbita

    indice_cola = 0 # Reiniciamos cola circular
    total_en_cola = 0 # Reiniciamos contador de cola
    contador_medias_altas_tierra = 0 # Reiniciamos racha de medias altas
    tiempo_inicio = time.time() # Empezamos a contar desde ahora
    sistema_pausado = False # Quitamos pausa general
    th_pausado = False # Activamos T/H
    radar_pausado = False # Activamos radar
    orbita_pausada = False # Activamos órbita
    alarma_activa = False # Limpiamos estado de alarma

    linea_temp.set_data([], []) # Limpiamos curva de temperatura
    linea_hum.set_data([], []) # Limpiamos curva de humedad
    linea_med.set_data([], []) # Limpiamos curva de media
    puntos_radar.set_data([], []) # Limpiamos puntos del radar
    linea_barrido.set_data([], []) # Limpiamos línea del radar
    linea_orbita.set_data([], []) # Limpiamos trayectoria orbital
    punto_satelite.set_data([], []) # Limpiamos posición del satélite
    ax.set_xlim(0, 20) # Eje X inicial de 0 a 20 s
    ax.set_ylim(0, 50) # Eje Y inicial de 0 a 50
    canvas.draw() # Redibujamos las gráficas vacías

    if mySerial and mySerial.is_open:
        mySerial.reset_input_buffer()
        enviar_con_checksum("Inicio")
        registrar_evento("Comando", "Inicio / Reseteo del sistema")
        tituloLabel.config(text="Gráfica Iniciada (Reseteada)", fg="white")
        actualizar_indicador(lbl_estado_th, "T/H: OK", COLOR_OK)
        actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK)
        actualizar_indicador(lbl_estado_orbita, "Órbita: OK", COLOR_OK)
        actualizar_indicador(lbl_estado_media, "Media: OK", COLOR_OK)
        actualizar_indicador(lbl_estado_com, "Com: OK", COLOR_OK)
    else:
        registrar_evento("Alarma", "Error: El puerto serie no está abierto al pulsar Iniciar")
        tituloLabel.config(text="Error: El puerto serie no está abierto", fg="#F87171")
        actualizar_indicador(lbl_estado_com, "Com: SIN PUERTO", COLOR_FALLO)

# BOTÓN PARAR T/H: Pausa solo T/H (8:0) y pone su indicador en amarillo
def PararTHClick():
    global th_pausado
    th_pausado = True
    if enviar_con_checksum("8:0"):
        registrar_evento("Comando", "Parar recepción T/H (8:0)")
        tituloLabel.config(text="Recepción T/H Parada", fg="white")
        actualizar_indicador(lbl_estado_th, "T/H: PAUSA", COLOR_PAUSA)

# BOTÓN PARAR RADAR: Pausa solo Radar (4:0) y pone su indicador en amarillo
def PararRadarClick():
    global radar_pausado
    radar_pausado = True
    if enviar_con_checksum("4:0"):
        registrar_evento("Comando", "Parar recepción Radar (4:0)")
        tituloLabel.config(text="Recepción Radar Parada", fg="white")
        actualizar_indicador(lbl_estado_radar, "Radar: PAUSA", COLOR_PAUSA)

# BOTÓN REANUDAR: Retoma T/H y Radar, generando el hueco si T/H estaba pausado
def CClick():
    global sistema_pausado, th_pausado, radar_pausado, orbita_pausada, alarma_activa, contador_medias_altas_tierra
    if tiempo_inicio is None: # Si aún no se había iniciado nunca
        AClick() # Ejecutamos AClick
        return

    if th_pausado: # Si T y H estuvo pausado, metemos un None para cortar la línea en el hueco
        if len(eje_x) > 0:
            t_hueco = round(time.time() - tiempo_inicio, 1) # Instante en el que reanudamos
            eje_x.append(t_hueco) # Añadimos tiempo del hueco
            temperaturas.append(None) # Cortamos línea de temperatura
            humedad.append(None) # Cortamos línea de humedad
        if len(eje_x_med) > 0:
            t_hueco = round(time.time() - tiempo_inicio, 1) # Instante para la media
            eje_x_med.append(t_hueco) # Añadimos tiempo
            medias_temp.append(None) # Cortamos línea de media

    sistema_pausado = False # Quitamos pausa general
    th_pausado = False # Reactivamos T/H
    radar_pausado = False # Reactivamos radar
    orbita_pausada = False # Reactivamos órbita
    alarma_activa = False # Limpiamos alarma previa
    contador_medias_altas_tierra = 0 # Reiniciamos contador

    ok1 = enviar_con_checksum("3:3") # Orden de reanudar en general
    ok2 = enviar_con_checksum("8:1") # Orden de reanudar T/H
    ok3 = enviar_con_checksum("4:1") # Orden de reanudar radar
    ok4 = enviar_con_checksum("6:1") # Orden de reanudar órbita
    if ok1 and ok2 and ok3 and ok4: # Si todos los envíos salieron bien
        registrar_evento("Comando", "Reanudar recepción T/H, Radar y Órbita (3:3, 8:1, 4:1, 6:1)")
        tituloLabel.config(text="Recepción Reanudada", fg="white")
        actualizar_indicador(lbl_estado_th, "T/H: OK", COLOR_OK)
        actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK)
        actualizar_indicador(lbl_estado_orbita, "Órbita: OK", COLOR_OK)
        actualizar_indicador(lbl_estado_media, "Media: OK", COLOR_OK)

def fijar_periodo_th():
    ms = leer_entero(entrada_periodo_th, "Periodo T/H", 500, 60000) # Validamos entre 0.5s y 60s
    if ms is not None and enviar_con_checksum(f"1:{ms}"): # Enviamos el nuevo periodo
        registrar_evento("Comando", f"Periodo T/H fijado a {ms} ms (1:{ms})") 
        tituloLabel.config(text=f"Periodo T/H: {ms} ms", fg="white") # Mostramos confirmación

def fijar_periodo_dist():
    ms = leer_entero(entrada_periodo_dist, "Periodo Dist.", 200, 30000) # Validamos periodo de distancia
    if ms is not None and enviar_con_checksum(f"5:{ms}"): # Enviamos comando 5:ms
        registrar_evento("Comando", f"Periodo Distancia fijado a {ms} ms (5:{ms})") # Registramos acción
        tituloLabel.config(text=f"Periodo Distancia: {ms} ms", fg="white") # Actualizamos título

def fijar_periodo_orbita():
    ms = leer_entero(entrada_periodo_orbita, "Periodo Órbita", 200, 30000) # Validamos periodo de órbita
    if ms is not None and enviar_con_checksum(f"7:{ms}"): # Enviamos comando 7:ms
        registrar_evento("Comando", f"Periodo Órbita fijado a {ms} ms (7:{ms})") 
        tituloLabel.config(text=f"Periodo Órbita: {ms} ms", fg="white") # Avisamos en pantalla

def fijar_angulo_servo():
    grados = leer_entero(entrada_angulo, "Ángulo Servo", 0, 180) # Validamos ángulo de 0° a 180°
    if grados is not None and enviar_con_checksum(f"2:{grados}"): # Mandamos ángulo fijo
        registrar_evento("Comando", f"Servo fijado a {grados}° (2:{grados})") # Anotamos en eventos
        tituloLabel.config(text=f"Radar fijo en {grados}°", fg="white") # Mostramos ángulo fijado

def activar_barrido_servo():
    if enviar_con_checksum("2:AUTO"): # Pedimos volver al barrido automático
        registrar_evento("Comando", "Radar en modo barrido (2:AUTO)")
        tituloLabel.config(text="Radar en modo barrido automático", fg="white") # Confirmamos en pantalla

def toggle_distancia(estado):
    global radar_pausado
    cmd = f"4:{estado}" # 4:0 para apagar, 4:1 para encender
    if enviar_con_checksum(cmd):
        radar_pausado = (estado == 0) # Si es 0 queda pausado
        txt = "Reanudada" if estado == 1 else "Pausada"
        registrar_evento("Comando", f"Distancia {txt} ({cmd})") # Registramos el cambio
        tituloLabel.config(text=f"Distancia {txt}", fg="white")
        if estado == 0:
            actualizar_indicador(lbl_estado_radar, "Radar: PAUSA", COLOR_PAUSA)
        else:
            actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK)

def toggle_orbita(estado):
    global orbita_pausada
    cmd = f"6:{estado}" # 6:0 pausa órbita, 6:1 la reanuda
    if enviar_con_checksum(cmd):
        orbita_pausada = (estado == 0) # Pausada si estado es 0
        txt = "Reanudada" if estado == 1 else "Pausada"
        registrar_evento("Comando", f"Órbita {txt} ({cmd})")
        tituloLabel.config(text=f"Órbita {txt}", fg="white")
        if estado == 0:
            actualizar_indicador(lbl_estado_orbita, "Órbita: PAUSA", COLOR_PAUSA)
        else:
            actualizar_indicador(lbl_estado_orbita, "Órbita: OK", COLOR_OK)

def simular_error_cs(): # Mandamos orden de prueba para forzar error de checksum
    if enviar_con_checksum("Corromper"):
        registrar_evento("Comando", "Simulación de error Checksum solicitada (Corromper)")
        tituloLabel.config(text="Enviada orden de simular corrupción CS", fg="#FBBF24") #Aviso

# PROTOCOLO NUMÉRICO PARA LA MEDIA: 10:1 (Satélite) | 10:0 (Tierra)
def MediaSateliteClick():
    global calcular_en_satelite
    calcular_en_satelite = True
    if enviar_con_checksum("10:1"):
        registrar_evento("Comando", "Cálculo de media cambiado a Satélite (10:1)")
        tituloLabel.config(text="Modo Media: Satélite (10:1)", fg="white")

def MediaTierraClick():
    global calcular_en_satelite
    calcular_en_satelite = False
    if enviar_con_checksum("10:0"):
        registrar_evento("Comando", "Cálculo de media cambiado a Tierra (10:0)")
        tituloLabel.config(text="Modo Media: Tierra (10:0)", fg="white")

def enviar_max_temp():
    valor = entrada_max_temp.get().strip() # Leemos el límite escrito
    if valor and enviar_con_checksum(f"MaxTemp:{valor}"): # Lo mandamos al satélite
        registrar_evento("Comando", f"Nuevo límite Tª máxima: {valor}°C")
        tituloLabel.config(text=f"Límite Tª Alarma: {valor}°C", fg="white") # Confirmamos en pantalla

# BOTÓN CERRAR: Detiene la transmisión, cierra el puerto serie de forma segura y finaliza el programa
def cerrar_programa():
    try:
        if mySerial and mySerial.is_open:
            enviar_con_checksum("3:2")  # Ordena al satélite detener el envío antes de salir
            mySerial.close()            # Libera el puerto COM para futuras ejecuciones
    except Exception as e:
        print(f"Error al cerrar el puerto serie: {e}")
    
    registrar_evento("Comando", "Cierre de la aplicación por el usuario")
    window.quit()
    window.destroy()

# Configuramos la ventana de la interfaz más alargada horizontalmente (panorámica):
window = Tk()
window.title("Control y Monitorización Arduino - Versión 3")
window.geometry("1440x630")
window.configure(bg=COLOR_FONDO)

# Configuramos la cuadrícula: columna 0 para controles y columna 1 (más ancha) para las 3 gráficas en fila
window.rowconfigure(0, weight=0)
for r in range(1, 13):
    window.rowconfigure(r, weight=1)
window.rowconfigure(13, weight=0)
window.columnconfigure(0, weight=1)
window.columnconfigure(1, weight=4)

# --- FILA 0: CUADRO HEARTBEAT (ARRIBA IZQUIERDA) + TÍTULO + INDICADORES DE ESTADO ---
frame_superior = Frame(window, bg=COLOR_FONDO)
frame_superior.grid(row=0, column=0, columnspan=2, padx=10, pady=(6, 2), sticky="ew")

# Cuadro parpadeante de Heartbeat arriba a la izquierda
lbl_heartbeat = Label(frame_superior,text="♡ LATIDO",font=("Arial", 9, "bold"),bg="#1E293B",fg="#94A3B8",width=11,pady=4,relief="ridge",bd=2)
lbl_heartbeat.pack(side=LEFT, padx=(0, 12))

# Título central de mensajes del sistema
tituloLabel = Label(frame_superior, text="Pulsa Iniciar para empezar", font=("Courier", 11, "bold"), bg=COLOR_FONDO, fg="white", anchor="w")
tituloLabel.pack(side=LEFT, fill=X, expand=True)

# Cuadros de estado de sensores, radar, órbita, media y comunicación (a la misma altura)
frame_estados = Frame(frame_superior, bg=COLOR_FONDO)
frame_estados.pack(side=RIGHT)

lbl_estado_th = Label(frame_estados, text="T/H: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=13, pady=4, relief="ridge", bd=1)
lbl_estado_th.pack(side=LEFT, padx=3)

lbl_estado_radar = Label(frame_estados, text="Radar: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=14, pady=4, relief="ridge", bd=1)
lbl_estado_radar.pack(side=LEFT, padx=3)

lbl_estado_orbita = Label(frame_estados, text="Órbita: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=14, pady=4, relief="ridge", bd=1)
lbl_estado_orbita.pack(side=LEFT, padx=3)

lbl_estado_media = Label(frame_estados, text="Media: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=14, pady=4, relief="ridge", bd=1)
lbl_estado_media.pack(side=LEFT, padx=3)

color_com_inicial = COLOR_NEUTRO if (mySerial and mySerial.is_open) else COLOR_FALLO
texto_com_inicial = "Com: ESPERA" if (mySerial and mySerial.is_open) else "Com: SIN PUERTO"
lbl_estado_com = Label(frame_estados, text=texto_com_inicial, font=("Arial", 8, "bold"), bg=color_com_inicial, fg="white", width=15, pady=4, relief="ridge", bd=1)
lbl_estado_com.pack(side=LEFT, padx=(3, 0))

#COLUMNA 0: CONTROLES 
# Fila 1: Botón Iniciar
AButton = Button(window, text="Iniciar", bg="#0AAE28", fg="white", font=("Arial", 10, "bold"), command=AClick)
AButton.grid(row=1, column=0, padx=10, pady=2, sticky=N + S + E + W)

# Fila 2: Botones Parar divididos mitad y mitad (Parar T/H | Parar Radar)
frame_parar = Frame(window, bg=COLOR_FONDO)
frame_parar.grid(row=2, column=0, padx=10, pady=2, sticky="nsew")
frame_parar.columnconfigure(0, weight=1, uniform="parar_half")
frame_parar.columnconfigure(1, weight=1, uniform="parar_half")
frame_parar.rowconfigure(0, weight=1)

BButtonTH = Button(frame_parar, text="Parar T/H", bg="#BC0C0C", fg="white", font=("Arial", 9, "bold"), command=PararTHClick)
BButtonTH.grid(row=0, column=0, padx=(0, 2), sticky="nsew")

BButtonRadar = Button(frame_parar, text="Parar Radar", bg="#DC2626", fg="white", font=("Arial", 9, "bold"), command=PararRadarClick)
BButtonRadar.grid(row=0, column=1, padx=(2, 0), sticky="nsew")

# Fila 3: Botón Reanudar
CButton = Button(window, text="Reanudar", bg='#818CF8', fg="white", font=("Arial", 10, "bold"), command=CClick)
CButton.grid(row=3, column=0, padx=10, pady=2, sticky=N + S + E + W)

# Fila 4: Periodo T/H (ms)
frame_pth = Frame(window, bg=COLOR_FONDO)
frame_pth.grid(row=4, column=0, padx=10, pady=1, sticky=N + S + E + W)
Label(frame_pth, text="Periodo T/H (ms):", width=16, anchor="w", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
entrada_periodo_th = Entry(frame_pth, width=6, font=('Arial', 9), justify='center')
entrada_periodo_th.insert(0, "3000")
entrada_periodo_th.pack(side=LEFT, padx=3)
Button(frame_pth, text="Fijar", bg="#2563EB", fg="white", font=('Arial', 8, 'bold'), command=fijar_periodo_th).pack(side=LEFT)

# Fila 5: Periodo Distancia (ms) + Pausar/Reanudar
frame_pdist = Frame(window, bg=COLOR_FONDO)
frame_pdist.grid(row=5, column=0, padx=10, pady=1, sticky=N + S + E + W)
Label(frame_pdist, text="Periodo Dist (ms):", width=16, anchor="w", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
entrada_periodo_dist = Entry(frame_pdist, width=6, font=('Arial', 9), justify='center')
entrada_periodo_dist.insert(0, "1000")
entrada_periodo_dist.pack(side=LEFT, padx=3)
Button(frame_pdist, text="Fijar", bg="#2563EB", fg="white", font=('Arial', 8, 'bold'), command=fijar_periodo_dist).pack(side=LEFT, padx=(0, 2))
Button(frame_pdist, text="Off", bg="#B91C1C", fg="white", font=('Arial', 7, 'bold'), command=lambda: toggle_distancia(0)).pack(side=LEFT, padx=1)
Button(frame_pdist, text="On", bg="#15803D", fg="white", font=('Arial', 7, 'bold'), command=lambda: toggle_distancia(1)).pack(side=LEFT, padx=1)

# Fila 6: Periodo Órbita (ms) + Pausar/Reanudar
frame_porb = Frame(window, bg=COLOR_FONDO)
frame_porb.grid(row=6, column=0, padx=10, pady=1, sticky=N + S + E + W)
Label(frame_porb, text="Periodo Órb (ms):", width=16, anchor="w", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
entrada_periodo_orbita = Entry(frame_porb, width=6, font=('Arial', 9), justify='center')
entrada_periodo_orbita.insert(0, "1000")
entrada_periodo_orbita.pack(side=LEFT, padx=3)
Button(frame_porb, text="Fijar", bg="#2563EB", fg="white", font=('Arial', 8, 'bold'), command=fijar_periodo_orbita).pack(side=LEFT, padx=(0, 2))
Button(frame_porb, text="Off", bg="#B91C1C", fg="white", font=('Arial', 7, 'bold'), command=lambda: toggle_orbita(0)).pack(side=LEFT, padx=1)
Button(frame_porb, text="On", bg="#15803D", fg="white", font=('Arial', 7, 'bold'), command=lambda: toggle_orbita(1)).pack(side=LEFT, padx=1)

# Fila 7: Ángulo Servo (0-180°) + Barrido
frame_ang = Frame(window, bg=COLOR_FONDO)
frame_ang.grid(row=7, column=0, padx=10, pady=1, sticky=N + S + E + W)
Label(frame_ang, text="Ángulo (0-180°):", width=16, anchor="w", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
entrada_angulo = Entry(frame_ang, width=5, font=('Arial', 9), justify='center')
entrada_angulo.insert(0, "90")
entrada_angulo.pack(side=LEFT, padx=3)
Button(frame_ang, text="Fijar", bg="#2563EB", fg="white", font=('Arial', 8, 'bold'), command=fijar_angulo_servo).pack(side=LEFT, padx=(0, 2))
Button(frame_ang, text="Barrido", bg="#7C3AED", fg="white", font=('Arial', 8, 'bold'), command=activar_barrido_servo).pack(side=LEFT)

# Filas 8 y 9: Dónde se calcula la media (10:1 Satélite / 10:0 Tierra)
MediaSat = Button(window, text='Media Satélite (10:1)', bg="#FBAE14", fg='white', font=('Arial', 9, 'bold'), command=MediaSateliteClick)
MediaSat.grid(row=8, column=0, padx=10, pady=2, sticky=N + S + E + W)

MediaTie = Button(window, text='Media Tierra (10:0)', bg="#19E4DE", fg='white', font=('Arial', 9, 'bold'), command=MediaTierraClick)
MediaTie.grid(row=9, column=0, padx=10, pady=2, sticky=N + S + E + W)

# Fila 10: Control de Temperatura Máxima para Alarma
frame_max = Frame(window, bg=COLOR_FONDO)
frame_max.grid(row=10, column=0, padx=10, pady=2, sticky=N + S + E + W)
Label(frame_max, text="T. Máx Alarma (°C):", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
entrada_max_temp = Entry(frame_max, width=5, font=('Arial', 9), justify='center')
entrada_max_temp.insert(0, "30.0")
entrada_max_temp.pack(side=LEFT, padx=4)
Button(frame_max, text="Fijar", bg="#F59E0B", fg="white", font=('Arial', 8, 'bold'), command=enviar_max_temp).pack(side=LEFT)

# Fila 11: Observaciones
frame_obs = Frame(window, bg=COLOR_FONDO)
frame_obs.grid(row=11, column=0, padx=10, pady=2, sticky=N + S + E + W)
entrada_observacion = Entry(frame_obs, font=('Arial', 9))  # Caja para escribir notas rápidas
entrada_observacion.pack(side=LEFT, fill=X, expand=True, padx=(0, 4))
Button(frame_obs, text="Anotar Obs.", bg="#4B5563", fg="white", font=('Arial', 8, 'bold'), command=guardar_observacion).pack(side=LEFT)  # Guarda la nota en el log

# Fila 12: Consultar Eventos + Simular Error CS
frame_logs = Frame(window, bg=COLOR_FONDO)
frame_logs.grid(row=12, column=0, padx=10, pady=2, sticky=N + S + E + W)
Button(frame_logs, text="Eventos (Log)", bg="#1F2937", fg="white", font=('Arial', 8, 'bold'), command=abrir_ventana_eventos).pack(side=LEFT, fill=X, expand=True, padx=(0, 3)) # Abre la ventana del historial
Button(frame_logs, text="Error CS", bg="#B45309", fg="white", font=('Arial', 8, 'bold'), command=simular_error_cs).pack(side=LEFT) # Prueba de checksum fallido

# Fila 13: Botón rojo de Cerrar abajo a la izquierda
CerrarButton = Button(window, text="Cerrar", bg="#DC2626", fg="white", font=("Arial", 9, "bold"), command=cerrar_programa)
CerrarButton.grid(row=13, column=0, padx=10, pady=(2, 6), sticky=E + W)

# --- COLUMNA 1: FIGURA CON LAS 3 GRÁFICAS EN FILA (1x3) ---
fig = Figure(figsize=(12.2, 4.5), dpi=90, facecolor=COLOR_FONDO)
ax = fig.add_subplot(131, facecolor=COLOR_GRAFICA_INTERIOR)
ax_radar = fig.add_subplot(132, projection='polar', facecolor=COLOR_GRAFICA_INTERIOR)
ax_orbita = fig.add_subplot(133, facecolor=COLOR_GRAFICA_INTERIOR)

# Subgráfica 1: Temperatura, Humedad y Media
linea_temp, = ax.plot([], [], color='#F87171', marker='o', label='Temp') # Curva de temperatura
linea_hum, = ax.plot([], [], color='#38BDF8', marker='o', label='Hum')# Curva de humedad
linea_med, = ax.plot([], [], color='#4ADE80', marker='s', linestyle='--', label='Media (10)') # Curva de la media
ax.set_title("Evolución Tª, Humedad y Media", fontsize=10, color='white')
ax.set_xlabel("Tiempo (s)", color='white')
ax.set_ylabel("Valor", color='white')
ax.tick_params(colors='white')
for spine in ax.spines.values():# Pintamos los bordes de la gráfica
    spine.set_color('#475569')
ax.legend(loc='upper left', fontsize=8, facecolor=COLOR_FONDO, edgecolor='#475569', labelcolor='white')
ax.grid(True, color='#334155', linestyle='--', alpha=0.7)

# Subgráfica 2: Radar Ultrasonidos (0° a 180°)
ax_radar.set_thetamin(0)
ax_radar.set_thetamax(180)
ax_radar.set_title("Radar", fontsize=10, color='white')
ax_radar.tick_params(colors='white')
ax_radar.spines['polar'].set_color('#475569')
ax_radar.grid(True, color='#334155', linestyle='--', alpha=0.7)
puntos_radar, = ax_radar.plot([], [], 'ro', markersize=6, label='Objeto') # Puntos detectados por el radar
linea_barrido, = ax_radar.plot([], [], '#4ADE80', linewidth=1.5) # Línea que marca el ángulo actual

# Subgráfica 3: Órbita Ecuatorial 2D (tierra.jpg recortada sin halo blanco)
carpeta_actual = os.path.dirname(os.path.abspath(__file__)) # Carpeta donde está este script
posibles_nombres = ["tierra.jpg", "tierra.png", "tierra.png.jpg"] # Posibles nombres de la imagen
ruta_imagen_tierra = next( # Buscamos el primer archivo de imagen que exista
    (os.path.join(carpeta_actual, nombre) for nombre in posibles_nombres if os.path.exists(os.path.join(carpeta_actual, nombre))),
    None # Si no hay imagen, queda en None
)

if ruta_imagen_tierra: # Si encontramos la imagen de la Tierra
    img_tierra = plt.imread(ruta_imagen_tierra) # Cargamos la imagen
    ancho_visual = R_EARTH * 1.74
    alto_visual = R_EARTH * 1.42
    im_artista = ax_orbita.imshow( img_tierra,extent=[-ancho_visual, ancho_visual, -alto_visual, alto_visual],zorder=1) # Dibujamos la imagen en el fondo
    recorte_circular = plt.Circle((0, 0), R_EARTH, transform=ax_orbita.transData)
    im_artista.set_clip_path(recorte_circular) # Recortamos la imagen con forma de círculo
else: # Si no hay imagen disponible
    tierra_circulo = plt.Circle((0, 0), R_EARTH, color='orange', fill=False, linewidth=2, label='Tierra')
    ax_orbita.add_artist(tierra_circulo)

linea_orbita, = ax_orbita.plot([], [], color='#38BDF8', linestyle='--', linewidth=1.3, label='Trayectoria', zorder=2) # Rastro de la órbita
punto_satelite, = ax_orbita.plot([], [], 'ro', markersize=7, label='Satélite', zorder=3) # Posición actual del satélite
ax_orbita.set_xlim(-7.5e6, 7.5e6) # Límite en X (en metros)
ax_orbita.set_ylim(-7.5e6, 7.5e6) # Límite en Y (en metros)
ax_orbita.set_aspect('equal', 'box') # Misma escala en ambos ejes
ax_orbita.set_title("Órbita Ecuatorial (Polo Norte)", fontsize=10, color='white')
ax_orbita.set_xlabel("X (m)", color='white')
ax_orbita.set_ylabel("Y (m)", color='white')
ax_orbita.tick_params(colors='white')
for spine in ax_orbita.spines.values(): # Recorremos los bordes de la gráfica de órbita
    spine.set_color('#475569')
ax_orbita.legend(loc='upper right', fontsize=8, facecolor=COLOR_FONDO, edgecolor='#475569', labelcolor='white')
ax_orbita.grid(True, color='#334155', linestyle=':', alpha=0.7)

fig.tight_layout(pad=2.2) # Ajustamos espaciados para que no se pise nada

canvas = FigureCanvasTkAgg(fig, master=window) # Metemos la figura dentro de Tkinter
canvas_widget = canvas.get_tk_widget() # Sacamos el widget de la gráfica
canvas_widget.configure(bg=COLOR_FONDO, highlightthickness=0)
canvas_widget.grid(row=1, column=1, rowspan=13, padx=10, pady=10, sticky=N + S + E + W)

# Vinculamos también el cierre con la 'X' de la ventana al cierre limpio
window.protocol("WM_DELETE_WINDOW", cerrar_programa)

window.after(500, leer_datos) # Empezamos a leer datos del puerto a los 0.5s
window.mainloop()
