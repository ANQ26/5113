from typing import Dict, Any, Optional, Set
from datetime import datetime
import asyncio
import websockets
from websockets.server import WebSocketServerProtocol
import threading
import json
import logging

from .handlers import WebSocketMessage, EventType, message_handler
from config.settings import settings
from negotiation.engine import negotiation_engine
from negotiation.context import NegotiationStatus
from products.manager import product_manager


class ConnectionManager:
    def __init__(self):
        self._active_connections: Dict[str, WebSocketServerProtocol] = {}
        self._subscriptions: Dict[str, Set[str]] = {}
        self._lock = threading.RLock()
        
        self._user_connections: Dict[str, str] = {}
        self._connection_users: Dict[str, str] = {}
    
    def get_connection(self, connection_id: str) -> Optional[WebSocketServerProtocol]:
        with self._lock:
            return self._active_connections.get(connection_id)
    
    def register_connection(self, connection: WebSocketServerProtocol) -> str:
        import uuid
        connection_id = str(uuid.uuid4())
        
        with self._lock:
            self._active_connections[connection_id] = connection
        
        return connection_id
    
    def unregister_connection(self, connection_id: str):
        with self._lock:
            if connection_id in self._active_connections:
                del self._active_connections[connection_id]
            
            if connection_id in self._connection_users:
                user_id = self._connection_users[connection_id]
                if user_id in self._user_connections:
                    del self._user_connections[user_id]
                del self._connection_users[connection_id]
            
            for channel, connections in self._subscriptions.items():
                if connection_id in connections:
                    connections.remove(connection_id)
    
    def associate_user(self, connection_id: str, user_id: str):
        with self._lock:
            self._user_connections[user_id] = connection_id
            self._connection_users[connection_id] = user_id
    
    def subscribe(self, connection_id: str, channel: str):
        with self._lock:
            if channel not in self._subscriptions:
                self._subscriptions[channel] = set()
            self._subscriptions[channel].add(connection_id)
    
    def unsubscribe(self, connection_id: str, channel: str):
        with self._lock:
            if channel in self._subscriptions:
                self._subscriptions[channel].discard(connection_id)
    
    async def broadcast(self, channel: str, message: WebSocketMessage):
        json_message = message.to_json()
        
        with self._lock:
            connections = list(self._subscriptions.get(channel, []))
        
        for connection_id in connections:
            connection = self.get_connection(connection_id)
            if connection:
                try:
                    await connection.send(json_message)
                except Exception as e:
                    logging.error(f"Error broadcasting to {connection_id}: {e}")
    
    async def send_to_user(self, user_id: str, message: WebSocketMessage):
        json_message = message.to_json()
        
        with self._lock:
            connection_id = self._user_connections.get(user_id)
        
        if connection_id:
            connection = self.get_connection(connection_id)
            if connection:
                try:
                    await connection.send(json_message)
                except Exception as e:
                    logging.error(f"Error sending to user {user_id}: {e}")
    
    async def send_to_connection(self, connection_id: str, message: WebSocketMessage):
        json_message = message.to_json()
        connection = self.get_connection(connection_id)
        
        if connection:
            try:
                await connection.send(json_message)
            except Exception as e:
                logging.error(f"Error sending to connection {connection_id}: {e}")
    
    def get_active_connections_count(self) -> int:
        with self._lock:
            return len(self._active_connections)


connection_manager = ConnectionManager()


class WebSocketServer:
    def __init__(self, host: str = None, port: int = None):
        self.host = host or settings.WS_HOST
        self.port = port or settings.WS_PORT
        self._server = None
        self._running = False
        
        self._setup_handlers()
    
    def _setup_handlers(self):
        message_handler.register_handler(EventType.SUBSCRIBE, self._handle_subscribe)
        message_handler.register_handler(EventType.UNSUBSCRIBE, self._handle_unsubscribe)
        message_handler.register_handler(EventType.PRODUCT_LIST, self._handle_product_list)
        message_handler.register_handler(EventType.PRODUCT_DETAIL, self._handle_product_detail)
        message_handler.register_handler(EventType.PRODUCT_SEARCH, self._handle_product_search)
        message_handler.register_handler(EventType.MARKET_STATS, self._handle_market_stats)
    
    async def _handle_subscribe(self, data: Dict[str, Any], connection) -> Dict[str, Any]:
        channel = data.get("channel")
        connection_id = getattr(connection, 'connection_id', None)
        
        if channel and connection_id:
            connection_manager.subscribe(connection_id, channel)
            return {"status": "subscribed", "channel": channel}
        
        return {"error": "Invalid channel or connection"}
    
    async def _handle_unsubscribe(self, data: Dict[str, Any], connection) -> Dict[str, Any]:
        channel = data.get("channel")
        connection_id = getattr(connection, 'connection_id', None)
        
        if channel and connection_id:
            connection_manager.unsubscribe(connection_id, channel)
            return {"status": "unsubscribed", "channel": channel}
        
        return {"error": "Invalid channel or connection"}
    
    async def _handle_product_list(self, data: Dict[str, Any], connection) -> Dict[str, Any]:
        category = data.get("category")
        min_price = data.get("min_price")
        max_price = data.get("max_price")
        limit = data.get("limit", 20)
        offset = data.get("offset", 0)
        
        products = product_manager.list_products(
            category=category,
            min_price=min_price,
            max_price=max_price,
            limit=limit,
            offset=offset
        )
        
        return {
            "products": [p.to_dict() for p in products],
            "total": len(products),
            "limit": limit,
            "offset": offset
        }
    
    async def _handle_product_detail(self, data: Dict[str, Any], connection) -> Dict[str, Any]:
        product_id = data.get("product_id")
        
        if not product_id:
            return {"error": "Product ID required"}
        
        product = product_manager.get_product(product_id)
        
        if product:
            product_manager.increment_view(product_id)
            return {"product": product.to_dict()}
        
        return {"error": "Product not found"}
    
    async def _handle_product_search(self, data: Dict[str, Any], connection) -> Dict[str, Any]:
        query = data.get("query", "")
        category = data.get("category")
        min_price = data.get("min_price")
        max_price = data.get("max_price")
        limit = data.get("limit", 20)
        
        products = product_manager.search_products(
            query=query,
            category=category,
            min_price=min_price,
            max_price=max_price,
            limit=limit
        )
        
        return {
            "products": [p.to_dict() for p in products],
            "query": query,
            "total": len(products)
        }
    
    async def _handle_market_stats(self, data: Dict[str, Any], connection) -> Dict[str, Any]:
        product_stats = product_manager.get_statistics()
        negotiation_stats = negotiation_engine.get_statistics()
        
        return {
            "products": product_stats,
            "negotiations": negotiation_stats,
            "active_connections": connection_manager.get_active_connections_count()
        }
    
    async def _handle_connection(self, websocket: WebSocketServerProtocol, path: str):
        connection_id = connection_manager.register_connection(websocket)
        websocket.connection_id = connection_id
        
        try:
            connect_message = WebSocketMessage(
                event=EventType.CONNECT,
                data={"connection_id": connection_id, "message": "Connected successfully"},
                timestamp=datetime.now()
            )
            await websocket.send(connect_message.to_json())
            
            async for message in websocket:
                try:
                    ws_message = WebSocketMessage.from_json(message)
                    response = await message_handler.handle_message(ws_message, websocket)
                    
                    if response:
                        await websocket.send(response.to_json())
                        
                except Exception as e:
                    error_message = WebSocketMessage(
                        event=EventType.ERROR,
                        data={"error": str(e)},
                        timestamp=datetime.now()
                    )
                    await websocket.send(error_message.to_json())
        
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            connection_manager.unregister_connection(connection_id)
    
    async def start(self):
        if self._running:
            return
        
        self._server = await websockets.serve(
            self._handle_connection,
            self.host,
            self.port
        )
        
        self._running = True
        logging.info(f"WebSocket server started on ws://{self.host}:{self.port}")
    
    async def stop(self):
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        
        self._running = False
        logging.info("WebSocket server stopped")
    
    async def broadcast_negotiation_update(self, negotiation_id: str, update_data: Dict[str, Any]):
        message = WebSocketMessage(
            event=EventType.NEGOTIATION_UPDATE,
            data={
                "negotiation_id": negotiation_id,
                **update_data
            },
            timestamp=datetime.now()
        )
        
        await connection_manager.broadcast(f"negotiation:{negotiation_id}", message)
        await connection_manager.broadcast("market:updates", message)
    
    async def broadcast_deal_made(self, negotiation_id: str, deal_data: Dict[str, Any]):
        message = WebSocketMessage(
            event=EventType.NEGOTIATION_COMPLETE,
            data={
                "negotiation_id": negotiation_id,
                "success": True,
                **deal_data
            },
            timestamp=datetime.now()
        )
        
        await connection_manager.broadcast(f"negotiation:{negotiation_id}", message)
        await connection_manager.broadcast("market:updates", message)
        await connection_manager.broadcast("market:deals", message)


ws_server = WebSocketServer()
