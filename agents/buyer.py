from typing import Dict, Any, Optional
import random
from datetime import datetime

from .base import BaseAgent, AgentState
from .personality import PersonalityType


class BuyerAgent(BaseAgent):
    target_price: Optional[float] = None
    max_acceptable_price: float = 0.0
    min_acceptable_price: float = 0.0
    
    def __init__(self, **data):
        super().__init__(**data)
        if 'target_price' in data and data['target_price'] is not None:
            self.set_price_range(data['target_price'])
    
    def set_price_range(self, target_price: float):
        self.target_price = target_price
        
        price_sensitivity = self.personality.price_sensitivity
        
        if self.personality.personality_type == PersonalityType.STINGY:
            self.min_acceptable_price = target_price * 0.6
            self.max_acceptable_price = target_price * 0.9
        elif self.personality.personality_type == PersonalityType.GENEROUS:
            self.min_acceptable_price = target_price * 0.8
            self.max_acceptable_price = target_price * 1.2
        elif self.personality.personality_type == PersonalityType.RATIONAL:
            self.min_acceptable_price = target_price * 0.7
            self.max_acceptable_price = target_price * 1.1
        elif self.personality.personality_type == PersonalityType.IMPULSIVE:
            self.min_acceptable_price = target_price * 0.75
            self.max_acceptable_price = target_price * 1.3
        
        self.max_acceptable_price = min(self.max_acceptable_price, self.budget)
    
    def decide_price(self, 
                     base_price: float, 
                     round_number: int, 
                     max_rounds: int) -> float:
        if self.target_price is None:
            self.set_price_range(base_price)
        
        adjustment = self.personality.calculate_bid_adjustment(self.target_price, round_number)
        proposed_price = self.target_price + adjustment
        
        if self.personality.should_compromise(round_number, max_rounds):
            compromise_factor = 0.05 * round_number
            proposed_price = min(proposed_price + (self.target_price * compromise_factor), 
                                 self.max_acceptable_price)
        
        proposed_price = max(self.min_acceptable_price, 
                            min(proposed_price, self.max_acceptable_price, self.budget))
        
        return round(proposed_price, 2)
    
    def evaluate_offer(self, 
                       price: float, 
                       product_details: Dict[str, Any], 
                       round_number: int) -> bool:
        if self.target_price is None:
            self.target_price = product_details.get('base_price', price)
            self.set_price_range(self.target_price)
        
        if price <= self.max_acceptable_price:
            if self.personality.personality_type == PersonalityType.STINGY:
                return price <= self.target_price * 0.95
            elif self.personality.personality_type == PersonalityType.GENEROUS:
                return True
            elif self.personality.personality_type == PersonalityType.RATIONAL:
                return price <= self.target_price * 1.05
            elif self.personality.personality_type == PersonalityType.IMPULSIVE:
                if random.random() < self.personality.urgency_factor:
                    return price <= self.max_acceptable_price * 1.1
                return price <= self.target_price * 1.1
        
        return False
    
    def generate_response(self, 
                          negotiation_context: Dict[str, Any], 
                          counter_message: str) -> str:
        personality_prompt = self.personality.generate_communication_style_prompt()
        
        context = negotiation_context.get('context', '')
        current_round = negotiation_context.get('round', 1)
        my_price = negotiation_context.get('my_price', 0)
        counter_price = negotiation_context.get('counter_price', 0)
        
        system_prompt = f"""你是一个模拟的二手交易市场的买家。{personality_prompt}

当前谈判轮次: 第 {current_round} 轮
你的预算: {self.budget} 元
你的目标价格: {self.target_price} 元
你能接受的最高价格: {self.max_acceptable_price} 元

对方（卖家）的最新报价: {counter_price} 元
你的上一轮出价: {my_price} 元

商品信息:
{context}

请根据你的性格，用自然语言回复对方。你可以：
1. 接受价格 - 如果价格在你可接受范围内
2. 提出新的出价 - 给出你愿意支付的价格
3. 拒绝交易 - 如果价格超出你的预期

请用中文回复，保持口语化，像真实的人在聊天一样。不要只说价格，要给出理由。"""

        try:
            from langchain_openai import ChatOpenAI
            from langchain_core.messages import HumanMessage, SystemMessage
            
            llm = ChatOpenAI(
                model="gpt-3.5-turbo",
                temperature=0.7
            )
            
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=f"卖家说: {counter_message}\n\n请给出你的回复:")
            ]
            
            response = llm.invoke(messages)
            return response.content
        except Exception as e:
            return self._generate_fallback_response(counter_price, my_price, current_round)
    
    def _generate_fallback_response(self, counter_price: float, my_price: float, round_number: int) -> str:
        if self.personality.personality_type == PersonalityType.STINGY:
            if counter_price > my_price * 1.1:
                return f"这个价格太贵了，我最多只能出 {my_price} 元。"
            return f"我可以加到 {my_price * 1.05:.2f} 元，不能再多了。"
        elif self.personality.personality_type == PersonalityType.GENEROUS:
            if counter_price <= self.max_acceptable_price:
                return f"好吧，这个价格我可以接受。"
            return f"价格有点高，但我可以出 {min(counter_price * 0.95, self.max_acceptable_price):.2f} 元。"
        elif self.personality.personality_type == PersonalityType.RATIONAL:
            avg_price = (my_price + counter_price) / 2
            return f"根据市场行情，我觉得 {avg_price:.2f} 元是个合理的价格。"
        elif self.personality.personality_type == PersonalityType.IMPULSIVE:
            if counter_price <= self.max_acceptable_price * 1.05:
                return f"行吧，我买了！"
            return f"这个价格我不能接受，你看 {my_price * 1.1:.2f} 元怎么样？"
        
        return f"我觉得这个价格还可以商量。"
