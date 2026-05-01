from enum import Enum
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field


class PersonalityType(str, Enum):
    STINGY = "stingy"
    GENEROUS = "generous"
    RATIONAL = "rational"
    IMPULSIVE = "impulsive"


class Personality(BaseModel):
    personality_type: PersonalityType
    name: str
    description: str
    
    negotiation_aggressiveness: float = Field(ge=0.0, le=1.0)
    compromise_rate: float = Field(ge=0.0, le=1.0)
    patience: float = Field(ge=0.0, le=1.0)
    risk_tolerance: float = Field(ge=0.0, le=1.0)
    communication_style: str
    
    price_sensitivity: float = Field(ge=0.0, le=1.0)
    quality_priority: float = Field(ge=0.0, le=1.0)
    urgency_factor: float = Field(ge=0.0, le=1.0)
    
    def calculate_bid_adjustment(self, base_price: float, round_number: int) -> float:
        adjustment = 0.0
        
        if self.personality_type == PersonalityType.STINGY:
            adjustment = -base_price * 0.1 * (1 + round_number * 0.05)
        elif self.personality_type == PersonalityType.GENEROUS:
            adjustment = base_price * 0.05 * (1 + round_number * 0.05)
        elif self.personality_type == PersonalityType.RATIONAL:
            adjustment = base_price * 0.02 * round_number
        elif self.personality_type == PersonalityType.IMPULSIVE:
            adjustment = base_price * 0.08 * round_number
        
        return max(-base_price * 0.3, min(base_price * 0.2, adjustment))
    
    def should_compromise(self, current_round: int, max_rounds: int) -> bool:
        round_progress = current_round / max_rounds
        compromise_chance = self.compromise_rate + (round_progress * 0.3)
        
        if self.personality_type == PersonalityType.STINGY:
            compromise_chance *= 0.5
        elif self.personality_type == PersonalityType.GENEROUS:
            compromise_chance *= 1.5
        elif self.personality_type == PersonalityType.IMPULSIVE:
            compromise_chance *= (1.2 if round_progress > 0.5 else 0.8)
        
        import random
        return random.random() < min(compromise_chance, 0.95)
    
    def generate_communication_style_prompt(self) -> str:
        style_map = {
            PersonalityType.STINGY: "你非常注重价格，总是试图得到最优惠的价格。你说话直接，不喜欢浪费时间。",
            PersonalityType.GENEROUS: "你比较慷慨，更注重交易的顺利完成而不是追求极端低价。你说话友好，愿意妥协。",
            PersonalityType.RATIONAL: "你非常理性，会基于市场价格和商品价值做出判断。你说话有逻辑，注重事实和数据。",
            PersonalityType.IMPULSIVE: "你比较冲动，容易受到情绪影响。你可能会突然改变主意，或者因为喜欢商品而愿意支付更高价格。"
        }
        return style_map.get(self.personality_type, self.communication_style)


class PersonalityFactory:
    @staticmethod
    def create_personality(personality_type: PersonalityType) -> Personality:
        personality_configs = {
            PersonalityType.STINGY: {
                "name": "吝啬型",
                "description": "非常注重价格，总是试图得到最优惠的价格",
                "negotiation_aggressiveness": 0.9,
                "compromise_rate": 0.2,
                "patience": 0.8,
                "risk_tolerance": 0.3,
                "communication_style": "直接、坚持",
                "price_sensitivity": 0.95,
                "quality_priority": 0.4,
                "urgency_factor": 0.3
            },
            PersonalityType.GENEROUS: {
                "name": "豪爽型",
                "description": "比较慷慨，更注重交易的顺利完成",
                "negotiation_aggressiveness": 0.3,
                "compromise_rate": 0.8,
                "patience": 0.6,
                "risk_tolerance": 0.6,
                "communication_style": "友好、灵活",
                "price_sensitivity": 0.4,
                "quality_priority": 0.7,
                "urgency_factor": 0.7
            },
            PersonalityType.RATIONAL: {
                "name": "理性型",
                "description": "基于市场价格和商品价值做出判断",
                "negotiation_aggressiveness": 0.5,
                "compromise_rate": 0.5,
                "patience": 0.9,
                "risk_tolerance": 0.4,
                "communication_style": "逻辑、数据驱动",
                "price_sensitivity": 0.7,
                "quality_priority": 0.8,
                "urgency_factor": 0.4
            },
            PersonalityType.IMPULSIVE: {
                "name": "冲动型",
                "description": "容易受到情绪影响，决策变化快",
                "negotiation_aggressiveness": 0.7,
                "compromise_rate": 0.6,
                "patience": 0.3,
                "risk_tolerance": 0.8,
                "communication_style": "情绪化、直接",
                "price_sensitivity": 0.5,
                "quality_priority": 0.6,
                "urgency_factor": 0.9
            }
        }
        
        config = personality_configs[personality_type]
        return Personality(
            personality_type=personality_type,
            **config
        )
    
    @staticmethod
    def random_personality() -> Personality:
        import random
        personality_types = list(PersonalityType)
        random_type = random.choice(personality_types)
        return PersonalityFactory.create_personality(random_type)
