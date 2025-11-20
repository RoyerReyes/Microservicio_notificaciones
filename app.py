import os
import jwt
import logging
from datetime import datetime
from flask import Flask, request, jsonify
from flask_socketio import SocketIO, join_room, emit, leave_room

# Este diccionario es un placeholder para el estado.
# En un sistema real con múltiples workers, esto DEBE ser reemplazado
# por un sistema de estado compartido como Redis.
sid_to_user = {}

def create_app(testing=False):
    """Fábrica de la aplicación Flask y SocketIO."""
    app = Flask(__name__)
    app.config['TESTING'] = testing
    app.config['SECRET_KEY'] = os.environ.get('JWT_SECRET', 'a_default_secret')

    if not app.debug or testing:
        logging.basicConfig(level=logging.INFO)
        app.logger.setLevel(logging.INFO)

    # Crear la instancia de SocketIO DENTRO de la fábrica
    message_queue = None if testing else os.environ.get('REDIS_URL')
    socketio = SocketIO(app, message_queue=message_queue, cors_allowed_origins="*")

    # --- Definición de handlers y rutas DENTRO de la fábrica ---
    @app.route('/health')
    def health_check():
        return jsonify(status="ok")

    @socketio.on('connect')
    def handle_connect():
        token = request.args.get('token')
        user_id = None
        
        # En modo prueba, permitir conexión por user_id
        if app.config['TESTING'] and request.args.get('user_id'):
            user_id = request.args.get('user_id')
        elif token:
            try:
                decoded = jwt.decode(token, app.config['SECRET_KEY'], algorithms=["HS256"])
                user_id = decoded.get('user_id')
            except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
                return False # Falla silenciosa en conexión
        
        if not user_id:
            return False

        user_room = f"user_{user_id}"
        join_room(user_room)
        sid_to_user[request.sid] = user_id
        app.logger.info(f"Cliente conectado: user_id={user_id}, sid={request.sid}, sala={user_room}")

    @socketio.on('disconnect')
    def handle_disconnect():
        user_id = sid_to_user.pop(request.sid, None)
        if user_id:
            app.logger.info(f"Cliente desconectado: user_id={user_id}, sid={request.sid}")

    @app.route('/api/notificacion', methods=['POST'])
    def trigger_notification():
        data = request.get_json()
        user_id = data.get('user_id')
        if not user_id:
            return jsonify(error="Falta user_id"), 400
        
        room = f"user_{user_id}"
        payload = {
            'message': data.get('message', ''),
            'type': data.get('type', 'info'),
            'timestamp': datetime.utcnow().isoformat() + 'Z'
        }
        socketio.emit('notification:new', payload, to=room)
        return jsonify(success=True)

    @app.route('/api/order_update', methods=['POST'])
    def trigger_order_update():
        data = request.get_json()
        user_id = data.get('user_id')
        order_id = data.get('order_id')
        if not user_id or not order_id:
            return jsonify(error="Falta user_id o order_id"), 400
            
        room = f"user_{user_id}"
        payload = {
            'order_id': order_id,
            'new_state': data.get('new_state', 'desconocido'),
            'timestamp': datetime.utcnow().isoformat() + 'Z'
        }
        socketio.emit('order:update', payload, to=room)
        return jsonify(success=True)

    return app, socketio

if __name__ == '__main__':
    app, socketio_instance = create_app()
    app.logger.info("Iniciando servicio de notificaciones Flask-SocketIO...")
    socketio_instance.run(app, host='0.0.0.0', port=5003, debug=True, allow_unsafe_werkzeug=True)