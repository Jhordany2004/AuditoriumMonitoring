from flask import Flask
from app.extensions import socketio, gestor_sesion, db
import os

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'una-clave-secreta-muy-segura' # Cambia esto por una clave real y segura
    
    # Asegurar que el directorio data existe
    directorio_datos = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data')
    os.makedirs(directorio_datos, exist_ok=True)
    
    # Usar ruta absoluta para la base de datos
    ruta_db = os.path.join(directorio_datos, 'database.sqlite3')
    app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{ruta_db}'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False # Deshabilitar seguimiento de modificaciones (opcional pero recomendado)
    
    # Inicializar extensiones
    db.init_app(app)
    socketio.init_app(app)
    gestor_sesion.init_app(app)
    
    # Registrar blueprints
    from app.routes.main import main
    app.register_blueprint(main)
    
    # Importar modelos para que SQLAlchemy los conozca (asegurarse de que estén definidos antes de create_all)
    from app import user_models
    
    # Crear tablas si no existen (mover de routes a aquí o usar un comando click)
    with app.app_context():
         db.create_all()
         # También inicializar el usuario admin aquí si es el primer inicio
         from app.routes.main import inicializar_usuario_admin
         inicializar_usuario_admin()
    
    return app
