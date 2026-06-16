from typing import Dict, Any, Optional
import random
from datetime import datetime

from .base import BaseAgent, AgentState
from .personality import PersonalityType


class SellerAgent(BaseAgent):
    listed_price: float = 0.0
    min_acceptable_price: float = 0.0
    ideal_price: float = 0.0
    
    def __init__(self, **data):
        super().__init__(**data)
        if 'listed_price' in data:
            self.set_price_range(data['listed_price'])
    
    def set_price_range(self, listed_price: float):
        self.listed_price = listed_price
        self.ideal_price = listed_price
        
        if self.personality.personality_type == PersonalityType.STINGY:
            self.min_acceptable_price = listed_price * 0.9
            self.ideal_price = listed_price * 1.1
        elif self.personality.personality_type == PersonalityType.GENEROUS:
            self.min_acceptable_price = listed_price * 0.7
            self.ideal_price = listed_price * 0.95
        elif self.personality.personality_type == PersonalityType.RATIONAL:
            self.min_acceptable_price = listed_price * 0.8
            self.ideal_price = listed_price
        elif self.personality.personality_type == PersonalityType.IMPULSIVE:
            self.min_acceptable_price = listed_price * 0.75
            self.ideal_price = listed_price * 1.05
    
    def decide_price(self, 
                     base_price: float, 
                     round_number: int, 
                     max_rounds: int) -> float:
        if self.listed_price == 0:
            self.set_price_range(base_price)
        
        adjustment = self.personality.calculate_bid_adjustment(self.listed_price, round_number)
        
        if self.personality.personality_type == PersonalityType.STINGY:
            proposed_price = self.ideal_price - (abs(adjustment) * 0.3)
        elif self.personality.personality_type == PersonalityType.GENEROUS:
            proposed_price = self.ideal_price + adjustment
        elif self.personality.personality_type == PersonalityType.RATIONAL:
            proposed_price = self.listed_price - (round_number * 0.02 * self.listed_price)
        else:
            proposed_price = self.ideal_price + adjustment
        
        if self.personality.should_compromise(round_number, max_rounds):
            compromise_factor = 0.03 * round_number
            proposed_price = max(proposed_price - (self.listed_price * compromise_factor),
                                self.min_acceptable_price)
        
        proposed_price = max(self.min_acceptable_price, 
                            min(proposed_price, self.ideal_price * 1.2))
        
        return round(proposed_price, 2)
    
    def evaluate_offer(self, 
                       price: float, 
                       product_details: Dict[str, Any], 
                       round_number: int) -> bool:
        if self.listed_price == 0:
            self.listed_price = product_details.get('listed_price', price)
            self.set_price_range(self.listed_price)
        
        if price >= self.min_acceptable_price:
            if self.personality.personality_type == PersonalityType.STINGY:
                return price >= self.ideal_price * 0.95
            elif self.personality.personality_type == PersonalityType.GENEROUS:
                return True
            elif self.personality.personality_type == PersonalityType.RATIONAL:
                return price >= self.listed_price * 0.9
            elif self.personality.personality_type == PersonalityType.IMPULSIVE:
                if random.random() < self.personality.urgency_factor:
                    return price >= self.min_acceptable_price * 0.9
                return price >= self.listed_price * 0.95
        
        return False
    
    def generate_response(self, 
                          negotiation_context: Dict[str, Any], 
                          counter_message: str) -> str:
        personality_prompt = self.personality.generate_communication_style_prompt()
        
        context = negotiation_context.get('context', '')
        current_round = negotiation_context.get('round', 1)
        my_price = negotiation_context.get('my_price', 0)
        counter_price = negotiation_context.get('counter_price', 0)
        
        system_prompt = f"""你是一个模拟的二手交易市场的卖家。{personality_prompt}

当前谈判轮次: 第 {current_round} 轮
你的挂牌价格: {self.listed_price} 元
你理想的价格: {self.ideal_price} 元
你能接受的最低价格: {self.min_acceptable_price} 元

对方（买家）的最新出价: {counter_price} 元
你的上一轮报价: {my_price} 元

商品信息:
{context}

请根据你的性格，用自然语言回复对方。你可以：
1. 接受价格 - 如果价格在你可接受范围内
2. 提出新的报价 - 给出你期望的价格
3. 拒绝交易 - 如果价格低于你的预期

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
                HumanMessage(content=f"买家说: {counter_message}\n\n请给出你的回复:")
            ]
            
            response = llm.invoke(messages)
            return response.content
        except Exception as e:
            return self._generate_fallback_response(counter_price, my_price, current_round)
    
    def _generate_fallback_response(self, counter_price: float, my_price: float, round_number: int) -> str:
        if self.personality.personality_type == PersonalityType.STINGY:
            if counter_price < self.min_acceptable_price:
                return f"这个价格太低了，我最少要 {self.min_acceptable_price} 元。"
            if counter_price < self.ideal_price:
                return f"价格可以商量，但不能低于 {self.ideal_price * 0.98:.2f} 元。"
            return f"这个价格可以，成交！"
        elif self.personality.personality_type == PersonalityType.GENEROUS:
            if counter_price >= self.min_acceptable_price:
                return f"好吧，这个价格我可以接受。"
            return f"价格确实有点低，你看 {max(counter_price * 1.1, self.min_acceptable_price):.2f} 元怎么样？"
        elif self.personality.personality_type == PersonalityType.RATIONAL:
            avg_price = (my_price + counter_price) / 2
            if avg_price >= self.min_acceptable_price:
                return f"根据市场行情，我觉得 {avg_price:.2f} 元是个合理的价格。"
            return f"这个价格低于我的底线，最少 {self.min_acceptable_price} 元。"
        elif self.personality.personality_type == PersonalityType.IMPULSIVE:
            if counter_price >= self.min_acceptable_price * 0.95:
                return f"行吧，就这样吧！"
            return f"不行，这个价格我不能接受，最少 {self.min_acceptable_price} 元。"
        
        return f"我觉得这个价格还可以商量。"
