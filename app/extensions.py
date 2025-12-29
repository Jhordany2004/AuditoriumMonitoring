from flask_socketio import SocketIO
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy

# Inicializar extensiones
socketio = SocketIO()
gestor_sesion = LoginManager()
db = SQLAlchemy()

# Estado global para el mapa de calor
estado_mapa_calor = {}

gestor_sesion.login_view = 'main.login'
gestor_sesion.login_message = 'Por favor inicia sesión para acceder a esta página.'
gestor_sesion.login_message_category = 'info'

@gestor_sesion.user_loader
def cargar_usuario(id_usuario):
    # Importar la función de carga de usuario aquí para evitar circularidad al inicio
    from .user_models import obtener_usuario_por_id
    return obtener_usuario_por_id(id_usuario)

# No necesitamos close_db aquí, ya está en user_models.py 