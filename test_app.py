import unittest
import os
import jwt
from datetime import datetime, timedelta
from unittest.mock import patch

# Importar la fábrica de la aplicación
from app import create_app

# Establecer variables de entorno para pruebas
os.environ['FLASK_ENV'] = 'testing'
JWT_SECRET = 'test-secret-key'

def generate_jwt(user_id, secret=JWT_SECRET, expired=False):
    """Genera un token JWT para las pruebas."""
    payload = {
        'user_id': user_id,
        'exp': datetime.utcnow() + timedelta(minutes=5)
    }
    if expired:
        payload['exp'] = datetime.utcnow() - timedelta(seconds=1)
    return jwt.encode(payload, secret, algorithm='HS256')

class TestNotificationService(unittest.TestCase):

    def setUp(self):
        """Crea una nueva instancia de la app para cada prueba."""
        self.app, self.socketio = create_app(testing=True)
        self.app.config['SECRET_KEY'] = JWT_SECRET
        self.client = self.app.test_client()

    # --- Pruebas de Conexión ---
    def test_connect_with_user_id_in_testing(self):
        """En modo de prueba, la conexión con user_id debe ser exitosa."""
        socket_client = self.socketio.test_client(self.app, query_string='?user_id=test_user')
        self.assertTrue(socket_client.is_connected())
        socket_client.disconnect()

    def test_connect_with_valid_jwt(self):
        """La conexión con un JWT válido debe ser exitosa."""
        token = generate_jwt('jwt_user')
        socket_client = self.socketio.test_client(self.app, query_string=f'?token={token}')
        self.assertTrue(socket_client.is_connected())
        socket_client.disconnect()

    def test_connect_with_invalid_jwt(self):
        """La conexión con un JWT inválido (firma incorrecta) debe ser rechazada."""
        token = generate_jwt('invalid_jwt_user', secret='wrong-secret')
        socket_client = self.socketio.test_client(self.app, query_string=f'?token={token}')
        self.assertFalse(socket_client.is_connected())

    def test_connect_with_expired_jwt(self):
        """La conexión con un JWT expirado debe ser rechazada."""
        token = generate_jwt('expired_jwt_user', expired=True)
        socket_client = self.socketio.test_client(self.app, query_string=f'?token={token}')
        self.assertFalse(socket_client.is_connected())

    def test_connect_without_auth(self):
        """La conexión sin ningún tipo de autenticación debe ser rechazada."""
        socket_client = self.socketio.test_client(self.app)
        self.assertFalse(socket_client.is_connected())

    # --- Pruebas de API y Emisión de Eventos ---
    @patch('flask_socketio.SocketIO.emit')
    def test_api_notification(self, mock_emit):
        """La ruta /api/notificacion debe emitir un evento 'notification:new'."""
        user_id = 'notif_user'
        room = f"user_{user_id}"
        # Conectar un cliente para que la sala exista
        client = self.socketio.test_client(self.app, query_string=f'?user_id={user_id}')
        
        # Llamar a la API
        response = self.client.post('/api/notificacion', json={
            'user_id': user_id,
            'message': 'Este es un mensaje'
        })
        
        # Verificar la respuesta de la API
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['success'])
        
        # Verificar que el evento fue emitido a la sala correcta
        mock_emit.assert_called_once()
        args, kwargs = mock_emit.call_args
        self.assertEqual(args[0], 'notification:new') # Nombre del evento
        self.assertEqual(kwargs['to'], room) # Sala de destino
        self.assertEqual(args[1]['message'], 'Este es un mensaje') # Payload

        client.disconnect()

    @patch('flask_socketio.SocketIO.emit')
    def test_api_order_update(self, mock_emit):
        """La ruta /api/order_update debe emitir un evento 'order:update'."""
        user_id = 'order_user'
        order_id = 'abc-123'
        room = f"user_{user_id}"
        client = self.socketio.test_client(self.app, query_string=f'?user_id={user_id}')

        response = self.client.post('/api/order_update', json={
            'user_id': user_id,
            'order_id': order_id,
            'new_state': 'Entregado'
        })
        
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['success'])
        
        mock_emit.assert_called_once()
        args, kwargs = mock_emit.call_args
        self.assertEqual(args[0], 'order:update')
        self.assertEqual(kwargs['to'], room)
        self.assertEqual(args[1]['order_id'], order_id)
        self.assertEqual(args[1]['new_state'], 'Entregado')

        client.disconnect()

    # --- Pruebas de Health Check ---
    def test_health_check(self):
        """La ruta /health debe devolver un estado 'ok'."""
        response = self.client.get('/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['status'], 'ok')

if __name__ == '__main__':
    unittest.main()