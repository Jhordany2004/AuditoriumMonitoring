from app import create_app
from app.socketio_events import socketio


app = create_app()

if __name__ == '__main__':
    # Iniciar la aplicación Flask con Socket.IO
    socketio.run(app, debug=True, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)    