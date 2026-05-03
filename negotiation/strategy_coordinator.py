"""
统一谈判策略协调器 (v2.0)
整合所有增强功能，直接驱动智能体谈判决策

核心功能：
1. 信用分影响：对手信用 → 信任度/激进度
2. 价格预测：市场趋势 → 等待/加速决策
3. 风险预警：风险等级 → 谨慎程度
4. 风格学习：对手画像 → 策略选择
5. 标签匹配：偏好匹配 → 估值调整

数据流：
买家偏好 → 标签匹配 → 基础估值
          ↓
    信用评分 + 风险预警 + 价格预测
          ↓
    综合策略调整 + 风格学习
          ↓
    最终报价决策
"""
from typing import Dict, Any, Optional, List, Tuple
from pydantic import BaseModel, Field
from datetime import datetime
import asyncio
import logging
from enum import Enum

from config.settings import settings
from agents.credit import credit_scoring_engine, CreditRating
from analysis.price_prediction import price_predictor, PriceTrend
from negotiation.style_learner import negotiation_style_learner


logger = logging.getLogger(__name__)


class NegotiationPhase(str, Enum):
    OPENING = "opening"
    MID_GAME = "mid_game"
    END_GAME = "end_game"
    CLOSING = "closing"


class StrategySignal(str, Enum):
    AGGRESSIVE = "aggressive"
    MODERATE = "moderate"
    CONSERVATIVE = "conservative"
    COLLABORATIVE = "collaborative"
    WAIT = "wait"
    WITHDRAW = "withdraw"


class ComprehensiveStrategyInput(BaseModel):
    agent_id: str
    agent_role: str
    agent_name: str
    agent_personality: str
    
    counterpart_id: str
    counterpart_name: Optional[str] = None
    counterpart_personality: Optional[str] = None
    
    product_id: str
    product_name: str
    product_category: str
    
    listed_price: float
    agent_budget: Optional[float] = None
    
    current_round: int = 0
    max_rounds: int = 10
    
    current_agent_offer: Optional[float] = None
    current_counterpart_offer: Optional[float] = None
    
    previous_offers: List[Dict[str, Any]] = Field(default_factory=list)
    
    negotiation_phase: NegotiationPhase = NegotiationPhase.OPENING
    
    def get_phase(self) -> NegotiationPhase:
        if self.current_round <= 1:
            return NegotiationPhase.OPENING
        elif self.current_round <= self.max_rounds * 0.4:
            return NegotiationPhase.MID_GAME
        elif self.current_round <= self.max_rounds * 0.7:
            return NegotiationPhase.END_GAME
        else:
            return NegotiationPhase.CLOSING


class PriceAdjustmentFactors(BaseModel):
    base_adjustment: float = 0.0
    credit_adjustment: float = 0.0
    risk_adjustment: float = 0.0
    price_trend_adjustment: float = 0.0
    phase_adjustment: float = 0.0
    style_adjustment: float = 0.0
    
    total_adjustment: float = 0.0
    
    def calculate_total(self) -> float:
        self.total_adjustment = (
            self.base_adjustment +
            self.credit_adjustment +
            self.risk_adjustment +
            self.price_trend_adjustment +
            self.phase_adjustment +
            self.style_adjustment
        )
        return max(-0.5, min(0.5, self.total_adjustment))


class ComprehensiveStrategyOutput(BaseModel):
    base_price: float
    recommended_price: float
    
    price_adjustments: PriceAdjustmentFactors
    
    strategy_signal: StrategySignal
    confidence: float = Field(ge=0.0, le=1.0)
    
    aggressiveness: float = Field(ge=0.0, le=1.0)
    compromise_willingness: float = Field(ge=0.0, le=1.0)
    trust_factor: float = Field(ge=0.0, le=1.0)
    
    should_wait: bool
    should_escalate: bool
    should_withdraw: bool
    
    reasoning: List[str] = Field(default_factory=list)
    
    credit_input: Optional[Dict[str, Any]] = None
    price_prediction_input: Optional[Dict[str, Any]] = None
    risk_input: Optional[Dict[str, Any]] = None
    style_input: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "base_price": round(self.base_price, 2),
            "recommended_price": round(self.recommended_price, 2),
            "price_adjustments": {
                "base": round(self.price_adjustments.base_adjustment, 4),
                "credit": round(self.price_adjustments.credit_adjustment, 4),
                "risk": round(self.price_adjustments.risk_adjustment, 4),
                "price_trend": round(self.price_adjustments.price_trend_adjustment, 4),
                "phase": round(self.price_adjustments.phase_adjustment, 4),
                "style": round(self.price_adjustments.style_adjustment, 4),
                "total": round(self.price_adjustments.calculate_total(), 4)
            },
            "strategy_signal": self.strategy_signal,
            "confidence": round(self.confidence, 4),
            "aggressiveness": round(self.aggressiveness, 4),
            "compromise_willingness": round(self.compromise_willingness, 4),
            "trust_factor": round(self.trust_factor, 4),
            "should_wait": self.should_wait,
            "should_escalate": self.should_escalate,
            "should_withdraw": self.should_withdraw,
            "reasoning": self.reasoning
        }


class AsyncNegotiationStrategyCoordinator:
    def __init__(self):
        self._lock: asyncio.Lock = asyncio.Lock()
        
        self._base_aggressiveness = 0.5
        self._base_compromise = 0.5
        self._base_trust = 0.5
        
        self._phase_adjustment_factors = {
            NegotiationPhase.OPENING: {
                "aggressiveness": +0.2,
                "compromise": -0.1,
                "price_adjustment": -0.05
            },
            NegotiationPhase.MID_GAME: {
                "aggressiveness": -0.1,
                "compromise": +0.1,
                "price_adjustment": 0.0
            },
            NegotiationPhase.END_GAME: {
                "aggressiveness": -0.2,
                "compromise": +0.2,
                "price_adjustment": +0.03
            },
            NegotiationPhase.CLOSING: {
                "aggressiveness": -0.3,
                "compromise": +0.3,
                "price_adjustment": +0.05
            }
        }
        
        self._credit_rating_impacts = {
            CreditRating.EXCELLENT: {
                "aggressiveness": -0.15,
                "compromise": +0.15,
                "trust": +0.3,
                "price_adjustment": +0.03
            },
            CreditRating.GOOD: {
                "aggressiveness": -0.05,
                "compromise": +0.05,
                "trust": +0.15,
                "price_adjustment": +0.01
            },
            CreditRating.FAIR: {
                "aggressiveness": +0.05,
                "compromise": -0.05,
                "trust": 0.0,
                "price_adjustment": -0.02
            },
            CreditRating.POOR: {
                "aggressiveness": +0.2,
                "compromise": -0.2,
                "trust": -0.3,
                "price_adjustment": -0.05
            },
            CreditRating.UNRATED: {
                "aggressiveness": 0.0,
                "compromise": 0.0,
                "trust": 0.0,
                "price_adjustment": 0.0
            }
        }
        
        self._price_trend_impacts = {
            PriceTrend.RISING: {
                "buyer": {
                    "aggressiveness": -0.15,
                    "compromise": +0.1,
                    "price_adjustment": +0.04,
                    "should_wait": False
                },
                "seller": {
                    "aggressiveness": +0.15,
                    "compromise": -0.1,
                    "price_adjustment": -0.04,
                    "should_wait": True
                }
            },
            PriceTrend.FALLING: {
                "buyer": {
                    "aggressiveness": +0.15,
                    "compromise": -0.1,
                    "price_adjustment": -0.04,
                    "should_wait": True
                },
                "seller": {
                    "aggressiveness": -0.15,
                    "compromise": +0.1,
                    "price_adjustment": +0.04,
                    "should_wait": False
                }
            },
            PriceTrend.STABLE: {
                "buyer": {
                    "aggressiveness": 0.0,
                    "compromise": 0.0,
                    "price_adjustment": 0.0,
                    "should_wait": False
                },
                "seller": {
                    "aggressiveness": 0.0,
                    "compromise": 0.0,
                    "price_adjustment": 0.0,
                    "should_wait": False
                }
            },
            PriceTrend.UNKNOWN: {
                "buyer": {
                    "aggressiveness": 0.0,
                    "compromise": 0.0,
                    "price_adjustment": 0.0,
                    "should_wait": False
                },
                "seller": {
                    "aggressiveness": 0.0,
                    "compromise": 0.0,
                    "price_adjustment": 0.0,
                    "should_wait": False
                }
            }
        }
    
    async def calculate_comprehensive_strategy(self,
                                                 input_data: ComprehensiveStrategyInput) -> ComprehensiveStrategyOutput:
        
        async with self._lock:
            try:
                reasoning: List[str] = []
                
                agent_role = input_data.agent_role
                phase = input_data.get_phase()
                
                base_price = self._calculate_base_price(input_data, reasoning)
                
                adjustments = PriceAdjustmentFactors()
                
                credit_adjustments = await self._calculate_credit_adjustments(
                    input_data, reasoning
                )
                adjustments.credit_adjustment = credit_adjustments.get("price_adjustment", 0.0)
                
                price_trend_adjustments = await self._calculate_price_trend_adjustments(
                    input_data, reasoning
                )
                adjustments.price_trend_adjustment = price_trend_adjustments.get("price_adjustment", 0.0)
                
                phase_adjustments = self._calculate_phase_adjustments(
                    phase, agent_role, reasoning
                )
                adjustments.phase_adjustment = phase_adjustments.get("price_adjustment", 0.0)
                
                style_adjustments = await self._calculate_style_adjustments(
                    input_data, reasoning
                )
                adjustments.style_adjustment = style_adjustments.get("price_adjustment", 0.0)
                
                total_adjustment = adjustments.calculate_total()
                
                recommended_price = base_price * (1 + total_adjustment)
                
                if input_data.agent_budget and agent_role == "buyer":
                    recommended_price = min(recommended_price, input_data.agent_budget)
                
                base_aggressiveness = self._base_aggressiveness
                base_compromise = self._base_compromise
                base_trust = self._base_trust
                
                base_aggressiveness += credit_adjustments.get("aggressiveness", 0.0)
                base_aggressiveness += price_trend_adjustments.get("aggressiveness", 0.0)
                base_aggressiveness += phase_adjustments.get("aggressiveness", 0.0)
                base_aggressiveness += style_adjustments.get("aggressiveness", 0.0)
                
                base_compromise += credit_adjustments.get("compromise", 0.0)
                base_compromise += price_trend_adjustments.get("compromise", 0.0)
                base_compromise += phase_adjustments.get("compromise", 0.0)
                base_compromise += style_adjustments.get("compromise", 0.0)
                
                base_trust += credit_adjustments.get("trust", 0.0)
                
                base_aggressiveness = max(0.0, min(1.0, base_aggressiveness))
                base_compromise = max(0.0, min(1.0, base_compromise))
                base_trust = max(0.1, min(0.95, base_trust))
                
                should_wait = (
                    price_trend_adjustments.get("should_wait", False) or
                    style_adjustments.get("should_wait", False)
                )
                
                strategy_signal = self._determine_strategy_signal(
                    base_aggressiveness, base_compromise, should_wait, phase
                )
                
                confidence = self._calculate_confidence(reasoning, input_data)
                
                should_withdraw = False
                if base_aggressiveness >= 0.9 or base_trust <= 0.15:
                    should_withdraw = True
                    reasoning.append("⚠ 建议退出：风险过高或信任度过低")
                
                should_escalate = False
                if base_trust <= 0.3 and input_data.current_round >= 3:
                    should_escalate = True
                    reasoning.append("⚠ 建议升级风险监控")
                
                output = ComprehensiveStrategyOutput(
                    base_price=base_price,
                    recommended_price=recommended_price,
                    price_adjustments=adjustments,
                    strategy_signal=strategy_signal,
                    confidence=confidence,
                    aggressiveness=base_aggressiveness,
                    compromise_willingness=base_compromise,
                    trust_factor=base_trust,
                    should_wait=should_wait,
                    should_escalate=should_escalate,
                    should_withdraw=should_withdraw,
                    reasoning=reasoning
                )
                
                logger.info(f"策略协调完成: 角色={agent_role}, 基础价格={base_price:.0f}, 推荐价格={recommended_price:.0f}")
                logger.info(f"  调整因子: 信用={adjustments.credit_adjustment:.2%}, 趋势={adjustments.price_trend_adjustment:.2%}")
                logger.info(f"  策略信号: {strategy_signal}, 置信度={confidence:.1%}")
                
                return output
                
            except Exception as e:
                logger.error(f"计算综合策略失败: {e}", exc_info=True)
                return self._get_fallback_strategy(input_data)
    
    def _calculate_base_price(self,
                               input_data: ComprehensiveStrategyInput,
                               reasoning: List[str]) -> float:
        
        listed_price = input_data.listed_price
        agent_role = input_data.agent_role
        phase = input_data.get_phase()
        
        if agent_role == "buyer":
            if phase == NegotiationPhase.OPENING:
                base_price = listed_price * 0.75
                reasoning.append(f"开局报价: 挂牌价 {listed_price:.0f} 的 75% = {base_price:.0f}")
            elif phase == NegotiationPhase.MID_GAME:
                base_price = listed_price * 0.85
                reasoning.append(f"中期报价: 挂牌价 {listed_price:.0f} 的 85% = {base_price:.0f}")
            elif phase == NegotiationPhase.END_GAME:
                base_price = listed_price * 0.92
                reasoning.append(f"后期报价: 挂牌价 {listed_price:.0f} 的 92% = {base_price:.0f}")
            else:
                base_price = listed_price * 0.95
                reasoning.append(f"收尾报价: 挂牌价 {listed_price:.0f} 的 95% = {base_price:.0f}")
        else:
            if phase == NegotiationPhase.OPENING:
                base_price = listed_price * 1.0
                reasoning.append(f"开局报价: 挂牌价 {listed_price:.0f}")
            elif phase == NegotiationPhase.MID_GAME:
                base_price = listed_price * 0.98
                reasoning.append(f"中期报价: 挂牌价 {listed_price:.0f} 的 98% = {base_price:.0f}")
            elif phase == NegotiationPhase.END_GAME:
                base_price = listed_price * 0.95
                reasoning.append(f"后期报价: 挂牌价 {listed_price:.0f} 的 95% = {base_price:.0f}")
            else:
                base_price = listed_price * 0.92
                reasoning.append(f"收尾报价: 挂牌价 {listed_price:.0f} 的 92% = {base_price:.0f}")
        
        if input_data.current_counterpart_offer:
            counterpart_offer = input_data.current_counterpart_offer
            if agent_role == "buyer":
                base_price = (base_price + counterpart_offer) / 2
                reasoning.append(f"考虑对手报价 {counterpart_offer:.0f}，调整为中间价 {base_price:.0f}")
            else:
                if counterpart_offer < listed_price * 0.7:
                    reasoning.append(f"对手报价过低 {counterpart_offer:.0f}，坚持原报价")
                else:
                    base_price = (base_price + counterpart_offer * 1.1) / 2
                    reasoning.append(f"考虑对手报价 {counterpart_offer:.0f}，调整报价")
        
        return base_price
    
    async def _calculate_credit_adjustments(self,
                                               input_data: ComprehensiveStrategyInput,
                                               reasoning: List[str]) -> Dict[str, float]:
        
        adjustments = {
            "aggressiveness": 0.0,
            "compromise": 0.0,
            "trust": 0.0,
            "price_adjustment": 0.0
        }
        
        try:
            if not settings.CREDIT_SYSTEM_ENABLED:
                reasoning.append("信用评分系统已禁用")
                return adjustments
            
            agent_rating = await credit_scoring_engine.get_credit_rating(input_data.agent_id)
            counterpart_rating = await credit_scoring_engine.get_credit_rating(input_data.counterpart_id)
            
            agent_credit = await credit_scoring_engine.get_credit_score(input_data.agent_id)
            counterpart_credit = await credit_scoring_engine.get_credit_score(input_data.counterpart_id)
            
            reasoning.append(f"己方信用: {agent_rating} ({agent_credit:.1f}分)")
            reasoning.append(f"对手信用: {counterpart_rating} ({counterpart_credit:.1f}分)")
            
            counterpart_impact = self._credit_rating_impacts.get(
                counterpart_rating, self._credit_rating_impacts[CreditRating.UNRATED]
            )
            
            adjustments["aggressiveness"] = counterpart_impact.get("aggressiveness", 0.0)
            adjustments["compromise"] = counterpart_impact.get("compromise", 0.0)
            adjustments["trust"] = counterpart_impact.get("trust", 0.0)
            adjustments["price_adjustment"] = counterpart_impact.get("price_adjustment", 0.0)
            
            if counterpart_rating == CreditRating.EXCELLENT:
                reasoning.append(f"✓ 对手信用优秀，增加信任度 (+{adjustments['trust']:.1%})")
            elif counterpart_rating == CreditRating.POOR:
                reasoning.append(f"⚠ 对手信用较差，提高警惕度 (激进度+{adjustments['aggressiveness']:.1%})")
            
        except Exception as e:
            logger.error(f"计算信用调整失败: {e}")
            reasoning.append("信用评分计算失败，使用默认值")
        
        return adjustments
    
    async def _calculate_price_trend_adjustments(self,
                                                   input_data: ComprehensiveStrategyInput,
                                                   reasoning: List[str]) -> Dict[str, Any]:
        
        result = {
            "aggressiveness": 0.0,
            "compromise": 0.0,
            "price_adjustment": 0.0,
            "should_wait": False
        }
        
        try:
            if not settings.PRICE_PREDICTION_ENABLED:
                reasoning.append("价格预测系统已禁用")
                return result
            
            prediction = await price_predictor.predict_price_trend(input_data.product_category)
            
            reasoning.append(f"市场趋势: {prediction.trend} (强度: {prediction.trend_strength:.1%}, 置信度: {prediction.confidence:.1%})")
            reasoning.append(f"  当前均价: {prediction.current_avg_price:.0f} 元")
            reasoning.append(f"  24h预测: {prediction.predicted_price_24h:.0f} 元")
            reasoning.append(f"  建议: {prediction.recommendation}")
            
            trend_impact = self._price_trend_impacts.get(
                prediction.trend, self._price_trend_impacts[PriceTrend.UNKNOWN]
            )
            
            role_impact = trend_impact.get(input_data.agent_role, trend_impact["buyer"])
            
            result["aggressiveness"] = role_impact.get("aggressiveness", 0.0)
            result["compromise"] = role_impact.get("compromise", 0.0)
            result["price_adjustment"] = role_impact.get("price_adjustment", 0.0)
            result["should_wait"] = role_impact.get("should_wait", False)
            
            if prediction.trend == PriceTrend.RISING:
                if input_data.agent_role == "buyer":
                    reasoning.append("✓ 价格上涨，建议加快成交节奏")
                else:
                    reasoning.append("✓ 价格上涨，可持货观望")
            elif prediction.trend == PriceTrend.FALLING:
                if input_data.agent_role == "buyer":
                    reasoning.append("✓ 价格下跌，可观望等待")
                else:
                    reasoning.append("✓ 价格下跌，建议加快成交")
            
            if prediction.trend_strength > 0.3:
                result["aggressiveness"] *= 1.5
                result["price_adjustment"] *= 1.5
                reasoning.append(f"  趋势较强，调整因子放大 1.5 倍")
            
        except Exception as e:
            logger.error(f"计算价格趋势调整失败: {e}")
            reasoning.append("价格趋势计算失败，使用默认值")
        
        return result
    
    def _calculate_phase_adjustments(self,
                                       phase: NegotiationPhase,
                                       agent_role: str,
                                       reasoning: List[str]) -> Dict[str, float]:
        
        phase_impact = self._phase_adjustment_factors.get(
            phase, self._phase_adjustment_factors[NegotiationPhase.MID_GAME]
        )
        
        result = {
            "aggressiveness": phase_impact.get("aggressiveness", 0.0),
            "compromise": phase_impact.get("compromise", 0.0),
            "price_adjustment": phase_impact.get("price_adjustment", 0.0)
        }
        
        reasoning.append(f"谈判阶段: {phase}")
        
        if phase == NegotiationPhase.OPENING:
            reasoning.append("  开局阶段: 较激进，测试对手底线")
        elif phase == NegotiationPhase.END_GAME:
            reasoning.append("  后期阶段: 增加妥协意愿，寻求成交")
        elif phase == NegotiationPhase.CLOSING:
            reasoning.append("  收尾阶段: 高度妥协，力求成交")
        
        return result
    
    async def _calculate_style_adjustments(self,
                                              input_data: ComprehensiveStrategyInput,
                                              reasoning: List[str]) -> Dict[str, Any]:
        
        result = {
            "aggressiveness": 0.0,
            "compromise": 0.0,
            "price_adjustment": 0.0,
            "should_wait": False
        }
        
        try:
            if not settings.STYLE_LEARNING_ENABLED or not settings.STYLE_ADAPTATION_ENABLED:
                reasoning.append("风格学习系统已禁用")
                return result
            
            adaptation = await self._get_style_adaptation(input_data)
            
            if adaptation:
                result["aggressiveness"] = adaptation.get("aggressiveness_adjustment", 0.0)
                result["price_adjustment"] = adaptation.get("opening_offer_adjustment", 0.0)
                
                strategy = adaptation.get("recommended_strategy", "moderate")
                
                reasoning.append(f"风格学习推荐策略: {strategy}")
                reasoning.append(f"  置信度: {adaptation.get('confidence', 0.3):.1%}")
                
                if strategy == "aggressive":
                    result["aggressiveness"] += 0.15
                    result["price_adjustment"] -= 0.03
                    reasoning.append("  → 应用激进策略调整")
                elif strategy == "conservative":
                    result["aggressiveness"] -= 0.15
                    result["price_adjustment"] += 0.03
                    reasoning.append("  → 应用保守策略调整")
                
                reasoning.append(adaptation.get("reasoning", "无详细说明"))
            
        except Exception as e:
            logger.error(f"计算风格调整失败: {e}")
            reasoning.append("风格学习计算失败，使用默认值")
        
        return result
    
    async def _get_style_adaptation(self, input_data: ComprehensiveStrategyInput) -> Optional[Dict[str, Any]]:
        try:
            try:
                from negotiation.style_learner import negotiation_style_learner
                
                adaptation = negotiation_style_learner.recommend_adaptation(
                    agent_id=input_data.agent_id,
                    counterpart_id=input_data.counterpart_id,
                    product_category=input_data.product_category,
                    agent_personality=input_data.agent_personality,
                    base_price=input_data.listed_price,
                    target_price=input_data.listed_price * 0.9
                )
                
                return adaptation.to_dict() if hasattr(adaptation, 'to_dict') else None
                
            except ImportError:
                return None
                
        except Exception as e:
            logger.debug(f"获取风格适配失败: {e}")
            return None
    
    def _determine_strategy_signal(self,
                                     aggressiveness: float,
                                     compromise: float,
                                     should_wait: bool,
                                     phase: NegotiationPhase) -> StrategySignal:
        
        if should_wait:
            return StrategySignal.WAIT
        
        if aggressiveness >= 0.7:
            return StrategySignal.AGGRESSIVE
        elif aggressiveness >= 0.55:
            return StrategySignal.MODERATE
        elif compromise >= 0.65:
            return StrategySignal.COLLABORATIVE
        else:
            return StrategySignal.CONSERVATIVE
    
    def _calculate_confidence(self,
                                reasoning: List[str],
                                input_data: ComprehensiveStrategyInput) -> float:
        
        base_confidence = 0.5
        
        if input_data.current_round >= 3:
            base_confidence += 0.1
        
        if len(reasoning) >= 4:
            base_confidence += 0.1
        
        if input_data.current_counterpart_offer:
            base_confidence += 0.1
        
        return min(0.95, max(0.3, base_confidence))
    
    def _get_fallback_strategy(self, input_data: ComprehensiveStrategyInput) -> ComprehensiveStrategyOutput:
        logger.warning("使用回退策略")
        
        fallback_adjustments = PriceAdjustmentFactors()
        
        if input_data.agent_role == "buyer":
            recommended_price = input_data.listed_price * 0.8
        else:
            recommended_price = input_data.listed_price
        
        return ComprehensiveStrategyOutput(
            base_price=input_data.listed_price,
            recommended_price=recommended_price,
            price_adjustments=fallback_adjustments,
            strategy_signal=StrategySignal.MODERATE,
            confidence=0.3,
            aggressiveness=0.5,
            compromise_willingness=0.5,
            trust_factor=0.5,
            should_wait=False,
            should_escalate=False,
            should_withdraw=False,
            reasoning=["⚠ 系统异常，使用默认策略"]
        )


strategy_coordinator = AsyncNegotiationStrategyCoordinator()
