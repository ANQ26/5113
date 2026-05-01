from typing import Dict, Any, Optional, List, Tuple
from pydantic import BaseModel
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import logging

from products.product import Product, ProductCategory, ProductStatus
from products.manager import product_manager
from agents.personality import PersonalityType
from .scorer import Scorer, ScoreWeights, BudgetRange
from config.settings import settings


logger = logging.getLogger(__name__)


class MatchResult(BaseModel):
    product_id: str
    product_name: str
    product_category: str
    listed_price: float
    market_price: float
    
    seller_id: Optional[str]
    seller_name: Optional[str]
    
    match_score: float
    detailed_scores: Dict[str, float]
    
    estimated_deal_probability: float
    negotiation_rounds_estimate: int
    
    price_fit_score: float
    category_fit_score: float
    
    matched_at: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "product_id": self.product_id,
            "product_name": self.product_name,
            "product_category": self.product_category,
            "listed_price": self.listed_price,
            "market_price": self.market_price,
            "seller_id": self.seller_id,
            "seller_name": self.seller_name,
            "match_score": self.match_score,
            "detailed_scores": self.detailed_scores,
            "estimated_deal_probability": self.estimated_deal_probability,
            "negotiation_rounds_estimate": self.negotiation_rounds_estimate,
            "price_fit_score": self.price_fit_score,
            "category_fit_score": self.category_fit_score,
            "matched_at": self.matched_at.isoformat()
        }


class BuyerPreference(BaseModel):
    buyer_id: Optional[str] = None
    buyer_name: Optional[str] = None
    
    budget: float
    personality: PersonalityType
    
    preferred_categories: List[ProductCategory] = []
    excluded_categories: List[ProductCategory] = []
    
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    ideal_price: Optional[float] = None
    
    min_condition: str = 'good'
    
    urgency: float = 0.5
    
    require_category_match: bool = False
    require_price_in_budget: bool = True


class Matcher:
    def __init__(self, scorer: Optional[Scorer] = None):
        self.scorer = scorer or Scorer()
        self._executor = ThreadPoolExecutor(max_workers=10)
        self._match_cache: Dict[str, Tuple[MatchResult, datetime]] = {}
        self._cache_ttl_seconds = 60
    
    def _is_in_price_range(self,
                           product_price: float,
                           preference: BuyerPreference) -> Tuple[bool, str]:
        if product_price <= 0:
            return False, "商品价格无效"
        
        if preference.min_price is not None and product_price < preference.min_price:
            return False, f"价格低于最低价格 {preference.min_price}"
        
        if preference.max_price is not None and product_price > preference.max_price:
            return False, f"价格高于最高价格 {preference.max_price}"
        
        if preference.require_price_in_budget:
            if product_price > preference.budget:
                over_budget = product_price - preference.budget
                if over_budget > preference.budget * 0.2:
                    return False, f"价格超出预算 {over_budget} 元"
        
        return True, "价格符合要求"
    
    def _is_in_category_range(self,
                              product_category: ProductCategory,
                              preference: BuyerPreference) -> Tuple[bool, str]:
        if product_category in preference.excluded_categories:
            return False, f"品类 {product_category.value} 被排除"
        
        if preference.require_category_match and preference.preferred_categories:
            if product_category not in preference.preferred_categories:
                return False, f"品类 {product_category.value} 不在偏好列表中"
        
        return True, "品类符合要求"
    
    def _filter_products(self,
                        products: List[Product],
                        preference: BuyerPreference) -> List[Product]:
        filtered = []
        excluded_reasons = []
        
        for product in products:
            in_price, price_reason = self._is_in_price_range(product.listed_price, preference)
            if not in_price:
                excluded_reasons.append(f"{product.name}: {price_reason}")
                continue
            
            in_category, category_reason = self._is_in_category_range(product.category, preference)
            if not in_category:
                excluded_reasons.append(f"{product.name}: {category_reason}")
                continue
            
            filtered.append(product)
        
        if excluded_reasons:
            logger.debug(f"过滤掉 {len(excluded_reasons)} 个商品: {excluded_reasons[:5]}...")
        
        return filtered
    
    def match_single(self,
                    buyer_budget: float,
                    buyer_personality: PersonalityType,
                    product: Product,
                    preferred_categories: List[ProductCategory] = None,
                    min_condition: str = 'good',
                    buyer_urgency: float = 0.5,
                    seller_personality: PersonalityType = None,
                    buyer_ideal_price: Optional[float] = None) -> Optional[MatchResult]:
        
        try:
            if product.status != ProductStatus.AVAILABLE:
                return None
            
            if buyer_budget < product.listed_price * 0.5:
                return None
            
            if seller_personality is None:
                import random
                from agents.personality import PersonalityFactory
                seller_personality = PersonalityFactory.random_personality().personality_type
            
            price_fit_score = self.scorer.calculate_budget_fit_score(
                product_price=product.listed_price,
                buyer_budget=buyer_budget,
                buyer_personality=buyer_personality
            )
            
            if price_fit_score <= 0.1:
                return None
            
            category_score = self.scorer.calculate_category_score(
                preferred_categories or [],
                product.category
            )
            
            detailed_scores = self.scorer.get_detailed_scores(
                buyer_budget=buyer_budget,
                product=product,
                preferred_categories=preferred_categories or [],
                min_condition=min_condition,
                buyer_personality=buyer_personality,
                seller_personality=seller_personality,
                buyer_urgency=buyer_urgency
            )
            
            total_score = detailed_scores['total_score']
            
            deal_probability = self._calculate_deal_probability(
                total_score,
                product.listed_price,
                buyer_budget,
                detailed_scores['personality_score']
            )
            
            rounds_estimate = self._estimate_negotiation_rounds(
                total_score,
                detailed_scores['personality_score']
            )
            
            return MatchResult(
                product_id=product.product_id,
                product_name=product.name,
                product_category=product.category.value,
                listed_price=product.listed_price,
                market_price=product.market_price,
                seller_id=product.seller_id,
                seller_name=product.seller_name,
                match_score=total_score,
                detailed_scores=detailed_scores,
                estimated_deal_probability=deal_probability,
                negotiation_rounds_estimate=rounds_estimate,
                price_fit_score=price_fit_score,
                category_fit_score=category_score,
                matched_at=datetime.now()
            )
        
        except Exception as e:
            logger.error(f"单个匹配失败: {e}")
            return None
    
    def _calculate_deal_probability(self,
                                   match_score: float,
                                   product_price: float,
                                   buyer_budget: float,
                                   personality_score: float) -> float:
        base_probability = match_score * 0.6
        
        price_ratio = min(1.0, buyer_budget / product_price)
        price_factor = price_ratio * 0.2
        
        personality_factor = personality_score * 0.2
        
        total_probability = base_probability + price_factor + personality_factor
        
        return min(0.95, max(0.05, total_probability))
    
    def _estimate_negotiation_rounds(self,
                                    match_score: float,
                                    personality_score: float) -> int:
        base_rounds = 3
        
        score_factor = int((1.0 - match_score) * 4)
        personality_factor = int((1.0 - personality_score) * 2)
        
        total_rounds = base_rounds + score_factor + personality_factor
        
        return max(1, min(10, total_rounds))
    
    def batch_match(self,
                   buyer_budget: float,
                   buyer_personality: PersonalityType,
                   products: List[Product],
                   preferred_categories: List[ProductCategory] = None,
                   min_condition: str = 'good',
                   buyer_urgency: float = 0.5,
                   min_score: float = 0.5,
                   max_results: int = 20) -> List[MatchResult]:
        
        results = []
        
        for product in products:
            result = self.match_single(
                buyer_budget=buyer_budget,
                buyer_personality=buyer_personality,
                product=product,
                preferred_categories=preferred_categories,
                min_condition=min_condition,
                buyer_urgency=buyer_urgency
            )
            if result and result.match_score >= min_score:
                results.append(result)
        
        results.sort(key=lambda x: (x.match_score, x.estimated_deal_probability), reverse=True)
        
        return results[:max_results]


class MatchingEngine:
    def __init__(self):
        self.matcher = Matcher()
        self._match_history: List[Dict[str, Any]] = []
        self._lock = threading.RLock()
    
    def find_matches_with_preference(self,
                                     preference: BuyerPreference,
                                     min_score: float = 0.4,
                                     max_results: int = 15) -> List[MatchResult]:
        try:
            logger.info(f"开始匹配 - 买家预算: {preference.budget}, 性格: {preference.personality.value}")
            
            available_products = product_manager.list_products(
                category=None,
                status=ProductStatus.AVAILABLE,
                min_price=preference.min_price,
                max_price=preference.max_price
            )
            
            if not available_products:
                logger.warning("没有可用的商品进行匹配")
                return []
            
            filtered_products = self.matcher._filter_products(
                products=available_products,
                preference=preference
            )
            
            logger.info(f"筛选后商品数量: {len(filtered_products)} (原始: {len(available_products)})")
            
            if not filtered_products:
                return []
            
            results = []
            for product in filtered_products:
                result = self.matcher.match_single(
                    buyer_budget=preference.budget,
                    buyer_personality=preference.personality,
                    product=product,
                    preferred_categories=preference.preferred_categories,
                    min_condition=preference.min_condition,
                    buyer_urgency=preference.urgency,
                    buyer_ideal_price=preference.ideal_price
                )
                
                if result and result.match_score >= min_score:
                    results.append(result)
            
            results.sort(key=lambda x: (x.match_score, x.estimated_deal_probability, x.price_fit_score), reverse=True)
            
            top_results = results[:max_results]
            
            with self._lock:
                for result in top_results:
                    self._match_history.append({
                        "timestamp": datetime.now().isoformat(),
                        "buyer_budget": preference.budget,
                        "buyer_personality": preference.personality.value,
                        "match_result": result.to_dict()
                    })
            
            logger.info(f"匹配完成 - 找到 {len(top_results)} 个匹配结果")
            return top_results
            
        except Exception as e:
            logger.error(f"匹配过程出错: {e}", exc_info=True)
            return []
    
    def find_matches_for_buyer(self,
                                buyer_budget: float,
                                buyer_personality: PersonalityType,
                                preferred_categories: List[ProductCategory] = None,
                                min_condition: str = 'good',
                                buyer_urgency: float = 0.5,
                                min_price: Optional[float] = None,
                                max_price: Optional[float] = None,
                                min_score: float = 0.4,
                                max_results: int = 15) -> List[MatchResult]:
        
        preference = BuyerPreference(
            budget=buyer_budget,
            personality=buyer_personality,
            preferred_categories=preferred_categories or [],
            min_condition=min_condition,
            urgency=buyer_urgency,
            min_price=min_price,
            max_price=max_price,
            require_category_match=False
        )
        
        return self.find_matches_with_preference(
            preference=preference,
            min_score=min_score,
            max_results=max_results
        )
    
    def get_recommendation(self,
                          buyer_budget: float,
                          buyer_personality: PersonalityType,
                          product: Product) -> Optional[MatchResult]:
        
        return self.matcher.match_single(
            buyer_budget=buyer_budget,
            buyer_personality=buyer_personality,
            product=product
        )
    
    def get_match_statistics(self) -> Dict[str, Any]:
        with self._lock:
            history = self._match_history.copy()
        
        if not history:
            return {
                "total_matches": 0,
                "average_score": 0,
                "average_deal_probability": 0
            }
        
        total_scores = sum(h['match_result']['match_score'] for h in history)
        total_probs = sum(h['match_result']['estimated_deal_probability'] for h in history)
        
        return {
            "total_matches": len(history),
            "average_score": round(total_scores / len(history), 4),
            "average_deal_probability": round(total_probs / len(history), 4)
        }


matching_engine = MatchingEngine()
