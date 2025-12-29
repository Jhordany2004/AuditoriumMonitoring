from flask import Blueprint, render_template, Response, jsonify, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash, generate_password_hash
import sqlite3
from app.utils.vision import generar_frames, conteo_personas, alternar_mapa_calor
from app.user_models import db, Usuario, crear_usuario, obtener_usuario_por_nombre, obtener_todos_usuarios, obtener_configuracion, establecer_configuracion, obtener_usuario_por_id, eliminar_usuario, cambiar_estado_usuario
from datetime import datetime, timedelta
from app.utils.statistics import estadisticas

main = Blueprint('main', __name__)

def inicializar_usuario_admin():
    usuario_admin = obtener_usuario_por_nombre('admin')
    if usuario_admin is None:
        try:
            # Crear usuario administrador con credenciales por defecto
            contraseña_hash = generate_password_hash('admin123', method='pbkdf2:sha256')
            crear_usuario('admin', contraseña_hash, 'Administrador')
            print("Usuario administrador creado exitosamente.")
            print("Usuario: admin")
            print("Contraseña: admin123")
            
            # Configurar duración de sesión por defecto
            if obtener_configuracion('duracion_sesion_normal_minutos') is None:
                establecer_configuracion('duracion_sesion_normal_minutos', '30')
        except Exception as e:
            print(f"Error al crear usuario administrador: {e}")

@main.before_request
def verificar_expiracion_sesion():
    if request.endpoint and 'main.login' in request.endpoint or \
       request.endpoint and 'main.logout' in request.endpoint or \
       request.endpoint and 'static' in request.endpoint:
        return

    if current_user.is_authenticated:
        # Verificar si el usuario está activo
        if not current_user.esta_activo:
            logout_user()
            flash('Tu cuenta ha sido desactivada.')
            return redirect(url_for('main.login'))

        # Verificar expiración de sesión para usuarios
        if current_user.rol == 'Usuario':
            if current_user.expiracion_sesion and current_user.expiracion_sesion < datetime.now():
                logout_user()
                flash('Tu sesión ha expirado.')
                return redirect(url_for('main.login'))

@main.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    
    inicializar_usuario_admin()

    if request.method == 'POST':
        nombre_usuario = request.form.get('username')
        contraseña = request.form.get('password')
        
        usuario = obtener_usuario_por_nombre(nombre_usuario)
        
        if usuario and usuario.esta_activo and check_password_hash(usuario.contraseña, contraseña):
            login_user(usuario)
            
            if usuario.rol == 'Usuario':
                usuario.ultimo_acceso = datetime.now()
                duracion_sesion_minutos = int(obtener_configuracion('duracion_sesion_normal_minutos') or 30)
                usuario.expiracion_sesion = usuario.ultimo_acceso + timedelta(minutes=duracion_sesion_minutos)
                db.session.commit()

            siguiente_pagina = request.args.get('next')
            return redirect(siguiente_pagina or url_for('main.dashboard'))
        else:
            if usuario and not usuario.esta_activo:
                flash('Esta cuenta está desactivada.')
            else:
                flash('Usuario o contraseña incorrectos')
            
    return render_template('login.html')

@main.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Has cerrado sesión exitosamente')
    return redirect(url_for('main.login'))

@main.route('/')
@login_required
def dashboard():
    return render_template('dashboard.html')

@main.route('/video_feed')
@login_required
def video_feed():
    return Response(generar_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@main.route('/person_count')
@login_required
def obtener_conteo_personas():
    return jsonify({'count': conteo_personas})

@main.route('/toggle_heatmap', methods=['POST'])
@login_required
def alternar_mapa_calor_ruta():
    try:
        esta_activado = alternar_mapa_calor()
        return jsonify({'enabled': esta_activado})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@main.route('/reports')
@login_required
def reports():
    return render_template('reports.html')

@main.route('/config', methods=['GET', 'POST'])
@login_required
def config():
    if not current_user.es_administrador():
        flash('No tienes permisos para acceder a esta sección.')
        return redirect(url_for('main.dashboard'))

    if request.method == 'POST':
        if 'create_user' in request.form:
            nombre_usuario = request.form.get('username')
            contraseña = request.form.get('password')
            rol = request.form.get('role', 'Usuario')

            if nombre_usuario and contraseña:
                contraseña_hash = generate_password_hash(contraseña, method='pbkdf2:sha256')
                try:
                    crear_usuario(nombre_usuario, contraseña_hash, rol)
                    flash(f'Usuario {nombre_usuario} creado exitosamente.')
                except Exception as e:
                    flash(f'Error al crear usuario: {e}')
            else:
                flash('Nombre de usuario y contraseña son requeridos para crear usuario.')

        elif 'update_session_config' in request.form:
             duracion_por_defecto = request.form.get('default_session_duration')
             if duracion_por_defecto and duracion_por_defecto.isdigit():
                 establecer_configuracion('duracion_sesion_normal_minutos', duracion_por_defecto)
                 flash('Duración de sesión por defecto actualizada.')
             else:
                 flash('Duración de sesión por defecto inválida.')

        elif 'manage_user' in request.form:
            id_usuario = request.form.get('user_id')
            accion = request.form.get('action')

            usuario = obtener_usuario_por_id(id_usuario)

            if usuario:
                if accion == 'extend_session' and usuario.rol == 'Usuario':
                    usuario.expiracion_sesion = datetime.now() + timedelta(minutes=30) 
                    db.session.commit()
                    flash(f'Sesión del usuario {usuario.nombre_usuario} extendida.')
                elif accion == 'set_session_expiry' and usuario.rol == 'Usuario':
                    flash('Funcionalidad para establecer expiración de sesión específica pendiente.')
                elif accion == 'toggle_status':
                    if usuario.id != current_user.id:
                        if cambiar_estado_usuario(id_usuario):
                            estado = "activada" if usuario.esta_activo else "desactivada"
                            flash(f'Cuenta del usuario {usuario.nombre_usuario} {estado}.')
                        else:
                            flash(f'Error al cambiar el estado del usuario {usuario.nombre_usuario}.')
                    else:
                        flash('No puedes desactivar tu propia cuenta.')
                elif accion == 'delete_user':
                    if usuario.id != current_user.id:
                        if eliminar_usuario(id_usuario):
                            flash(f'Usuario {usuario.nombre_usuario} eliminado exitosamente.')
                        else:
                            flash(f'Error al eliminar usuario {usuario.nombre_usuario}.')
                    else:
                        flash('No puedes eliminar tu propio usuario.')
                else:
                    flash('Acción de gestión de usuario no válida.')
            else:
                flash('Usuario no encontrado.')

        return redirect(url_for('main.config'))

    usuarios = obtener_todos_usuarios()
    duracion_sesion_por_defecto = obtener_configuracion('duracion_sesion_normal_minutos') or '30'
    return render_template('config.html', users=usuarios, default_session_duration=duracion_sesion_por_defecto)

@main.route('/get_statistics')
@login_required
def obtener_estadisticas():
    estadisticas_datos = estadisticas.obtener_estadisticas()
    analisis_tiempo = estadisticas.obtener_analisis_tiempo()
    return jsonify({
        **estadisticas_datos,
        'time_analysis': analisis_tiempo,
        'ingresos_salidas': estadisticas_datos.get('ingresos_salidas', {'ingresos': 0, 'salidas': 0}),
        'tiempos_personas': estadisticas_datos.get('tiempos_personas', {})
    })