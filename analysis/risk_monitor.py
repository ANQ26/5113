"""
交易风险预警系统
基于多维度风险因素评估交易风险，提供预警和规避建议
"""
from typing import Dict, Any, Optional, List, Callable
from pydantic import BaseModel, Field
from datetime import datetime, timedelta
from collections import defaultdict
import threading
import logging
import math

from config.settings import settings
from agents.credit import credit_scoring_engine, CreditRating
from analysis.price_prediction import price_predictor


logger = logging.getLogger(__name__)


class RiskLevel(str):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class RiskCategory(str):
    PRICE_ANOMALY = "price_anomaly"
    CREDIT_RISK = "credit_risk"
    NEGOTIATION_PATTERN = "negotiation_pattern"
    CONFLICT_HISTORY = "conflict_history"
    MARKET_CONDITIONS = "market_conditions"
    UNKNOWN = "unknown"


class RiskFactor(BaseModel):
    category: RiskCategory
    score: float = Field(ge=0.0, le=1.0)
    weight: float = Field(default=1.0, ge=0.0, le=2.0)
    description: str
    mitigation_suggestion: Optional[str] = None


class RiskAssessmentResult(BaseModel):
    transaction_id: str
    overall_risk_score: float = Field(ge=0.0, le=1.0)
    risk_level: RiskLevel
    
    risk_factors: List[RiskFactor] = Field(default_factory=list)
    
    primary_risk_category: RiskCategory
    primary_risk_description: str
    
    should_escalate: bool
    recommended_action: str
    
    assessment_timestamp: datetime = Field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "transaction_id": self.transaction_id,
            "overall_risk_score": round(self.overall_risk_score, 4),
            "risk_level": self.risk_level,
            "risk_factors": [
                {
                    "category": f.category,
                    "score": round(f.score, 4),
                    "weight": f.weight,
                    "description": f.description,
                    "mitigation_suggestion": f.mitigation_suggestion
                }
                for f in self.risk_factors
            ],
            "primary_risk_category": self.primary_risk_category,
            "primary_risk_description": self.primary_risk_description,
            "should_escalate": self.should_escalate,
            "recommended_action": self.recommended_action,
            "assessment_timestamp": self.assessment_timestamp.isoformat()
        }


class RiskThreshold:
    LOW_MAX = 0.25
    MEDIUM_MAX = 0.50
    HIGH_MAX = 0.75
    
    ESCALATE_THRESHOLD = 0.60


class RiskFactorWeight:
    PRICE_ANOMALY = 1.0
    CREDIT_RISK = 1.2
    NEGOTIATION_PATTERN = 0.9
    CONFLICT_HISTORY = 1.3
    MARKET_CONDITIONS = 0.8


class ConflictRecord(BaseModel):
    conflict_id: str
    transaction_id: str
    agent_id: str
    counterpart_id: str
    
    conflict_type: str
    severity: float
    resolved: bool
    resolution_details: Optional[str] = None
    
    created_at: datetime
    resolved_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "transaction_id": self.transaction_id,
            "agent_id": self.agent_id,
            "counterpart_id": self.counterpart_id,
            "conflict_type": self.conflict_type,
            "severity": round(self.severity, 2),
            "resolved": self.resolved,
            "resolution_details": self.resolution_details,
            "created_at": self.created_at.isoformat(),
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None
        }


class SuspiciousPattern(BaseModel):
    pattern_id: str
    agent_id: str
    pattern_type: str
    
    occurrences: int
    first_seen: datetime
    last_seen: datetime
    
    average_price_deviation: float
    success_rate: float
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "pattern_id": self.pattern_id,
            "agent_id": self.agent_id,
            "pattern_type": self.pattern_type,
            "occurrences": self.occurrences,
            "first_seen": self.first_seen.isoformat(),
            "last_seen": self.last_seen.isoformat(),
            "average_price_deviation": round(self.average_price_deviation, 4),
            "success_rate": round(self.success_rate, 4)
        }


class RiskWarningEngine:
    def __init__(self):
        self._assessments: Dict[str, RiskAssessmentResult] = {}
        self._conflicts: Dict[str, ConflictRecord] = {}
        self._suspicious_patterns: Dict[str, SuspiciousPattern] = {}
        self._agent_conflict_counts: Dict[str, int] = defaultdict(int)
        self._lock = threading.RLock()
        
        self._risk_callbacks: List[Callable] = []
        
        self._price_anomaly_threshold_high = 1.25
        self._price_anomaly_threshold_low = 0.70
        
        self._max_stored_assessments = 1000
    
    def register_risk_callback(self, callback: Callable):
        with self._lock:
            self._risk_callbacks.append(callback)
    
    def _notify_risk(self, assessment: RiskAssessmentResult):
        for callback in self._risk_callbacks:
            try:
                callback(assessment)
            except Exception as e:
                logger.error(f"风险回调执行失败: {e}")
    
    def assess_transaction_risk(self,
                                 transaction_id: str,
                                 buyer_id: str,
                                 buyer_name: str,
                                 seller_id: str,
                                 seller_name: str,
                                 product_id: str,
                                 product_category: str,
                                 asking_price: float,
                                 initial_bid: Optional[float] = None,
                                 negotiation_rounds: int = 0) -> RiskAssessmentResult:
        
        risk_factors: List[RiskFactor] = []
        
        price_bands = price_predictor.get_price_bands(product_category, asking_price)
        sample_size = price_bands.get("sample_size", 0)
        
        if sample_size >= 5:
            market_position = price_bands.get("market_position", "fair")
            price_ratio = price_bands.get("price_ratio", 1.0)
            
            if market_position == "very_high" and price_ratio > self._price_anomaly_threshold_high:
                risk_score = min(1.0, (price_ratio - 1.0) * 1.5)
                risk_factors.append(RiskFactor(
                    category=RiskCategory.PRICE_ANOMALY,
                    score=risk_score,
                    weight=RiskFactorWeight.PRICE_ANOMALY,
                    description=f"卖家报价过高（市场价比率: {price_ratio:.2%}），可能存在价格欺诈风险",
                    mitigation_suggestion="建议买家进行市场调研，考虑大幅还价或寻找其他卖家"
                ))
            elif market_position == "very_low" and price_ratio < self._price_anomaly_threshold_low:
                risk_score = min(1.0, (1.0 - price_ratio) * 1.5)
                risk_factors.append(RiskFactor(
                    category=RiskCategory.PRICE_ANOMALY,
                    score=risk_score,
                    weight=RiskFactorWeight.PRICE_ANOMALY,
                    description=f"卖家报价过低（市场价比率: {price_ratio:.2%}），可能存在商品质量问题或诈骗风险",
                    mitigation_suggestion="建议买家谨慎核实商品详情，要求提供更多证明"
                ))
            
            if initial_bid is not None:
                bid_ratio = initial_bid / asking_price if asking_price > 0 else 0
                
                if bid_ratio < 0.5:
                    risk_factors.append(RiskFactor(
                        category=RiskCategory.PRICE_ANOMALY,
                        score=0.6,
                        weight=RiskFactorWeight.PRICE_ANOMALY,
                        description=f"买家初始出价过低（仅为报价的 {bid_ratio:.1%}）",
                        mitigation_suggestion="卖家应评估买家诚意，考虑是否继续谈判"
                    ))
        
        buyer_credit = credit_scoring_engine.get_credit_profile(buyer_id)
        seller_credit = credit_scoring_engine.get_credit_profile(seller_id)
        
        for profile, role, agent_name in [
            (buyer_credit, "buyer", buyer_name),
            (seller_credit, "seller", seller_name)
        ]:
            if profile and profile.total_transactions >= 3:
                rating = profile.calculate_rating()
                success_rate = profile.get_success_rate()
                
                if rating == CreditRating.POOR:
                    risk_score = 0.7
                    risk_factors.append(RiskFactor(
                        category=RiskCategory.CREDIT_RISK,
                        score=risk_score,
                        weight=RiskFactorWeight.CREDIT_RISK,
                        description=f"{role}信用评级较低（信用分: {profile.credit_score:.1f}）",
                        mitigation_suggestion=f"建议密切关注{agent_name}的谈判行为，保持谨慎"
                    ))
                elif rating == CreditRating.FAIR:
                    if success_rate < 0.4:
                        risk_score = 0.4
                        risk_factors.append(RiskFactor(
                            category=RiskCategory.CREDIT_RISK,
                            score=risk_score,
                            weight=RiskFactorWeight.CREDIT_RISK,
                            description=f"{role}交易成功率较低（{success_rate:.1%}）",
                            mitigation_suggestion=f"注意{agent_name}可能有拖延或取消谈判的倾向"
                        ))
                
                conflict_count = self._agent_conflict_counts.get(profile.agent_id, 0)
                if conflict_count >= 2:
                    risk_score = min(1.0, conflict_count * 0.25)
                    risk_factors.append(RiskFactor(
                        category=RiskCategory.CONFLICT_HISTORY,
                        score=risk_score,
                        weight=RiskFactorWeight.CONFLICT_HISTORY,
                        description=f"{role}有 {conflict_count} 次历史纠纷记录",
                        mitigation_suggestion=f"建议与{agent_name}谈判时保持警惕，明确交易条款"
                    ))
        
        prediction = price_predictor.predict_price_trend(product_category)
        
        if prediction.trend == "rising" and prediction.trend_strength > 0.3:
            risk_factors.append(RiskFactor(
                category=RiskCategory.MARKET_CONDITIONS,
                score=0.3,
                weight=RiskFactorWeight.MARKET_CONDITIONS,
                description=f"该品类价格呈上涨趋势（强度: {prediction.trend_strength:.2%}）",
                mitigation_suggestion="买家可考虑加快决策，卖家可等待更好时机"
            ))
        elif prediction.trend == "falling" and prediction.trend_strength > 0.3:
            risk_factors.append(RiskFactor(
                category=RiskCategory.MARKET_CONDITIONS,
                score=0.3,
                weight=RiskFactorWeight.MARKET_CONDITIONS,
                description=f"该品类价格呈下跌趋势（强度: {prediction.trend_strength:.2%}）",
                mitigation_suggestion="买家可观望等待更低价格，卖家可考虑尽快成交"
            ))
        
        if negotiation_rounds > 8:
            risk_factors.append(RiskFactor(
                category=RiskCategory.NEGOTIATION_PATTERN,
                score=0.4,
                weight=RiskFactorWeight.NEGOTIATION_PATTERN,
                description=f"谈判轮次过多（已达 {negotiation_rounds} 轮）",
                mitigation_suggestion="建议考虑设定最后期限或寻找替代方案"
            ))
        
        if not risk_factors:
            risk_factors.append(RiskFactor(
                category=RiskCategory.UNKNOWN,
                score=0.0,
                weight=1.0,
                description="未检测到明显风险因素",
                mitigation_suggestion=None
            ))
        
        weighted_score = 0.0
        total_weight = 0.0
        highest_risk = 0.0
        primary_category = RiskCategory.UNKNOWN
        primary_description = "无明显风险"
        
        for factor in risk_factors:
            weighted_score += factor.score * factor.weight
            total_weight += factor.weight
            
            if factor.score > highest_risk:
                highest_risk = factor.score
                primary_category = factor.category
                primary_description = factor.description
        
        if total_weight > 0:
            overall_risk_score = weighted_score / total_weight
        else:
            overall_risk_score = 0.0
        
        overall_risk_score = max(0.0, min(1.0, overall_risk_score))
        
        if overall_risk_score <= RiskThreshold.LOW_MAX:
            risk_level = RiskLevel.LOW
            recommended_action = "正常进行交易，保持常规关注"
        elif overall_risk_score <= RiskThreshold.MEDIUM_MAX:
            risk_level = RiskLevel.MEDIUM
            recommended_action = "保持警惕，关注风险因素，考虑适度调整策略"
        elif overall_risk_score <= RiskThreshold.HIGH_MAX:
            risk_level = RiskLevel.HIGH
            recommended_action = "高度警惕，建议采取风险缓解措施，考虑设置保护条款"
        else:
            risk_level = RiskLevel.CRITICAL
            recommended_action = "强烈建议暂停或重新评估此交易，考虑寻找替代方案"
        
        should_escalate = overall_risk_score >= RiskThreshold.ESCALATE_THRESHOLD
        
        assessment = RiskAssessmentResult(
            transaction_id=transaction_id,
            overall_risk_score=overall_risk_score,
            risk_level=risk_level,
            risk_factors=risk_factors,
            primary_risk_category=primary_category,
            primary_risk_description=primary_description,
            should_escalate=should_escalate,
            recommended_action=recommended_action
        )
        
        with self._lock:
            self._assessments[transaction_id] = assessment
            
            if len(self._assessments) > self._max_stored_assessments:
                sorted_ids = sorted(
                    self._assessments.keys(),
                    key=lambda tid: self._assessments[tid].assessment_timestamp
                )
                for old_id in sorted_ids[:len(self._assessments) - self._max_stored_assessments]:
                    del self._assessments[old_id]
        
        if should_escalate:
            self._notify_risk(assessment)
            logger.warning(f"高风险交易预警 [ID: {transaction_id}]: 风险评分={overall_risk_score:.2%}, 级别={risk_level}")
        
        return assessment
    
    def get_assessment(self, transaction_id: str) -> Optional[RiskAssessmentResult]:
        with self._lock:
            return self._assessments.get(transaction_id)
    
    def record_conflict(self,
                        conflict_id: str,
                        transaction_id: str,
                        agent_id: str,
                        counterpart_id: str,
                        conflict_type: str,
                        severity: float) -> Optional[ConflictRecord]:
        try:
            record = ConflictRecord(
                conflict_id=conflict_id,
                transaction_id=transaction_id,
                agent_id=agent_id,
                counterpart_id=counterpart_id,
                conflict_type=conflict_type,
                severity=max(0.0, min(1.0, severity)),
                resolved=False,
                created_at=datetime.now()
            )
            
            with self._lock:
                self._conflicts[conflict_id] = record
                self._agent_conflict_counts[agent_id] += 1
                self._agent_conflict_counts[counterpart_id] += 1
            
            logger.warning(f"记录交易冲突: {conflict_type}, 严重度: {severity:.2%}")
            
            return record
            
        except Exception as e:
            logger.error(f"记录冲突失败: {e}")
            return None
    
    def resolve_conflict(self, conflict_id: str, resolution_details: str) -> bool:
        with self._lock:
            conflict = self._conflicts.get(conflict_id)
            if not conflict:
                return False
            
            conflict.resolved = True
            conflict.resolution_details = resolution_details
            conflict.resolved_at = datetime.now()
            
            if self._agent_conflict_counts.get(conflict.agent_id, 0) > 0:
                self._agent_conflict_counts[conflict.agent_id] -= 1
            if self._agent_conflict_counts.get(conflict.counterpart_id, 0) > 0:
                self._agent_conflict_counts[conflict.counterpart_id] -= 1
        
        logger.info(f"冲突已解决: {conflict_id}")
        return True
    
    def get_high_risk_transactions(self, threshold: float = 0.6) -> List[RiskAssessmentResult]:
        with self._lock:
            return [
                a for a in self._assessments.values()
                if a.overall_risk_score >= threshold
            ]
    
    def get_risk_statistics(self) -> Dict[str, Any]:
        with self._lock:
            assessments = list(self._assessments.values())
            conflicts = list(self._conflicts.values())
        
        if not assessments:
            return {
                "total_assessments": 0,
                "risk_distribution": {}
            }
        
        risk_dist = defaultdict(int)
        avg_score = sum(a.overall_risk_score for a in assessments) / len(assessments)
        high_risk_count = sum(1 for a in assessments if a.overall_risk_score >= RiskThreshold.ESCALATE_THRESHOLD)
        
        for a in assessments:
            risk_dist[a.risk_level] += 1
        
        unresolved_conflicts = sum(1 for c in conflicts if not c.resolved)
        
        return {
            "total_assessments": len(assessments),
            "avg_risk_score": round(avg_score, 4),
            "high_risk_count": high_risk_count,
            "high_risk_ratio": round(high_risk_count / len(assessments), 4) if assessments else 0,
            "risk_distribution": dict(risk_dist),
            "total_conflicts": len(conflicts),
            "unresolved_conflicts": unresolved_conflicts
        }
    
    def suggest_mitigation_strategies(self, assessment: RiskAssessmentResult) -> List[Dict[str, Any]]:
        strategies = []
        
        for factor in assessment.risk_factors:
            if factor.score > 0.3:
                strategy = {
                    "risk_category": factor.category,
                    "risk_score": factor.score,
                    "description": factor.description,
                    "mitigation": factor.mitigation_suggestion,
                    "priority": "high" if factor.score > 0.6 else "medium"
                }
                strategies.append(strategy)
        
        return strategies


risk_warning_engine = RiskWarningEngine()
