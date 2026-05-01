from typing import Dict, Any, Optional, List
from pydantic import BaseModel
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from products.product import Product, ProductCategory, ProductStatus
from products.manager import product_manager
from agents.personality import PersonalityType
from .scorer import Scorer, ScoreWeights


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
            "matched_at": self.matched_at.isoformat()
        }


class Matcher:
    def __init__(self, scorer: Optional[Scorer] = None):
        self.scorer = scorer or Scorer()
        self._executor = ThreadPoolExecutor(max_workers=10)
    
    def match_single(self,
                    buyer_budget: float,
                    buyer_personality: PersonalityType,
                    product: Product,
                    preferred_categories: List[ProductCategory] = None,
                    min_condition: str = 'good',
                    buyer_urgency: float = 0.5,
                    seller_personality: PersonalityType = None) -> Optional[MatchResult]:
        
        if product.status != ProductStatus.AVAILABLE:
            return None
        
        if buyer_budget < product.listed_price * 0.6:
            return None
        
        if seller_personality is None:
            import random
            from agents.personality import PersonalityFactory
            seller_personality = PersonalityFactory.random_personality().personality_type
        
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
            matched_at=datetime.now()
        )
    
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
        
        available_products = product_manager.list_products(
            category=None,
            status=ProductStatus.AVAILABLE,
            min_price=min_price,
            max_price=max_price
        )
        
        if preferred_categories:
            category_products = []
            for cat in preferred_categories:
                cat_products = product_manager.list_products(
                    category=cat,
                    status=ProductStatus.AVAILABLE,
                    min_price=min_price,
                    max_price=max_price
                )
                category_products.extend(cat_products)
            
            category_product_ids = {p.product_id for p in category_products}
            other_products = [p for p in available_products if p.product_id not in category_product_ids]
            
            all_products = category_products + other_products
        else:
            all_products = available_products
        
        if not all_products:
            return []
        
        results = self.matcher.batch_match(
            buyer_budget=buyer_budget,
            buyer_personality=buyer_personality,
            products=all_products,
            preferred_categories=preferred_categories,
            min_condition=min_condition,
            buyer_urgency=buyer_urgency,
            min_score=min_score,
            max_results=max_results
        )
        
        with self._lock:
            for result in results:
                self._match_history.append({
                    "timestamp": datetime.now().isoformat(),
                    "buyer_budget": buyer_budget,
                    "buyer_personality": buyer_personality.value,
                    "match_result": result.to_dict()
                })
        
        return results
    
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
