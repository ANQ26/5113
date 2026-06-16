from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
import uuid
from datetime import datetime

from .personality import Personality, PersonalityFactory, PersonalityType


class AgentState(str):
    IDLE = "idle"
    NEGOTIATING = "negotiating"
    WAITING = "waiting"
    DEAL_MADE = "deal_made"
    DEAL_FAILED = "deal_failed"


class BaseAgent(BaseModel, ABC):
    agent_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    personality: Personality
    
    budget: float = Field(ge=0.0)
    initial_budget: float = Field(ge=0.0)
    
    state: AgentState = AgentState.IDLE
    current_negotiation: Optional[str] = None
    
    negotiation_history: List[Dict[str, Any]] = Field(default_factory=list)
    completed_deals: List[Dict[str, Any]] = Field(default_factory=list)
    
    created_at: datetime = Field(default_factory=datetime.now)
    
    class Config:
        arbitrary_types_allowed = True
    
    def __init__(self, **data):
        super().__init__(**data)
        if 'budget' in data:
            self.initial_budget = data['budget']
    
    @abstractmethod
    def generate_response(self, 
                          negotiation_context: Dict[str, Any], 
                          counter_message: str) -> str:
        pass
    
    @abstractmethod
    def decide_price(self, 
                     base_price: float, 
                     round_number: int, 
                     max_rounds: int) -> float:
        pass
    
    @abstractmethod
    def evaluate_offer(self, 
                       price: float, 
                       product_details: Dict[str, Any], 
                       round_number: int) -> bool:
        pass
    
    def start_negotiation(self, negotiation_id: str):
        self.state = AgentState.NEGOTIATING
        self.current_negotiation = negotiation_id
    
    def end_negotiation(self, success: bool, deal_details: Optional[Dict[str, Any]] = None):
        if success and deal_details:
            self.state = AgentState.DEAL_MADE
            self.completed_deals.append(deal_details)
        else:
            self.state = AgentState.DEAL_FAILED
        
        self.current_negotiation = None
    
    def add_to_history(self, message: str, price: float, role: str, round_number: int):
        self.negotiation_history.append({
            "round": round_number,
            "role": role,
            "message": message,
            "price": price,
            "timestamp": datetime.now().isoformat()
        })
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "personality": self.personality.personality_type.value,
            "state": self.state,
            "initial_budget": self.initial_budget,
            "current_budget": self.budget,
            "total_deals": len(self.completed_deals),
            "total_negotiations": len(self.negotiation_history)
        }
    
    def reset(self):
        self.state = AgentState.IDLE
        self.current_negotiation = None
        self.budget = self.initial_budget
