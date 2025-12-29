from flask_login import UserMixin
from app.extensions import db # Importar la instancia de db desde extensions.py
from datetime import datetime

class Usuario(UserMixin, db.Model):
    __tablename__ = 'usuarios'
    id = db.Column(db.Integer, primary_key=True)
    nombre_usuario = db.Column(db.Text, unique=True, nullable=False)
    contraseña = db.Column(db.Text, nullable=False) # Almacenar hash de contraseña
    rol = db.Column(db.Text, nullable=False, default='Usuario')
    ultimo_acceso = db.Column(db.DateTime)
    expiracion_sesion = db.Column(db.DateTime)
    esta_activo = db.Column(db.Boolean, default=True)  # Nuevo campo para controlar si el usuario está activo

    def __init__(self, nombre_usuario, contraseña, rol='Usuario'):
        self.nombre_usuario = nombre_usuario
        self.contraseña = contraseña # Se espera que ya sea el hash
        self.rol = rol
        self.esta_activo = True

    def es_administrador(self):
        return self.rol == 'Administrador'

    def __repr__(self):
        return f'<Usuario {self.nombre_usuario}>'

class Configuracion(db.Model):
    __tablename__ = 'configuraciones'
    clave = db.Column(db.Text, primary_key=True)
    valor = db.Column(db.Text, nullable=False)

# Funciones de ayuda que ahora usan SQLAlchemy

def obtener_usuario_por_id(id_usuario):
    return Usuario.query.get(id_usuario)

def obtener_usuario_por_nombre(nombre_usuario):
    return Usuario.query.filter_by(nombre_usuario=nombre_usuario).first()

def crear_usuario(nombre_usuario, contraseña, rol='Usuario'):
    nuevo_usuario = Usuario(nombre_usuario=nombre_usuario, contraseña=contraseña, rol=rol)
    db.session.add(nuevo_usuario)
    db.session.commit()
    return nuevo_usuario

def obtener_todos_usuarios():
    return Usuario.query.all()

def eliminar_usuario(id_usuario):
    usuario_a_eliminar = Usuario.query.get(id_usuario)
    if usuario_a_eliminar:
        db.session.delete(usuario_a_eliminar)
        db.session.commit()
        return True
    return False

def cambiar_estado_usuario(id_usuario):
    usuario = Usuario.query.get(id_usuario)
    if usuario:
        usuario.esta_activo = not usuario.esta_activo
        db.session.commit()
        return True
    return False

def obtener_configuracion(clave):
    configuracion = Configuracion.query.get(clave)
    return configuracion.valor if configuracion else None

def establecer_configuracion(clave, valor):
    configuracion = Configuracion.query.get(clave)
    if configuracion:
        configuracion.valor = valor
    else:
        nueva_configuracion = Configuracion(clave=clave, valor=valor)
        db.session.add(nueva_configuracion)
    db.session.commit()