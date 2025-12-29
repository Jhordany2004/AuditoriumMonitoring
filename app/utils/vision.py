import cv2
from ultralytics import YOLO
from app.extensions import socketio, estado_mapa_calor
from app.utils.heatmap import aplicar_filtro_mapa_calor
from app.utils.statistics import estadisticas
from app.utils.seguimiento import Seguimiento
import time
import base64
from flask import request
from flask_socketio import disconnect
import threading
from queue import Queue

# Cambiamos la URL de la cámara IP por la ruta al archivo de video
RUTA_VIDEO = "data/videos/video.mp4"  # Asegúrate de tener este archivo en la carpeta videos
RUTA_MODELO = "best.pt"

# Inicializa el modelo solo una vez
modelo = YOLO(RUTA_MODELO)
conteo_personas = 0
ultimos_recuadros = []  # Guardar los últimos recuadros detectados
posiciones_personas = []  # Lista para almacenar las posiciones de las personas
mapa_calor_global_activado = False  # Estado global del mapa de calor
seguidor = Seguimiento()  # Instancia del sistema de seguimiento

# Cola para compartir frames procesados
frame_queue = Queue(maxsize=10)
detection_queue = Queue(maxsize=2)  # Cola para las detecciones de YOLO

# Variables para control de detección
FRAMES_ENTRE_DETECCIONES = 15  # Número de frames entre detecciones de YOLO
contador_frames = 0
ultimas_detecciones = []  # Almacena las últimas detecciones de YOLO
lock_detecciones = threading.Lock()  # Lock para proteger el acceso a ultimas_detecciones
# Variables para ingresos/salidas
ultimo_ingresos = 0
ultimo_salidas = 0

def alternar_mapa_calor():
    """
    Alterna el estado global del mapa de calor
    """
    global mapa_calor_global_activado
    mapa_calor_global_activado = not mapa_calor_global_activado
    return mapa_calor_global_activado

def detectar_personas(frame):
    """
    Detecta personas en el frame usando YOLO
    """
    resultados = modelo(frame, classes=[0], conf=0.5)
    detecciones = []
    
    for r in resultados:
        for recuadro in r.boxes:
            if int(recuadro.cls[0]) == 0:  # Clase 0 = persona
                x1, y1, x2, y2 = map(int, recuadro.xyxy[0])
                w = x2 - x1
                h = y2 - y1
                detecciones.append([x1, y1, w, h])
    
    return detecciones

def procesador_yolo():
    """
    Procesa frames en un hilo separado para ejecutar YOLO
    """
    global ultimas_detecciones
    
    while True:
        if not detection_queue.empty():
            frame = detection_queue.get()
            detecciones = detectar_personas(frame)
            with lock_detecciones:
                ultimas_detecciones = detecciones
            print(f"YOLO detectó {len(detecciones)} personas")
        else:
            time.sleep(0.01)  # Pequeña pausa 

def procesar_frame(frame, dibujar_recuadros=True):
    """
    Procesa un frame usando Deep SORT para seguimiento y YOLO solo cuando es necesario
    """
    global conteo_personas, ultimos_recuadros, posiciones_personas, contador_frames
    global ultimo_ingresos, ultimo_salidas
    
    # Enviar frame para detección si es necesario
    if contador_frames % FRAMES_ENTRE_DETECCIONES == 0 and not detection_queue.full():
        detection_queue.put(frame.copy())
    
    contador_frames += 1
    
    # Obtener las últimas detecciones de forma segura
    with lock_detecciones:
        detecciones_actuales = ultimas_detecciones.copy()
    
    # Actualizar seguimiento con las últimas detecciones
    personas_seguidas = seguidor.actualizar(detecciones_actuales)
    bboxes_seguidos = seguidor.obtener_bboxes()
    
    # Procesar personas seguidas
    recuadros = []
    posiciones = []
    conteo = 0
    
    for id_persona, bbox in bboxes_seguidos.items():
        x, y, w, h = bbox
        conteo += 1
        recuadros.append((x, y, x+w, y+h))
        
        if dibujar_recuadros:
            cv2.rectangle(frame, (x, y), (x+w, y+h), (0,255,0), 2)
            cv2.putText(frame, f"ID: {id_persona}", (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2)
        
        # Calcular posición relativa
        centro_x = x + w // 2
        centro_y = y + h // 2
        posiciones.append({
            'x': int(centro_x * 100 / frame.shape[1]),
            'y': int(centro_y * 100 / frame.shape[0]),
            'id': id_persona
        })
    
    # Actualizar conteo global si hay cambios
    if conteo != conteo_personas:
        conteo_personas = conteo
        posiciones_personas = posiciones
        from app.socketio_events import emitir_conteo_personas
        emitir_conteo_personas(conteo)
    
    ultimos_recuadros = recuadros
    
    # Actualizar estadísticas
    estadisticas.actualizar_conteo_sectores(posiciones, frame.shape[1], frame.shape[0])
    estadisticas.actualizar_ocupacion(len(posiciones))
    # Guardar tiempos de permanencia e ingresos/salidas
    estadisticas.tiempos_personas = seguidor.obtener_tiempos_personas()
    estadisticas.ingresos_salidas = seguidor.obtener_ingresos_salidas()
    # Emitir ingresos/salidas si cambiaron
    ingresos_salidas = estadisticas.ingresos_salidas
    if ingresos_salidas['ingresos'] != ultimo_ingresos or ingresos_salidas['salidas'] != ultimo_salidas:
        from app.socketio_events import emitir_ingresos_salidas
        emitir_ingresos_salidas(ingresos_salidas['ingresos'], ingresos_salidas['salidas'])
        ultimo_ingresos = ingresos_salidas['ingresos']
        ultimo_salidas = ingresos_salidas['salidas']
    
    return frame, recuadros, posiciones

def procesar_video_continuamente():
    """
    Procesa el video continuamente y pone los frames en la cola
    """
    print("Abriendo archivo de video...")
    cap = cv2.VideoCapture(RUTA_VIDEO)
    if not cap.isOpened():
        print("Error: No se pudo abrir el archivo de video")
        return

    print("Video abierto correctamente")
    # Obtener FPS original del video
    fps_original = cap.get(cv2.CAP_PROP_FPS)
    frame_delay = 1.0 / fps_original  # Tiempo entre frames en segundos
    
    # Obtener dimensiones originales del video
    ancho_original = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    alto_original = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Dimensiones del video: {ancho_original}x{alto_original}")
    print(f"FPS del video: {fps_original}")

    # Iniciar el hilo de YOLO
    hilo_yolo = threading.Thread(target=procesador_yolo, daemon=True)
    hilo_yolo.start()

    frame_count = 0
    while True:
        tiempo_inicio = time.time()
        
        exito, frame = cap.read()
        if not exito:
            print("Reiniciando video...")
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            resetear_conteo_global()
            continue

        frame_count += 1
        if frame_count % 30 == 0:  # Mostrar mensaje cada 30 frames
            print(f"Procesando frame {frame_count}")

        # Asegurar que el frame mantiene las dimensiones originales
        if frame.shape[1] != ancho_original or frame.shape[0] != alto_original:
            frame = cv2.resize(frame, (ancho_original, alto_original))

        # Procesar frame
        frame, recuadros, posiciones = procesar_frame(frame)
        
        # Dibujar líneas divisorias de sectores
        h, w = frame.shape[:2]
        # Línea vertical central (50/50)
        cv2.line(frame, (w//2, 0), (w//2, h), (255, 255, 255), 2)
        # Línea horizontal (70/30)
        cv2.line(frame, (0, int(h*0.7)), (w, int(h*0.7)), (255, 255, 255), 2)

        # Aplicar mapa de calor si está activado
        if mapa_calor_global_activado:
            frame = aplicar_filtro_mapa_calor(frame, posiciones)

        # Poner el frame procesado en la cola
        if not frame_queue.full():
            frame_queue.put((frame, posiciones))

        # Control de FPS
        tiempo_procesamiento = time.time() - tiempo_inicio
        tiempo_espera = max(0, frame_delay - tiempo_procesamiento)
        time.sleep(tiempo_espera)

def generar_frames():
    """
    Generador de frames para streaming MJPEG
    """
    while True:
        if not frame_queue.empty():
            frame, _ = frame_queue.get()
            ret, buffer = cv2.imencode('.jpg', frame)
            frame = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
        else:
            time.sleep(0.01)  # Pequeña pausa para no saturar la CPU

def procesar_video_para_clientes():
    """
    Procesa el video y envía frames a los clientes conectados via Socket.IO
    """
    while True:
        if not frame_queue.empty():
            frame, posiciones = frame_queue.get()
            
            # Enviar frames a clientes conectados
            for sid, usar_mapa_calor in list(estado_mapa_calor.items()):
                try:
                    frame_a_enviar = frame.copy()
                    
                    if usar_mapa_calor:
                        frame_a_enviar = aplicar_filtro_mapa_calor(frame_a_enviar, posiciones)

                    # Optimizar codificación de imagen
                    ret, buffer = cv2.imencode('.jpg', frame_a_enviar, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    frame_bytes = buffer.tobytes()
                    frame_codificado = base64.b64encode(frame_bytes).decode('utf-8')
                    
                    # Emitir frame con posiciones
                    from app.socketio_events import emitir_frame_video
                    emitir_frame_video(sid, frame_codificado, posiciones)
                except Exception as e:
                    if sid in estado_mapa_calor:
                        del estado_mapa_calor[sid]
        else:
            time.sleep(0.01)  # Pequeña pausa para no saturar la CPU

def resetear_conteo_global():
    global conteo_personas, ultimos_recuadros, posiciones_personas, contador_frames, ultimas_detecciones, ultimo_ingresos, ultimo_salidas, seguidor
    conteo_personas = 0
    ultimos_recuadros = []
    posiciones_personas = []
    contador_frames = 0
    ultimas_detecciones = []
    ultimo_ingresos = 0
    ultimo_salidas = 0
    seguidor.reset()
    estadisticas.reset()

# Importar y ejecutar process_video_for_clients en el hilo de Socket.IO
# Esto se hará en el archivo run.py o donde inicialices Socket.IO