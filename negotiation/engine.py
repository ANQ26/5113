from typing import Dict, Any, Optional, List
from pydantic import BaseModel
from datetime import datetime
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
import logging

from .context import NegotiationContext, NegotiationStatus, NegotiationRound
from .message import NegotiationMessage, MessageType
from agents.base import BaseAgent
from agents.buyer import BuyerAgent
from agents.seller import SellerAgent
from products.product import Product
from config.settings import settings


class NegotiationResult(BaseModel):
    negotiation_id: str
    product_id: str
    success: bool
    
    final_price: Optional[float] = None
    winner: Optional[str] = None
    
    total_rounds: int
    total_messages: int
    
    buyer_final_price: Optional[float] = None
    seller_final_price: Optional[float] = None
    
    price_history: List[Dict[str, Any]]
    
    started_at: datetime
    ended_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    
    buyer_id: str
    seller_id: str
    
    details: Dict[str, Any] = {}
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "negotiation_id": self.negotiation_id,
            "product_id": self.product_id,
            "success": self.success,
            "final_price": self.final_price,
            "winner": self.winner,
            "total_rounds": self.total_rounds,
            "total_messages": self.total_messages,
            "buyer_final_price": self.buyer_final_price,
            "seller_final_price": self.seller_final_price,
            "price_history": self.price_history,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "duration_seconds": self.duration_seconds,
            "buyer_id": self.buyer_id,
            "seller_id": self.seller_id,
            "details": self.details
        }


class NegotiationEngine:
    def __init__(self):
        self._active_negotiations: Dict[str, NegotiationContext] = {}
        self._completed_negotiations: List[NegotiationResult] = []
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=10)
        
        self._max_rounds = settings.MAX_NEGOTIATION_ROUNDS
        self._callbacks = {}
    
    def register_callback(self, event: str, callback):
        if event not in self._callbacks:
            self._callbacks[event] = []
        self._callbacks[event].append(callback)
    
    def _trigger_callback(self, event: str, *args, **kwargs):
        if event in self._callbacks:
            for callback in self._callbacks[event]:
                try:
                    callback(*args, **kwargs)
                except Exception as e:
                    logging.error(f"Callback error for {event}: {e}")
    
    def create_negotiation(self,
                           product: Product,
                           buyer: BuyerAgent,
                           seller: SellerAgent,
                           max_rounds: Optional[int] = None) -> NegotiationContext:
        
        context = NegotiationContext(
            product_id=product.product_id,
            product_name=product.name,
            product_details=product.to_dict(),
            buyer_id=buyer.agent_id,
            buyer_name=buyer.name,
            buyer_personality=buyer.personality.personality_type.value,
            seller_id=seller.agent_id,
            seller_name=seller.name,
            seller_personality=seller.personality.personality_type.value,
            initial_price=product.listed_price,
            max_rounds=max_rounds or self._max_rounds
        )
        
        with self._lock:
            self._active_negotiations[context.negotiation_id] = context
        
        self._trigger_callback('negotiation_created', context)
        
        return context
    
    def start_negotiation(self, negotiation_id: str) -> bool:
        with self._lock:
            context = self._active_negotiations.get(negotiation_id)
        
        if not context:
            return False
        
        success = context.start_negotiation()
        
        if success:
            self._trigger_callback('negotiation_started', context)
        
        return success
    
    async def run_negotiation_async(self,
                                    context: NegotiationContext,
                                    buyer: BuyerAgent,
                                    seller: SellerAgent,
                                    product: Product) -> NegotiationResult:
        if not context.start_negotiation():
            return self._create_failure_result(context)
        
        self._trigger_callback('negotiation_started', context)
        
        seller_initial_price = seller.listed_price
        buyer_budget = buyer.budget
        
        product_details = product.to_dict()
        
        for round_num in range(1, context.max_rounds + 1):
            if context.status != NegotiationStatus.ACTIVE:
                break
            
            self._trigger_callback('round_started', context, round_num)
            
            buyer_price = buyer.decide_price(
                base_price=seller_initial_price,
                round_number=round_num,
                max_rounds=context.max_rounds
            )
            
            seller_price = seller.decide_price(
                base_price=seller_initial_price,
                round_number=round_num,
                max_rounds=context.max_rounds
            )
            
            buyer_accepts = buyer.evaluate_offer(
                price=seller_price,
                product_details=product_details,
                round_number=round_num
            )
            
            seller_accepts = seller.evaluate_offer(
                price=buyer_price,
                product_details=product_details,
                round_number=round_num
            )
            
            negotiation_context_data = {
                "context": f"商品: {product.name}, 描述: {product.description}",
                "round": round_num,
                "my_price": buyer_price if context.current_buyer_price is None else context.current_buyer_price,
                "counter_price": seller_price
            }
            
            try:
                buyer_message = buyer.generate_response(
                    negotiation_context=negotiation_context_data,
                    counter_message=f"我报价 {seller_price} 元。"
                )
            except Exception:
                buyer_message = self._generate_default_message(buyer, buyer_price, round_num, is_buyer=True)
            
            try:
                seller_message = seller.generate_response(
                    negotiation_context={
                        **negotiation_context_data,
                        "my_price": seller_price,
                        "counter_price": buyer_price
                    },
                    counter_message=f"我出价 {buyer_price} 元。"
                )
            except Exception:
                seller_message = self._generate_default_message(seller, seller_price, round_num, is_buyer=False)
            
            buyer_msg = NegotiationMessage.create_counter_offer(
                negotiation_id=context.negotiation_id,
                round_number=round_num,
                sender_id=buyer.agent_id,
                sender_role="buyer",
                receiver_id=seller.agent_id,
                content=buyer_message,
                price=buyer_price,
                previous_price=context.current_buyer_price or seller_initial_price
            )
            
            seller_msg = NegotiationMessage.create_counter_offer(
                negotiation_id=context.negotiation_id,
                round_number=round_num,
                sender_id=seller.agent_id,
                sender_role="seller",
                receiver_id=buyer.agent_id,
                content=seller_message,
                price=seller_price,
                previous_price=context.current_seller_price or seller_initial_price
            )
            
            context.add_message(buyer_msg)
            context.add_message(seller_msg)
            
            self._trigger_callback('message_sent', buyer_msg)
            self._trigger_callback('message_sent', seller_msg)
            
            if buyer_accepts and seller_accepts:
                final_price = (buyer_price + seller_price) / 2
                context.complete_successfully(final_price, "both")
                self._trigger_callback('deal_made', context, final_price)
                break
            elif buyer_accepts:
                context.complete_successfully(seller_price, "seller")
                self._trigger_callback('deal_made', context, seller_price)
                break
            elif seller_accepts:
                context.complete_successfully(buyer_price, "buyer")
                self._trigger_callback('deal_made', context, buyer_price)
                break
            
            if round_num < context.max_rounds:
                context.advance_round()
        
        result = self._create_result_from_context(context)
        
        with self._lock:
            if context.negotiation_id in self._active_negotiations:
                del self._active_negotiations[context.negotiation_id]
            self._completed_negotiations.append(result)
        
        self._trigger_callback('negotiation_completed', result)
        
        return result
    
    def _generate_default_message(self,
                                   agent: BaseAgent,
                                   price: float,
                                   round_num: int,
                                   is_buyer: bool) -> str:
        personality = agent.personality.personality_type
        
        if is_buyer:
            messages = {
                "stingy": f"这个价格还是有点高，我最多只能出 {price} 元。",
                "generous": f"好吧，我可以出 {price} 元，这个价格怎么样？",
                "rational": f"根据市场行情，我觉得 {price} 元是个合理的价格。",
                "impulsive": f"行吧，我出 {price} 元，就这个价格了！"
            }
        else:
            messages = {
                "stingy": f"不行，这个价格太低了，最少 {price} 元。",
                "generous": f"好吧，我让一步，{price} 元给你。",
                "rational": f"考虑到商品的价值，{price} 元是个合理的价格。",
                "impulsive": f"行行行，{price} 元，拿走拿走！"
            }
        
        return messages.get(personality.value, f"我报价 {price} 元。")
    
    def _create_result_from_context(self, context: NegotiationContext) -> NegotiationResult:
        success = context.status == NegotiationStatus.SUCCESS
        
        duration = None
        if context.ended_at and context.started_at:
            duration = (context.ended_at - context.started_at).total_seconds()
        
        return NegotiationResult(
            negotiation_id=context.negotiation_id,
            product_id=context.product_id,
            success=success,
            final_price=context.final_price,
            winner=context.winner,
            total_rounds=context.current_round,
            total_messages=len(context.messages),
            buyer_final_price=context.current_buyer_price,
            seller_final_price=context.current_seller_price,
            price_history=context.get_price_history(),
            started_at=context.started_at,
            ended_at=context.ended_at,
            duration_seconds=duration,
            buyer_id=context.buyer_id,
            seller_id=context.seller_id,
            details=context.get_negotiation_summary()
        )
    
    def _create_failure_result(self, context: NegotiationContext) -> NegotiationResult:
        return NegotiationResult(
            negotiation_id=context.negotiation_id,
            product_id=context.product_id,
            success=False,
            total_rounds=0,
            total_messages=0,
            price_history=[],
            started_at=datetime.now(),
            buyer_id=context.buyer_id,
            seller_id=context.seller_id,
            details={"error": "Negotiation failed to start"}
        )
    
    def get_negotiation(self, negotiation_id: str) -> Optional[NegotiationContext]:
        with self._lock:
            return self._active_negotiations.get(negotiation_id)
    
    def get_completed_negotiations(self, limit: int = 100) -> List[NegotiationResult]:
        with self._lock:
            return self._completed_negotiations[-limit:]
    
    def get_statistics(self) -> Dict[str, Any]:
        with self._lock:
            completed = self._completed_negotiations.copy()
            active_count = len(self._active_negotiations)
        
        if not completed:
            return {
                "active_negotiations": active_count,
                "total_completed": 0,
                "success_rate": 0,
                "average_rounds": 0,
                "average_duration": 0
            }
        
        success_count = sum(1 for r in completed if r.success)
        success_rate = success_count / len(completed) if completed else 0
        
        avg_rounds = sum(r.total_rounds for r in completed) / len(completed)
        avg_duration = sum(r.duration_seconds or 0 for r in completed) / len(completed)
        
        return {
            "active_negotiations": active_count,
            "total_completed": len(completed),
            "success_count": success_count,
            "success_rate": round(success_rate, 4),
            "average_rounds": round(avg_rounds, 2),
            "average_duration_seconds": round(avg_duration, 2)
        }


negotiation_engine = NegotiationEngine()
