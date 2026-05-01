from typing import Dict, Any, Optional
import random
import string

from .base import BaseAgent
from .buyer import BuyerAgent
from .seller import SellerAgent
from .personality import Personality, PersonalityFactory, PersonalityType


class AgentFactory:
    buyer_name_pool = [
        "小明", "小红", "小华", "小李", "小张", "小王", "小陈", "小林",
        "阿明", "阿红", "阿华", "阿李", "阿张", "阿王", "阿陈", "阿林"
    ]
    
    seller_name_pool = [
        "张老板", "李老板", "王老板", "陈老板", "林老板", "赵老板",
        "孙老板", "周老板", "吴老板", "郑老板"
    ]
    
    @staticmethod
    def create_buyer(
        budget: float,
        personality_type: Optional[PersonalityType] = None,
        target_price: Optional[float] = None,
        name: Optional[str] = None
    ) -> BuyerAgent:
        if personality_type is None:
            personality = PersonalityFactory.random_personality()
        else:
            personality = PersonalityFactory.create_personality(personality_type)
        
        if name is None:
            name = random.choice(AgentFactory.buyer_name_pool)
        
        return BuyerAgent(
            name=name,
            personality=personality,
            budget=budget,
            target_price=target_price
        )
    
    @staticmethod
    def create_seller(
        listed_price: float,
        personality_type: Optional[PersonalityType] = None,
        name: Optional[str] = None
    ) -> SellerAgent:
        if personality_type is None:
            personality = PersonalityFactory.random_personality()
        else:
            personality = PersonalityFactory.create_personality(personality_type)
        
        if name is None:
            name = random.choice(AgentFactory.seller_name_pool)
        
        return SellerAgent(
            name=name,
            personality=personality,
            budget=0,
            listed_price=listed_price
        )
    
    @staticmethod
    def create_buyers_batch(
        count: int,
        min_budget: float,
        max_budget: float,
        personality_types: Optional[list] = None
    ) -> list:
        buyers = []
        for _ in range(count):
            budget = random.uniform(min_budget, max_budget)
            
            if personality_types:
                personality_type = random.choice(personality_types)
            else:
                personality_type = None
            
            buyer = AgentFactory.create_buyer(
                budget=budget,
                personality_type=personality_type
            )
            buyers.append(buyer)
        
        return buyers
    
    @staticmethod
    def create_sellers_batch(
        count: int,
        min_price: float,
        max_price: float,
        personality_types: Optional[list] = None
    ) -> list:
        sellers = []
        for _ in range(count):
            listed_price = random.uniform(min_price, max_price)
            
            if personality_types:
                personality_type = random.choice(personality_types)
            else:
                personality_type = None
            
            seller = AgentFactory.create_seller(
                listed_price=listed_price,
                personality_type=personality_type
            )
            sellers.append(seller)
        
        return sellers
    
    @staticmethod
    def create_market_agents(
        buyer_count: int,
        seller_count: int,
        min_budget: float,
        max_budget: float,
        min_price: float,
        max_price: float
    ) -> Dict[str, list]:
        buyers = AgentFactory.create_buyers_batch(
            count=buyer_count,
            min_budget=min_budget,
            max_budget=max_budget
        )
        
        sellers = AgentFactory.create_sellers_batch(
            count=seller_count,
            min_price=min_price,
            max_price=max_price
        )
        
        return {
            "buyers": buyers,
            "sellers": sellers
        }
