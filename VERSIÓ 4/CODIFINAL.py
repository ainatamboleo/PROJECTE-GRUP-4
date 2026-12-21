import tkinter as tk                                                    # Interfaz gráfica principal
from tkinter import *                                                   # Widgets básicos de Tkinter
from tkinter import messagebox, ttk                                     # Ventanas emergentes y desplegables
import serial                                                           # Comunicación por puerto serie con Arduino Tierra
import time                                                             # Control segundos transcurridos
from datetime import datetime                                           # Fecha y hora para el registro de eventos
import math                                                             # Funciones matemáticas
import os                                                               # Comprobación de ficheros (eventos, caja negra, Tierra)
import sys
import subprocess 
import json
import csv
import threading
import queue
import numpy as np                                                      #Ayuda a generar la cuadrícula 3D
import matplotlib.pyplot as plt                                         # Para el círculo/imagen de la Tierra en la órbita
from matplotlib.figure import Figure                                    # Contenedor de gráficas de Matplotlib
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

#GENERAR ARCHIVOS EXCEL
try:
    import openpyxl                                 #Librería que permite crear archivos Excel
    from openpyxl.styles import Font, PatternFill   #Estilos de fuente
    OPENPYXL_DISPONIBLE = True                      #Excel disponible
except ImportError:                                 #Si openpyxl no está instalado
    OPENPYXL_DISPONIBLE = False                     #Desactivamos las funciones de Excel

# ============================================================================
# RUTAS Y FICHEROS PERSISTENTES
# ============================================================================
CARPETA_SCRIPT = os.path.dirname(os.path.abspath(__file__))                                 #Metemos todos los ficheros en la carpeta
FICHERO_EVENTOS = os.path.join(CARPETA_SCRIPT, "eventos_satelite.txt")                      #Fichero que guarda los eventos del satélite
FICHERO_EXCEL_EVENTOS = os.path.join(CARPETA_SCRIPT, "eventos_satelite.xlsx")               #Excel donde exportaremos los eventos
FICHERO_EXCEL_OPERADOR = os.path.join(CARPETA_SCRIPT, "eventos_satelite_operador.xlsx")     #Excel específico del operador
FICHERO_CSV_RESPALDO = os.path.join(CARPETA_SCRIPT, "eventos_satelite.csv")                 #Excel
FICHERO_CAJA_NEGRA = os.path.join(CARPETA_SCRIPT, "caja_negra.txt")                         #Fichero para guardar los datos de la Caja Negra
FICHERO_USUARIOS = os.path.join(CARPETA_SCRIPT, "usuarios.json")                            #Datos de usuario en JSON

# ============================================================================
# CONFIGURACIÓN PUERTO SERIE E HILO DE LECTURA NO BLOQUEANTE
# ============================================================================
device = 'COM5' #Puerto asignado al dispositivo
try:
    mySerial = serial.Serial(device, 9600, timeout=0.1) #Intentamos abrir el puerto
except Exception: #Si no está conectado
    mySerial = None

cola_recepcion_serie = queue.Queue() #Guardado temporal de datos
hilo_serie_activo = True #Permite que vayan llegando datos

# Paleta de colores
COLOR_FONDO = "#143833"
COLOR_GRAFICA_INTERIOR = "#1E293B"
COLOR_OK = "#16A34A"        # Verde: funcionando / Reanudar / Encender
COLOR_PAUSA = "#D97706"     # Amarillo: pausado
COLOR_FALLO = "#DC2626"     # Rojo: alarma / fallo / Parar / Apagar
COLOR_NEUTRO = "#334155"    # Gris

# ============================================================================
# ESTADO DE SESIÓN Y TELEMETRÍA GLOBAL
# ============================================================================
SESION_ACTUAL = {"usuario": None, "es_admin": False, "es_superadmin": False} #Determina quién hay conectado y sus permisos

temperaturas = [] #Lista donde guardamos los datos de temperatura
humedad = [] #Lista donde guardamos los datos de humedad
medias_temp = [] #Lista donde guardamos los datos de temperatura
#Valores de los ejes
eje_x = []
eje_x_med = []

R_EARTH = 6371000.0 #Radio de la Tierra aproximadamente
#Coordenadas 3D (x,y,z) para ir dibujando el recorrido del satélite
orbita_x = [] 
orbita_y = []
orbita_z = []

cola_circular_tierra = [0.0] * 10 #Lista que guarda las últimas 10 temperaturas
indice_cola = 0 #Marca la posición 
total_en_cola = 0 #Cuántas llevamos guardadas (máximo 10)
calcular_en_satelite = False #Marca si las medias se calculan en Tierra o Satélite

tiempo_inicio = None #Instante en el que se inicia la lectura
#Interruptores que congelan la recepción de datos(T y H,radar,orbita,sistema y alarmas)
th_pausado = False 
radar_pausado = False
orbita_pausada = False
sistema_pausado = False
alarma_activa = False
contador_medias_altas_tierra = 0 #Lleva la cuenta de cuántas medias han superado el umbral de temperatura
#============================================================================
contador_fallos_dist = 0
ultimo_popup_dist = 0.0
#=====================================================================================
#Estado Radar y Línea Guía Manual
angulos_radar = []          #Lista que va guardando los ángulos
distancias_radar = []       #Lista que va guardando las distancias
modo_track_activo = False   #Indica si el radar está en modo trackeo
angulo_guia_manual = None   #Ángulo fijado o seleccionado por el usuario

#Estado Ventilador 
ventilador_encendido = False

# Acumulador temporal para volcado de Caja Negra
buffer_descarga_bb = {}

# Referencias a ventanas ampliadas activas y estado de sesión UI
ventanas_ampliadas = {}         #Guarda qué ventanas están ampliadas
sesion_ui_activa = False        #Indica si la ventana de inicio de sesión se ha abierto
cerrar_app_definitivo = False   #Indica si se ha pedido cerrar el programa por completo

# ============================================================================
# PREPARACIÓN DE MALLA Y TEXTURA 3D DE LA TIERRA (Coordinada con R_EARTH)
# ============================================================================
posibles_nombres = ["tierra.jpg", "tierra.png", "tierra.png.jpg"] #Revisa si en la carpeta hay algun script con los siguientes nombres
ruta_imagen_tierra = next(
    (os.path.join(CARPETA_SCRIPT, nombre) for nombre in posibles_nombres if os.path.exists(os.path.join(CARPETA_SCRIPT, nombre))),
    None
) #Si encuentra alguna guarda su ruta, si no, deja None

def generar_esfera_tierra_3d(n_lon=120, n_lat=60): #Longitud 120 puntos y latitud 60 puntos
    """Genera coordenadas (X, Y, Z) de radio R_EARTH y mapea exactamente la textura equirectangular."""
    u = np.linspace(0, 2 * np.pi, n_lon) #Generamos 120 angulos entre 0 y 2pi (una vuelta completa)
    v = np.linspace(0, np.pi, n_lat) #Generamos 60 ángulos entre 0 y pi (0 a 180º)
    U, V = np.meshgrid(u, v) #Con u y v creamos una cuadrícula

    #Formulas para calcular las coordenadas tridimensionales a partir de los ángulos
    X = R_EARTH * np.cos(U) * np.sin(V) 
    Y = R_EARTH * np.sin(U) * np.sin(V)
    Z = R_EARTH * np.cos(V)

    # Centros de cada celda (n_lat - 1, n_lon - 1) para encajar exactamente con facecolors de plot_surface
    u_centros = 0.5 * (u[:-1] + u[1:])
    v_centros = 0.5 * (v[:-1] + v[1:])

    facecolors = None
    if ruta_imagen_tierra:  #Si se encontró el archivo
        try:
            img = plt.imread(ruta_imagen_tierra) #Carga la imagen como un arreglo de numeros
            if img.dtype == np.uint8: #Si tiene formato unit8 (de 0 a 255)
                img = img.astype(np.float32) / 255.0 #Pasamos a decimales entre 0 y 1 (Formato Matplotlib)
            if img.ndim == 3 and img.shape[2] >= 3: #Mientras que la imagen tenga 3 dimensiones y 3 canales (RGB)
                h_img, w_img = img.shape[0], img.shape[1] #Guardamos la alturay anchura de la imagen

                # Desplazamiento de +w_img//2 para alinear el meridiano 0° (centro de la imagen) con u = 0 (+X)
                idx_x = (np.round(u_centros / (2 * np.pi) * (w_img - 1)).astype(int) + (w_img // 2)) % w_img
                idx_y = np.clip(np.round(v_centros / np.pi * (h_img - 1)).astype(int), 0, h_img - 1)

                IX, IY = np.meshgrid(idx_x, idx_y) #Creamos una cuadrícula de indices fila,columna para todas las celdas
                facecolors = img[IY, IX, :3] #Extraemos el color de cada píxel y hacemos un arreglo de colores
        except Exception as e:
            print(f"No se pudo cargar textura 3D de la Tierra: {e}")

    if facecolors is None: #Si no se pudo cargar una imagen
        U_c, V_c = np.meshgrid(u_centros, v_centros) #Creamos una cuadricula con los centros de cada cuadro
        facecolors = np.zeros((n_lat - 1, n_lon - 1, 3), dtype=np.float32) #Creamos una tabla llena de ceros del tamaño de los cuadritos
        facecolors[:, :] = [0.10, 0.38, 0.72] #Pintsamos todo azul
        continente = (np.sin(2 * U_c) * np.sin(V_c) > 0.25) 
        facecolors[continente] = [0.18, 0.58, 0.28] #Donde continente sea true pintnamos de verde

    return X, Y, Z, facecolors #Retornamos las coordenadas 3D y los colores para que Matplotlib dibuje la esfera

ESFERA_X, ESFERA_Y, ESFERA_Z, ESFERA_COLORES = generar_esfera_tierra_3d() #Ejecutamos una sola vez la funcion

# ============================================================================
# GESTIÓN DE USUARIOS Y ROLES
# ============================================================================
def cargar_usuarios():
    if not os.path.exists(FICHERO_USUARIOS): #Si no existe el fichero
        return {}
    try:
        #Abrimos el fichero en modo lectura
        with open(FICHERO_USUARIOS, "r", encoding="utf-8") as f:
            data = json.load(f)
            for k, v in data.items(): #Recorremos cada usuario y sus datos
                if "is_admin" not in v: #Si el usuario no es admin
                    v["is_admin"] = False
            return data #Devolvemos los datos de los usuarios
    except Exception: #Si hay algún error durante la lectura o apertura
        return {} #No retornamos nada

def guardar_usuarios(usuarios):
    try:
        with open(FICHERO_USUARIOS, "w", encoding="utf-8") as f: #Abre el fichero en modo escritura
            json.dump(usuarios, f, indent=4, ensure_ascii=False)
    except Exception as e: #Si hay algún error
        print(f"Error guardando usuarios: {e}") #Mostramos el error en consola

def obtener_usuario_actual(): #Función para saber quien tiene la sesión abierta
    usr = SESION_ACTUAL.get("usuario") #Buscamos "usuario" 
    return usr if usr else "Desconocido" #Devuelve el nombre del usuario si existe, en caso contrario, devuelve "Desconocido"

def usuario_actual_tiene_permisos_admin(): #Comprueba si el usuario es admin
    return bool(SESION_ACTUAL.get("es_admin", False) or SESION_ACTUAL.get("es_superadmin", False)) #Devolvemos True si es admin o superadnim, y False si no es ninguno

# ============================================================================
# GESTIÓN INTEGRADA DE EXCEL (.xlsx): ESCRITURA, LECTURA Y APERTURA EXTERNA
# ============================================================================
def inicializar_libro_excel(ruta_xlsx):
    """Crea un libro Excel con cabeceras formateadas y anchos de columna adecuados."""
    wb = openpyxl.Workbook() #Crea un excel
    ws = wb.active #Tomamos la hoja
    ws.title = "Registro_Eventos" #Cambiamos su nombre
    cabeceras = ["Fecha y Hora", "Usuario", "Tipo de Evento", "Descripción", "Confidencial Admin"] #Definimos 5 campos diferentes
    ws.append(cabeceras) #Añadimos la cabecera como la fila 1 del excel

    estilo_cabecera = Font(bold=True, color="FFFFFF")  #Letra negrita y blanca
    relleno_cabecera = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid") #Fondo de color gris
    for col_idx in range(1, 6): #Recorre las 5 columnas de la primera fila
        celda = ws.cell(row=1, column=col_idx) 
        celda.font = estilo_cabecera #Aplicamos el estilo definido anteriormente
        celda.fill = relleno_cabecera #Aplicamos el relleno definido anteriormente

    #Fijamos el ancho de cada columna
    ws.column_dimensions["A"].width = 21
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 58
    ws.column_dimensions["E"].width = 19
    return wb, ws #Retornamos el excel y la hoja

def guardar_evento_en_excel(fecha_hora, usuario, tipo_evento, descripcion, es_admin_event=False):
    """Añade una fila persistente al libro Excel de eventos (o CSV si openpyxl no está instalado)."""
    if OPENPYXL_DISPONIBLE:
        try:
            if os.path.exists(FICHERO_EXCEL_EVENTOS): #Si existe un excel, lo abrimos, si no, la creamos
                wb = openpyxl.load_workbook(FICHERO_EXCEL_EVENTOS)
                ws = wb.active #Cogemos la hoja activa para añadir la fila
            else:
                wb, ws = inicializar_libro_excel(FICHERO_EXCEL_EVENTOS) #Creamos el excel si  no existe
            ws.append([fecha_hora, usuario, tipo_evento, descripcion, "SÍ" if es_admin_event else "NO"]) #Añadimos el evento en una nueva fila
            wb.save(FICHERO_EXCEL_EVENTOS) #Guardamos y creamos el excel en el disco
        except PermissionError:
            print(f"Aviso: '{FICHERO_EXCEL_EVENTOS}' está abierto en Excel; el evento se respaldó en TXT.")
        except Exception as e:
            print(f"Error al guardar en Excel ({FICHERO_EXCEL_EVENTOS}): {e}")
    else: #Si openpyxl no está instalado, usamos CSV
        try:
            existe = os.path.exists(FICHERO_CSV_RESPALDO) #Comprobamos si existe el CSV de respaldo
            with open(FICHERO_CSV_RESPALDO, "a", newline="", encoding="utf-8-sig") as f: #Lo abrimos en modo añadir
                writer = csv.writer(f, delimiter=";") #Crea un escritor CSV sobre el archivo separando las columnas con ;
                if not existe: #Si no existe y está vacío
                    writer.writerow(["Fecha y Hora", "Usuario", "Tipo de Evento", "Descripción", "Confidencial Admin"]) #Escribimos la cabecera
                writer.writerow([fecha_hora, usuario, tipo_evento, descripcion, "SÍ" if es_admin_event else "NO"]) #Escribimos los datos del evento
        except Exception as e: #Si hay algún fallo
            print(f"Error al guardar en CSV de respaldo: {e}") #Avisamos y mostramos el error

def leer_eventos_desde_excel(incluir_admin=False):
    """Lee las filas desde el Excel principal (o respaldo TXT/CSV) filtrando eventos confidenciales según el rol."""
    registros = [] #Lista donde se irán metiendo los eventos
    if OPENPYXL_DISPONIBLE and os.path.exists(FICHERO_EXCEL_EVENTOS): #Leemos el excel si tenemos openpyxl y existe el fichero
        try:
            wb = openpyxl.load_workbook(FICHERO_EXCEL_EVENTOS, read_only=True) #Lo abrimos en modo lectura
            ws = wb.active #Cogemos la hoja de eventos
            for fila in ws.iter_rows(min_row=2, values_only=True): #Empezamos en la fila 2 para saltarnos las cabeceras
                if not fila or not fila[0]: #Si la fila esta vacía o no hay fecha y hora, la saltamos
                    continue
                fecha_ev = str(fila[0])
                #Comprobamos la longitud y si es None para que si falta algún campo no pete
                usr_ev = str(fila[1]) if len(fila) > 1 and fila[1] is not None else ""
                tipo_ev = str(fila[2]) if len(fila) > 2 and fila[2] is not None else ""
                desc_ev = str(fila[3]) if len(fila) > 3 and fila[3] is not None else ""
                #Pasamos a mayúsculas para comparar
                conf_adm = str(fila[4]).upper() if len(fila) > 4 and fila[4] is not None else "NO"
                #Marcamos como confidencials si se indicó "SÍ" o si el tipo de evento es "Administrador"
                es_confidencial = (conf_adm == "SÍ" or tipo_ev == "Administrador")
                #Si es confidencial y quien pide los datos no es admin 
                if es_confidencial and not incluir_admin:
                    continue #Omitimos
                registros.append((fecha_ev, usr_ev, tipo_ev, desc_ev, es_confidencial)) #Guardamos el registro 
            wb.close() #Cerramos
            return registros
        except Exception as e: #Si hay algún error
            print(f"Error leyendo Excel, usando respaldo TXT: {e}") #Avisamos y mostramos el error

    # Respaldo desde fichero de texto si openpyxl no está instalado o aún no existe el .xlsx
    if os.path.exists(FICHERO_EVENTOS): #Miramos si hay un fichero de respaldo
        with open(FICHERO_EVENTOS, "r", encoding="utf-8") as f: #Lo abrimos en modo lectura
            for linea in f: #aRecorremos el archivo linea a linea
                linea_limpia = linea.strip() #Quitamos espacios o saltos de linea sobrantes
                if not linea_limpia: #Si la linea quedó vacía, omitimos
                    continue
                if "--> (Administrador)" in linea_limpia: #Si es una linea marcada como de Admin
                    if not incluir_admin: #Si el usuario no tiene permisos
                        continue #Ocultamos la linea
                    registros.append(("", "Admin", "Administrador", linea_limpia, True))
                else: #Si es una linea normal
                    partes = [p.strip() for p in linea_limpia.split("|")] #Divide en la "|" y limpia espacios innecesarios
                    if len(partes) == 4: #Comprobamos que hayan 4 campos
                        registros.append((partes[0], partes[1], partes[2], partes[3], False)) #Guardamos como no confidencial
    return registros #Devolvemos la lista de eventos

def abrir_archivo_excel_externo(parent_win=None):
    """Abre el archivo Excel directamente desde la interfaz respetando la privacidad de eventos de administrador."""
    es_admin = usuario_actual_tiene_permisos_admin() #Comprueba si el usuario es admin

    if OPENPYXL_DISPONIBLE: #Si tenemos openpyxl
        if not os.path.exists(FICHERO_EXCEL_EVENTOS): #Si no existe el fichero de eventos
            wb, _ = inicializar_libro_excel(FICHERO_EXCEL_EVENTOS) #Lo creamos
            wb.save(FICHERO_EXCEL_EVENTOS) #Lo guardamos en el disco

        if es_admin: #Si es admin
            ruta_a_abrir = FICHERO_EXCEL_EVENTOS #Abrimos el excel con todo
        else:
            #Si el usuario no es admin,creamos una copia sin eventos connfidenciales
            try:
                wb_op, ws_op = inicializar_libro_excel(FICHERO_EXCEL_OPERADOR) #Preparamos la hoja
                filas_publicas = leer_eventos_desde_excel(incluir_admin=False) #Leemos los eventos no confidenciales
                for f_ev, u_ev, t_ev, d_ev, _ in filas_publicas: #Recorremos cada fila
                    ws_op.append([f_ev, u_ev, t_ev, d_ev, "NO"]) #Añadimos "NO" en confidencial
                wb_op.save(FICHERO_EXCEL_OPERADOR) #Guardamos la copia
                ruta_a_abrir = FICHERO_EXCEL_OPERADOR 
            except PermissionError:
                messagebox.showwarning(
                    "Excel en uso",
                    f"Cierra '{os.path.basename(FICHERO_EXCEL_OPERADOR)}' en Excel antes de volver a abrirlo.",
                    parent=parent_win
                )
                return
    else: #Si no hay openpyxl
        ruta_a_abrir = FICHERO_CSV_RESPALDO if os.path.exists(FICHERO_CSV_RESPALDO) else FICHERO_EVENTOS #Usamos el CSV y como último recurso el TXT

    if not os.path.exists(ruta_a_abrir): #Si no  hay fichero creado
        messagebox.showinfo("Sin datos", "Todavía no se ha generado ningún archivo de eventos.", parent=parent_win) #Avisamos
        return #Salimos de la función

    try: #Abrimos el fichero con la aplicación por defecto de cada sitema operativo
        if sys.platform.startswith("win"): #Si es windows
            os.startfile(ruta_a_abrir)
        elif sys.platform.startswith("darwin"): #Si es macOS
            subprocess.Popen(["open", ruta_a_abrir])
        else: #Si es Linux
            subprocess.Popen(["xdg-open", ruta_a_abrir])

        if 'tituloLabel' in globals() and sesion_ui_activa:
            tituloLabel.config(text=f"Abriendo registro en Excel: {os.path.basename(ruta_a_abrir)}", fg="#38BDF8")
    except Exception as e:
        messagebox.showerror("Error al abrir Excel", f"No se pudo abrir el archivo:\n{e}", parent=parent_win)

def registrar_evento(tipo_evento, descripcion, usuario_forzado=None): #Registra un evento normal
    fecha_hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S") #Coge la fecha y hora actual
    usr = usuario_forzado if usuario_forzado is not None else obtener_usuario_actual()
    linea_log = f"{fecha_hora} | {usr} | {tipo_evento} | {descripcion}\n" #Monta la linea separada por "|"
    try:
        with open(FICHERO_EVENTOS, "a", encoding="utf-8") as f: #Abre el fichero en modo añadir para no borrar eventos anteriores
            f.write(linea_log) #Escribe la linea
    except Exception as e: #Si hay algún error
        print(f"Error al guardar evento: {e}") #Avisamos
    guardar_evento_en_excel(fecha_hora, usr, tipo_evento, descripcion, es_admin_event=False) #Guardamos el evento en el Excel

def registrar_evento_admin(accion_detalle, actor="Admin"): #Registra un evento confidencial
    fecha_hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S") #Coge la fecha y hora actual
    linea_log = f"[{fecha_hora}] --> (Administrador) [{actor}] {accion_detalle}\n" #Monta la linea 
    try:
        with open(FICHERO_EVENTOS, "a", encoding="utf-8") as f: #Abrimos el fichero en modo añadir
            f.write(linea_log) #Escribimos la linea
    except Exception as e: #Si hay algún error
        print(f"Error al guardar evento admin: {e}") #Avisamos
    guardar_evento_en_excel(fecha_hora, actor, "Administrador", accion_detalle, es_admin_event=True) #Lo mandamos al Excel como confidencial

# ============================================================================
# FUNCIONES DE CHECKSUM Y COMUNICACIÓN SERIE
# ============================================================================
def calcular_checksum(mensaje):
    suma = sum(mensaje.encode('utf-8')) & 0xFF #Calculamos el checksum
    return f"{suma:02X}" #Formateamos el numero a hexadecimal de 2 dígitos

def enviar_con_checksum(payload): #Añadimos el checksum al mensaje
    if mySerial and mySerial.is_open: #Si el puerto serie está abierto
        try:
            cs = calcular_checksum(payload) #Calculamos el checksum del payload
            trama = f"{payload}*{cs}\n" #Añadimos el checksum calculado a la trama a continuación del "*"
            mySerial.write(trama.encode('utf-8')) #Mandamos por el puerto serie
            return True #Devolvemos True si todo ha ido bien
        except Exception as e: #Si ha habido algún fallo
            registrar_evento("Alarma", f"Error de escritura serie ({payload}): {e}") #Avisamos del error
            return False #Retornamos False
    else: #Si el puerto serie no está abierto
        mensaje_error = f"Error: El puerto serie no está abierto (intento de envío: '{payload}')" #Avisamos del error
        print(mensaje_error) #Imprimimos en consola
        registrar_evento("Alarma", mensaje_error) #Guardamos en el registro como evento de alarma
        if 'tituloLabel' in globals() and sesion_ui_activa:
            tituloLabel.config(text="Error: El puerto serie no está abierto", fg="#F87171") #Avisamos del error en la interfaz
            actualizar_indicador(lbl_estado_com, "Com: SIN PUERTO", COLOR_FALLO) #Actualizamos el aspecto de la interfaz 
        return False

def verificar_y_extraer(trama): #Comprobamos que la trama tenga checksum
    if '*' not in trama: #Si la trama no tiene "*", no presenta el formato checksum
        return None #Retornamos None
    payload, cs_recibido = trama.rsplit('*', 1) #Separamos a partir del "*", la primera parte será el payload y la segunda el checksum
    if calcular_checksum(payload) == cs_recibido.strip().upper(): #Si los checksum coinciden
        return payload #Retornamos el payload
    return None #Si no coinciden, retornamos None

def hilo_lector_serie():
    """Hilo en segundo plano para leer el puerto serie sin bloquear Tkinter."""
    while hilo_serie_activo: #Mientras el hilo esté activo
        if mySerial and mySerial.is_open: #SSi el puerto serie está abierto
            try:
                if mySerial.in_waiting > 0: #Si hay informacion lista para ser leída
                    raw_linea = mySerial.readline().decode('utf-8', errors='ignore').rstrip() #>eemos hasta el salto de linea
                    if raw_linea and sesion_ui_activa: #Si la interfaz sigue activa y hay linea
                        cola_recepcion_serie.put(raw_linea) #Añadimos la linea a una cola 
                else: #Si no hay datos disponibles
                    time.sleep(0.02) #Breve pausa
            except Exception as e: #Si hay un error de lectura
                print(f"Error en hilo serie: {e}") #Mostramos el error
                time.sleep(0.2) #Breve pausa
        else: #Si el puerto serie no estaba disponible
            time.sleep(0.2) #Breve pausa

# ============================================================================
# VENTANA DE EVENTOS CON LECTURA/APERTURA EN EXCEL Y LIMPIEZA DE CONSOLA
# ============================================================================
def guardar_observacion(): #Guardar la nota escrita por el usuario
    texto = entrada_observacion.get().strip() #Leemos el texto introducido por el usuario
    if texto: #Si se escribió algo
        registrar_evento("Observación", texto) #Enviamos el texto a la función indicada para añadirla al Excel
        entrada_observacion.delete(0, tk.END) #Borra el contenido de la etiqueta de texto
        tituloLabel.config(text="Observación registrada en historial y Excel", fg="white")

def abrir_ventana_eventos(): #Abre una ventana secundaria para ver y filtrar el historial de eventos
    """Muestra eventos leídos desde Excel, permite limpiar la consola y abrir el Excel directamente."""
    es_admin = usuario_actual_tiene_permisos_admin() #Comprobamos si el usuario tiene permisos de administrador

    ventana_log = Toplevel(window) #Creamos una ventana independiente de la principal
    ventana_log.title("Registro de Eventos del Sistema (Vinculado a Excel)") #Ponemos un título
    ventana_log.geometry("960x500") #Definimos el tamaño
    ventana_log.configure(bg=COLOR_FONDO) #Ponemos un color de fondo

    frame_filtros = Frame(ventana_log, bg=COLOR_FONDO) #Frame superior de la ventana
    frame_filtros.pack(fill=X, padx=10, pady=10) #Dimensiones

    Label(frame_filtros, text="Tipo:", font=("Arial", 9, "bold"), bg=COLOR_FONDO, fg="white").pack(side=LEFT, padx=4) #Etiqueta "Tipo"
    opciones_filtro = ["Todos", "Comando", "Alarma", "Observación", "Sesión", "Caja Negra"]
    if es_admin:
        opciones_filtro.append("Administrador") #Añadimos la categoría "Administrador" a los filtros

    combo_tipo = ttk.Combobox(frame_filtros, values=opciones_filtro, state="readonly", width=14) #Desplegables
    combo_tipo.set("Todos") #"Todos" seleccionado por defecto
    combo_tipo.pack(side=LEFT, padx=4) #Dimensiones (Situado a continuación de "Tipo: ")

    Label(frame_filtros, text="Fecha/Hora:", font=("Arial", 9, "bold"), bg=COLOR_FONDO, fg="white").pack(side=LEFT, padx=4) #Etiqueta para el filtro de fecha y hora
    entrada_fecha = Entry(frame_filtros, width=15) #Caja de texto para que el usuario introduzca los datos
    entrada_fecha.pack(side=LEFT, padx=4) #Dimensiones

    texto_eventos = Text(ventana_log, wrap=WORD, font=("Courier", 9), bg="#1E293B", fg="white") #Caja donde se muestran los eventos
    texto_eventos.pack(fill=BOTH, expand=True, padx=10, pady=(0, 6)) #Dimensiones

    nombre_archivo_visible = ( #Nota informativa en la parte inferior de la ventana
        os.path.basename(FICHERO_EXCEL_EVENTOS if es_admin else FICHERO_EXCEL_OPERADOR) #Si hay Excel, dependiendo de si es admin o no abre un Excel u otro
        if OPENPYXL_DISPONIBLE else os.path.basename(FICHERO_CSV_RESPALDO) #Si no hay openpyxl abre el CSV
    )
    lbl_pie_excel = Label( #Etiqueta de la parte inferior de la ventana
        ventana_log,
        text=f"Vinculado a Excel: {nombre_archivo_visible} (Limpiar consola vacía esta vista sin borrar el Excel)",
        font=("Arial", 8, "italic"),
        bg=COLOR_FONDO,
        fg="#94A3B8"
    )
    lbl_pie_excel.pack(anchor="w", padx=12, pady=(0, 8))

    def actualizar_lista(): 
        texto_eventos.delete("1.0", tk.END) #Borra el contenido de la caja de texto donde se muestran los eventos
        tipo_sel = combo_tipo.get() #Obtenemos el tipo de evento elegido
        fecha_sel = entrada_fecha.get().strip() #Leemos la fecha y hora escritas por el usuario

        registros = leer_eventos_desde_excel(incluir_admin=es_admin) #Carga los eventos
        if not registros: #Si no hay evento devuelto
            texto_eventos.insert(tk.END, "Todavía no hay eventos registrados.\n") #Avisamos
            return #Salimos

        for fecha_ev, usr_ev, tipo_ev, desc_ev, es_conf in registros: #Recorremos los eventos desempaquetando los 5 campos
            coincide_tipo = (tipo_sel == "Todos" or tipo_ev == tipo_sel) #Si es "Todos" o el tipo de evento coincide con el seleccionado
            coincide_fecha = (fecha_sel == "" or fecha_sel in fecha_ev or fecha_sel in desc_ev) 
            if not (coincide_tipo and coincide_fecha): #Si falla alguno de los filtros
                continue #Omitimos

            if es_conf: #Si el evento es confidencial
                if fecha_ev: #Si tiene fecha/hore
                    texto_eventos.insert(tk.END, f"[{fecha_ev}] --> (Administrador) [{usr_ev}] {desc_ev}\n") #Mostramos con la marca de administrador
                else: #Si no hay fecha
                    texto_eventos.insert(tk.END, f"{desc_ev}\n") #Insertamos solo la descripción
            else: #Si es un evento normal
                texto_eventos.insert(tk.END, f"[{fecha_ev}] [Usuario: {usr_ev}] ({tipo_ev.upper()}) -> {desc_ev}\n")

    def limpiar_consola_visual(): #Borramos ell contenido de la caja de texto
        """Vacía la vista de la consola para evitar saturación visual manteniendo intacto el archivo Excel."""
        texto_eventos.delete("1.0", tk.END) #Borra el texto desde el inicio hasta el final
        texto_eventos.insert(
            tk.END,
            f"--- Consola visual limpiada. Todos los registros siguen guardados en '{nombre_archivo_visible}' ---\n"
        ) #Informamos de que la caja está vacía 

    Button(frame_filtros, text="Filtrar / Recargar", bg="#3B82F6", fg="white", font=("Arial", 9, "bold"),
           command=actualizar_lista).pack(side=LEFT, padx=3) #Boton de Filtrar/Recargar
    Button(frame_filtros, text="Limpiar Consola", bg="#D97706", fg="white", font=("Arial", 9, "bold"),
           command=limpiar_consola_visual).pack(side=LEFT, padx=3) #Botón para limpiar la caja
    Button(frame_filtros, text="Abrir en Excel", bg="#15803D", fg="white", font=("Arial", 9, "bold"),
           command=lambda: abrir_archivo_excel_externo(ventana_log)).pack(side=LEFT, padx=3) #Botón para abrir en Excel

    if es_admin: #Si el usuario es admin
        Label(frame_filtros, text="[Vista Admin]", font=("Arial", 8, "bold"),
              bg=COLOR_FONDO, fg="#FBBF24").pack(side=RIGHT, padx=5) #Indicamos la que lo está viendo como admin

    actualizar_lista()

# ============================================================================
# PERSISTENCIA DE CAJA NEGRA
# ============================================================================
def formatear_bb_th(raw_th):
    if not raw_th or raw_th in ("Sin datos", "NONE"):
        return [raw_th if raw_th else "Sin datos"]
    partes = [p.strip() for p in raw_th.split(":")]
    if len(partes) == 6:
        t_max, t_min, t_ult, h_max, h_min, h_ult = partes
        return [
            f"Temp -> Máx: {t_max} °C | Mín: {t_min} °C | Últ: {t_ult} °C",
            f"Hum  -> Máx: {h_max} %  | Mín: {h_min} %  | Últ: {h_ult} %",
        ]
    return [raw_th]

def formatear_bb_t10(raw_t10):
    if not raw_t10 or raw_t10 in ("Sin datos", "NONE"):
        return [raw_t10 if raw_t10 else "Sin datos"]
    valores = [f"{v.strip()} °C" for v in raw_t10.split(",") if v.strip()]
    return [" | ".join(valores)] if valores else [raw_t10]

def formatear_bb_rad(raw_rad):
    if not raw_rad or raw_rad in ("Sin datos", "NONE"):
        return [raw_rad if raw_rad else "Sin datos"]
    pares = []
    for item in raw_rad.split(","):
        item = item.strip()
        if ":" in item:
            ang, dist = item.split(":", 1)
            pares.append(f"{ang.strip()}° -> {dist.strip()} cm")
    if not pares:
        return [raw_rad]
    # Agrupamos de 4 en 4 para que no quede una línea interminable
    lineas = []
    for i in range(0, len(pares), 4):
        lineas.append("   " + " | ".join(pares[i:i + 4]))
    return lineas

def guardar_caja_negra_txt(datos_bb):
    fecha_hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    usr = obtener_usuario_actual()
    th_val = datos_bb.get("BB_TH", "Sin datos")
    t10_val = datos_bb.get("BB_T10", "Sin datos")
    rad_val = datos_bb.get("BB_RAD", "Sin datos")

    try:
        with open(FICHERO_CAJA_NEGRA, "a", encoding="utf-8") as f:
            f.write("====================================================================\n")
            f.write(f"VOLCADO DE CAJA NEGRA RECIBIDO: {fecha_hora} (Operador: {usr})\n")
            f.write("====================================================================\n")

            f.write("1. RESUMEN T/H:\n")
            for linea in formatear_bb_th(th_val):
                f.write(f"   {linea}\n")

            f.write("2. ÚLTIMAS 10 Tª:\n")
            for linea in formatear_bb_t10(t10_val):
                f.write(f"   {linea}\n")

            f.write("3. BARRIDO RADAR 0-180°:\n")
            for linea in formatear_bb_rad(rad_val):
                f.write(f"{linea}\n")
            f.write("\n")

        resumen_bb = f"Volcado BB | TH={th_val} | T10={t10_val} | RAD={rad_val}"
        registrar_evento("Caja Negra", resumen_bb)
        tituloLabel.config(text="Caja Negra descargada en caja_negra.txt", fg="#38BDF8")
    except Exception as e:
        print(f"Error al escribir caja_negra.txt: {e}")
# ============================================================================
# INDICADORES, CÁLCULOS Y ALARMAS
# ============================================================================
def actualizar_indicador(etiqueta, texto, color_bg):
    etiqueta.config(text=texto, bg=color_bg) #Aplica el nuevo texto y color de fondo

def parpadear_heartbeat(): #Provoca un parpadeo para mostrar la comuncicación
    if not sesion_ui_activa: #Si se cerró la sesión
        return #Salimos
    lbl_heartbeat.config(text="♥ LATIDO", bg="#22C55E", fg="#052E16") #Rellenamos el corazón
    window.after(220, lambda: lbl_heartbeat.config(text="♡ LATIDO", bg="#1E293B", fg="#94A3B8") if sesion_ui_activa else None) #Corazón hueco

def calcular_media_tierra(nueva_temp): #Añade una nueva temperatura y devuelve la media
    global indice_cola, total_en_cola
    cola_circular_tierra[indice_cola] = nueva_temp #Escribimos la temperatura en el índice indicado la cola circular
    indice_cola = (indice_cola + 1) % 10 #Índice avanza hasta el nueve y vuelve a cero
    if total_en_cola < 10: #Si aún no se han registrado las 10 últimas temperaturas
        total_en_cola += 1 #Incrementamos el contador en fuunción de la cantidad de temperaturas que haya en la cola
    return sum(cola_circular_tierra[:total_en_cola]) / total_en_cola #Retornamos la media

def comprobar_alarma_temperatura(valor_media):
    global contador_medias_altas_tierra
    try: #Intentamos convertir el texto introducido a float
        limite = float(entrada_max_temp.get()) #Lee el límite
    except Exception: #Si el campo está vacío
        limite = 30.0 #Ponemos como predeterminado un límite de 30ºC

    if valor_media > limite: #Si la última media supera el umbral
        contador_medias_altas_tierra += 1 #Sumamos 1 al contador
        if contador_medias_altas_tierra >= 3: #Si el contador supera o llega a las 3 consecutivas
            actualizar_indicador(lbl_estado_media, "Media: ALARMA", COLOR_FALLO) #Avisamos 
            activar_parada_por_alarma(f"ALARMA 3 medias consecutivas > {limite}°C") #Activamos la parada por alarma
    else:
        contador_medias_altas_tierra = 0 #Reiniciamos el contador a 0
        actualizar_indicador(lbl_estado_media, "Media: OK", COLOR_OK) #Actualizamos el indicador

def activar_parada_por_alarma(mensaje_alarma): #Ejecutamos una parada de todos los subsistemas
    global sistema_pausado, th_pausado, radar_pausado, orbita_pausada, alarma_activa
    if not alarma_activa:  #Solo actúa si aún no hay una alarma activa 
        alarma_activa = True  #Marca que el sistema ya está en estado de alarma activa
        sistema_pausado = True  #Pausa el estado general del sistema
        th_pausado = True  #Pausa el subsistema de temperatura y humedad 
        radar_pausado = True  #Pausa el subsistema de radar
        orbita_pausada = True  #Pausa el subsistema de órbita
        actualizar_botones_subsistemas()  #Sincroniza los botones de la interfaz para reflejar que los subsistemas están pausados
        enviar_con_checksum("3:2")  #Envía por serie el comando "3:2" con checksum
        registrar_evento("Alarma", mensaje_alarma)  #Guarda el incidente en el historial TXT y Excel bajo la categoría "Alarma"
        tituloLabel.config(text=mensaje_alarma, fg="#F87171")  #Muestra el mensaje de alarma en el título superior en rojo 
        window.bell()  #Reproduce el sonido de alerta
        messagebox.showwarning("Alarma del Sistema", mensaje_alarma)  #Abre un cuadro emergente de advertencia con el detalle de la alarma

# ============================================================================
# ACTUALIZACIÓN DE ETIQUETAS, ÓRBITA 3D Y VENTANAS AMPLIADAS
# ============================================================================
def actualizar_etiquetas_th(ax_obj, lbl_max, lbl_min, lbl_ult): #Actualiza las etiquetas de máximo mínimo y último punto
    datos_validos = [(x, t, h) for x, t, h in zip(eje_x, temperaturas, humedad) if t is not None and h is not None]
    if not datos_validos: #Si no hay dato válido
        lbl_max.set_visible(False)  #Oculta la etiqueta de temperatura máxima en la gráfica
        lbl_min.set_visible(False)  #Oculta la etiqueta de temperatura mínima en la gráfica
        lbl_ult.set_visible(False)  #Oculta la etiqueta del último dato en la gráfica
        return

    p_max = max(datos_validos, key=lambda item: item[1]) #Buscamos la temperatura mayor
    p_min = min(datos_validos, key=lambda item: item[1]) #Buscamos la temperatura más baja
    p_ult = datos_validos[-1] #Toma el último elemento válido de la lista

    lbl_max.set_position((p_max[0], p_max[1] + 2.2))  #Colocamos la etiqueta en la misma x del máximo y 2.2 unidades por encima de su temperatura 
    lbl_max.set_text(f"Max: {p_max[1]:.1f}°C")  #Escribimos la temperatura máxima con 1 decimal
    lbl_max.set_visible(True)  #Hacemos visible la etiqueta de máximo

    lbl_min.set_position((p_min[0], p_min[1] + 2.2))  #Colocamos la etiqueta en la x del mínimo y 2.2 unidades por encima de su temperatura
    lbl_min.set_text(f"Min: {p_min[1]:.1f}°C")  #Escribimos la temperatura mínima con 1 decimal
    lbl_min.set_visible(True)  #Hacemos visible la etiqueta de mínimo

    lbl_ult.set_position((p_ult[0], p_ult[1] + 2.2))  #Colocamos la etiqueta sobre la última lectura válida desplazada +2.2 
    lbl_ult.set_text(f"Últ: {p_ult[1]:.1f}°C / {p_ult[2]:.0f}%")  #Mostramos la última temperatura 1 decimal y humedad 
    lbl_ult.set_visible(True)  #Hacemos visible la etiqueta del último dato

def actualizar_etiquetas_radar(lbl_min_rad, lbl_ult_rad): #Actualiza etiquetas de la distancia mínima y última del radar
    if not distancias_radar or not angulos_radar: #Si alguna de las dos listas está vacía
        #Ocultamos las etiquetas y salimos de la función
        lbl_min_rad.set_visible(False)
        lbl_ult_rad.set_visible(False)
        return

    idx_min = min(range(len(distancias_radar)), key=lambda i: distancias_radar[i]) #Obtenemos el índice "i" con menor distancia
    ang_min = angulos_radar[idx_min] #Obtenemos su ángulo
    dist_min = distancias_radar[idx_min] #Obtenemos la distancia mínima

    ang_ult = angulos_radar[-1] #Tomamos el último ángulo registrado
    dist_ult = distancias_radar[-1] #Tomamos la última distancia registrada

    lbl_min_rad.set_position((ang_min, dist_min + 6.0)) #Situamos la etiqueta 6cm encima ¡
    lbl_min_rad.set_text(f"Min: {dist_min:.1f} cm") #Escribimos la distancia mínima con 1 decimal
    lbl_min_rad.set_visible(True) #Hacemos visible la etiqueta

    lbl_ult_rad.set_position((ang_ult, dist_ult + 6.0)) #Situamos la etiqueta 6cm por encima
    lbl_ult_rad.set_text(f"Últ: {dist_ult:.1f} cm") #Escribimos la última distancia con 1 decimal
    lbl_ult_rad.set_visible(True) #Hacemos visible la etiqueta

def calcular_angulos_camara_satelite():
    """Calcula (elev, azim) en grados para mantener la cámara 3D siempre centrada sobre el satélite."""
    if not orbita_x or not orbita_y: #Si no hay posiciones en X o Y
        return 25.0, 45.0 #Devolvemos unas coordenadas predeterminadas
    x = orbita_x[-1] #Tomamos la última coordenada X
    y = orbita_y[-1] #Tomamos la última coordenada Y
    z = orbita_z[-1] if orbita_z else 0.0 #Tomamos la última coordenada Z, sino hay, cogemos 0.0
    azim = math.degrees(math.atan2(y, x)) #Calculamos el Azimut en el plano XY y lo pasamos a radianes
    r_xy = math.hypot(x, y) #Calculamos la distancia horizontal en el plano XY
    elev = math.degrees(math.atan2(z, r_xy)) + 20.0 #Calculamos el ángulo vertical respecto XY y sumamos 20º
    return elev, azim #Retornamos la elevación y el azimut en grados

def refrescar_ventanas_ampliadas():
    """Sincroniza en tiempo real cualquier gráfica abierta en ventana Toplevel."""
    for tipo, info in list(ventanas_ampliadas.items()):
        if not info["win"].winfo_exists(): #Comprueba si la ventana Tkinter sigue existiendo
            del ventanas_ampliadas[tipo]
            continue #Pasamos

        if tipo == "TH": #Si es la gráfica de humedades y temperaturas
            info["l_temp"].set_data(eje_x, temperaturas) #Actualiza la serie de temperatura en la ventana ampliada
            info["l_hum"].set_data(eje_x, humedad) #Actualiza la serie de humedad en la ventana ampliada
            info["l_med"].set_data(eje_x_med, medias_temp) #Actualiza la curva de media de temperatura
            valid_x = [x for x in eje_x if x is not None] #Extrae las marcas de tiempo válidas
            if valid_x: #Si existe al menos una coordenada válida
                t_act = valid_x[-1] 
                info["ax"].set_xlim(max(0, t_act - 15), max(20, t_act + 5)) #Desplazamos la ventana horizontal 
            info["ax"].set_ylim(0, 100) #Fija el rsngo vertical de 0 a 100
            actualizar_etiquetas_th(info["ax"], info["lbl_max"], info["lbl_min"], info["lbl_ult"]) #Recalcula la posición de las etiquetas de Máx, Mín y Último
            info["canvas"].draw_idle() #Redibujamos

        elif tipo == "RADAR": #Si la gráfica ampliada es la del radar
            info["puntos"].set_data(angulos_radar, distancias_radar) #Actualiza los puntos detectados
            if angulos_radar and distancias_radar: #Si hay lecturas disponibles
                max_r = max(100, max(distancias_radar) + 15) #Calcula el radio máximo
                info["barrido"].set_data([0, angulos_radar[-1]], [0, max_r]) #Dibuja la línea de barrido desde el centro hasta el último ángulo y radio máximo
                info["ax"].set_ylim(0, max_r) #Ajustamos el límite de radio máximo
            if angulo_guia_manual is not None: #Si el usuario fijó el ángulo
                max_r = info["ax"].get_ylim()[1]
                info["guia"].set_data([0, math.radians(angulo_guia_manual)], [0, max_r]) #Traza la línea guía convirtiendo grados a radianes
            else:
                info["guia"].set_data([], []) #Oculta la línea guía
            actualizar_etiquetas_radar(info["lbl_min"], info["lbl_ult"]) #Actualiza las etiquetas de distancia mínima y última
            info["canvas"].draw_idle() #Redibujamos

        elif tipo == "ORBITA": #Si la gráfica ampliada es la de la órbita
            info["l_orb"].set_data_3d(orbita_x, orbita_y, orbita_z) #Actualiza la trayectoria de la órbita
            if orbita_x and orbita_y:
                info["p_sat"].set_data_3d([orbita_x[-1]], [orbita_y[-1]], [orbita_z[-1]]) #Mueve el marcador del satélite a su úlyima coordenada
            else: #Si no hay coordenadas orbitales
                info["p_sat"].set_data_3d([], [], []) #Ocultamos el marcador der satélite
            info["canvas"].draw_idle()

# ============================================================================
# PROCESAMIENTO DE COLA SERIE EN HILO PRINCIPAL DE TKINTER
# ============================================================================
def procesar_cola_serie():
    global tiempo_inicio, modo_track_activo, contador_fallos_dist, ultimo_popup_dist

    if not sesion_ui_activa: #Si se cerró sesión o la interfaz no está activa
        return #salimos

    hubo_cambios_graficas = False #Nos permite saber si al menos una gráfica recibió datos nuevos

    if buffer_descarga_bb and (time.time() - buffer_descarga_bb.get('_ts', 0) > 25.0):
        datos_parciales = {k: v for k, v in buffer_descarga_bb.items() if k != '_ts'}
        datos_parciales.setdefault('BB_TH', 'Sin datos (timeout BB_TH)')
        datos_parciales.setdefault('BB_T10', 'Sin datos (timeout BB_T10)')
        datos_parciales.setdefault('BB_RAD', 'Sin datos (timeout BB_RAD)')
        guardar_caja_negra_txt(datos_parciales)
        buffer_descarga_bb.clear()

    while not cola_recepcion_serie.empty(): #Procesamos los mensajes pendientes
        raw_linea = cola_recepcion_serie.get_nowait() #Extraemos la línea cruda
        print(f"[RX TIERRA RAW] {raw_linea}", flush=True)
        linea = verificar_y_extraer(raw_linea) #Comprobamos el checksum
        if linea is None: #Si falló el checksum
            print(f"Mensaje corrupto descartado: {raw_linea}") #Informamos del descarte
            registrar_evento("Alarma", f"Mensaje corrupto descartado por Checksum: {raw_linea}") #Registramos el evento
            continue

        try:
            trozos = linea.split(':') #Separamos el mensaje usando ':' como separador
            codigo = trozos[0] #El primer trozo (codigo) nos indica qué tipo de mensaje se recibe

            # CÓDIGO 9: Heartbeat
            if codigo == '9': #Si el código es "9"
                parpadear_heartbeat() #Hacemos "latir" el corazón
                actualizar_indicador(lbl_estado_com, "Com: OK", COLOR_OK) #Marcamos la comunicación como correcta
                continue

            if codigo not in ('88', '99'): #Para códigos distintos de "88" o "99"
                actualizar_indicador(lbl_estado_com, "Com: OK", COLOR_OK) #Confirmamos la comunicación activa

            # VOLCADO DE CAJA NEGRA (BB_TH, BB_T10, BB_RAD)
            # VOLCADO DE CAJA NEGRA (BB_TH, BB_T10, BB_RAD)
            # VOLCADO DE CAJA NEGRA (BB_TH, BB_T10, BB_RAD)
            if codigo == 'BB_TH':
                buffer_descarga_bb['BB_TH'] = linea[6:]
                buffer_descarga_bb['_ts'] = time.time()
                continue
            elif codigo == 'BB_T10':
                buffer_descarga_bb['BB_T10'] = linea[7:]
                buffer_descarga_bb['_ts'] = time.time()
                continue
            elif codigo == 'BB_RAD':
                buffer_descarga_bb['BB_RAD'] = linea[7:]
                buffer_descarga_bb['_ts'] = time.time()
                if all(k in buffer_descarga_bb for k in ('BB_TH', 'BB_T10', 'BB_RAD')):
                    datos_limpios = {k: v for k, v in buffer_descarga_bb.items() if k != '_ts'}
                    guardar_caja_negra_txt(datos_limpios)
                    buffer_descarga_bb.clear()
                continue
            # CÓDIGO 1: Temperatura y Humedad -> "1:temp:hum"
            if codigo == '1' and len(trozos) >= 3 and not sistema_pausado and not th_pausado:
                if tiempo_inicio is None:
                    tiempo_inicio = time.time() #Guardamos el instante de inicio
                t_actual = round(time.time() - tiempo_inicio, 1) #Calculamos el tiempo transcurrido 

                temp_valor = float(trozos[1]) #Cogemos la temperatura
                hum_valor = float(trozos[2])  #Cogemos la humedad

                eje_x.append(t_actual) #Añadimos el instante actual al eje
                temperaturas.append(temp_valor) #Añadimos la temperatura al historial
                humedad.append(hum_valor) #Añadimos la humedad al historial
                actualizar_indicador(lbl_estado_th, "T/H: OK", COLOR_OK) #Actualizamos el indicador

                if not calcular_en_satelite: #Si la media se calcula en tierra
                    media_val = calcular_media_tierra(temp_valor) #Calcula la media
                    eje_x_med.append(t_actual) #Registra el tiempo de la media
                    medias_temp.append(media_val) #Guarda la media calculada
                    comprobar_alarma_temperatura(media_val) #Evalúa si se superó el límite de 3 medias consecutivas

                linea_temp.set_data(eje_x, temperaturas)  #Actualiza la línea de temperatura en la gráfica principal
                linea_hum.set_data(eje_x, humedad)  #Actualiza la línea de humedad en la gráfica principal
                linea_med.set_data(eje_x_med, medias_temp)  #Actualiza la línea de media en la gráfica principal
                ax.set_xlim(max(0, t_actual - 15), max(20, t_actual + 5))  #Desplaza la ventana horizontal de tiempo
                ax.set_ylim(0, 100)  #Fija el rango vertical de 0 a 100
                actualizar_etiquetas_th(ax, lbl_th_max, lbl_th_min, lbl_th_ult)  #Reposiciona las etiquetas de Máx, Mín y Último
                hubo_cambios_graficas = True  #Marca que hay cambios pendientes de redibujar en las gráficas

            # CÓDIGO 4: Media enviada desde el Satélite -> "4:media"
            elif codigo == '4' and len(trozos) >= 2 and not sistema_pausado and not th_pausado: #Si el código es 4 y tiene al menos un dato y no está pausado
                if calcular_en_satelite: #Si la media se calcula en satélite
                    if tiempo_inicio is None: #Si no se ha fijado el instante de inicio
                        tiempo_inicio = time.time() #Lo fijamos
                    t_actual = round(time.time() - tiempo_inicio, 1) #Calculamos los segundos transcurridos desde el inicio
                    media_val = float(trozos[1]) #Convertimos a decimal la media

                    eje_x_med.append(t_actual) #Añadimos el instante actual al eje X
                    medias_temp.append(media_val) #Añadimos la media al historial
                    linea_med.set_data(eje_x_med, medias_temp) 
                    hubo_cambios_graficas = True #Marcamos el cambio

            # CÓDIGO 2: Distancia y Ángulo para el Radar -> "2:dist:angulo[:LOCK]"
            elif codigo == '2' and len(trozos) >= 3 and not sistema_pausado and not radar_pausado:
                #Convertimos la distacia a decimal, ángulo a radianes
                contador_fallos_dist = 0
                dist_val = float(trozos[1])
                ang_grados = float(trozos[2])
                ang_rad = math.radians(ang_grados)

                angulos_radar.append(ang_rad) #Añadimos el ángulo al historial
                distancias_radar.append(dist_val) #Añadimos la distancia al historial
                if len(angulos_radar) > 15: #Si supera el límite de 15 muestras almacenadas
                    angulos_radar.pop(0) #Eliminamos el ángulo más antigui
                    distancias_radar.pop(0) #Elimina la distancia más antigua

                if len(trozos) >= 4 and trozos[3] == "LOCK": #Si viene "LOCK"
                    actualizar_indicador(lbl_estado_radar, "Radar: LOCK", "#8B5CF6") #Mostramos el indicador
                else: #Si no hay "LOCK"
                    actualizar_indicador(lbl_estado_radar, "Radar: TRACK" if modo_track_activo else "Radar: OK", COLOR_OK)

                max_r = max(100, max(distancias_radar) + 15) #Calculamos el radio máximo del radar, mínimo 100 o la mayor distancia detectada más 15cm
                puntos_radar.set_data(angulos_radar, distancias_radar) #Actualizamos las coordenadas
                linea_barrido.set_data([0, ang_rad], [0, max_r]) #Dibujamos la linea barrido
                if angulo_guia_manual is not None: #Si hay ángulo manual
                    linea_guia_radar.set_data([0, math.radians(angulo_guia_manual)], [0, max_r]) #Traza la linea hasta el borde del radar
                ax_radar.set_ylim(0, max_r) #Ajustamos el límite radial a max_r
                actualizar_etiquetas_radar(lbl_rad_min, lbl_rad_ult) #Recalculamos y mostramos las etiquetas min y ult
                hubo_cambios_graficas = True #Marcamos que hubo cambios

            # CÓDIGO 7: Posición Orbital 3D -> "7:X:Y:Z"
            elif codigo == '7' and len(trozos) >= 4 and not sistema_pausado and not orbita_pausada:
                x_pos = float(trozos[1])  #Conviertimos la coordenada X recibida a número decimal 
                y_pos = float(trozos[2])  #Conviertimos la coordenada Y recibida a número decimal 
                z_pos = float(trozos[3])  #Conviertimos la coordenada Z recibida a número decimal 

                orbita_x.append(x_pos)  #Añadimos la nueva posición X al recorrido acumulado de la órbita
                orbita_y.append(y_pos)  #Añadimos la nueva posición Y al recorrido acumulado de la órbita
                orbita_z.append(z_pos)  #Añadimos la nueva posición Z al recorrido acumulado de la órbita
                actualizar_indicador(lbl_estado_orbita, "Órbita: OK", COLOR_OK)  #Actualizamos el indicador visual de órbita a estado OK

                linea_orbita.set_data_3d(orbita_x, orbita_y, orbita_z)  #Actualizamos la línea 3D que dibuja la trayectoria recorrida hasta ahora
                punto_satelite.set_data_3d([x_pos], [y_pos], [z_pos])  #Movemos el marcador 3D del satélite a su coordenada actual 

                # En la interfaz principal, el modelo 3D permanece siempre centrado en el satélite
                elev_seg, azim_seg = calcular_angulos_camara_satelite()  #Calculamos los ángulos (elevación, azimut) en función de la última posición del satélite
                ax_orbita.view_init(elev=elev_seg, azim=azim_seg)  #Orientamos la cámara 3D del eje principal con los ángulos calculados
                hubo_cambios_graficas = True  #Marcamos que el gráfico 3D tuvo cambios 

            # ALARMAS DESDE ARDUINO
            elif codigo == '3': #Fallo del sensor de T/H
                actualizar_indicador(lbl_estado_th, "T/H: FALLO", COLOR_FALLO)
                activar_parada_por_alarma("ALARMA: Fallo en sensor Temperatura/Humedad")
            #======================================================================================
            elif codigo == '5': #Fallo en el radar
                contador_fallos_dist += 1
                actualizar_indicador(lbl_estado_radar, "Radar: FALLO", COLOR_FALLO)
                ahora = time.time()
                if contador_fallos_dist >= 3 and (ahora - ultimo_popup_dist) > 10.0:
                    ultimo_popup_dist = ahora
                    activar_parada_por_alarma("ALARMA: Fallo en sensor de Distancia")
            #=========================================================================================
            elif codigo == '6': #Alarma media térmica
                actualizar_indicador(lbl_estado_media, "Media: ALARMA", COLOR_FALLO)
                activar_parada_por_alarma("ALARMA SATÉLITE: 3 medias consecutivas excesivas")
            elif codigo == '12': #Fallo sistema refrigeración
                actualizar_indicador(lbl_estado_fan, "Vent: FALLO", COLOR_FALLO)
                registrar_evento("Alarma", "Fallo detectado en el sistema de refrigeración")
                tituloLabel.config(text="ALARMA: Fallo en sistema de refrigeración", fg="#F87171")
                window.bell()
            elif codigo == '120': #Recuperación ventilador
                actualizar_indicador(lbl_estado_fan, "Vent: OK", COLOR_OK)
            elif codigo == '88': #Código indica el descarte de una trama corrupta del Satélite
                registrar_evento("Alarma", "Arduino Tierra descartó un mensaje corrupto del Satélite")
                tituloLabel.config(text="Aviso: Trama corrupta descartada en Tierra", fg="#FBBF24")
            elif codigo == '99': #Pérdida de comunicación con el satélite
                actualizar_indicador(lbl_estado_com, "Com: FALLO", COLOR_FALLO)
                activar_parada_por_alarma("ALARMA: Pérdida de comunicación con el Satélite")

        except Exception as e:
            print(f"Error al procesar la línea '{linea}': {e}")

    if hubo_cambios_graficas: #Redibujamos si al menos un código modificó datos de las gráficas
        canvas.draw_idle() #Redibujado
        refrescar_ventanas_ampliadas()

    if sesion_ui_activa: #Si la sesión sigue activa
        window.after(100, procesar_cola_serie)

# ============================================================================
# CONTROLES DE SUBSISTEMAS, RADAR, REFRIGERACIÓN Y CIERRE DE SESIÓN
# ============================================================================
def limpiar_estado_telemetria_local():
    """Restablece todas las listas, buffers y banderas locales a estado inicial."""
    global tiempo_inicio, sistema_pausado, th_pausado, radar_pausado, orbita_pausada, alarma_activa
    global indice_cola, total_en_cola, contador_medias_altas_tierra
    global modo_track_activo, angulo_guia_manual, ventilador_encendido

    temperaturas.clear()  #Vacíamos el historial de temperaturas
    humedad.clear()  #Vacíamos el historial de humedad 
    medias_temp.clear()  #Vacíamos el historial de medias  
    eje_x.clear()  #Vacíamos el eje temporal de lecturas T/H 
    eje_x_med.clear()  #Vacíamos el eje temporal de medias 
    angulos_radar.clear()  #Borramos los ángulos acumulados del radar 
    distancias_radar.clear()  #Borramos las distancias acumuladas del radar 
    orbita_x.clear()  #Borramos las coordenadas X de la órbita 
    orbita_y.clear()  #Borramos las coordenadas Y de la órbita 
    orbita_z.clear()  #Borramos las coordenadas Z de la órbita 
    buffer_descarga_bb.clear()  #Vacíamos el diccionario temporal donde se ensamblan los bloques de caja negra

    indice_cola = 0  #Reiniciamos el puntero de escritura del búfer circular de 10 temperaturas al índice 0
    total_en_cola = 0  #Indicamos que el búfer circular vuelve a tener 0 muestras válidas
    contador_medias_altas_tierra = 0  #Reiniciamos a 0 la racha de medias consecutivas por encima del umbral
    tiempo_inicio = None  #Borramos el instante inicial para que el próximo dato válido marque t = 0
    sistema_pausado = False  #Reactivamos el estado general del sistema 
    th_pausado = False  #Reactivamos el subsistema de temperatura y humedad
    radar_pausado = False  #Reactivamos el subsistema de radar
    orbita_pausada = False  #Reactivamos el subsistema de órbita
    alarma_activa = False  #Limpiamos el estado de alarma activa 
    modo_track_activo = False  #Desactivamos el modo de seguimiento automático del radar
    angulo_guia_manual = None  #Eliminamos cualquier línea guía manual 
    ventilador_encendido = False  #Marcamos el ventilador/refrigeración como apagado 

    while not cola_recepcion_serie.empty():  #Drenamos cualquier trama serie que haya quedado pendiente en la cola
        try:  
            cola_recepcion_serie.get_nowait()  #Descartamos un mensaje acumulado para no arrastrar datos viejos 
        except Exception:  
            break  #Salimos del bucle de limpieza de forma segura

def actualizar_botones_subsistemas():
    """Actualiza el texto y color de los botones alternables Parar/Reanudar."""
    if th_pausado: #Si el subsistema de T/H está pausado
        BButtonTH.config(text="Reanudar T/H", bg=COLOR_OK) #Ofrecemos reanudar
    else: #Si está activo
        BButtonTH.config(text="Parar T/H", bg=COLOR_FALLO) #Ofrecemos detenerlo

    if radar_pausado: #Si el subsistema del radar está pausado
        BButtonRadar.config(text="Reanudar Radar", bg=COLOR_OK) #Ofrecemos reanudar
    else:
        BButtonRadar.config(text="Parar Radar", bg=COLOR_FALLO) #Ofrecemos detener

def actualizar_boton_ventilador():
    """Actualiza el botón unificado Encender/Apagar Ventilador."""
    if ventilador_encendido: #Si el ventilador está encendido
        btn_ventilador.config(text="Apagar Vent.", bg=COLOR_FALLO) #Ofrecemos apagar
    else:
        btn_ventilador.config(text="Encender Vent.", bg=COLOR_OK) #Ofrecemos encender

def leer_entero(casilla, nombre, minimo, maximo):
    texto = casilla.get().strip() #Obtenemos el texto de la casilla y eliminamos espacios sobrantes
    try:
        valor = int(texto) #Intentamos convertir el texto a número entero
    except ValueError: #Si no se pudo
        tituloLabel.config(text=f"Aviso {nombre}: '{texto}' no es entero", fg="#F87171") #Avisamos
        return None
    if valor < minimo or valor > maximo: #Si queda fuera del rango
        tituloLabel.config(text=f"Aviso {nombre}: rango {minimo}-{maximo}", fg="#F87171") #Avisamos
        return None
    return valor

def AClick():
    global tiempo_inicio
    limpiar_estado_telemetria_local()  #Vaciamos listas, búferes, colas...
    tiempo_inicio = time.time()  #Fijamos el nuevo instante t = 0 

    actualizar_botones_subsistemas()  #Sincronizamos los botones de T/H y Radar con su estado no pausado
    actualizar_boton_ventilador()  #Sincronizamos el botón del ventilador con el estado apagado inicial
    btn_track.config(bg="#0284C7", text="Track")  #Restablecemos el aspecto visual por defecto del botón de seguimiento 

    linea_temp.set_data([], [])  #Vaciamos la curva de temperatura en la gráfica principal
    linea_hum.set_data([], [])  #Vaciamos la curva de humedad en la gráfica principal
    linea_med.set_data([], [])  #Vaciamos la curva de media de temperatura en la gráfica principal
    puntos_radar.set_data([], [])  #Borramos los puntos detectados en el gráfico del radar
    linea_barrido.set_data([], [])  #Ocultamos la línea de barrido del radar
    linea_guia_radar.set_data([], [])  #Ocultamos la línea guía manual del radar
    linea_orbita.set_data_3d([], [], [])  #Vaciamos la trayectoria 3D de la órbita
    punto_satelite.set_data_3d([], [], [])  #Vaciamos el marcador 3D del satélite
    ax_orbita.view_init(elev=25, azim=45)  #Devolvemos la cámara 3D de la órbita a su orientación inicial (25° elevación, 45° azimut)

    lbl_th_max.set_visible(False)  #Ocultamos la etiqueta de temperatura máxima en la gráfica T/H
    lbl_th_min.set_visible(False)  #Ocultamos la etiqueta de temperatura mínima en la gráfica T/H
    lbl_th_ult.set_visible(False)  #Ocultamos la etiqueta del último dato en la gráfica T/H
    lbl_rad_min.set_visible(False)  #Ocultamos la etiqueta de distancia mínima en el radar
    lbl_rad_ult.set_visible(False)  #Ocultamos la etiqueta de última lectura en el radar

    ax.set_xlim(0, 20)  #Restablecemos el eje horizontal de la gráfica T/H al rango inicial de 0 a 20
    ax.set_ylim(0, 50)  #Restablecemos el eje vertical inicial de la gráfica T/H de 0 a 50
    canvas.draw_idle()  
    refrescar_ventanas_ampliadas()  #Reseteo de cualquier ventana secundaria abierta

    if mySerial and mySerial.is_open:  #Comprobamos si el puerto está actualmente abierto
        mySerial.reset_input_buffer()  
        enviar_con_checksum("Inicio")  #Enviamos el comando "Inicio" con checksum 
        registrar_evento("Comando", "Inicio / Reseteo del sistema")  #Registramos la acción en el historial de eventos
        tituloLabel.config(text="Gráfica Iniciada (Reseteada)", fg="white")  #Actualizamos el título principal 
        actualizar_indicador(lbl_estado_th, "T/H: OK", COLOR_OK)  #Marcamos el indicador de T/H como operativo
        actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK)  #Marcamos el indicador de radar como operativo
        actualizar_indicador(lbl_estado_orbita, "Órbita: OK", COLOR_OK)  #Marcamos el indicador de órbita como operativo
        actualizar_indicador(lbl_estado_media, "Media: OK", COLOR_OK)  #Marcamos el indicador de media como operativo
        actualizar_indicador(lbl_estado_fan, "Vent: AUTO", COLOR_OK)  #Indicamos que el ventilador arranca en modo automático ("Vent: AUTO")
        actualizar_indicador(lbl_estado_com, "Com: OK", COLOR_OK)  #Confirmamos que la comunicación serie está activa y lista
    else:  # Si mySerial es None o mySerial.is_open es False
        registrar_evento("Alarma", "Error: El puerto serie no está abierto al pulsar Iniciar")  #Registramos el fallo de conexión
        tituloLabel.config(text="Error: El puerto serie no está abierto", fg="#F87171")  
        actualizar_indicador(lbl_estado_com, "Com: SIN PUERTO", COLOR_FALLO)  #Marcamos el indicador de comunicación en fallo por falta de puerto

def ToggleTHClick():
    """Botón alternable Parar / Reanudar T/H."""
    global th_pausado
    if not th_pausado: #Si T/H está activo
        th_pausado = True #Lo pausamos
        if enviar_con_checksum("8:0"): #Enviamos el comando con checksum
            registrar_evento("Comando", "Parar recepción T/H (8:0)") #Anotamos en el historial de eventos
            tituloLabel.config(text="Recepción T/H Parada", fg="white")
            actualizar_indicador(lbl_estado_th, "T/H: PAUSA", COLOR_PAUSA) 
    else: #Si T/H estaba pausado
        if tiempo_inicio is not None and len(eje_x) > 0: #Si la sesión ya arrancó
            t_hueco = round(time.time() - tiempo_inicio, 1) #Calculamos el instante actual relativo al inicio de sesión
            eje_x.append(t_hueco) #Añadimos el instante al eje X
            temperaturas.append(None) #Insertamos None para que quede un hueco vacío en el gráfico
            humedad.append(None) #Insertamos None para que quede un hueco vacío en el gráfico
            if len(eje_x_med) > 0: #Si hay puntos previos en la curva de la media
                eje_x_med.append(t_hueco) #Añadimos el instante al eje X
                medias_temp.append(None) #Insertamos None para que quede un hueco vacío en el gráfico
        th_pausado = False 
        if enviar_con_checksum("8:1"): #Enviamos el comando con checksum para reanudar
            registrar_evento("Comando", "Reanudar recepción T/H (8:1)") #Registramos la reanudación en los eventos
            tituloLabel.config(text="Recepción T/H Reanudada", fg="white")
            actualizar_indicador(lbl_estado_th, "T/H: OK", COLOR_OK)
    actualizar_botones_subsistemas() 

def ToggleRadarClick():
    """Botón alternable Parar / Reanudar Radar."""
    global radar_pausado
    if not radar_pausado: #Si el radar está activo
        radar_pausado = True #Lo marcamos como pausado
        if enviar_con_checksum("4:0"): #Enviamos el comando con checksum para pausar el radar
            registrar_evento("Comando", "Parar recepción Radar (4:0)") #Registramos la orden de pausa en eventos
            tituloLabel.config(text="Recepción Radar Parada", fg="white")
            actualizar_indicador(lbl_estado_radar, "Radar: PAUSA", COLOR_PAUSA)
    else: #Si ya estaba pausado, lo reanudamos
        radar_pausado = False
        if enviar_con_checksum("4:1"): #Enviamos el comando con el checksum
            registrar_evento("Comando", "Reanudar recepción Radar (4:1)") #Registramos en eventos
            tituloLabel.config(text="Recepción Radar Reanudada", fg="white")
            actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK)
    actualizar_botones_subsistemas()

def ToggleVentiladorClick():
    """Botón unificado alternable Encender Vent. / Apagar Vent."""
    global ventilador_encendido
    if not ventilador_encendido: #Si el ventilador está apagado
        if enviar_con_checksum("11:1"): #Enviamos el comando con su checksum
            ventilador_encendido = True #>o encendemos
            actualizar_boton_ventilador() #Actualizamos el botón
            actualizar_indicador(lbl_estado_fan, "Vent: ON (MAN)", COLOR_OK)
            registrar_evento("Comando", "Ventilador encendido manualmente (11:1)") #Registramos en el historial dee eventos
            tituloLabel.config(text="Ventilador encendido manualmente (11:1)", fg="white")
    else: #Si el ventilador estaba encendido
        if enviar_con_checksum("11:0"): #Enviamos el comando con checksum
            ventilador_encendido = False #Lo apagamos
            actualizar_boton_ventilador() #Actualizamos el botón
            actualizar_indicador(lbl_estado_fan, "Vent: OFF (MAN)", COLOR_NEUTRO)
            registrar_evento("Comando", "Ventilador apagado manualmente (11:0)") #Registramos en eventos
            tituloLabel.config(text="Ventilador apagado manualmente (11:0)", fg="white")

def CClick():
    """Botón Reanudar Todo: reactiva todos los subsistemas y restablece botones a Parar (rojo)."""
    global sistema_pausado, th_pausado, radar_pausado, orbita_pausada, alarma_activa, contador_medias_altas_tierra
    if tiempo_inicio is None: #Si no se hay marca de tiempo inicial
        AClick() #Ejecutamos el inicio
        return #Salimos

    if th_pausado: #Si el subsistema T/H está en pausa
        if len(eje_x) > 0: #Si ya se registraron datos
            t_hueco = round(time.time() - tiempo_inicio, 1) #Calculamos el instante actual relativo al inicio
            eje_x.append(t_hueco) #Añaddimos a la grafica
            temperaturas.append(None) #None para generar el hueco
            humedad.append(None) #None para generar el hueco
        if len(eje_x_med) > 0: #Si habían medias registradas
            t_hueco = round(time.time() - tiempo_inicio, 1) #Calculamos el tiempo actual relativo al inicio
            eje_x_med.append(t_hueco) #Lo añadimos al eje X
            medias_temp.append(None) #None para crear el hueco

    sistema_pausado = False  #Reactivamos el estado general del sistema
    th_pausado = False  #Desactivamos la pausa del subsistema de T/H
    radar_pausado = False  #Desactivamos la pausa del subsistema de radar
    orbita_pausada = False  #Desactivamos la pausa del subsistema de órbita
    alarma_activa = False  #Desactivamos la alarma activa
    contador_medias_altas_tierra = 0  #Reiniciamos a cero el contador de medias térmicas consecutivas 

    actualizar_botones_subsistemas() 

    ok1 = enviar_con_checksum("3:3")  #Enviamos comando de reanudación general con checksum
    ok2 = enviar_con_checksum("8:1")  #Enviamos comando para reanudar T/H con checksum
    ok3 = enviar_con_checksum("4:1")  #Enviamos comando para reanudar radar con checksum
    ok4 = enviar_con_checksum("6:1")  #Enviamos comando de reanudación/activación con checksum
    if ok1 and ok2 and ok3 and ok4: #Si los comandos se enviaron bien
        registrar_evento("Comando", "Reanudar Todo (3:3, 8:1, 4:1, 6:1)") #Registramos la acción en eventos
        tituloLabel.config(text="Todos los subsistemas reanudados", fg="white") #Actualizamos el título
        actualizar_indicador(lbl_estado_th, "T/H: OK", COLOR_OK) #Marcamos T/H como ok
        actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK) #Marcamos radar como ok
        actualizar_indicador(lbl_estado_orbita, "Órbita: OK", COLOR_OK) #Marcamos Órbita como ok
        actualizar_indicador(lbl_estado_media, "Media: OK", COLOR_OK) #Marcamos media como ok

def fijar_periodo_th():
    ms = leer_entero(entrada_periodo_th, "Periodo T/H", 500, 60000) #Leemos el nuevo periodo
    if ms is not None and enviar_con_checksum(f"1:{ms}"): #Si los datos son válidos
        registrar_evento("Comando", f"Periodo T/H fijado a {ms} ms (1:{ms})") #Registramos el cambio de periodo en eventos
        tituloLabel.config(text=f"Periodo T/H: {ms} ms", fg="white") #Informamos

def fijar_periodo_dist():
    ms = leer_entero(entrada_periodo_dist, "Periodo Dist.", 200, 30000) #Leemos el nuevo periodo del sensor distancia
    if ms is not None and enviar_con_checksum(f"5:{ms}"): #Si los datos son válidos
        registrar_evento("Comando", f"Periodo Distancia fijado a {ms} ms (5:{ms})") #Registramos el cambio de periodo en eventos
        tituloLabel.config(text=f"Periodo Distancia: {ms} ms", fg="white") #Informamos

def fijar_periodo_orbita():
    ms = leer_entero(entrada_periodo_orbita, "Periodo Órbita", 200, 30000) #Leemos el nuevo periodo
    if ms is not None and enviar_con_checksum(f"7:{ms}"): #Si los datos son válidos
        registrar_evento("Comando", f"Periodo Órbita fijado a {ms} ms (7:{ms})") #Registramos el cambio en eventos
        tituloLabel.config(text=f"Periodo Órbita: {ms} ms", fg="white") #Informamos

def ordenar_posicion_servo(grados, origen="Manual"):
    global modo_track_activo, angulo_guia_manual
    grados = max(0, min(180, int(grados))) #Acotamos el ángulo en un intervalo de entr 0 y 180 grados
    modo_track_activo = False #Desactivamos el modo trackeo
    angulo_guia_manual = grados #Guardamos el ángulo para que se mantenga dibujado
    btn_track.config(bg="#0284C7", text="Track") #Restablecemos el aspecto visual del botón

    max_r = ax_radar.get_ylim()[1] #Obtenemos el radio máximo del gráfico
    linea_guia_radar.set_data([0, math.radians(grados)], [0, max_r]) #Dibujamos la linea guia desde el centro hasta el angulo 
    canvas.draw_idle()
    refrescar_ventanas_ampliadas()

    if enviar_con_checksum(f"2:{grados}"): #Envia el comando con checksum al arduino
        registrar_evento("Comando", f"Servo fijado a {grados}° ({origen}) (2:{grados})") #Registra la acción en eventos
        tituloLabel.config(text=f"Radar fijo en {grados}° ({origen})", fg="white")
        actualizar_indicador(lbl_estado_radar, f"Radar: {grados}°", COLOR_OK)

def fijar_angulo_servo():
    grados = leer_entero(entrada_angulo, "Ángulo Servo", 0, 180) #Validamos que el ángulo sea un entero entre 0 y 180
    if grados is not None: #Si es válido
        ordenar_posicion_servo(grados, origen="Entrada") #Movemos el servo, dibujamos la linea guia y mandamos los grados con su checksum

def activar_barrido_servo():
    global modo_track_activo, angulo_guia_manual
    modo_track_activo = False #Apagamos el trackeo
    angulo_guia_manual = None #Borramos el ángulo fijo anterior
    btn_track.config(bg="#0284C7", text="Track") #Devolvemos a su aspecto original el botón "track"
    linea_guia_radar.set_data([], []) 
    canvas.draw_idle() #Redibujamos 
    refrescar_ventanas_ampliadas() #Sincronizamos los cambios con las ventanas abiertas

    if enviar_con_checksum("2:AUTO"): #Pedimos que vuelva el modo barrido automático
        registrar_evento("Comando", "Radar en modo barrido (2:AUTO)") #Guardamos en eventos
        tituloLabel.config(text="Radar en modo barrido automático", fg="white") #Actualizamos el mensaje informativo
        actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK) #Marcamos el radar como operativo

def activar_track_servo():
    global modo_track_activo, angulo_guia_manual
    modo_track_activo = True #Activamos el modo trackeo
    angulo_guia_manual = None #Borramos cualquier ángulo guia previo
    btn_track.config(bg="#8B5CF6", text="Track ON") #Cambiamos el aspecto del botón
    linea_guia_radar.set_data([], []) #Ocultamos la línea amarilla manual
    canvas.draw_idle() #Redibujamos
    refrescar_ventanas_ampliadas() #Sincronizamos los cambios con las ventanas ampliadas

    if enviar_con_checksum("2:TRACK"): #Pedimos la activación del modo track
        registrar_evento("Comando", "Radar en modo Target Lock (2:TRACK)") #Guardamos en eventos
        tituloLabel.config(text="Radar en modo Seguimiento (Target Lock < 10 cm)", fg="#C4B5FD") #Informamos en la cabecera
        actualizar_indicador(lbl_estado_radar, "Radar: TRACK", "#8B5CF6") #ambiamos el aspecto del botón

def toggle_distancia(estado):
    global radar_pausado
    cmd = f"4:{estado}"
    if enviar_con_checksum(cmd): #Si el envio no falló
        radar_pausado = (estado == 0) #Marcamos como pausado si el estado es 0 (4:0) o activo si es 1
        actualizar_botones_subsistemas() #Sincronizamos los botones
        txt = "Reanudada" if estado == 1 else "Pausada" #Según el estado, escribimos el texto
        registrar_evento("Comando", f"Distancia {txt} ({cmd})") #Guardamos el evento
        tituloLabel.config(text=f"Distancia {txt}", fg="white") #Mostramos en el título el cambio
        if estado == 0: #Si la distancia se pausó
            actualizar_indicador(lbl_estado_radar, "Radar: PAUSA", COLOR_PAUSA) #Actualizamos el indicador y cambiamos el color
        else:
            actualizar_indicador(lbl_estado_radar, "Radar: OK", COLOR_OK) #Actualizamos el indicador y cambiamos el color

def toggle_orbita(estado):
    global orbita_pausada
    cmd = f"6:{estado}" #Construimos el comando
    if enviar_con_checksum(cmd): #Si se pudo enviar correctamente
        orbita_pausada = (estado == 0) #Si el estado es 0, lo pausamos
        txt = "Reanudada" if estado == 1 else "Pausada" #Según el estado, escribimos el texto correspondiente
        registrar_evento("Comando", f"Órbita {txt} ({cmd})") #Registramos el evento
        tituloLabel.config(text=f"Órbita {txt}", fg="white") ##Reflejamos el estado en a cabecera
        if estado == 0: #Si está pausado
            actualizar_indicador(lbl_estado_orbita, "Órbita: PAUSA", COLOR_PAUSA) #Actualizamos el indicador y cambiamos el color
        else:
            actualizar_indicador(lbl_estado_orbita, "Órbita: OK", COLOR_OK) #Actualizamos el indicador y cambiamos el color

def simular_error_cs():
    if enviar_con_checksum("Corromper"): #Enviamos la orden para provocar el erroe
        registrar_evento("Comando", "Simulación de error Checksum solicitada (Corromper)") #Registramos el evento
        tituloLabel.config(text="Enviada orden de simular corrupción CS", fg="#FBBF24") #Avisamos en la cabecera

def MediaSateliteClick():
    global calcular_en_satelite
    calcular_en_satelite = True #Si las medias se calculan en el satélite
    if enviar_con_checksum("10:1"): #Enviamos el comando parar activar el cálculo en el satélite
        registrar_evento("Comando", "Cálculo de media cambiado a Satélite (10:1)") #Registramos el evento
        tituloLabel.config(text="Modo Media: Satélite (10:1)", fg="white") #Avisamos en la cabecera

def MediaTierraClick():
    global calcular_en_satelite
    calcular_en_satelite = False #Indicamos que la media se calculará en tierra
    if enviar_con_checksum("10:0"): #Enviamos el comando para poder calcular en tierra
        registrar_evento("Comando", "Cálculo de media cambiado a Tierra (10:0)") #Guardamos en eventos
        tituloLabel.config(text="Modo Media: Tierra (10:0)", fg="white") #Informamos en el título

def enviar_max_temp():
    valor = entrada_max_temp.get().strip() #Leemos el límite escrito en la caja y eliminamos espacios sobrantes
    if valor and enviar_con_checksum(f"MaxTemp:{valor}"): #Si hay texto, enviamos el umbral con su checksum
        registrar_evento("Comando", f"Nuevo límite Tª máxima: {valor}°C") #Registramos el evento
        tituloLabel.config(text=f"Límite Tª Alarma: {valor}°C", fg="white") #Avisamos en la cabecera

def cerrar_sesion_usuario():
    """Devuelve el satélite al estado inicial (3:2 / reposo), limpia la telemetría y regresa al inicio de sesión."""
    global sesion_ui_activa
    usr = obtener_usuario_actual() #Guardamos el usuario antes de cerrar la sesión

    if mySerial and mySerial.is_open: #Si hay puerto serie
        enviar_con_checksum("3:2") #Pausamos
        enviar_con_checksum("2:AUTO") #Radar al barrido automático
        enviar_con_checksum("11:0") #Apagamos el ventilador

    registrar_evento("Sesión", f"Cierre de sesión por '{usr}' (satélite devuelto a estado inicial)", usuario_forzado=usr) #Registramos el cierre en eventos

    for tipo, info in list(ventanas_ampliadas.items()):
        try:
            if info["win"].winfo_exists(): #Comprobamos si la ventana secundaria existe
                info["win"].destroy() #Cerramos la ventana ampliada
        except Exception:
            pass
    ventanas_ampliadas.clear() #Limpiamos el registro de ventanas abiertas

    limpiar_estado_telemetria_local() #Vaciamos listas,contadores,colas...
    SESION_ACTUAL["usuario"] = None #Borramos el usuario activo
    SESION_ACTUAL["es_admin"] = False #Quitamos permisos de admin
    SESION_ACTUAL["es_superadmin"] = False #Quitamos permisos de superadmin

    sesion_ui_activa = False
    window.quit() #Detenemos el loop principal de la ventana actual
    window.destroy() #Destruimos la ventana principal

def salir_aplicacion_completa():
    """Cierra completamente el programa al pulsar la 'X' de la ventana."""
    global hilo_serie_activo, sesion_ui_activa, cerrar_app_definitivo
    cerrar_app_definitivo = True
    sesion_ui_activa = False
    hilo_serie_activo = False #Pedimos salir del bucle
    usr = obtener_usuario_actual()

    try:
        if mySerial and mySerial.is_open: #Si el puerto sigue abierto
            enviar_con_checksum("3:2") #Enviamos orden de parar
            time.sleep(0.05) #Pequeña espera
            mySerial.close() #Cerramos el COM
    except Exception as e: #Si hubo algún error durante el proceso
        print(f"Error al cerrar el puerto serie: {e}") #Avisamos

    if usr != "Desconocido":
        registrar_evento("Sesión", f"Cierre total de la aplicación por '{usr}'", usuario_forzado=usr) #Guardamos el evento
    window.quit() #Salimos del loop principal
    window.destroy() #Destruimos la ventana principal

# ============================================================================
# AMPLIACIÓN DE GRÁFICOS EN VENTANA SECUNDARIA 
# ============================================================================
def abrir_grafico_ampliado(tipo):
    if tipo in ventanas_ampliadas and ventanas_ampliadas[tipo]["win"].winfo_exists(): #Comprobamos si ya hay una ventana abierta
        ventanas_ampliadas[tipo]["win"].lift() #La llevamos al frente
        return

    win_amp = Toplevel(window) #Creamos la ventana secundaria
    win_amp.configure(bg=COLOR_FONDO) #Ponemos el color de fondo
    win_amp.geometry("960x640") #Fijamos el tamaño de la ventana ampliada

    titulos = { #Títulos según el tipo de gráfico
        "TH": "Vista Ampliada - Evolución Temperatura, Humedad y Media",
        "RADAR": "Vista Ampliada - Radar Ultrasonidos (Clic para apuntar servo)",
        "ORBITA": "Vista Ampliada 3D - Órbita Ecuatorial (Arrastra con clic para rotar)"
    }
    win_amp.title(titulos.get(tipo, "Gráfico Ampliado")) #Titulo de la ventana

    frame_top_amp = Frame(win_amp, bg=COLOR_FONDO) #Encabezado de la ventana
    frame_top_amp.pack(fill=X, padx=10, pady=(8, 0)) #Ajustamos las dimensiones
    Label(frame_top_amp, text=titulos.get(tipo, ""), font=("Arial", 10, "bold"), bg=COLOR_FONDO, fg="white").pack(side=LEFT) #Mostramos el título en la parte superior

    fig_amp = Figure(figsize=(9.2, 5.1), dpi=100, facecolor=COLOR_FONDO)
    info_amp = {"win": win_amp, "fig": fig_amp}

    if tipo == "TH": #Si la ventana ampliada es de T/H
        ax_amp = fig_amp.add_subplot(111, facecolor=COLOR_GRAFICA_INTERIOR) #Eje 2D con el color de fondo predeterminado
        l_t, = ax_amp.plot(eje_x, temperaturas, color='#F87171', marker='o', label='Temp') #Curva de temperatura
        l_h, = ax_amp.plot(eje_x, humedad, color='#38BDF8', marker='o', label='Hum') #Curva de humedad
        l_m, = ax_amp.plot(eje_x_med, medias_temp, color='#4ADE80', marker='s', linestyle='--', label='Media (10)') #Curva de medias
        ax_amp.set_title("Evolución Tª, Humedad y Media", fontsize=12, color='white') #Título del gráfico
        ax_amp.set_xlabel("Tiempo (s)", color='white') #Título del eje X
        ax_amp.set_ylabel("Valor", color='white') #Título del eje Y
        ax_amp.tick_params(colors='white') #Números y parámetros de color blanco
        for sp in ax_amp.spines.values(): #Recorremos los bordes
            sp.set_color('#475569') #Color bordes
        ax_amp.legend(loc='upper left', fontsize=9, facecolor=COLOR_FONDO, edgecolor='#475569', labelcolor='white') #Configuramos la leyenda
        ax_amp.grid(True, color='#334155', linestyle='--', alpha=0.7) #Rejilla de fondo

        lbl_max = ax_amp.text(0, 0, "", fontsize=8, color='white', fontweight='bold', ha='center',
                                bbox=dict(boxstyle='round,pad=0.2', facecolor='#DC2626', alpha=0.75, edgecolor='none'), visible=False) #Etiqueta temperatura máxima
        lbl_min = ax_amp.text(0, 0, "", fontsize=8, color='white', fontweight='bold', ha='center',
                                bbox=dict(boxstyle='round,pad=0.2', facecolor='#16A34A', alpha=0.75, edgecolor='none'), visible=False) #Etiqueta temperatura mínima
        lbl_ult = ax_amp.text(0, 0, "", fontsize=8, color='black', fontweight='bold', ha='center',
                                bbox=dict(boxstyle='round,pad=0.2', facecolor='#FACC15', alpha=0.80, edgecolor='none'), visible=False) #Etiqueta última temperatura leída

        info_amp.update({"ax": ax_amp, "l_temp": l_t, "l_hum": l_h, "l_med": l_m,
                         "lbl_max": lbl_max, "lbl_min": lbl_min, "lbl_ult": lbl_ult}) #Guardamos los ejes,lineas y etiquetas

    elif tipo == "RADAR": #Si la ventana ampliada es la del radar
        ax_amp = fig_amp.add_subplot(111, projection='polar', facecolor=COLOR_GRAFICA_INTERIOR) #Creamos un eje polar para el radar
        ax_amp.set_thetamin(0) #Angulo mínimo
        ax_amp.set_thetamax(180) #Ángulo máximo
        ax_amp.set_title("Radar Ultrasonidos (Clic en el semicírculo para apuntar)", fontsize=12, color='white') #Título de la ventana ampliada
        ax_amp.tick_params(colors='white') #Coloreamos los parámetros en blanco
        ax_amp.spines['polar'].set_color('#475569')
        ax_amp.grid(True, color='#334155', linestyle='--', alpha=0.7)

        pts, = ax_amp.plot(angulos_radar, distancias_radar, 'ro', markersize=7, label='Objeto') #Puntos de detección
        bar, = ax_amp.plot([], [], '#4ADE80', linewidth=1.8, label='Haz') #Línea para el barrido
        guia, = ax_amp.plot([], [], '#FACC15', linestyle='--', linewidth=1.8, label='Objetivo Manual') #Línea para el ángulo fijado

        lbl_min = ax_amp.text(0, 0, "", fontsize=8, color='white', fontweight='bold', ha='center',
                                bbox=dict(boxstyle='round,pad=0.2', facecolor='#DC2626', alpha=0.75, edgecolor='none'), visible=False) #Etiqueta para la distancia mínima
        lbl_ult = ax_amp.text(0, 0, "", fontsize=8, color='black', fontweight='bold', ha='center',
                                bbox=dict(boxstyle='round,pad=0.2', facecolor='#FACC15', alpha=0.80, edgecolor='none'), visible=False) #Etiqueta para la última distancia detectada

        def on_click_radar_amp(event):
            if event.inaxes == ax_amp and event.xdata is not None: #Comprobamos que se hizo clic en el eje polar
                grados = round(math.degrees(event.xdata)) #Convertimos el ángulo en radianes
                if 0 <= grados <= 180: #Limitamos el apuntado ente 0 y 180 grados
                    entrada_angulo.delete(0, tk.END) #Limpiamos el ángulo de la ventana principal
                    entrada_angulo.insert(0, str(grados)) #Reflejamos el ángulo clicado
                    ordenar_posicion_servo(grados, origen="Clic Radar Ampliado") #Movemos el servo

        fig_amp.canvas.mpl_connect('button_press_event', on_click_radar_amp)
        info_amp.update({"ax": ax_amp, "puntos": pts, "barrido": bar, "guia": guia,
                         "lbl_min": lbl_min, "lbl_ult": lbl_ult})

    elif tipo == "ORBITA": #Si la gráfica ampliada es la de la órbita
        ax_amp = fig_amp.add_subplot(111, projection='3d', facecolor=COLOR_GRAFICA_INTERIOR) #Creamos el eje 3D
        ax_amp.plot_surface(
            ESFERA_X, ESFERA_Y, ESFERA_Z,
            facecolors=ESFERA_COLORES,
            rstride=1, cstride=1,
            linewidth=0, antialiased=False, shade=False, zorder=1
        ) #Dibujamos la Tierra
        l_orb, = ax_amp.plot(orbita_x, orbita_y, orbita_z, color='#38BDF8', linestyle='--', linewidth=1.6, label='Trayectoria', zorder=2) #Trazamos el recorrido del satélite
        p_sat, = ax_amp.plot([], [], [], 'ro', markersize=8, label='Satélite', zorder=3) #Punto rojo que representa el satélite

        lim = 7.5e6
        ax_amp.set_xlim(-lim, lim) #Fijamos los límites del eje X
        ax_amp.set_ylim(-lim, lim) #Fijamos los límites del eje Y
        ax_amp.set_zlim(-lim, lim) #Fijamos los límites del eje Z
        ax_amp.set_box_aspect([1, 1, 1]) #Mantenemos proporciones cúbicas
        ax_amp.set_xlabel("X (m)", color='white', fontsize=8) #Etiqueta del eje X
        ax_amp.set_ylabel("Y (m)", color='white', fontsize=8) #Etiqueta del eje Y
        ax_amp.set_zlabel("Z (m)", color='white', fontsize=8) #Etiqueta del eje Z
        ax_amp.tick_params(colors='white', labelsize=7) #Marcas de los ejes en blanco
        ax_amp.xaxis.pane.fill = False #Hacemos transparentes los planos de fondo de los ejes
        ax_amp.yaxis.pane.fill = False
        ax_amp.zaxis.pane.fill = False
        ax_amp.legend(loc='upper left', fontsize=9, facecolor=COLOR_FONDO, edgecolor='#475569', labelcolor='white') #Leyenda

        elev_init, azim_init = calcular_angulos_camara_satelite() #Calculamos la orientación inicial
        ax_amp.view_init(elev=elev_init, azim=azim_init) #Aplicamos la elevación y el azimut

        def centrar_vista_3d():
            el, az = calcular_angulos_camara_satelite() #Recalculamos la posición según la última posición
            ax_amp.view_init(elev=el, azim=az) #Reorientamos
            canvas_amp.draw_idle() #Redibujamos

        Button(frame_top_amp, text="Centrar Vista", bg="#0284C7", fg="white", font=("Arial", 9, "bold"),
               padx=10, pady=2, command=centrar_vista_3d).pack(side=RIGHT) #Botón de la cabbecera que centra la órbita

        info_amp.update({"ax": ax_amp, "l_orb": l_orb, "p_sat": p_sat}) #Guardamos las referencias

    fig_amp.tight_layout(pad=1.5)
    canvas_amp = FigureCanvasTkAgg(fig_amp, master=win_amp)
    canvas_amp.get_tk_widget().pack(fill=BOTH, expand=True, padx=10, pady=(6, 5))
    info_amp["canvas"] = canvas_amp #Guardamos el canvas para que refrescar_ventanas_ampliadas() pueda redibujarlo

    # Solo en el gráfico ampliado se permite rotar arrastrando con el clic
    if tipo == "ORBITA":
        ax_amp.mouse_init()

    def minimizar_ventana():
        if tipo in ventanas_ampliadas: #Comprobamos que siga existiendo la entrada
            del ventanas_ampliadas[tipo]
        win_amp.destroy() #Destruye la ventana
        window.lift() #Trae al frente la ventana principal

    win_amp.protocol("WM_DELETE_WINDOW", minimizar_ventana) #Si pulsamos X ejecutamos minimizar_ventana()
    Button(win_amp, text="Minimizar", bg="#2563EB", fg="white", font=("Arial", 10, "bold"),
           pady=6, command=minimizar_ventana).pack(fill=X, padx=10, pady=(0, 10)) #Botón para cerrar la ampliación

    ventanas_ampliadas[tipo] = info_amp #Registra la ventana creada
    refrescar_ventanas_ampliadas() #Dibujamos con los datos que había guardados

# ============================================================================
# PANTALLA DE INICIO DE SESIÓN, REGISTRO Y ADMINISTRADOR
# ============================================================================
def ejecutar_pantalla_acceso():
    acceso_exitoso = {"ok": False} #Guarda el resultado del login

    login_win = Tk() #Creación de una ventana intependiente
    login_win.title("Control Satelital - Autenticación de Operadores") #T´´itulo de la ventana
    login_win.geometry("580x450") #Dimensiones
    login_win.configure(bg=COLOR_FONDO) #Color de fondo
    login_win.resizable(False, False) #No es posible la redimensión

    estilo = ttk.Style() #Gestor de estilos
    estilo.theme_use('clam') #Tema
    estilo.configure("TNotebook", background=COLOR_FONDO, borderwidth=0) #Fondo del contenedor de pestañas
    estilo.configure("TNotebook.Tab", background="#1E293B", foreground="white", padding=[12, 6], font=("Arial", 9, "bold")) #Estilo de las pestañas inactivas
    estilo.map("TNotebook.Tab", background=[("selected", "#2563EB")]) #Fondo a zul cuando la ventana está seleccionada

    Label(login_win, text="ESTACIÓN TERRENA - ACCESO AL SISTEMA", font=("Courier", 12, "bold"),
          bg=COLOR_FONDO, fg="white").pack(pady=(12, 8)) #Encabezado superior

    notebook = ttk.Notebook(login_win) #Widget de pestañas
    notebook.pack(fill=BOTH, expand=True, padx=16, pady=(0, 14)) #Dimensiones

    # ------------------------------------------------------------------------
    # PESTAÑA 1: INICIO DE SESIÓN (+ CAMBIAR CONTRASEÑA)
    # ------------------------------------------------------------------------
    tab_login = Frame(notebook, bg="#1E293B") #Pestaña
    notebook.add(tab_login, text="Inicio de Sesión")

    frame_form_login = Frame(tab_login, bg="#1E293B") #Contenedor
    frame_form_login.pack(fill=BOTH, expand=True, padx=30, pady=20) #Dimensiones

    def mostrar_vista_login():
        for w in frame_form_login.winfo_children(): #Recorre los widgets
            w.destroy() #Los va eliminando

        Label(frame_form_login, text="Iniciar Sesión", font=("Arial", 12, "bold"), bg="#1E293B", fg="white").pack(pady=(0, 15)) #Título de la pestaña

        Label(frame_form_login, text="Nombre de usuario:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w") #Etiqueta de entrar el usuario
        ent_usr = Entry(frame_form_login, font=("Arial", 10)) #Caja para escribir el usuario
        ent_usr.pack(fill=X, pady=(2, 10)) #Dimensiones (lo estiramos a lo ancho)

        Label(frame_form_login, text="Contraseña:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w") #Etiqueta de entrar la contraseña
        ent_pwd = Entry(frame_form_login, font=("Arial", 10), show="*") #Caja donde se escribe la contraseña
        ent_pwd.pack(fill=X, pady=(2, 14)) #Dimensiones (lo estiramos a lo ancho)

        def hacer_login():
            u = ent_usr.get().strip() #Leemos el usuario
            p = ent_pwd.get().strip() #Leemos la contraseña
            if not u or not p: #Si falta alf¡guno de los campos
                messagebox.showwarning("Campos vacíos", "Introduce usuario y contraseña.", parent=login_win) #Avisamos
                return #Salimos

            usuarios = cargar_usuarios() #Cargamos la base de usuarios guardados en json
            if u == "Admin" and p == "Grupo_4": #Si el usuario es admin
                SESION_ACTUAL["usuario"] = "Admin" #Guardamos el nombre del operador
                SESION_ACTUAL["es_admin"] = True #Concedemos permisos
                SESION_ACTUAL["es_superadmin"] = True #Concedemos permisoos
                registrar_evento("Sesión", "Inicio de sesión en panel de control (Admin)", usuario_forzado="Admin") #Registramos en eventos el inicio de sesión
                acceso_exitoso["ok"] = True #Señalamos que el inicio de sesión fue correcto
                login_win.destroy() #Cerramos la ventana de acceso
            elif u in usuarios and usuarios[u]["password"] == p: #Validamos un usuario
                es_adm_designado = bool(usuarios[u].get("is_admin", False)) #Leemos si el usuario es admin
                SESION_ACTUAL["usuario"] = u #Establecemos el usuario activo en la sesión
                SESION_ACTUAL["es_admin"] = es_adm_designado #Damos permisos de admin si se corresponde
                SESION_ACTUAL["es_superadmin"] = False
                rol_txt = " (Administrador)" if es_adm_designado else "" #Añadimos la etiqueta que muestra el rol solo si es admin
                registrar_evento("Sesión", f"Inicio de sesión del operador '{u}'{rol_txt}", usuario_forzado=u) #Registramos el inicio de sesión
                acceso_exitoso["ok"] = True #Marcamos como válido el acceso
                login_win.destroy() #Cerramos la ventana login
            else: #Si no es admin ni coincide con ningún usuario registrado
                messagebox.showerror("Error de acceso", "Usuario o contraseña incorrectos.", parent=login_win) #Mostramos el error

        Button(frame_form_login, text="Entrar al Sistema", bg="#16A34A", fg="white", font=("Arial", 10, "bold"),
               pady=6, command=hacer_login).pack(fill=X, pady=(0, 12)) #Botón que ejecuta el login

        lbl_cambiar = Label(frame_form_login, text="Cambiar contraseña", font=("Arial", 8, "underline"),
                            bg="#1E293B", fg="#38BDF8", cursor="hand2") #Etiqueta para cambiar la contraseña
        lbl_cambiar.pack() #Centramos la etiqueta
        lbl_cambiar.bind("<Button-1>", lambda e: mostrar_vista_cambio_password()) #Si hacemos clic, se ejecuta mostrat_vista_cambio_password

    def mostrar_vista_cambio_password():
        for w in frame_form_login.winfo_children(): #Recorremos los widgets
            w.destroy() #>os borramos

        Label(frame_form_login, text="Recuperar / Cambiar Contraseña", font=("Arial", 11, "bold"), bg="#1E293B", fg="white").pack(pady=(0, 10)) #Título principal

        Label(frame_form_login, text="Nombre de usuario:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w") #Etiqueta para el nombre de usuario
        ent_u_rec = Entry(frame_form_login, font=("Arial", 10)) #Caja para escribir el nombre
        ent_u_rec.pack(fill=X, pady=(2, 6))

        Label(frame_form_login, text="DNI asociado:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w") #Etiqueta de DNI asociado
        ent_dni_rec = Entry(frame_form_login, font=("Arial", 10)) #Caja para poner el DNI del usuario
        ent_dni_rec.pack(fill=X, pady=(2, 6))

        Label(frame_form_login, text="Nueva contraseña:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w") #Etiqueta de nueva contraseña
        ent_new_pwd = Entry(frame_form_login, font=("Arial", 10), show="*") #Caja para escribir la nueva contraseña
        ent_new_pwd.pack(fill=X, pady=(2, 10))

        def guardar_nueva_pwd():
            u = ent_u_rec.get().strip() #Leemos el usuario 
            dni = ent_dni_rec.get().strip().upper() #Leemos y ponemos en mayúsculas el DNI
            npwd = ent_new_pwd.get().strip() #Leemos la nueva contraseña
            if not u or not dni or not npwd: #Si hay algún campo vacío
                messagebox.showwarning("Datos incompletos", "Rellena todos los campos.", parent=login_win) #Avisamos
                return

            usuarios = cargar_usuarios() #Cargamos el guardado de usuarios
            if u in usuarios and usuarios[u]["dni"].upper() == dni: #Verificamos quee el usuario y DNI asociados sean válidos
                usuarios[u]["password"] = npwd #Actualizamos la contraseña
                guardar_usuarios(usuarios)
                registrar_evento("Sesión", f"Contraseña actualizada mediante verificación DNI para '{u}'", usuario_forzado=u) #REgistramos el cambio en eventos
                messagebox.showinfo("Éxito", "Contraseña actualizada correctamente.", parent=login_win) #Informamos que la operación se haya realizado con éxito
                mostrar_vista_login() #Regresamos a la ventana de inicio de sesión
            else:
                messagebox.showerror("Verificación fallida", "El usuario y el DNI no coinciden.", parent=login_win) #Informamos del fallo

        Button(frame_form_login, text="Actualizar Contraseña", bg="#2563EB", fg="white", font=("Arial", 9, "bold"),
               pady=5, command=guardar_nueva_pwd).pack(fill=X, pady=(0, 8)) #Botón para ejecutar guardar_nueva_pwd

        lbl_volver = Label(frame_form_login, text="← Volver a Inicio de Sesión", font=("Arial", 8, "underline"),
                           bg="#1E293B", fg="#94A3B8", cursor="hand2") #label para cancelar la acción
        lbl_volver.pack()
        lbl_volver.bind("<Button-1>", lambda e: mostrar_vista_login()) #Al hacer clic vuelve a la vista del login

    mostrar_vista_login()
    # ------------------------------------------------------------------------
    # PESTAÑA 2: REGISTRO DE NUEVOS USUARIOS
    # ------------------------------------------------------------------------
    tab_registro = Frame(notebook, bg="#1E293B") #Creamos el contenedor de la pestaña de registro
    notebook.add(tab_registro, text="Registro")

    frame_reg = Frame(tab_registro, bg="#1E293B") #Caja interior
    frame_reg.pack(fill=BOTH, expand=True, padx=30, pady=18) #Dimensiones

    Label(frame_reg, text="Registro de Nuevo Operador", font=("Arial", 12, "bold"), bg="#1E293B", fg="white").pack(pady=(0, 12)) #Título de la pestañña

    Label(frame_reg, text="Nombre de usuario:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w") #Etiqueta de nombre de usuario
    reg_usr = Entry(frame_reg, font=("Arial", 10)) #Caja para introducir el nombre
    reg_usr.pack(fill=X, pady=(2, 8))

    Label(frame_reg, text="Contraseña:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w") #Etiqueta de contraseña del usuario
    reg_pwd = Entry(frame_reg, font=("Arial", 10), show="*") #Caja para introducir la contraseña
    reg_pwd.pack(fill=X, pady=(2, 8))

    Label(frame_reg, text="DNI (para recuperación de cuenta):", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w") #Etiqueta del DNI de usuario
    reg_dni = Entry(frame_reg, font=("Arial", 10)) #Caja para introducir el DNI
    reg_dni.pack(fill=X, pady=(2, 14))

    def registrar_nuevo_usuario():
        u = reg_usr.get().strip() #Leemos el nombre
        p = reg_pwd.get().strip() #Leemos la contraseña
        d = reg_dni.get().strip().upper() #Leemos el DNI
        if not u or not p or not d: #Si falta algún campo
            messagebox.showwarning("Campos requeridos", "Todos los campos son obligatorios.", parent=login_win) #Avisamos
            return
        if u.lower() == "admin": 
            messagebox.showerror("No permitido", "El nombre 'Admin' está reservado.", parent=login_win) #No se permiteregistrarse con el nombre admin
            return

        usuarios = cargar_usuarios() #Cargamos los usuarios existentes
        if u in usuarios: #Si existe el usuario
            messagebox.showerror("Usuario existente", "Ese nombre de usuario ya está registrado.", parent=login_win) #Avisamos de que ya existe
            return

        usuarios[u] = {"password": p, "dni": d, "is_admin": False} #Creamos el perfil del usuario
        guardar_usuarios(usuarios) #Lo guardamos
        registrar_evento("Sesión", f"Nuevo usuario registrado: '{u}'", usuario_forzado=u) #Registramos el evento
        messagebox.showinfo("Registro completado", f"Usuario '{u}' registrado correctamente.", parent=login_win) #Informamos del registro efectivo
        #Limpiamos las cajas de usuario, contraseña y DNI
        reg_usr.delete(0, tk.END) 
        reg_pwd.delete(0, tk.END)
        reg_dni.delete(0, tk.END)
        notebook.select(tab_login)

    Button(frame_reg, text="Registrar Usuario", bg="#2563EB", fg="white", font=("Arial", 10, "bold"),
           pady=6, command=registrar_nuevo_usuario).pack(fill=X) #Botón para dar el

    # ------------------------------------------------------------------------
    # PESTAÑA 3: VISTA DE ADMINISTRADOR (Admin + Administradores Designados)
    # ------------------------------------------------------------------------
    tab_admin = Frame(notebook, bg="#1E293B") #Creamos el contenedor de vista de administrador
    notebook.add(tab_admin, text="Vista de Administrador")

    frame_admin_contenedor = Frame(tab_admin, bg="#1E293B")
    frame_admin_contenedor.pack(fill=BOTH, expand=True, padx=18, pady=12)

    def mostrar_login_admin():
        for w in frame_admin_contenedor.winfo_children(): #Limpia lo que habia en el contenedor
            w.destroy()

        Label(frame_admin_contenedor, text="Acceso Restringido - Panel de Administración", font=("Arial", 11, "bold"),
              bg="#1E293B", fg="#FBBF24").pack(pady=(15, 12)) #Encabezado

        Label(frame_admin_contenedor, text="Usuario Administrador:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w", padx=25) #Etiqueta de usuario administrador
        adm_u = Entry(frame_admin_contenedor, font=("Arial", 10)) #Caja para ontroducir el usuario administrador
        adm_u.pack(fill=X, padx=25, pady=(2, 8))

        Label(frame_admin_contenedor, text="Contraseña Administrador:", font=("Arial", 9, "bold"), bg="#1E293B", fg="#CBD5E1").pack(anchor="w", padx=25) #Etiqueta de contraseña de administrador
        adm_p = Entry(frame_admin_contenedor, font=("Arial", 10), show="*") #Caja para introducir la contraseña de administrador
        adm_p.pack(fill=X, padx=25, pady=(2, 14))

        def validar_admin():
            u_in = adm_u.get().strip() #Leemos el usuario
            p_in = adm_p.get().strip() #Leemos la contraseña
            usrs = cargar_usuarios() #Cargamos los usuarios

            if u_in == "Admin" and p_in == "Grupo_4": #Cuenta fija 
                registrar_evento_admin("Acceso concedido al panel de administración", actor="Admin") #Registramos el evento
                mostrar_panel_gestion_admin(actor_admin="Admin", es_superadmin=True) #Abre el panel con privilegios
            elif u_in in usrs and usrs[u_in]["password"] == p_in and usrs[u_in].get("is_admin", False):
                registrar_evento_admin("Acceso concedido al panel de administración", actor=u_in) #Registramos quén entró al panel
                mostrar_panel_gestion_admin(actor_admin=u_in, es_superadmin=False) #Abrimos el panel con restricciones
            else:
                messagebox.showerror("Acceso denegado", "El usuario no tiene permisos de administrador o contraseña incorrecta.", parent=login_win) #Informamos del error

        Button(frame_admin_contenedor, text="Acceder como Administrador", bg="#D97706", fg="white",
               font=("Arial", 10, "bold"), pady=6, command=validar_admin).pack(fill=X, padx=25) #Botón de validación

    def mostrar_panel_gestion_admin(actor_admin, es_superadmin):
        for w in frame_admin_contenedor.winfo_children(): #>impiamos lo que había antes
            w.destroy()

        titulo_rol = "Super-Administrador (Admin)" if es_superadmin else f"Administrador Delegado ({actor_admin})" #Título según el rol
        Label(frame_admin_contenedor, text=f"Gestión de Usuarios - {titulo_rol}", font=("Arial", 10, "bold"),
              bg="#1E293B", fg="#FBBF24").pack(pady=(0, 6))  #Cabecerra con el rol

        lista_usuarios = Listbox(frame_admin_contenedor, height=7, font=("Courier", 9), bg="#0F172A", fg="white", selectbackground="#2563EB") #Caja donde aparecen los usuarios
        lista_usuarios.pack(fill=X, pady=(0, 8))

        def refrescar_lista_admin():
            lista_usuarios.delete(0, tk.END) #Vaciamos la lista
            usrs = cargar_usuarios() #>eemos el diccionario actualizado
            for nombre, datos in usrs.items(): #Recorremos cada usuario
                etiqueta_rol = "[ADMIN]" if datos.get("is_admin", False) else "[USER] " #Marcamos si tiene permisos de admin
                lista_usuarios.insert(tk.END, f"{etiqueta_rol} {nombre} | DNI: {datos['dni']} | Pass: {datos['password']}") #Añade una línea resumida

        refrescar_lista_admin() #Rellena la lista al abrir el panel

        frame_edicion = Frame(frame_admin_contenedor, bg="#1E293B")
        frame_edicion.pack(fill=X, pady=4)

        Label(frame_edicion, text="Usuario:", font=("Arial", 8), bg="#1E293B", fg="white").grid(row=0, column=0, padx=2)
        ed_usr = Entry(frame_edicion, width=13, font=("Arial", 8)) #Campo para el nombre de usuario
        ed_usr.grid(row=0, column=1, padx=2)

        Label(frame_edicion, text="Pass:", font=("Arial", 8), bg="#1E293B", fg="white").grid(row=0, column=2, padx=2)
        ed_pwd = Entry(frame_edicion, width=12, font=("Arial", 8)) # Campo para la contraseña del usuario
        ed_pwd.grid(row=0, column=3, padx=2)

        Label(frame_edicion, text="DNI:", font=("Arial", 8), bg="#1E293B", fg="white").grid(row=0, column=4, padx=2)
        ed_dni = Entry(frame_edicion, width=12, font=("Arial", 8)) # Campo para el DNI del usuario
        ed_dni.grid(row=0, column=5, padx=2)

        def extraer_nombre_seleccionado():
            sel = lista_usuarios.curselection()
            if not sel: #Si el admin no seleccionó ninguna fila
                return None
            linea = lista_usuarios.get(sel[0]) #Recuperamos el texto de la primera fila seleccionada
            parte_izq = linea.split("|")[0].strip() #Corta por "|" y se queda con el primer trozo ([rol] nombre)
            return parte_izq.split("]", 1)[1].strip() #Quita el rol y se queda con el nombre

        def al_seleccionar_usuario(evt):
            nombre_sel = extraer_nombre_seleccionado() #Extrae el nombre del usuario seleccionado
            if not nombre_sel:
                return
            usrs = cargar_usuarios() #Leemos usuarios.json para extraer los datos
            if nombre_sel in usrs: #Comprobamos que el usuario exista
                ed_usr.delete(0, tk.END)  #Limpiamos la caja de usuario
                ed_usr.insert(0, nombre_sel)  #Escribimos el nombre seleccionado
                ed_pwd.delete(0, tk.END)  #Limpiamos la caja de contraseña
                ed_pwd.insert(0, usrs[nombre_sel]["password"])  #Rellenamos la contraseña actual
                ed_dni.delete(0, tk.END)  #Limpiamos la caja de DNI
                ed_dni.insert(0, usrs[nombre_sel]["dni"])  #Rellenamos el DNI actual

        lista_usuarios.bind("<<ListboxSelect>>", al_seleccionar_usuario) #Cuando hagamos click en el usuario se ejecutará dicha función

        frame_btns_adm = Frame(frame_admin_contenedor, bg="#1E293B") #Caja vacía para añadir bbotones
        frame_btns_adm.pack(fill=X, pady=(6, 0))

        def editar_usuario_admin():
            nombre_orig = extraer_nombre_seleccionado() #Miramos qué fila está marcada
            if not nombre_orig: #Si no hay nadie seleccionado
                messagebox.showwarning("Selección", "Selecciona un usuario de la lista.", parent=login_win) #Avisamos
                return

            usrs = cargar_usuarios() #Cargamos la base de usuarios
            if nombre_orig not in usrs: #Si no existe en el archivo no hacemos nada
                return

            if not es_superadmin and usrs[nombre_orig].get("is_admin", False): 
                messagebox.showerror("Permiso denegado", "Solo el usuario Admin puede modificar cuentas con privilegios de administrador.", parent=login_win)
                return

            nuevo_nombre = ed_usr.get().strip() #Leemos el nombre editado
            nueva_pwd = ed_pwd.get().strip() #Leemos la contraseña editada
            nuevo_dni = ed_dni.get().strip().upper() #Leemos el DNI editado en mayúsculas
            if not nuevo_nombre or not nueva_pwd or not nuevo_dni:
                return
            if nuevo_nombre.lower() == "admin":
                messagebox.showerror("No permitido", "El nombre 'Admin' está reservado.", parent=login_win) #No se permite renombrar cualquier cuenta a "admin"
                return

            era_admin = usrs[nombre_orig].get("is_admin", False) #Guardamos si la cuenta tenía rol de admin antes de editarla
            del usrs[nombre_orig] #Borra la antigua
            usrs[nuevo_nombre] = {"password": nueva_pwd, "dni": nuevo_dni, "is_admin": era_admin}
            guardar_usuarios(usrs) #Escribimos el cambio en usuarios.json
            registrar_evento_admin(f"Usuario editado [{nombre_orig} -> {nuevo_nombre}]", actor=actor_admin) #Registramos los cambios en eventos
            refrescar_lista_admin() #Volvemos a hacer la lista con los datos guardados

        def eliminar_usuario_admin():
            nombre_orig = extraer_nombre_seleccionado() #Obtenemos el usuario marcado
            if not nombre_orig: #Si no hay selección
                messagebox.showwarning("Selección", "Selecciona un usuario para eliminar.", parent=login_win) #Avisamos
                return

            usrs = cargar_usuarios() #Cargamos la base de usuarios
            if nombre_orig not in usrs: #Si la cuenta no existe
                return

            if not es_superadmin and usrs[nombre_orig].get("is_admin", False): #Un admin no puede borrar otro admin
                messagebox.showerror("Permiso denegado", "Solo el usuario Admin puede eliminar a otro administrador.", parent=login_win) #Informamos
                return

            del usrs[nombre_orig]
            guardar_usuarios(usrs) #Guardamos el cambio
            registrar_evento_admin(f"Usuario eliminado [{nombre_orig}]", actor=actor_admin) #Registramos los cambios en eventos
            refrescar_lista_admin() #Actualizamos la lista para que no aparezca

        def otorgar_admin():
            nombre_orig = extraer_nombre_seleccionado() #Lee el usuario seleccionado
            if not nombre_orig: #Si no hay fila elegido
                messagebox.showwarning("Selección", "Selecciona un usuario de la lista.", parent=login_win) #Avisamos
                return
            usrs = cargar_usuarios() #Cargamos la base de usuarios
            if nombre_orig in usrs and not usrs[nombre_orig].get("is_admin", False): #Si existe y no es admin
                usrs[nombre_orig]["is_admin"] = True #Activa el admin
                guardar_usuarios(usrs) #Guardamos el cambio
                registrar_evento_admin(f"Permisos de administrador otorgados a [{nombre_orig}]", actor=actor_admin) #Registramos los cambios en eventos
                refrescar_lista_admin() #Refrescamos la lista para mostrar el cambio con la etiqueta [ADMIN]

        def revocar_admin():
            if not es_superadmin: 
                messagebox.showerror("Permiso denegado", "Solo el usuario Admin puede revocar permisos de administrador.", parent=login_win) #Avisamos
                return
            nombre_orig = extraer_nombre_seleccionado() #Leemos la fila marcada
            if not nombre_orig: #Si no hay nadie seleccionado
                messagebox.showwarning("Selección", "Selecciona un administrador de la lista.", parent=login_win) #Avisamos
                return
            usrs = cargar_usuarios() #Cargamos la base deusuarios
            if nombre_orig in usrs and usrs[nombre_orig].get("is_admin", False): #Si existe y es admin
                usrs[nombre_orig]["is_admin"] = False #Quitamos el admin
                guardar_usuarios(usrs) #Guardamos los cambios
                registrar_evento_admin(f"Permisos de administrador revocados a [{nombre_orig}]", actor="Admin") #Registramos los cambios en eventos
                refrescar_lista_admin() #Refrescamos la lista para cambiar la etiqueta [ADMIN] a [USER]

        Button(frame_btns_adm, text="Guardar Cambios", bg="#2563EB", fg="white", font=("Arial", 8, "bold"),
               command=editar_usuario_admin).pack(side=LEFT, expand=True, fill=X, padx=2) #Guarda la edición de usuario/contraseña/DNI
        Button(frame_btns_adm, text="Hacer Admin", bg="#16A34A", fg="white", font=("Arial", 8, "bold"),
               command=otorgar_admin).pack(side=LEFT, expand=True, fill=X, padx=2) #Asciende el seleccionado a admin
        if es_superadmin: #Solo el superadmin ve el botón
            Button(frame_btns_adm, text="Revocar Admin", bg="#D97706", fg="white", font=("Arial", 8, "bold"),
                   command=revocar_admin).pack(side=LEFT, expand=True, fill=X, padx=2) #Quita el rol de admin
        Button(frame_btns_adm, text="Eliminar", bg="#DC2626", fg="white", font=("Arial", 8, "bold"),
               command=eliminar_usuario_admin).pack(side=LEFT, expand=True, fill=X, padx=2) #Borra la cuenta seleccionada
        Button(frame_btns_adm, text="Salir Admin", bg="#475569", fg="white", font=("Arial", 8, "bold"),
               command=mostrar_login_admin).pack(side=LEFT, expand=True, fill=X, padx=2) #Vuelve al inicio de sesión de admin

    mostrar_login_admin()  #Estado inicial de la pestaña de admin
    login_win.mainloop()  #Mantiene abierta la ventana de acceso hasta que se destruya
    return acceso_exitoso["ok"]  

# ============================================================================
# BUCLE DE SESIÓN: PERMITE CERRAR SESIÓN Y VOLVER AL LOGIN SIN CERRAR EL PROGRAMA
# ============================================================================
threading.Thread(target=hilo_lector_serie, daemon=True).start()
# Si el usuario cancela o cierra el login, se apaga el hilo, se libera el puerto y se sale del bucle
while not cerrar_app_definitivo:
    if not ejecutar_pantalla_acceso():
        hilo_serie_activo = False
        if mySerial and mySerial.is_open:
            mySerial.close()
        break
# Datos de cabecera de la sesión activa
    usuario_logado = obtener_usuario_actual()
    etiqueta_rol_header = " [ADMIN]" if usuario_actual_tiene_permisos_admin() else ""

    if mySerial is None or not mySerial.is_open:
        registrar_evento("Alarma", f"Error: El puerto serie no está abierto ({device})")

    # Construir ventana principal de telemetría para la sesión activa
    window = Tk()
    window.title(f"Control y Monitorización Arduino - Operador: {usuario_logado}{etiqueta_rol_header}")
    window.geometry("1520x670")
    window.configure(bg=COLOR_FONDO)

    window.rowconfigure(0, weight=0)
    for r in range(1, 14):
        window.rowconfigure(r, weight=1)
    window.rowconfigure(14, weight=0)
    window.columnconfigure(0, weight=1)
    window.columnconfigure(1, weight=4)

    # --- FILA 0: LATIDO + TÍTULO + INDICADORES DE ESTADO ---
    frame_superior = Frame(window, bg=COLOR_FONDO)
    frame_superior.grid(row=0, column=0, columnspan=2, padx=10, pady=(6, 2), sticky="ew")

    lbl_heartbeat = Label(
        frame_superior,
        text="♡ LATIDO",
        font=("Arial", 9, "bold"),
        bg="#1E293B",
        fg="#94A3B8",
        width=11,
        pady=4,
        relief="ridge",
        bd=2
    )
    lbl_heartbeat.pack(side=LEFT, padx=(0, 12))

    tituloLabel = Label(frame_superior, text=f"[{usuario_logado}{etiqueta_rol_header}] Pulsa Iniciar para empezar",
                        font=("Courier", 11, "bold"), bg=COLOR_FONDO, fg="white", anchor="w")
    tituloLabel.pack(side=LEFT, fill=X, expand=True)

    frame_estados = Frame(frame_superior, bg=COLOR_FONDO)
    frame_estados.pack(side=RIGHT)

    # Semáforos de estado: T/H, Radar, Órbita, Media, Ventilador y Comunicación serie (En la parte superior)
    lbl_estado_th = Label(frame_estados, text="T/H: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=12, pady=4, relief="ridge", bd=1)
    lbl_estado_th.pack(side=LEFT, padx=2)

    lbl_estado_radar = Label(frame_estados, text="Radar: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=13, pady=4, relief="ridge", bd=1)
    lbl_estado_radar.pack(side=LEFT, padx=2)

    lbl_estado_orbita = Label(frame_estados, text="Órbita: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=13, pady=4, relief="ridge", bd=1)
    lbl_estado_orbita.pack(side=LEFT, padx=2)

    lbl_estado_media = Label(frame_estados, text="Media: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=13, pady=4, relief="ridge", bd=1)
    lbl_estado_media.pack(side=LEFT, padx=2)

    lbl_estado_fan = Label(frame_estados, text="Vent: ESPERA", font=("Arial", 8, "bold"), bg=COLOR_NEUTRO, fg="white", width=13, pady=4, relief="ridge", bd=1)
    lbl_estado_fan.pack(side=LEFT, padx=2)

    color_com_inicial = COLOR_NEUTRO if (mySerial and mySerial.is_open) else COLOR_FALLO
    texto_com_inicial = "Com: ESPERA" if (mySerial and mySerial.is_open) else "Com: SIN PUERTO"
    lbl_estado_com = Label(frame_estados, text=texto_com_inicial, font=("Arial", 8, "bold"), bg=color_com_inicial, fg="white", width=14, pady=4, relief="ridge", bd=1)
    lbl_estado_com.pack(side=LEFT, padx=(2, 0))

    # --- COLUMNA 0: CONTROLES ---
    AButton = Button(window, text="Iniciar", bg="#0AAE28", fg="white", font=("Arial", 10, "bold"), command=AClick)
    AButton.grid(row=1, column=0, padx=10, pady=2, sticky=N + S + E + W)

    # Fila dividida en dos mitades iguales para pausar/alternar T/H y Radar por separado
    frame_parar = Frame(window, bg=COLOR_FONDO)
    frame_parar = Frame(window, bg=COLOR_FONDO)
    frame_parar.grid(row=2, column=0, padx=10, pady=2, sticky="nsew")
    frame_parar.columnconfigure(0, weight=1, uniform="parar_half")
    frame_parar.columnconfigure(1, weight=1, uniform="parar_half")
    frame_parar.rowconfigure(0, weight=1)

    BButtonTH = Button(frame_parar, text="Parar T/H", bg=COLOR_FALLO, fg="white", font=("Arial", 9, "bold"), command=ToggleTHClick)
    BButtonTH.grid(row=0, column=0, padx=(0, 2), sticky="nsew")

    BButtonRadar = Button(frame_parar, text="Parar Radar", bg=COLOR_FALLO, fg="white", font=("Arial", 9, "bold"), command=ToggleRadarClick)
    BButtonRadar.grid(row=0, column=1, padx=(2, 0), sticky="nsew")

    # Reactiva ambos tras pausas parciales
    CButton = Button(window, text="Reanudar Todo", bg='#818CF8', fg="white", font=("Arial", 10, "bold"), command=CClick)
    CButton.grid(row=3, column=0, padx=10, pady=2, sticky=N + S + E + W)

    # Configuración del intervalo de muestreo de T/H y envío del comando al Arduino
    frame_pth = Frame(window, bg=COLOR_FONDO)
    frame_pth.grid(row=4, column=0, padx=10, pady=1, sticky=N + S + E + W)
    Label(frame_pth, text="Periodo T/H (ms):", width=16, anchor="w", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
    entrada_periodo_th = Entry(frame_pth, width=6, font=('Arial', 9), justify='center')
    entrada_periodo_th.insert(0, "5000")
    entrada_periodo_th.pack(side=LEFT, padx=3)
    Button(frame_pth, text="Fijar", bg="#2563EB", fg="white", font=('Arial', 8, 'bold'), command=fijar_periodo_th).pack(side=LEFT)

    # Fila 5: control de frecuencia y  el encendido y apagado del radar de distancia
    frame_pdist = Frame(window, bg=COLOR_FONDO)
    frame_pdist.grid(row=5, column=0, padx=10, pady=1, sticky=N + S + E + W)
    Label(frame_pdist, text="Periodo Dist (ms):", width=16, anchor="w", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
    entrada_periodo_dist = Entry(frame_pdist, width=6, font=('Arial', 9), justify='center')
    entrada_periodo_dist.insert(0, "6000")
    entrada_periodo_dist.pack(side=LEFT, padx=3)
    Button(frame_pdist, text="Fijar", bg="#2563EB", fg="white", font=('Arial', 8, 'bold'), command=fijar_periodo_dist).pack(side=LEFT, padx=(0, 2))
    Button(frame_pdist, text="Off", bg="#B91C1C", fg="white", font=('Arial', 7, 'bold'), command=lambda: toggle_distancia(0)).pack(side=LEFT, padx=1)
    Button(frame_pdist, text="On", bg="#15803D", fg="white", font=('Arial', 7, 'bold'), command=lambda: toggle_distancia(1)).pack(side=LEFT, padx=1)

    # Fila 6: control de frecuencia y encendido y apagado del de la órbita
    frame_porb = Frame(window, bg=COLOR_FONDO)
    frame_porb.grid(row=6, column=0, padx=10, pady=1, sticky=N + S + E + W)
    Label(frame_porb, text="Periodo Órb (ms):", width=16, anchor="w", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
    entrada_periodo_orbita = Entry(frame_porb, width=6, font=('Arial', 9), justify='center')
    entrada_periodo_orbita.insert(0, "8000")
    entrada_periodo_orbita.pack(side=LEFT, padx=3)
    Button(frame_porb, text="Fijar", bg="#2563EB", fg="white", font=('Arial', 8, 'bold'), command=fijar_periodo_orbita).pack(side=LEFT, padx=(0, 2))
    Button(frame_porb, text="Off", bg="#B91C1C", fg="white", font=('Arial', 7, 'bold'), command=lambda: toggle_orbita(0)).pack(side=LEFT, padx=1)
    Button(frame_porb, text="On", bg="#15803D", fg="white", font=('Arial', 7, 'bold'), command=lambda: toggle_orbita(1)).pack(side=LEFT, padx=1)

    # Fila 7: posición del servo, modos Barrido y Track y ampliación del radar
    frame_ang = Frame(window, bg=COLOR_FONDO)
    frame_ang.grid(row=7, column=0, padx=10, pady=1, sticky=N + S + E + W)
    Label(frame_ang, text="Áng (0-180°):", width=11, anchor="w", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
    entrada_angulo = Entry(frame_ang, width=4, font=('Arial', 9), justify='center')
    entrada_angulo.insert(0, "90")
    entrada_angulo.pack(side=LEFT, padx=2)
    Button(frame_ang, text="Fijar", bg="#2563EB", fg="white", font=('Arial', 8, 'bold'), command=fijar_angulo_servo).pack(side=LEFT, padx=1)
    Button(frame_ang, text="Barrido", bg="#7C3AED", fg="white", font=('Arial', 8, 'bold'), command=activar_barrido_servo).pack(side=LEFT, padx=1)
    btn_track = Button(frame_ang, text="Track", bg="#0284C7", fg="white", font=('Arial', 8, 'bold'), command=activar_track_servo)
    btn_track.pack(side=LEFT, padx=1)
    Button(frame_ang, text="Ampliar", bg="#0D9488", fg="white", font=('Arial', 8, 'bold'), command=lambda: abrir_grafico_ampliado("RADAR")).pack(side=LEFT, padx=(2, 0))

    # Fila 8: solicita el cálculo de media en el satélite
    MediaSat = Button(window, text='Media Satélite (10:1)', bg="#FBAE14", fg='white', font=('Arial', 9, 'bold'), command=MediaSateliteClick)
    MediaSat.grid(row=8, column=0, padx=10, pady=2, sticky=N + S + E + W)

    # Fila 9: solicita el cálculo de media en tierra
    MediaTie = Button(window, text='Media Tierra (10:0)', bg="#19E4DE", fg='white', font=('Arial', 9, 'bold'), command=MediaTierraClick)
    MediaTie.grid(row=9, column=0, padx=10, pady=2, sticky=N + S + E + W)

    # Fila 10: límite de temperatura máxima 
    frame_max = Frame(window, bg=COLOR_FONDO)
    frame_max.grid(row=10, column=0, padx=10, pady=2, sticky=N + S + E + W)
    Label(frame_max, text="T.Máx (°C):", font=('Arial', 8, 'bold'), bg=COLOR_FONDO, fg="white").pack(side=LEFT)
    entrada_max_temp = Entry(frame_max, width=5, font=('Arial', 9), justify='center')
    entrada_max_temp.insert(0, "30.0")
    entrada_max_temp.pack(side=LEFT, padx=3)
    Button(frame_max, text="Fijar", bg="#F59E0B", fg="white", font=('Arial', 8, 'bold'), command=enviar_max_temp).pack(side=LEFT, padx=(0, 5))
    #Ventilador
    btn_ventilador = Button(frame_max, text="Encender Vent.", bg=COLOR_OK, fg="white", font=('Arial', 8, 'bold'), command=ToggleVentiladorClick)
    btn_ventilador.pack(side=LEFT, expand=True, fill=X)

    # Fila 11: caja para escribir una nota rápida y guardarla en el registro
    frame_obs = Frame(window, bg=COLOR_FONDO)
    frame_obs.grid(row=11, column=0, padx=10, pady=2, sticky=N + S + E + W)
    entrada_observacion = Entry(frame_obs, font=('Arial', 9))
    entrada_observacion.pack(side=LEFT, fill=X, expand=True, padx=(0, 4))
    Button(frame_obs, text="Anotar Obs.", bg="#4B5563", fg="white", font=('Arial', 8, 'bold'), command=guardar_observacion).pack(side=LEFT)

    # Fila 12: accesos rápidos a logs, exportación a Excel y prueba manual de error CS
    frame_logs = Frame(window, bg=COLOR_FONDO)
    frame_logs.grid(row=12, column=0, padx=10, pady=2, sticky=N + S + E + W)
    Button(frame_logs, text="Eventos (Log)", bg="#1F2937", fg="white", font=('Arial', 8, 'bold'), command=abrir_ventana_eventos).pack(side=LEFT, fill=X, expand=True, padx=(0, 2))
    Button(frame_logs, text="Abrir Excel", bg="#15803D", fg="white", font=('Arial', 8, 'bold'), command=lambda: abrir_archivo_excel_externo(window)).pack(side=LEFT, padx=2)
    Button(frame_logs, text="Error CS", bg="#B45309", fg="white", font=('Arial', 8, 'bold'), command=simular_error_cs).pack(side=LEFT, padx=(2, 0))
    Button(frame_logs, text="Volcar BB", bg="#0F766E", fg="white", font=('Arial', 8, 'bold'),
           command=lambda: (enviar_con_checksum("DumpBB") and registrar_evento("Comando", "Solicitado volcado Caja Negra (DumpBB)"))).pack(side=LEFT, padx=2)
    # Fila 13: Botón Cerrar Sesión (reinicia satélite y vuelve al sistema de inicio de sesión)
    CerrarSesionButton = Button(window, text="Cerrar Sesión", bg="#DC2626", fg="white", font=("Arial", 9, "bold"), command=cerrar_sesion_usuario)
    CerrarSesionButton.grid(row=13, column=0, padx=10, pady=(2, 6), sticky=E + W)

    # --- COLUMNA 1: FIGURA CON LAS 3 GRÁFICAS (T/H, RADAR 2D, ÓRBITA 3D BLOQUEADA EN SATÉLITE) ---
    # Lienzo principal de Matplotlib dividido en la serie temporal, radar polar y vista 3D
    fig = Figure(figsize=(12.2, 4.5), dpi=90, facecolor=COLOR_FONDO)
    ax = fig.add_subplot(131, facecolor=COLOR_GRAFICA_INTERIOR)
    ax_radar = fig.add_subplot(132, projection='polar', facecolor=COLOR_GRAFICA_INTERIOR)
    ax_orbita = fig.add_subplot(133, projection='3d', facecolor=COLOR_GRAFICA_INTERIOR)

    # Curvas vacías de temperatura, humedad y media
    linea_temp, = ax.plot([], [], color='#F87171', marker='o', label='Temp')
    linea_hum, = ax.plot([], [], color='#38BDF8', marker='o', label='Hum')
    linea_med, = ax.plot([], [], color='#4ADE80', marker='s', linestyle='--', label='Media (10)')

    # Estilo visual, leyenda y rejilla de la gráfica de T/H
    ax.set_title("Evolución Tª, Humedad y Media (Clic ampliar)", fontsize=9, color='white')
    ax.set_xlabel("Tiempo (s)", color='white')
    ax.set_ylabel("Valor", color='white')
    ax.tick_params(colors='white')
    for spine in ax.spines.values():
        spine.set_color('#475569')
    ax.legend(loc='upper left', fontsize=8, facecolor=COLOR_FONDO, edgecolor='#475569', labelcolor='white')
    ax.grid(True, color='#334155', linestyle='--', alpha=0.7)

    # Etiquetas flotantes para marcar máximo, mínimo y último dato en la gráfica
    lbl_th_max = ax.text(0, 0, "", fontsize=7, color='white', fontweight='bold', ha='center',
                         bbox=dict(boxstyle='round,pad=0.18', facecolor='#DC2626', alpha=0.75, edgecolor='none'), visible=False)
    lbl_th_min = ax.text(0, 0, "", fontsize=7, color='white', fontweight='bold', ha='center',
                         bbox=dict(boxstyle='round,pad=0.18', facecolor='#16A34A', alpha=0.75, edgecolor='none'), visible=False)
    lbl_th_ult = ax.text(0, 0, "", fontsize=7, color='black', fontweight='bold', ha='center',
                         bbox=dict(boxstyle='round,pad=0.18', facecolor='#FACC15', alpha=0.80, edgecolor='none'), visible=False)

    # Radar
    ax_radar.set_thetamin(0)
    ax_radar.set_thetamax(180)
    ax_radar.set_title("Radar (Clic: fijar ángulo)", fontsize=9, color='white')
    ax_radar.tick_params(colors='white')
    ax_radar.spines['polar'].set_color('#475569')
    ax_radar.grid(True, color='#334155', linestyle='--', alpha=0.7)

    # Elementos dibujables del radar:
    puntos_radar, = ax_radar.plot([], [], 'ro', markersize=6, label='Objeto')
    linea_barrido, = ax_radar.plot([], [], '#4ADE80', linewidth=1.5)
    linea_guia_radar, = ax_radar.plot([], [], '#FACC15', linestyle='--', linewidth=1.6)

    # Etiquetas reutilizables para la mínima y última distancia
    lbl_rad_min = ax_radar.text(0, 0, "", fontsize=7, color='white', fontweight='bold', ha='center',
                                bbox=dict(boxstyle='round,pad=0.18', facecolor='#DC2626', alpha=0.75, edgecolor='none'), visible=False)
    lbl_rad_ult = ax_radar.text(0, 0, "", fontsize=7, color='black', fontweight='bold', ha='center',
                                bbox=dict(boxstyle='round,pad=0.18', facecolor='#FACC15', alpha=0.80, edgecolor='none'), visible=False)

    # Superficie 3D de la Tierra con los colores predeterminados
    ax_orbita.plot_surface(
        ESFERA_X, ESFERA_Y, ESFERA_Z,
        facecolors=ESFERA_COLORES,
        rstride=1, cstride=1,
        linewidth=0, antialiased=False, shade=False, zorder=1
    )
    # Trayectoria orbital y posición actual del satélite
    linea_orbita, = ax_orbita.plot([], [], [], color='#38BDF8', linestyle='--', linewidth=1.4, label='Trayectoria', zorder=2)
    punto_satelite, = ax_orbita.plot([], [], [], 'ro', markersize=7, label='Satélite', zorder=3)

    # Límites simétricos de ±7500 km para que la Tierra no se deforme
    lim_orb = 7.5e6
    ax_orbita.set_xlim(-lim_orb, lim_orb)
    ax_orbita.set_ylim(-lim_orb, lim_orb)
    ax_orbita.set_zlim(-lim_orb, lim_orb)
    ax_orbita.set_box_aspect([1, 1, 1])

    # Estilo, paneles transparentes y ángulo inicial de cámara
    ax_orbita.set_title("Órbita 3D (Clic ampliar)", fontsize=9, color='white')
    ax_orbita.set_xlabel("X (m)", color='white', fontsize=7)
    ax_orbita.set_ylabel("Y (m)", color='white', fontsize=7)
    ax_orbita.set_zlabel("Z (m)", color='white', fontsize=7)
    ax_orbita.tick_params(colors='white', labelsize=6)
    ax_orbita.xaxis.pane.fill = False
    ax_orbita.yaxis.pane.fill = False
    ax_orbita.zaxis.pane.fill = False
    ax_orbita.legend(loc='upper right', fontsize=7, facecolor=COLOR_FONDO, edgecolor='#475569', labelcolor='white')
    ax_orbita.view_init(elev=25, azim=45)

    # Deshabilitar rotación manual con el ratón en la vista principal (siempre centrada en el satélite)
    ax_orbita.disable_mouse_rotation()

    # Acciones según qué gráfica reciban el clic
    def al_hacer_clic_en_figura(event):
        if event.inaxes == ax:
            abrir_grafico_ampliado("TH")
        elif event.inaxes == ax_orbita:
            abrir_grafico_ampliado("ORBITA")
        elif event.inaxes == ax_radar and event.xdata is not None:
            grados = round(math.degrees(event.xdata))
            if 0 <= grados <= 180:
                entrada_angulo.delete(0, tk.END)
                entrada_angulo.insert(0, str(grados))
                ordenar_posicion_servo(grados, origen="Clic Radar")

    fig.canvas.mpl_connect('button_press_event', al_hacer_clic_en_figura)
    fig.tight_layout(pad=2.0)

    # Mete la figura de en la columna derecha ocupando desde la fila 1 hasta el final
    canvas = FigureCanvasTkAgg(fig, master=window)
    canvas_widget = canvas.get_tk_widget()
    canvas_widget.configure(bg=COLOR_FONDO, highlightthickness=0)
    canvas_widget.grid(row=1, column=1, rowspan=14, padx=10, pady=10, sticky=N + S + E + W)

    # Intercepta la "X" de la ventana para salir  y arranca el temporizador de la cola serie
    window.protocol("WM_DELETE_WINDOW", salir_aplicacion_completa)
    sesion_ui_activa = True
    window.after(100, procesar_cola_serie)
    window.mainloop()
