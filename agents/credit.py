"""
智能体信用评分系统 - 异步安全版本
根据智能体的历史行为计算信用评分，影响谈判策略

重要：使用 asyncio.Lock 确保异步环境下的线程安全
"""
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from datetime import datetime, timedelta
import asyncio
import logging
import math

from config.settings import settings


logger = logging.getLogger(__name__)


class CreditRating(str):
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    UNRATED = "unrated"


class CreditFactor:
    DEAL_SUCCESS_RATE_WEIGHT = 0.30
    NEGOTIATION_EFFICIENCY_WEIGHT = 0.20
    FAIR_PRICE_RATIO_WEIGHT = 0.20
    CONSISTENCY_WEIGHT = 0.15
    RECENCY_WEIGHT = 0.15


class TransactionRecord(BaseModel):
    transaction_id: str
    agent_id: str
    agent_role: str
    counterpart_id: str
    
    product_id: str
    product_category: str
    
    initial_price: float
    final_price: float
    
    negotiation_rounds: int
    negotiation_duration_seconds: float
    
    success: bool
    was_initiator: bool
    
    opponent_feedback_score: Optional[float] = None
    
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "transaction_id": self.transaction_id,
            "agent_id": self.agent_id,
            "agent_role": self.agent_role,
            "counterpart_id": self.counterpart_id,
            "product_id": self.product_id,
            "product_category": self.product_category,
            "initial_price": self.initial_price,
            "final_price": self.final_price,
            "negotiation_rounds": self.negotiation_rounds,
            "negotiation_duration_seconds": self.negotiation_duration_seconds,
            "success": self.success,
            "was_initiator": self.was_initiator,
            "opponent_feedback_score": self.opponent_feedback_score,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }


class AgentCreditProfile(BaseModel):
    agent_id: str
    agent_name: str
    agent_role: str
    personality_type: str
    
    credit_score: float = Field(default=50.0, ge=0.0, le=100.0)
    credit_rating: CreditRating = CreditRating.UNRATED
    
    total_transactions: int = 0
    successful_transactions: int = 0
    failed_transactions: int = 0
    
    total_negotiation_rounds: int = 0
    total_negotiation_duration: float = 0.0
    
    total_initial_value: float = 0.0
    total_final_value: float = 0.0
    
    avg_price_ratio: float = 0.0
    
    last_transaction_at: Optional[datetime] = None
    first_transaction_at: Optional[datetime] = None
    
    transaction_history: List[str] = Field(default_factory=list)
    
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    
    def calculate_rating(self) -> CreditRating:
        if self.total_transactions < 3:
            return CreditRating.UNRATED
        
        if self.credit_score >= 80:
            return CreditRating.EXCELLENT
        elif self.credit_score >= 60:
            return CreditRating.GOOD
        elif self.credit_score >= 40:
            return CreditRating.FAIR
        else:
            return CreditRating.POOR
    
    def get_success_rate(self) -> float:
        if self.total_transactions == 0:
            return 0.0
        return self.successful_transactions / self.total_transactions
    
    def get_avg_negotiation_rounds(self) -> float:
        if self.total_transactions == 0:
            return 0.0
        return self.total_negotiation_rounds / self.total_transactions
    
    def get_avg_negotiation_duration(self) -> float:
        if self.total_transactions == 0:
            return 0.0
        return self.total_negotiation_duration / self.total_transactions
    
    def get_avg_price_ratio(self) -> float:
        return self.avg_price_ratio
    
    def get_recency_factor(self, days_cutoff: int = 90) -> float:
        if not self.last_transaction_at:
            return 0.5
        
        days_since = (datetime.now() - self.last_transaction_at).days
        
        if days_since <= 7:
            return 1.0
        elif days_since <= 30:
            return 0.9
        elif days_since <= 60:
            return 0.7
        elif days_since <= days_cutoff:
            return 0.5
        else:
            return 0.3
    
    def get_consistency_factor(self) -> float:
        if self.total_transactions < 5:
            return 0.7
        
        success_rate = self.get_success_rate()
        volatility = 1.0 - min(1.0, abs(success_rate - 0.7) * 2)
        
        return max(0.3, min(1.0, volatility))
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "agent_role": self.agent_role,
            "personality_type": self.personality_type,
            "credit_score": round(self.credit_score, 2),
            "credit_rating": self.calculate_rating(),
            "total_transactions": self.total_transactions,
            "successful_transactions": self.successful_transactions,
            "failed_transactions": self.failed_transactions,
            "success_rate": round(self.get_success_rate(), 4),
            "avg_negotiation_rounds": round(self.get_avg_negotiation_rounds(), 2),
            "avg_price_ratio": round(self.avg_price_ratio, 4),
            "recency_factor": round(self.get_recency_factor(), 4),
            "consistency_factor": round(self.get_consistency_factor(), 4),
            "first_transaction_at": self.first_transaction_at.isoformat() if self.first_transaction_at else None,
            "last_transaction_at": self.last_transaction_at.isoformat() if self.last_transaction_at else None,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }
    
    def get_strategy_adjustment_factors(self) -> Dict[str, float]:
        rating = self.calculate_rating()
        
        adjustments = {
            "aggressiveness_base": 0.5,
            "compromise_base": 0.5,
            "trust_base": 0.5,
            "urgency_base": 0.0
        }
        
        if rating == CreditRating.EXCELLENT:
            adjustments["aggressiveness_base"] = 0.4
            adjustments["compromise_base"] = 0.7
            adjustments["trust_base"] = 0.9
        elif rating == CreditRating.GOOD:
            adjustments["aggressiveness_base"] = 0.45
            adjustments["compromise_base"] = 0.6
            adjustments["trust_base"] = 0.75
        elif rating == CreditRating.FAIR:
            adjustments["aggressiveness_base"] = 0.55
            adjustments["compromise_base"] = 0.45
            adjustments["trust_base"] = 0.5
        elif rating == CreditRating.POOR:
            adjustments["aggressiveness_base"] = 0.7
            adjustments["compromise_base"] = 0.3
            adjustments["trust_base"] = 0.25
            adjustments["urgency_base"] = 0.15
        
        success_rate = self.get_success_rate()
        if success_rate > 0.8:
            adjustments["trust_base"] = min(0.95, adjustments["trust_base"] + 0.1)
        elif success_rate < 0.3:
            adjustments["trust_base"] = max(0.1, adjustments["trust_base"] - 0.2)
            adjustments["aggressiveness_base"] = min(0.9, adjustments["aggressiveness_base"] + 0.15)
        
        return adjustments


class AsyncCreditScoringEngine:
    def __init__(self):
        self._profiles: Dict[str, AgentCreditProfile] = {}
        self._transactions: Dict[str, TransactionRecord] = {}
        
        self._lock: asyncio.Lock = asyncio.Lock()
        
        self._min_transactions_for_rating = 3
        self._max_stored_records = 5000
    
    async def get_or_create_profile(self,
                                     agent_id: str,
                                     agent_name: str,
                                     agent_role: str,
                                     personality_type: str) -> AgentCreditProfile:
        
        async with self._lock:
            if agent_id not in self._profiles:
                profile = AgentCreditProfile(
                    agent_id=agent_id,
                    agent_name=agent_name,
                    agent_role=agent_role,
                    personality_type=personality_type
                )
                self._profiles[agent_id] = profile
                logger.info(f"创建信用档案: {agent_name} ({agent_id})")
            
            return self._profiles[agent_id]
    
    async def record_transaction(self,
                                  transaction_id: str,
                                  agent_id: str,
                                  agent_name: str,
                                  agent_role: str,
                                  personality_type: str,
                                  counterpart_id: str,
                                  product_id: str,
                                  product_category: str,
                                  initial_price: float,
                                  final_price: float,
                                  negotiation_rounds: int,
                                  negotiation_duration_seconds: float,
                                  success: bool,
                                  was_initiator: bool = False,
                                  opponent_feedback_score: Optional[float] = None) -> bool:
        
        try:
            async with self._lock:
                if transaction_id in self._transactions:
                    logger.warning(f"交易记录已存在: {transaction_id}")
                    return False
                
                if len(self._transactions) >= self._max_stored_records:
                    sorted_ids = sorted(
                        self._transactions.keys(),
                        key=lambda tid: self._transactions[tid].created_at
                    )
                    for old_id in sorted_ids[:len(sorted_ids) // 2]:
                        del self._transactions[old_id]
                
                record = TransactionRecord(
                    transaction_id=transaction_id,
                    agent_id=agent_id,
                    agent_role=agent_role,
                    counterpart_id=counterpart_id,
                    product_id=product_id,
                    product_category=product_category,
                    initial_price=initial_price,
                    final_price=final_price,
                    negotiation_rounds=negotiation_rounds,
                    negotiation_duration_seconds=negotiation_duration_seconds,
                    success=success,
                    was_initiator=was_initiator,
                    opponent_feedback_score=opponent_feedback_score,
                    created_at=datetime.now()
                )
                
                self._transactions[transaction_id] = record
                
                if agent_id not in self._profiles:
                    self._profiles[agent_id] = AgentCreditProfile(
                        agent_id=agent_id,
                        agent_name=agent_name,
                        agent_role=agent_role,
                        personality_type=personality_type
                    )
                
                profile = self._profiles[agent_id]
                
                profile.total_transactions += 1
                
                if success:
                    profile.successful_transactions += 1
                else:
                    profile.failed_transactions += 1
                
                profile.total_negotiation_rounds += negotiation_rounds
                profile.total_negotiation_duration += negotiation_duration_seconds
                
                profile.total_initial_value += initial_price
                profile.total_final_value += final_price
                
                if profile.total_initial_value > 0:
                    profile.avg_price_ratio = profile.total_final_value / profile.total_initial_value
                
                if not profile.first_transaction_at:
                    profile.first_transaction_at = datetime.now()
                
                profile.last_transaction_at = datetime.now()
                profile.updated_at = datetime.now()
                
                if transaction_id not in profile.transaction_history:
                    profile.transaction_history.append(transaction_id)
                
                profile.credit_score = await self._calculate_credit_score_async(profile)
                profile.credit_rating = profile.calculate_rating()
                
                logger.info(f"记录交易: {transaction_id}, 智能体: {agent_name}, 成功: {success}, 信用分: {profile.credit_score:.1f}")
                
                return True
                
        except Exception as e:
            logger.error(f"记录交易失败: {e}", exc_info=True)
            return False
    
    async def _calculate_credit_score_async(self, profile: AgentCreditProfile) -> float:
        if profile.total_transactions == 0:
            return 50.0
        
        success_rate = profile.get_success_rate()
        success_score = success_rate * 100 * CreditFactor.DEAL_SUCCESS_RATE_WEIGHT
        
        avg_rounds = profile.get_avg_negotiation_rounds()
        if avg_rounds <= 0:
            efficiency_score = 0
        elif avg_rounds <= 3:
            efficiency_score = 100 * CreditFactor.NEGOTIATION_EFFICIENCY_WEIGHT
        elif avg_rounds <= 5:
            efficiency_score = 70 * CreditFactor.NEGOTIATION_EFFICIENCY_WEIGHT
        elif avg_rounds <= 8:
            efficiency_score = 40 * CreditFactor.NEGOTIATION_EFFICIENCY_WEIGHT
        else:
            efficiency_score = 20 * CreditFactor.NEGOTIATION_EFFICIENCY_WEIGHT
        
        price_ratio = profile.get_avg_price_ratio()
        if profile.agent_role == "buyer":
            if price_ratio <= 0.9:
                price_score = 100 * CreditFactor.FAIR_PRICE_RATIO_WEIGHT
            elif price_ratio <= 1.0:
                price_score = 80 * CreditFactor.FAIR_PRICE_RATIO_WEIGHT
            elif price_ratio <= 1.1:
                price_score = 60 * CreditFactor.FAIR_PRICE_RATIO_WEIGHT
            else:
                price_score = 40 * CreditFactor.FAIR_PRICE_RATIO_WEIGHT
        else:
            if price_ratio >= 1.0:
                price_score = 100 * CreditFactor.FAIR_PRICE_RATIO_WEIGHT
            elif price_ratio >= 0.9:
                price_score = 80 * CreditFactor.FAIR_PRICE_RATIO_WEIGHT
            elif price_ratio >= 0.8:
                price_score = 60 * CreditFactor.FAIR_PRICE_RATIO_WEIGHT
            else:
                price_score = 40 * CreditFactor.FAIR_PRICE_RATIO_WEIGHT
        
        consistency_score = profile.get_consistency_factor() * 100 * CreditFactor.CONSISTENCY_WEIGHT
        
        recency_score = profile.get_recency_factor() * 100 * CreditFactor.RECENCY_WEIGHT
        
        total_score = (
            success_score +
            efficiency_score +
            price_score +
            consistency_score +
            recency_score
        )
        
        total_score = max(0.0, min(100.0, total_score))
        
        return total_score
    
    async def get_credit_profile(self, agent_id: str) -> Optional[AgentCreditProfile]:
        async with self._lock:
            return self._profiles.get(agent_id)
    
    async def get_credit_score(self, agent_id: str) -> float:
        profile = await self.get_credit_profile(agent_id)
        if profile:
            return profile.credit_score
        return 50.0
    
    async def get_credit_rating(self, agent_id: str) -> CreditRating:
        profile = await self.get_credit_profile(agent_id)
        if profile:
            return profile.calculate_rating()
        return CreditRating.UNRATED
    
    async def get_negotiation_strategy_adjustment(self,
                                                     agent_id: str,
                                                     counterpart_id: str) -> Dict[str, float]:
        
        agent_profile = await self.get_credit_profile(agent_id)
        counterpart_profile = await self.get_credit_profile(counterpart_id)
        
        base_adjustments = {
            "aggressiveness_adjustment": 0.0,
            "compromise_adjustment": 0.0,
            "trust_factor": 0.5,
            "urgency_adjustment": 0.0
        }
        
        if agent_profile:
            agent_factors = agent_profile.get_strategy_adjustment_factors()
            base_adjustments["aggressiveness_adjustment"] = agent_factors["aggressiveness_base"] - 0.5
            base_adjustments["compromise_adjustment"] = agent_factors["compromise_base"] - 0.5
        
        if counterpart_profile:
            counterpart_rating = await self.get_credit_rating(counterpart_id)
            counterpart_success_rate = counterpart_profile.get_success_rate()
            
            if counterpart_rating == CreditRating.EXCELLENT:
                base_adjustments["trust_factor"] = 0.9
                base_adjustments["compromise_adjustment"] += 0.1
            elif counterpart_rating == CreditRating.GOOD:
                base_adjustments["trust_factor"] = 0.75
                base_adjustments["compromise_adjustment"] += 0.05
            elif counterpart_rating == CreditRating.FAIR:
                base_adjustments["trust_factor"] = 0.5
                base_adjustments["aggressiveness_adjustment"] += 0.1
            elif counterpart_rating == CreditRating.POOR:
                base_adjustments["trust_factor"] = 0.25
                base_adjustments["aggressiveness_adjustment"] += 0.2
                base_adjustments["urgency_adjustment"] += 0.15
            
            if counterpart_success_rate < 0.3:
                base_adjustments["trust_factor"] *= 0.8
                base_adjustments["aggressiveness_adjustment"] += 0.1
        
        for key in base_adjustments:
            if key != "trust_factor":
                base_adjustments[key] = max(-0.5, min(0.5, base_adjustments[key]))
            else:
                base_adjustments[key] = max(0.1, min(0.95, base_adjustments[key]))
        
        return base_adjustments
    
    async def get_all_profiles(self) -> List[AgentCreditProfile]:
        async with self._lock:
            return list(self._profiles.values())
    
    async def get_statistics(self) -> Dict[str, Any]:
        async with self._lock:
            profiles = list(self._profiles.values())
        
        if not profiles:
            return {
                "total_profiles": 0,
                "avg_credit_score": 0.0,
                "rating_distribution": {}
            }
        
        avg_score = sum(p.credit_score for p in profiles) / len(profiles)
        
        rating_dist = {}
        for p in profiles:
            rating = p.calculate_rating()
            rating_dist[rating] = rating_dist.get(rating, 0) + 1
        
        return {
            "total_profiles": len(profiles),
            "avg_credit_score": round(avg_score, 2),
            "total_transactions": sum(p.total_transactions for p in profiles),
            "rating_distribution": rating_dist
        }
    
    async def export_profiles(self) -> List[Dict[str, Any]]:
        async with self._lock:
            return [p.to_dict() for p in self._profiles.values()]
    
    async def import_profiles(self, profiles_data: List[Dict[str, Any]]) -> int:
        imported = 0
        async with self._lock:
            for data in profiles_data:
                try:
                    agent_id = data.get("agent_id")
                    if not agent_id:
                        continue
                    
                    profile = AgentCreditProfile(
                        agent_id=agent_id,
                        agent_name=data.get("agent_name", "Unknown"),
                        agent_role=data.get("agent_role", "unknown"),
                        personality_type=data.get("personality_type", "rational"),
                        credit_score=data.get("credit_score", 50.0),
                        total_transactions=data.get("total_transactions", 0),
                        successful_transactions=data.get("successful_transactions", 0),
                        failed_transactions=data.get("failed_transactions", 0),
                        total_negotiation_rounds=data.get("total_negotiation_rounds", 0),
                        total_negotiation_duration=data.get("total_negotiation_duration", 0.0),
                        total_initial_value=data.get("total_initial_value", 0.0),
                        total_final_value=data.get("total_final_value", 0.0),
                        avg_price_ratio=data.get("avg_price_ratio", 0.0)
                    )
                    
                    self._profiles[agent_id] = profile
                    imported += 1
                    
                except Exception as e:
                    logger.error(f"导入信用档案失败: {e}")
                    continue
        
        logger.info(f"导入了 {imported} 个信用档案")
        return imported


credit_scoring_engine = AsyncCreditScoringEngine()
