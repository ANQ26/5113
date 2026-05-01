from enum import Enum
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from datetime import datetime
import uuid

from .message import NegotiationMessage


class NegotiationStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    SUCCESS = "success"
    FAILED = "failed"
    TERMINATED = "terminated"


class NegotiationRound(BaseModel):
    round_number: int
    buyer_message: Optional[NegotiationMessage] = None
    seller_message: Optional[NegotiationMessage] = None
    
    buyer_price: Optional[float] = None
    seller_price: Optional[float] = None
    
    started_at: datetime = Field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "round_number": self.round_number,
            "buyer_message": self.buyer_message.to_dict() if self.buyer_message else None,
            "seller_message": self.seller_message.to_dict() if self.seller_message else None,
            "buyer_price": self.buyer_price,
            "seller_price": self.seller_price,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None
        }


class NegotiationContext(BaseModel):
    negotiation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    
    product_id: str
    product_name: str
    product_details: Dict[str, Any]
    
    buyer_id: str
    buyer_name: str
    buyer_personality: str
    
    seller_id: str
    seller_name: str
    seller_personality: str
    
    initial_price: float
    current_buyer_price: Optional[float] = None
    current_seller_price: Optional[float] = None
    
    status: NegotiationStatus = NegotiationStatus.PENDING
    current_round: int = 0
    max_rounds: int = 10
    
    rounds: List[NegotiationRound] = Field(default_factory=list)
    messages: List[NegotiationMessage] = Field(default_factory=list)
    
    started_at: datetime = Field(default_factory=datetime.now)
    ended_at: Optional[datetime] = None
    
    final_price: Optional[float] = None
    winner: Optional[str] = None
    
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    def start_negotiation(self) -> bool:
        if self.status != NegotiationStatus.PENDING:
            return False
        
        self.status = NegotiationStatus.ACTIVE
        self.current_round = 1
        self.started_at = datetime.now()
        
        self.rounds.append(NegotiationRound(round_number=1))
        return True
    
    def add_message(self, message: NegotiationMessage) -> bool:
        if self.status != NegotiationStatus.ACTIVE:
            return False
        
        self.messages.append(message)
        
        current_round_obj = self._get_current_round()
        if current_round_obj:
            if message.sender_role == "buyer":
                current_round_obj.buyer_message = message
                current_round_obj.buyer_price = message.price
                self.current_buyer_price = message.price
            elif message.sender_role == "seller":
                current_round_obj.seller_message = message
                current_round_obj.seller_price = message.price
                self.current_seller_price = message.price
        
        return True
    
    def _get_current_round(self) -> Optional[NegotiationRound]:
        if not self.rounds:
            return None
        return self.rounds[-1]
    
    def advance_round(self) -> bool:
        if self.status != NegotiationStatus.ACTIVE:
            return False
        
        current_round_obj = self._get_current_round()
        if current_round_obj:
            current_round_obj.completed_at = datetime.now()
        
        self.current_round += 1
        
        if self.current_round > self.max_rounds:
            self.status = NegotiationStatus.FAILED
            self.ended_at = datetime.now()
            return False
        
        self.rounds.append(NegotiationRound(round_number=self.current_round))
        return True
    
    def complete_successfully(self, final_price: float, winner: str) -> bool:
        if self.status != NegotiationStatus.ACTIVE:
            return False
        
        self.status = NegotiationStatus.SUCCESS
        self.final_price = final_price
        self.winner = winner
        self.ended_at = datetime.now()
        
        current_round_obj = self._get_current_round()
        if current_round_obj:
            current_round_obj.completed_at = datetime.now()
        
        return True
    
    def terminate(self) -> bool:
        if self.status != NegotiationStatus.ACTIVE:
            return False
        
        self.status = NegotiationStatus.TERMINATED
        self.ended_at = datetime.now()
        
        current_round_obj = self._get_current_round()
        if current_round_obj:
            current_round_obj.completed_at = datetime.now()
        
        return True
    
    def get_negotiation_summary(self) -> Dict[str, Any]:
        return {
            "negotiation_id": self.negotiation_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "buyer": {
                "id": self.buyer_id,
                "name": self.buyer_name,
                "personality": self.buyer_personality
            },
            "seller": {
                "id": self.seller_id,
                "name": self.seller_name,
                "personality": self.seller_personality
            },
            "status": self.status.value,
            "initial_price": self.initial_price,
            "current_buyer_price": self.current_buyer_price,
            "current_seller_price": self.current_seller_price,
            "final_price": self.final_price,
            "winner": self.winner,
            "current_round": self.current_round,
            "max_rounds": self.max_rounds,
            "total_rounds_completed": len([r for r in self.rounds if r.completed_at]),
            "total_messages": len(self.messages),
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "duration_seconds": (self.ended_at - self.started_at).total_seconds() if self.ended_at else None
        }
    
    def get_price_history(self) -> List[Dict[str, Any]]:
        history = []
        for r in self.rounds:
            if r.buyer_price is not None or r.seller_price is not None:
                history.append({
                    "round": r.round_number,
                    "buyer_price": r.buyer_price,
                    "seller_price": r.seller_price
                })
        return history
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "negotiation_id": self.negotiation_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "product_details": self.product_details,
            "buyer_id": self.buyer_id,
            "buyer_name": self.buyer_name,
            "buyer_personality": self.buyer_personality,
            "seller_id": self.seller_id,
            "seller_name": self.seller_name,
            "seller_personality": self.seller_personality,
            "initial_price": self.initial_price,
            "current_buyer_price": self.current_buyer_price,
            "current_seller_price": self.current_seller_price,
            "status": self.status.value,
            "current_round": self.current_round,
            "max_rounds": self.max_rounds,
            "rounds": [r.to_dict() for r in self.rounds],
            "messages": [m.to_dict() for m in self.messages],
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "final_price": self.final_price,
            "winner": self.winner,
            "metadata": self.metadata
        }
