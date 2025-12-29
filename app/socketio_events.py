from flask_socketio import emit, disconnect
from flask_login import current_user
import threading
import time
from flask import request
from app.extensions import socketio, estado_mapa_calor
from app.utils.vision import procesar_video_continuamente, procesar_video_para_clientes

# Variable global para controlar si el procesamiento ya está iniciado
procesamiento_iniciado = False
lock = threading.Lock()

def emitir_conteo_personas(conteo):
    """
    Emite el conteo actual de personas a todos los clientes conectados
    """
    try:
        socketio.emit('actualizacion_conteo_personas', {'conteo': conteo}, namespace='/')
    except Exception as e:
        print(f"Error al emitir conteo de personas: {e}")

def emitir_ingresos_salidas(ingresos, salidas):
    """
    Emite los ingresos y salidas a todos los clientes conectados
    """
    try:
        socketio.emit('actualizacion_ingresos_salidas', {'ingresos': ingresos, 'salidas': salidas}, namespace='/')
    except Exception as e:
        print(f"Error al emitir ingresos/salidas: {e}")

@socketio.on('connect')
def manejar_conexion():
    """
    Maneja la conexión de un nuevo cliente
    """
    global procesamiento_iniciado
    
    if not current_user.is_authenticated:
        disconnect()
        return

    # Inicializar estado del mapa de calor para la nueva sesión
    estado_mapa_calor[request.sid] = False

    # Iniciar el procesamiento de video si no está corriendo
    with lock:
        if not procesamiento_iniciado:
            print("Iniciando procesamiento de video...")
            # Iniciar el procesamiento continuo del video
            hilo_procesamiento = threading.Thread(target=procesar_video_continuamente, daemon=True)
            hilo_procesamiento.start()
            
            # Iniciar el envío de frames a clientes
            hilo_clientes = threading.Thread(target=procesar_video_para_clientes, daemon=True)
            hilo_clientes.start()
            
            procesamiento_iniciado = True
            print("Procesamiento de video iniciado correctamente")

@socketio.on('disconnect')
def manejar_desconexion():
    """
    Maneja la desconexión de un cliente
    """
    if request.sid in estado_mapa_calor:
        del estado_mapa_calor[request.sid]

@socketio.on('alternar_mapa_calor')
def manejar_alternar_mapa_calor():
    """
    Maneja la solicitud de alternar el mapa de calor
    """
    if request.sid in estado_mapa_calor:
        estado_mapa_calor[request.sid] = not estado_mapa_calor[request.sid]
        emit('estado_mapa_calor', {'activado': estado_mapa_calor[request.sid]})

def emitir_frame_video(sid, frame_codificado, posiciones):
    """
    Emite un frame de video con las posiciones de las personas a un cliente específico
    """
    try:
        socketio.emit('video_frame', {
            'image': frame_codificado,
            'positions': posiciones
        }, room=sid)
    except Exception as e:
        print(f"Error al emitir frame de video: {e}")
        if sid in estado_mapa_calor:
            del estado_mapa_calor[sid]
