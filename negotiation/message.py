from enum import Enum
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


class MessageType(str, Enum):
    INITIAL_OFFER = "initial_offer"
    COUNTER_OFFER = "counter_offer"
    ACCEPT = "accept"
    REJECT = "reject"
    PROPOSAL = "proposal"
    QUESTION = "question"
    INFORMATION = "information"
    TERMINATE = "terminate"


class NegotiationMessage(BaseModel):
    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    negotiation_id: str
    round_number: int
    
    sender_id: str
    sender_role: str
    receiver_id: str
    
    message_type: MessageType
    content: str
    
    price: Optional[float] = None
    previous_price: Optional[float] = None
    
    intent: Optional[str] = None
    emotions: Optional[Dict[str, float]] = None
    
    created_at: datetime = Field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "negotiation_id": self.negotiation_id,
            "round_number": self.round_number,
            "sender_id": self.sender_id,
            "sender_role": self.sender_role,
            "receiver_id": self.receiver_id,
            "message_type": self.message_type.value,
            "content": self.content,
            "price": self.price,
            "previous_price": self.previous_price,
            "intent": self.intent,
            "emotions": self.emotions,
            "created_at": self.created_at.isoformat()
        }
    
    @classmethod
    def create_initial_offer(cls,
                            negotiation_id: str,
                            sender_id: str,
                            sender_role: str,
                            receiver_id: str,
                            content: str,
                            price: float) -> 'NegotiationMessage':
        return cls(
            negotiation_id=negotiation_id,
            round_number=1,
            sender_id=sender_id,
            sender_role=sender_role,
            receiver_id=receiver_id,
            message_type=MessageType.INITIAL_OFFER,
            content=content,
            price=price
        )
    
    @classmethod
    def create_counter_offer(cls,
                           negotiation_id: str,
                           round_number: int,
                           sender_id: str,
                           sender_role: str,
                           receiver_id: str,
                           content: str,
                           price: float,
                           previous_price: float) -> 'NegotiationMessage':
        return cls(
            negotiation_id=negotiation_id,
            round_number=round_number,
            sender_id=sender_id,
            sender_role=sender_role,
            receiver_id=receiver_id,
            message_type=MessageType.COUNTER_OFFER,
            content=content,
            price=price,
            previous_price=previous_price
        )
    
    @classmethod
    def create_accept(cls,
                     negotiation_id: str,
                     round_number: int,
                     sender_id: str,
                     sender_role: str,
                     receiver_id: str,
                     content: str,
                     price: float) -> 'NegotiationMessage':
        return cls(
            negotiation_id=negotiation_id,
            round_number=round_number,
            sender_id=sender_id,
            sender_role=sender_role,
            receiver_id=receiver_id,
            message_type=MessageType.ACCEPT,
            content=content,
            price=price
        )
    
    @classmethod
    def create_reject(cls,
                     negotiation_id: str,
                     round_number: int,
                     sender_id: str,
                     sender_role: str,
                     receiver_id: str,
                     content: str) -> 'NegotiationMessage':
        return cls(
            negotiation_id=negotiation_id,
            round_number=round_number,
            sender_id=sender_id,
            sender_role=sender_role,
            receiver_id=receiver_id,
            message_type=MessageType.REJECT,
            content=content
        )
    
    @classmethod
    def create_terminate(cls,
                        negotiation_id: str,
                        round_number: int,
                        sender_id: str,
                        sender_role: str,
                        receiver_id: str,
                        content: str) -> 'NegotiationMessage':
        return cls(
            negotiation_id=negotiation_id,
            round_number=round_number,
            sender_id=sender_id,
            sender_role=sender_role,
            receiver_id=receiver_id,
            message_type=MessageType.TERMINATE,
            content=content
        )
