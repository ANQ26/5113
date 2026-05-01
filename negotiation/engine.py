from typing import Dict, Any, Optional, List
from pydantic import BaseModel
from datetime import datetime
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
import logging
import traceback
import time

from .context import NegotiationContext, NegotiationStatus, NegotiationRound
from .message import NegotiationMessage, MessageType
from agents.base import BaseAgent
from agents.buyer import BuyerAgent
from agents.seller import SellerAgent
from products.product import Product
from config.settings import settings


logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self):
        self._enabled = settings.LLM_ENABLED
        self._max_retries = settings.LLM_MAX_RETRIES
        self._timeout = settings.LLM_TIMEOUT
        self._llm_instance = None
        self._lock = threading.RLock()
    
    def _get_llm(self):
        if not self._enabled:
            return None
        
        with self._lock:
            if self._llm_instance is None:
                try:
                    from langchain_openai import ChatOpenAI
                    
                    if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.strip() == "":
                        logger.warning("OpenAI API密钥未配置，将使用规则-based谈判")
                        self._enabled = False
                        return None
                    
                    self._llm_instance = ChatOpenAI(
                        model=settings.LLM_MODEL,
                        temperature=settings.LLM_TEMPERATURE,
                        timeout=self._timeout
                    )
                    logger.info(f"LLM服务已初始化，模型: {settings.LLM_MODEL}")
                    
                except Exception as e:
                    logger.error(f"LLM初始化失败: {e}，将使用规则-based谈判")
                    self._enabled = False
                    return None
        
        return self._llm_instance
    
    async def generate_response_with_llm(self,
                                          system_prompt: str,
                                          user_message: str,
                                          fallback_function,
                                          *fallback_args,
                                          **fallback_kwargs) -> str:
        if not self._enabled:
            return fallback_function(*fallback_args, **fallback_kwargs)
        
        llm = self._get_llm()
        if llm is None:
            return fallback_function(*fallback_args, **fallback_kwargs)
        
        last_exception = None
        for attempt in range(self._max_retries):
            try:
                from langchain_core.messages import HumanMessage, SystemMessage
                
                messages = [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_message)
                ]
                
                response = await asyncio.wait_for(
                    asyncio.to_thread(llm.invoke, messages),
                    timeout=self._timeout
                )
                
                if response and response.content:
                    return response.content
                    
            except asyncio.TimeoutError:
                last_exception = Exception(f"LLM调用超时 (尝试 {attempt + 1}/{self._max_retries})")
                logger.warning(str(last_exception))
                
            except Exception as e:
                last_exception = e
                logger.warning(f"LLM调用失败 (尝试 {attempt + 1}/{self._max_retries}): {e}")
            
            if attempt < self._max_retries - 1:
                await asyncio.sleep(1)
        
        logger.error(f"LLM调用最终失败，使用回退机制: {last_exception}")
        return fallback_function(*fallback_args, **fallback_kwargs)
    
    def is_enabled(self) -> bool:
        return self._enabled and self._get_llm() is not None


llm_service = LLMService()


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
    error: Optional[str] = None
    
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
            "details": self.details,
            "error": self.error
        }


class NegotiationEngine:
    def __init__(self):
        self._active_negotiations: Dict[str, NegotiationContext] = {}
        self._completed_negotiations: List[NegotiationResult] = []
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=10)
        
        self._max_rounds = settings.MAX_NEGOTIATION_ROUNDS
        self._max_concurrent = settings.MAX_CONCURRENT_NEGOTIATIONS
        self._negotiation_timeout = settings.NEGOTIATION_TIMEOUT
        
        self._semaphore = asyncio.Semaphore(self._max_concurrent)
        self._callbacks = {}
        
        self._ws_callbacks = []
    
    def register_callback(self, event: str, callback):
        if event not in self._callbacks:
            self._callbacks[event] = []
        self._callbacks[event].append(callback)
    
    def register_ws_callback(self, callback):
        self._ws_callbacks.append(callback)
    
    async def _trigger_ws_callback(self, event: str, data: Dict[str, Any]):
        for callback in self._ws_callbacks:
            try:
                await callback(event, data)
            except Exception as e:
                logger.error(f"WebSocket回调执行失败: {e}")
    
    def _trigger_callback(self, event: str, *args, **kwargs):
        if event in self._callbacks:
            for callback in self._callbacks[event]:
                try:
                    callback(*args, **kwargs)
                except Exception as e:
                    logger.error(f"回调执行失败 ({event}): {e}")
    
    def create_negotiation(self,
                           product: Product,
                           buyer: BuyerAgent,
                           seller: SellerAgent,
                           max_rounds: Optional[int] = None) -> NegotiationContext:
        
        try:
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
            
            logger.info(f"创建谈判: {context.negotiation_id} - 商品: {product.name}")
            
            return context
            
        except Exception as e:
            logger.error(f"创建谈判失败: {e}", exc_info=True)
            raise
    
    def start_negotiation(self, negotiation_id: str) -> bool:
        with self._lock:
            context = self._active_negotiations.get(negotiation_id)
        
        if not context:
            logger.warning(f"尝试启动不存在的谈判: {negotiation_id}")
            return False
        
        try:
            success = context.start_negotiation()
            
            if success:
                self._trigger_callback('negotiation_started', context)
                asyncio.create_task(self._trigger_ws_callback('negotiation_started', {
                    'negotiation_id': negotiation_id,
                    'product_id': context.product_id,
                    'product_name': context.product_name,
                    'timestamp': datetime.now().isoformat()
                }))
            
            return success
            
        except Exception as e:
            logger.error(f"启动谈判失败: {e}")
            return False
    
    async def run_negotiation_async(self,
                                    context: NegotiationContext,
                                    buyer: BuyerAgent,
                                    seller: SellerAgent,
                                    product: Product) -> NegotiationResult:
        
        negotiation_id = context.negotiation_id
        
        try:
            async with self._semaphore:
                logger.info(f"开始谈判: {negotiation_id} (当前并发: {self._max_concurrent - self._semaphore._value})")
                
                try:
                    return await asyncio.wait_for(
                        self._run_negotiation_internal(context, buyer, seller, product),
                        timeout=self._negotiation_timeout
                    )
                except asyncio.TimeoutError:
                    logger.error(f"谈判超时: {negotiation_id}")
                    return self._create_timeout_result(context, "谈判超时")
                    
        except Exception as e:
            logger.error(f"谈判执行失败: {negotiation_id}, 错误: {e}", exc_info=True)
            return self._create_failure_result(context, str(e))
    
    async def _run_negotiation_internal(self,
                                        context: NegotiationContext,
                                        buyer: BuyerAgent,
                                        seller: SellerAgent,
                                        product: Product) -> NegotiationResult:
        
        negotiation_id = context.negotiation_id
        
        try:
            if not context.start_negotiation():
                return self._create_failure_result(context, "无法启动谈判")
            
            self._trigger_callback('negotiation_started', context)
            await self._trigger_ws_callback('negotiation_started', {
                'negotiation_id': negotiation_id,
                'product_id': context.product_id,
                'product_name': context.product_name,
                'buyer_name': buyer.name,
                'seller_name': seller.name,
                'initial_price': product.listed_price,
                'timestamp': datetime.now().isoformat()
            })
            
            seller_initial_price = seller.listed_price
            buyer_budget = buyer.budget
            
            product_details = product.to_dict()
            
            logger.info(f"谈判开始: {negotiation_id}")
            logger.info(f"  商品: {product.name}")
            logger.info(f"  买家: {buyer.name} ({buyer.personality.name}), 预算: {buyer_budget}")
            logger.info(f"  卖家: {seller.name} ({seller.personality.name}), 挂牌价: {seller_initial_price}")
            
            for round_num in range(1, context.max_rounds + 1):
                if context.status != NegotiationStatus.ACTIVE:
                    logger.info(f"谈判状态非活跃，终止: {negotiation_id}")
                    break
                
                logger.info(f"  第 {round_num}/{context.max_rounds} 轮谈判")
                
                self._trigger_callback('round_started', context, round_num)
                
                try:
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
                    
                    logger.info(f"    买家出价: {buyer_price}, 卖家报价: {seller_price}")
                    
                except Exception as e:
                    logger.error(f"价格决策失败: {e}")
                    buyer_price = context.current_buyer_price or buyer_budget * 0.8
                    seller_price = context.current_seller_price or seller_initial_price
                
                try:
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
                    
                    logger.info(f"    买家接受: {buyer_accepts}, 卖家接受: {seller_accepts}")
                    
                except Exception as e:
                    logger.error(f"报价评估失败: {e}")
                    buyer_accepts = False
                    seller_accepts = False
                
                negotiation_context_data = {
                    "context": f"商品: {product.name}, 描述: {product.description}",
                    "round": round_num,
                    "my_price": buyer_price if context.current_buyer_price is None else context.current_buyer_price,
                    "counter_price": seller_price
                }
                
                buyer_message = await self._generate_agent_message(
                    agent=buyer,
                    context_data=negotiation_context_data,
                    counter_message=f"我报价 {seller_price} 元。",
                    round_num=round_num,
                    is_buyer=True
                )
                
                seller_message = await self._generate_agent_message(
                    agent=seller,
                    context_data={
                        **negotiation_context_data,
                        "my_price": seller_price,
                        "counter_price": buyer_price
                    },
                    counter_message=f"我出价 {buyer_price} 元。",
                    round_num=round_num,
                    is_buyer=False
                )
                
                logger.info(f"    买家: {buyer_message[:100]}...")
                logger.info(f"    卖家: {seller_message[:100]}...")
                
                try:
                    buyer_msg = NegotiationMessage.create_counter_offer(
                        negotiation_id=negotiation_id,
                        round_number=round_num,
                        sender_id=buyer.agent_id,
                        sender_role="buyer",
                        receiver_id=seller.agent_id,
                        content=buyer_message,
                        price=buyer_price,
                        previous_price=context.current_buyer_price or seller_initial_price
                    )
                    
                    seller_msg = NegotiationMessage.create_counter_offer(
                        negotiation_id=negotiation_id,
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
                    
                    await self._trigger_ws_callback('negotiation_message', {
                        'negotiation_id': negotiation_id,
                        'round_number': round_num,
                        'buyer_message': buyer_message,
                        'seller_message': seller_message,
                        'buyer_price': buyer_price,
                        'seller_price': seller_price,
                        'timestamp': datetime.now().isoformat()
                    })
                    
                except Exception as e:
                    logger.error(f"消息处理失败: {e}")
                
                deal_made = False
                final_price = None
                winner = None
                
                if buyer_accepts and seller_accepts:
                    final_price = (buyer_price + seller_price) / 2
                    winner = "both"
                    deal_made = True
                elif buyer_accepts:
                    final_price = seller_price
                    winner = "seller"
                    deal_made = True
                elif seller_accepts:
                    final_price = buyer_price
                    winner = "buyer"
                    deal_made = True
                
                if deal_made and final_price:
                    logger.info(f"  ✓ 交易达成! 最终价格: {final_price}, 胜者: {winner}")
                    
                    context.complete_successfully(final_price, winner)
                    self._trigger_callback('deal_made', context, final_price)
                    
                    await self._trigger_ws_callback('negotiation_complete', {
                        'negotiation_id': negotiation_id,
                        'success': True,
                        'final_price': final_price,
                        'winner': winner,
                        'total_rounds': round_num,
                        'product_name': product.name,
                        'timestamp': datetime.now().isoformat()
                    })
                    
                    break
                
                if round_num < context.max_rounds:
                    context.advance_round()
            
            result = self._create_result_from_context(context)
            
            if not result.success:
                logger.info(f"  ✗ 谈判失败，已达最大轮次")
                await self._trigger_ws_callback('negotiation_complete', {
                    'negotiation_id': negotiation_id,
                    'success': False,
                    'total_rounds': context.current_round,
                    'product_name': product.name,
                    'timestamp': datetime.now().isoformat()
                })
            
            with self._lock:
                if negotiation_id in self._active_negotiations:
                    del self._active_negotiations[negotiation_id]
                self._completed_negotiations.append(result)
            
            self._trigger_callback('negotiation_completed', result)
            
            return result
            
        except Exception as e:
            logger.error(f"谈判内部执行失败: {negotiation_id}, 错误: {e}", exc_info=True)
            return self._create_failure_result(context, str(e))
    
    async def _generate_agent_message(self,
                                      agent: BaseAgent,
                                      context_data: Dict[str, Any],
                                      counter_message: str,
                                      round_num: int,
                                      is_buyer: bool) -> str:
        
        if not llm_service.is_enabled():
            return self._generate_default_message(agent, 
                context_data.get('my_price', 0), 
                round_num, 
                is_buyer)
        
        try:
            personality_prompt = agent.personality.generate_communication_style_prompt()
            
            system_prompt = f"""你是一个模拟的二手交易市场的{'买家' if is_buyer else '卖家'}。
{personality_prompt}

你的性格是: {agent.personality.name}
你的性格特点:
- 谈判激进程度: {agent.personality.negotiation_aggressiveness}
- 妥协意愿: {agent.personality.compromise_rate}
- 价格敏感度: {agent.personality.price_sensitivity}

请根据你的性格特点，用自然的中文回复对方。

要求:
1. 回复要符合你的性格特点
2. 不要只说价格，要给出理由或解释
3. 保持口语化，像真实的人在聊天
4. 如果同意价格，要表达出满意或接受的态度
5. 如果不同意价格，要说明为什么，并给出你的期望价格范围"""
            
            message = await llm_service.generate_response_with_llm(
                system_prompt=system_prompt,
                user_message=f"对方说: {counter_message}\n\n我的上一轮价格: {context_data.get('my_price')}\n当前谈判轮次: {context_data.get('round')}\n\n请用中文回复:",
                fallback_function=self._generate_default_message,
                agent=agent,
                price=context_data.get('my_price', 0),
                round_num=round_num,
                is_buyer=is_buyer
            )
            
            return message
            
        except Exception as e:
            logger.warning(f"LLM消息生成失败，使用回退: {e}")
            return self._generate_default_message(agent, 
                context_data.get('my_price', 0), 
                round_num, 
                is_buyer)
    
    def _generate_default_message(self,
                                   agent: BaseAgent,
                                   price: float,
                                   round_num: int,
                                   is_buyer: bool) -> str:
        personality = agent.personality.personality_type
        
        if is_buyer:
            messages = {
                "stingy": [
                    f"这个价格还是有点高，我最多只能出 {price} 元。",
                    f"能不能再便宜点？我最多接受 {price} 元。",
                    f"这个价格超出我的预算了，{price} 元是我的底线。"
                ],
                "generous": [
                    f"好吧，我可以出 {price} 元，这个价格怎么样？",
                    f"我觉得 {price} 元是个合理的价格，你觉得呢？",
                    f"行，我出价 {price} 元，可以接受吗？"
                ],
                "rational": [
                    f"根据市场行情，我觉得 {price} 元是个合理的价格。",
                    f"考虑到商品的情况，{price} 元是我可以接受的价格。",
                    f"我分析了一下，{price} 元应该是个公平的价格。"
                ],
                "impulsive": [
                    f"行吧，我出 {price} 元，就这个价格了！",
                    f"我喜欢这个商品，{price} 元我要了！",
                    f"不多说了，{price} 元，成交吗？"
                ]
            }
        else:
            messages = {
                "stingy": [
                    f"不行，这个价格太低了，最少 {price} 元。",
                    f"这个价格我不能接受，{price} 元是我的底线。",
                    f"你出的价格太低了，最少要 {price} 元。"
                ],
                "generous": [
                    f"好吧，我让一步，{price} 元给你。",
                    f"既然你有诚意，{price} 元就卖给你吧。",
                    f"行，{price} 元，就当交个朋友了。"
                ],
                "rational": [
                    f"考虑到商品的价值，{price} 元是个合理的价格。",
                    f"根据市场价格，{price} 元应该是合理的。",
                    f"我查了一下同类商品，{price} 元是公平的价格。"
                ],
                "impulsive": [
                    f"行行行，{price} 元，拿走拿走！",
                    f"我懒得跟你磨了，{price} 元！",
                    f"算了算了，{price} 元给你，我也不想等了。"
                ]
            }
        
        import random
        personality_messages = messages.get(personality.value, [f"我报价 {price} 元。"])
        return random.choice(personality_messages)
    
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
    
    def _create_failure_result(self, context: NegotiationContext, error: str) -> NegotiationResult:
        return NegotiationResult(
            negotiation_id=context.negotiation_id,
            product_id=context.product_id,
            success=False,
            total_rounds=context.current_round,
            total_messages=len(context.messages),
            price_history=context.get_price_history(),
            started_at=context.started_at,
            ended_at=datetime.now(),
            buyer_id=context.buyer_id,
            seller_id=context.seller_id,
            details=context.get_negotiation_summary(),
            error=error
        )
    
    def _create_timeout_result(self, context: NegotiationContext, error: str) -> NegotiationResult:
        return NegotiationResult(
            negotiation_id=context.negotiation_id,
            product_id=context.product_id,
            success=False,
            total_rounds=context.current_round,
            total_messages=len(context.messages),
            price_history=context.get_price_history(),
            started_at=context.started_at,
            ended_at=datetime.now(),
            buyer_id=context.buyer_id,
            seller_id=context.seller_id,
            details=context.get_negotiation_summary(),
            error=error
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
            "max_concurrent": self._max_concurrent,
            "total_completed": len(completed),
            "success_count": success_count,
            "success_rate": round(success_rate, 4),
            "average_rounds": round(avg_rounds, 2),
            "average_duration_seconds": round(avg_duration, 2),
            "llm_enabled": llm_service.is_enabled()
        }


negotiation_engine = NegotiationEngine()
