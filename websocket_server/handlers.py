from enum import Enum
from typing import Dict, Any, Optional
from pydantic import BaseModel
from datetime import datetime
import json


class EventType(str, Enum):
    CONNECT = "connect"
    DISCONNECT = "disconnect"
    ERROR = "error"
    
    PRODUCT_LIST = "product_list"
    PRODUCT_DETAIL = "product_detail"
    PRODUCT_SEARCH = "product_search"
    PRODUCT_CREATE = "product_create"
    
    MATCH_REQUEST = "match_request"
    MATCH_RESULT = "match_result"
    
    NEGOTIATION_START = "negotiation_start"
    NEGOTIATION_MESSAGE = "negotiation_message"
    NEGOTIATION_UPDATE = "negotiation_update"
    NEGOTIATION_COMPLETE = "negotiation_complete"
    
    SUBSCRIBE = "subscribe"
    UNSUBSCRIBE = "unsubscribe"
    
    MARKET_STATS = "market_stats"
    HEATMAP_UPDATE = "heatmap_update"


class WebSocketMessage(BaseModel):
    event: EventType
    data: Dict[str, Any]
    timestamp: datetime
    request_id: Optional[str] = None
    
    def to_json(self) -> str:
        return json.dumps({
            "event": self.event.value,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
            "request_id": self.request_id
        })
    
    @classmethod
    def from_json(cls, json_str: str) -> 'WebSocketMessage':
        data = json.loads(json_str)
        return cls(
            event=EventType(data.get("event")),
            data=data.get("data", {}),
            timestamp=datetime.fromisoformat(data.get("timestamp", datetime.now().isoformat())),
            request_id=data.get("request_id")
        )


class MessageHandler:
    def __init__(self):
        self._handlers: Dict[EventType, callable] = {}
    
    def register_handler(self, event: EventType, handler: callable):
        self._handlers[event] = handler
    
    async def handle_message(self, message: WebSocketMessage, connection) -> Optional[WebSocketMessage]:
        handler = self._handlers.get(message.event)
        
        if handler:
            try:
                result = await handler(message.data, connection)
                return WebSocketMessage(
                    event=message.event,
                    data=result if result else {"status": "success"},
                    timestamp=datetime.now(),
                    request_id=message.request_id
                )
            except Exception as e:
                return WebSocketMessage(
                    event=EventType.ERROR,
                    data={"error": str(e)},
                    timestamp=datetime.now(),
                    request_id=message.request_id
                )
        else:
            return WebSocketMessage(
                event=EventType.ERROR,
                data={"error": f"Unknown event type: {message.event}"},
                timestamp=datetime.now(),
                request_id=message.request_id
            )
    
    def create_response(self, event: EventType, data: Dict[str, Any], request_id: Optional[str] = None) -> WebSocketMessage:
        return WebSocketMessage(
            event=event,
            data=data,
            timestamp=datetime.now(),
            request_id=request_id
        )
    
    def create_error_response(self, error_message: str, request_id: Optional[str] = None) -> WebSocketMessage:
        return WebSocketMessage(
            event=EventType.ERROR,
            data={"error": error_message},
            timestamp=datetime.now(),
            request_id=request_id
        )


message_handler = MessageHandler()
