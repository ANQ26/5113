"""
谈判风格自动学习与适配机制
记录谈判历史，分析策略效果，自动调整谈判风格以适应不同对手
"""
from typing import Dict, Any, Optional, List, Tuple
from pydantic import BaseModel, Field
from datetime import datetime, timedelta
from collections import defaultdict
import threading
import logging
import math
import random
from enum import Enum

from config.settings import settings
from agents.personality import PersonalityType


logger = logging.getLogger(__name__)


class NegotiationPhase(str, Enum):
    OPENING = "opening"
    BARGAINING = "bargaining"
    CLOSING = "closing"


class StrategyType(str, Enum):
    AGGRESSIVE = "aggressive"
    MODERATE = "moderate"
    CONSERVATIVE = "conservative"
    COLLABORATIVE = "collaborative"
    COMPETITIVE = "competitive"


class NegotiationRecord(BaseModel):
    negotiation_id: str
    agent_id: str
    agent_role: str
    counterpart_id: str
    
    product_category: str
    product_id: str
    
    initial_price: float
    final_price: float
    target_price: float
    
    agent_opening_offer: float
    counterpart_opening_offer: float
    
    negotiation_rounds: int
    negotiation_duration_seconds: float
    
    success: bool
    was_initiator: bool
    
    agent_personality: str
    counterpart_personality: Optional[str] = None
    
    strategies_used: List[str] = Field(default_factory=list)
    concessions_made: List[float] = Field(default_factory=list)
    concessions_received: List[float] = Field(default_factory=list)
    
    final_discount_rate: Optional[float] = None
    price_satisfaction_score: Optional[float] = None
    
    created_at: datetime = Field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "negotiation_id": self.negotiation_id,
            "agent_id": self.agent_id,
            "agent_role": self.agent_role,
            "counterpart_id": self.counterpart_id,
            "product_category": self.product_category,
            "product_id": self.product_id,
            "initial_price": self.initial_price,
            "final_price": self.final_price,
            "target_price": self.target_price,
            "agent_opening_offer": self.agent_opening_offer,
            "counterpart_opening_offer": self.counterpart_opening_offer,
            "negotiation_rounds": self.negotiation_rounds,
            "negotiation_duration_seconds": self.negotiation_duration_seconds,
            "success": self.success,
            "was_initiator": self.was_initiator,
            "agent_personality": self.agent_personality,
            "counterpart_personality": self.counterpart_personality,
            "strategies_used": self.strategies_used,
            "concessions_made": self.concessions_made,
            "concessions_received": self.concessions_received,
            "final_discount_rate": round(self.final_discount_rate, 4) if self.final_discount_rate else None,
            "price_satisfaction_score": round(self.price_satisfaction_score, 4) if self.price_satisfaction_score else None,
            "created_at": self.created_at.isoformat()
        }


class CounterpartProfile(BaseModel):
    counterpart_id: str
    
    total_encounters: int = 0
    successful_encounters: int = 0
    
    avg_opening_ratio: float = 0.0
    avg_final_discount: float = 0.0
    avg_rounds: float = 0.0
    
    preferred_strategies: Dict[str, int] = Field(default_factory=dict)
    response_patterns: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    
    last_encounter_at: Optional[datetime] = None
    
    def get_success_rate(self) -> float:
        if self.total_encounters == 0:
            return 0.5
        return self.successful_encounters / self.total_encounters
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "counterpart_id": self.counterpart_id,
            "total_encounters": self.total_encounters,
            "successful_encounters": self.successful_encounters,
            "success_rate": round(self.get_success_rate(), 4),
            "avg_opening_ratio": round(self.avg_opening_ratio, 4),
            "avg_final_discount": round(self.avg_final_discount, 4),
            "avg_rounds": round(self.avg_rounds, 2),
            "preferred_strategies": self.preferred_strategies,
            "last_encounter_at": self.last_encounter_at.isoformat() if self.last_encounter_at else None
        }


class StrategyEffectiveness(BaseModel):
    strategy_type: str
    total_uses: int = 0
    successful_uses: int = 0
    
    avg_price_improvement: float = 0.0
    avg_rounds_reduction: float = 0.0
    
    effectiveness_by_personality: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    effectiveness_by_category: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    
    def get_success_rate(self) -> float:
        if self.total_uses == 0:
            return 0.5
        return self.successful_uses / self.total_uses
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "strategy_type": self.strategy_type,
            "total_uses": self.total_uses,
            "successful_uses": self.successful_uses,
            "success_rate": round(self.get_success_rate(), 4),
            "avg_price_improvement": round(self.avg_price_improvement, 4),
            "avg_rounds_reduction": round(self.avg_rounds_reduction, 2),
            "effectiveness_by_personality": {
                k: {"success_rate": v.get("success_rate", 0.5), "count": v.get("count", 0)}
                for k, v in self.effectiveness_by_personality.items()
            }
        }


class AdaptationRecommendation(BaseModel):
    recommended_strategy: str
    confidence: float = Field(ge=0.0, le=1.0)
    
    opening_offer_adjustment: float
    concession_rate_adjustment: float
    
    expected_improvement: float
    reasoning: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "recommended_strategy": self.recommended_strategy,
            "confidence": round(self.confidence, 4),
            "opening_offer_adjustment": round(self.opening_offer_adjustment, 4),
            "concession_rate_adjustment": round(self.concession_rate_adjustment, 4),
            "expected_improvement": round(self.expected_improvement, 4),
            "reasoning": self.reasoning
        }


class NegotiationStyleLearner:
    def __init__(self):
        self._negotiation_records: Dict[str, NegotiationRecord] = {}
        self._counterpart_profiles: Dict[str, CounterpartProfile] = {}
        self._strategy_effectiveness: Dict[str, StrategyEffectiveness] = {}
        self._agent_adaptations: Dict[str, Dict[str, Any]] = {}
        
        self._lock = threading.RLock()
        
        self._min_records_for_adaptation = 3
        self._max_stored_records = 5000
        
        self._initialize_strategies()
    
    def _initialize_strategies(self):
        for strategy in [
            StrategyType.AGGRESSIVE,
            StrategyType.MODERATE,
            StrategyType.CONSERVATIVE,
            StrategyType.COLLABORATIVE,
            StrategyType.COMPETITIVE
        ]:
            self._strategy_effectiveness[strategy] = StrategyEffectiveness(
                strategy_type=strategy
            )
    
    def record_negotiation(self,
                           negotiation_id: str,
                           agent_id: str,
                           agent_role: str,
                           counterpart_id: str,
                           product_category: str,
                           product_id: str,
                           initial_price: float,
                           final_price: float,
                           target_price: float,
                           agent_opening_offer: float,
                           counterpart_opening_offer: float,
                           negotiation_rounds: int,
                           negotiation_duration_seconds: float,
                           success: bool,
                           was_initiator: bool,
                           agent_personality: str,
                           counterpart_personality: Optional[str] = None,
                           strategies_used: List[str] = None,
                           concessions_made: List[float] = None,
                           concessions_received: List[float] = None) -> NegotiationRecord:
        
        try:
            if final_price > 0 and initial_price > 0:
                final_discount_rate = (initial_price - final_price) / initial_price
            else:
                final_discount_rate = 0.0
            
            if target_price > 0 and initial_price > 0:
                target_achievement = (initial_price - final_price) / max(initial_price - target_price, 0.01)
                price_satisfaction = min(1.0, max(0.0, target_achievement))
            else:
                price_satisfaction = 0.5
            
            record = NegotiationRecord(
                negotiation_id=negotiation_id,
                agent_id=agent_id,
                agent_role=agent_role,
                counterpart_id=counterpart_id,
                product_category=product_category,
                product_id=product_id,
                initial_price=initial_price,
                final_price=final_price,
                target_price=target_price,
                agent_opening_offer=agent_opening_offer,
                counterpart_opening_offer=counterpart_opening_offer,
                negotiation_rounds=negotiation_rounds,
                negotiation_duration_seconds=negotiation_duration_seconds,
                success=success,
                was_initiator=was_initiator,
                agent_personality=agent_personality,
                counterpart_personality=counterpart_personality,
                strategies_used=strategies_used or [],
                concessions_made=concessions_made or [],
                concessions_received=concessions_received or [],
                final_discount_rate=final_discount_rate,
                price_satisfaction_score=price_satisfaction
            )
            
            with self._lock:
                self._negotiation_records[negotiation_id] = record
                
                if len(self._negotiation_records) > self._max_stored_records:
                    sorted_ids = sorted(
                        self._negotiation_records.keys(),
                        key=lambda nid: self._negotiation_records[nid].created_at
                    )
                    for old_id in sorted_ids[:len(self._negotiation_records) - self._max_stored_records]:
                        del self._negotiation_records[old_id]
                
                self._update_counterpart_profile(record)
                
                self._update_strategy_effectiveness(record)
                
                self._update_agent_adaptations(agent_id, record)
            
            logger.info(f"记录谈判: {negotiation_id}, 成功: {success}, 折扣率: {final_discount_rate:.2%}")
            
            return record
            
        except Exception as e:
            logger.error(f"记录谈判失败: {e}", exc_info=True)
            raise
    
    def _update_counterpart_profile(self, record: NegotiationRecord):
        counterpart_id = record.counterpart_id
        
        if counterpart_id not in self._counterpart_profiles:
            self._counterpart_profiles[counterpart_id] = CounterpartProfile(
                counterpart_id=counterpart_id
            )
        
        profile = self._counterpart_profiles[counterpart_id]
        
        profile.total_encounters += 1
        if record.success:
            profile.successful_encounters += 1
        
        if record.initial_price > 0:
            opening_ratio = record.counterpart_opening_offer / record.initial_price
            current_avg = profile.avg_opening_ratio
            current_count = profile.total_encounters - 1
            profile.avg_opening_ratio = (current_avg * current_count + opening_ratio) / profile.total_encounters
        
        if record.final_discount_rate is not None:
            current_avg = profile.avg_final_discount
            current_count = profile.total_encounters - 1
            profile.avg_final_discount = (current_avg * current_count + record.final_discount_rate) / profile.total_encounters
        
        current_avg = profile.avg_rounds
        current_count = profile.total_encounters - 1
        profile.avg_rounds = (current_avg * current_count + record.negotiation_rounds) / profile.total_encounters
        
        for strategy in record.strategies_used:
            profile.preferred_strategies[strategy] = profile.preferred_strategies.get(strategy, 0) + 1
        
        profile.last_encounter_at = datetime.now()
    
    def _update_strategy_effectiveness(self, record: NegotiationRecord):
        for strategy in record.strategies_used:
            if strategy not in self._strategy_effectiveness:
                self._strategy_effectiveness[strategy] = StrategyEffectiveness(
                    strategy_type=strategy
                )
            
            effectiveness = self._strategy_effectiveness[strategy]
            effectiveness.total_uses += 1
            
            if record.success:
                effectiveness.successful_uses += 1
            
            if record.final_discount_rate is not None:
                current_avg = effectiveness.avg_price_improvement
                current_count = effectiveness.total_uses - 1
                effectiveness.avg_price_improvement = (
                    current_avg * current_count + record.final_discount_rate
                ) / effectiveness.total_uses
            
            counterpart_personality = record.counterpart_personality or "unknown"
            if counterpart_personality not in effectiveness.effectiveness_by_personality:
                effectiveness.effectiveness_by_personality[counterpart_personality] = {
                    "count": 0,
                    "successes": 0
                }
            
            pers_data = effectiveness.effectiveness_by_personality[counterpart_personality]
            pers_data["count"] += 1
            if record.success:
                pers_data["successes"] += 1
            pers_data["success_rate"] = pers_data["successes"] / pers_data["count"]
            
            category = record.product_category
            if category not in effectiveness.effectiveness_by_category:
                effectiveness.effectiveness_by_category[category] = {
                    "count": 0,
                    "successes": 0
                }
            
            cat_data = effectiveness.effectiveness_by_category[category]
            cat_data["count"] += 1
            if record.success:
                cat_data["successes"] += 1
            cat_data["success_rate"] = cat_data["successes"] / cat_data["count"]
    
    def _update_agent_adaptations(self, agent_id: str, record: NegotiationRecord):
        if agent_id not in self._agent_adaptations:
            self._agent_adaptations[agent_id] = {
                "total_negotiations": 0,
                "successful_negotiations": 0,
                "avg_discount_rate": 0.0,
                "preferred_strategies": {},
                "counterpart_patterns": {}
            }
        
        adaptations = self._agent_adaptations[agent_id]
        adaptations["total_negotiations"] += 1
        
        if record.success:
            adaptations["successful_negotiations"] += 1
        
        if record.final_discount_rate is not None:
            current_avg = adaptations["avg_discount_rate"]
            current_count = adaptations["total_negotiations"] - 1
            adaptations["avg_discount_rate"] = (
                current_avg * current_count + record.final_discount_rate
            ) / adaptations["total_negotiations"]
        
        for strategy in record.strategies_used:
            adaptations["preferred_strategies"][strategy] = \
                adaptations["preferred_strategies"].get(strategy, 0) + 1
    
    def get_counterpart_profile(self, counterpart_id: str) -> Optional[CounterpartProfile]:
        with self._lock:
            return self._counterpart_profiles.get(counterpart_id)
    
    def recommend_adaptation(self,
                              agent_id: str,
                              counterpart_id: str,
                              product_category: str,
                              agent_personality: str,
                              base_price: float,
                              target_price: float) -> AdaptationRecommendation:
        
        with self._lock:
            counterpart_profile = self._counterpart_profiles.get(counterpart_id)
            agent_adaptations = self._agent_adaptations.get(agent_id, {})
        
        default_recommendation = AdaptationRecommendation(
            recommended_strategy=StrategyType.MODERATE,
            confidence=0.3,
            opening_offer_adjustment=0.0,
            concession_rate_adjustment=0.0,
            expected_improvement=0.0,
            reasoning="数据不足，使用默认策略"
        )
        
        strategy_scores = {}
        
        for strategy, effectiveness in self._strategy_effectiveness.items():
            score = 0.5
            
            if effectiveness.total_uses >= self._min_records_for_adaptation:
                success_rate = effectiveness.get_success_rate()
                price_improvement = effectiveness.avg_price_improvement
                
                score = success_rate * 0.6 + price_improvement * 0.4
                
                if product_category in effectiveness.effectiveness_by_category:
                    cat_data = effectiveness.effectiveness_by_category[product_category]
                    if cat_data.get("count", 0) >= 3:
                        cat_success = cat_data.get("success_rate", 0.5)
                        score = score * 0.7 + cat_success * 0.3
            
            strategy_scores[strategy] = score
        
        if not strategy_scores:
            return default_recommendation
        
        best_strategy = max(strategy_scores.keys(), key=lambda s: strategy_scores[s])
        best_score = strategy_scores[best_strategy]
        
        opening_adjustment = 0.0
        concession_adjustment = 0.0
        expected_improvement = 0.0
        reasoning = ""
        
        if counterpart_profile:
            counterpart_success_rate = counterpart_profile.get_success_rate()
            avg_opening_ratio = counterpart_profile.avg_opening_ratio
            avg_final_discount = counterpart_profile.avg_final_discount
            avg_rounds = counterpart_profile.avg_rounds
            
            if counterpart_profile.total_encounters >= self._min_records_for_adaptation:
                if avg_opening_ratio > 0.9:
                    opening_adjustment = 0.05
                    reasoning += "对手开局报价较高，建议适度提高初始报价。"
                elif avg_opening_ratio < 0.7:
                    opening_adjustment = -0.05
                    reasoning += "对手开局报价较低，建议保持保守开局。"
                
                if avg_rounds > 5:
                    concession_adjustment = -0.1
                    reasoning += "对手谈判回合较多，建议减少让步幅度。"
                elif avg_rounds < 3:
                    concession_adjustment = 0.1
                    reasoning += "对手谈判回合较少，建议加快让步节奏。"
                
                if avg_final_discount > 0.2:
                    expected_improvement = 0.05
                    reasoning += f"历史对手平均折扣率为 {avg_final_discount:.1%}，预期可获得更好折扣。"
                
                if counterpart_success_rate > 0.7:
                    best_score *= 0.9
                    reasoning += "对手成功率较高，需谨慎应对。"
                elif counterpart_success_rate < 0.4:
                    best_score *= 1.1
                    reasoning += "对手成功率较低，可适度进取。"
        
        if best_strategy == StrategyType.AGGRESSIVE:
            opening_adjustment -= 0.05
            concession_adjustment -= 0.1
        elif best_strategy == StrategyType.CONSERVATIVE:
            opening_adjustment += 0.05
            concession_adjustment += 0.05
        elif best_strategy == StrategyType.COLLABORATIVE:
            opening_adjustment += 0.02
            concession_adjustment += 0.05
        
        if not reasoning:
            reasoning = f"基于历史数据分析，{best_strategy}策略成功率最高。"
        
        confidence = min(0.9, 0.3 + best_score * 0.4)
        
        return AdaptationRecommendation(
            recommended_strategy=best_strategy,
            confidence=confidence,
            opening_offer_adjustment=opening_adjustment,
            concession_rate_adjustment=concession_adjustment,
            expected_improvement=expected_improvement,
            reasoning=reasoning
        )
    
    def get_strategy_effectiveness_report(self) -> Dict[str, Any]:
        with self._lock:
            strategies = {
                name: eff.to_dict()
                for name, eff in self._strategy_effectiveness.items()
            }
        
        return {
            "total_strategies_tracked": len(strategies),
            "strategies": strategies
        }
    
    def get_agent_statistics(self, agent_id: str) -> Dict[str, Any]:
        with self._lock:
            adaptations = self._agent_adaptations.get(agent_id, {})
            agent_records = [
                r for r in self._negotiation_records.values()
                if r.agent_id == agent_id
            ]
        
        if not adaptations and not agent_records:
            return {
                "agent_id": agent_id,
                "has_history": False
            }
        
        total = adaptations.get("total_negotiations", len(agent_records))
        successful = adaptations.get("successful_negotiations", 
                                      sum(1 for r in agent_records if r.success))
        
        if total > 0:
            success_rate = successful / total
        else:
            success_rate = 0.0
        
        avg_discount = adaptations.get("avg_discount_rate", 0.0)
        if not avg_discount and agent_records:
            discounts = [r.final_discount_rate for r in agent_records if r.final_discount_rate]
            if discounts:
                avg_discount = sum(discounts) / len(discounts)
        
        return {
            "agent_id": agent_id,
            "has_history": True,
            "total_negotiations": total,
            "successful_negotiations": successful,
            "success_rate": round(success_rate, 4),
            "avg_discount_rate": round(avg_discount, 4),
            "preferred_strategies": adaptations.get("preferred_strategies", {})
        }
    
    def export_data(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "negotiation_records": [r.to_dict() for r in self._negotiation_records.values()],
                "counterpart_profiles": {
                    cid: cp.to_dict()
                    for cid, cp in self._counterpart_profiles.items()
                },
                "strategy_effectiveness": {
                    st: se.to_dict()
                    for st, se in self._strategy_effectiveness.items()
                },
                "agent_adaptations": self._agent_adaptations.copy(),
                "exported_at": datetime.now().isoformat()
            }
    
    def import_data(self, data: Dict[str, Any]) -> int:
        imported = 0
        
        with self._lock:
            try:
                for record_data in data.get("negotiation_records", []):
                    try:
                        record = NegotiationRecord(
                            negotiation_id=record_data["negotiation_id"],
                            agent_id=record_data["agent_id"],
                            agent_role=record_data["agent_role"],
                            counterpart_id=record_data["counterpart_id"],
                            product_category=record_data["product_category"],
                            product_id=record_data["product_id"],
                            initial_price=record_data["initial_price"],
                            final_price=record_data["final_price"],
                            target_price=record_data["target_price"],
                            agent_opening_offer=record_data["agent_opening_offer"],
                            counterpart_opening_offer=record_data["counterpart_opening_offer"],
                            negotiation_rounds=record_data["negotiation_rounds"],
                            negotiation_duration_seconds=record_data["negotiation_duration_seconds"],
                            success=record_data["success"],
                            was_initiator=record_data["was_initiator"],
                            agent_personality=record_data["agent_personality"],
                            counterpart_personality=record_data.get("counterpart_personality"),
                            strategies_used=record_data.get("strategies_used", []),
                            concessions_made=record_data.get("concessions_made", []),
                            concessions_received=record_data.get("concessions_received", [])
                        )
                        
                        self._negotiation_records[record.negotiation_id] = record
                        imported += 1
                        
                    except Exception:
                        continue
                
                self._agent_adaptations.update(data.get("agent_adaptations", {}))
                
                logger.info(f"导入了 {imported} 条谈判记录")
                
            except Exception as e:
                logger.error(f"导入谈判数据失败: {e}")
        
        return imported


negotiation_style_learner = NegotiationStyleLearner()
