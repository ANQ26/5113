from typing import Dict, Any, Optional
from pydantic import BaseModel, Field

from products.product import Product, ProductCategory
from agents.personality import PersonalityType


class ScoreWeights(BaseModel):
    price_weight: float = Field(ge=0.0, le=1.0, default=0.35)
    category_weight: float = Field(ge=0.0, le=1.0, default=0.25)
    condition_weight: float = Field(ge=0.0, le=1.0, default=0.15)
    personality_weight: float = Field(ge=0.0, le=1.0, default=0.15)
    urgency_weight: float = Field(ge=0.0, le=1.0, default=0.10)


class Scorer:
    def __init__(self, weights: Optional[ScoreWeights] = None):
        self.weights = weights or ScoreWeights()
    
    def calculate_price_score(self, 
                            buyer_budget: float,
                            product_price: float,
                            product_market_price: float) -> float:
        if product_price <= 0:
            return 0.0
        
        price_ratio = buyer_budget / product_price
        
        if price_ratio >= 1.0:
            excess_ratio = min(2.0, price_ratio)
            score = 0.5 + (excess_ratio - 1.0) * 0.25
        else:
            score = price_ratio * 0.5
        
        market_ratio = product_price / product_market_price if product_market_price > 0 else 1.0
        market_bonus = max(0.0, 0.3 * (1.0 - min(1.0, market_ratio - 1.0)))
        
        final_score = min(1.0, score + market_bonus)
        
        return max(0.0, final_score)
    
    def calculate_category_score(self,
                                 preferred_categories: list,
                                 product_category: ProductCategory) -> float:
        if not preferred_categories:
            return 0.5
        
        if product_category in preferred_categories:
            return 1.0
        
        category_relations = {
            ProductCategory.ELECTRONICS: [ProductCategory.TOYS, ProductCategory.SPORTS],
            ProductCategory.HOME: [ProductCategory.FURNITURE, ProductCategory.ELECTRONICS],
            ProductCategory.CLOTHING: [ProductCategory.SPORTS],
            ProductCategory.BOOKS: [ProductCategory.TOYS],
        }
        
        related = category_relations.get(product_category, [])
        for cat in preferred_categories:
            if cat in related:
                return 0.6
        
        return 0.2
    
    def calculate_condition_score(self,
                                   min_condition: str,
                                   product_condition: str) -> float:
        condition_order = ['poor', 'fair', 'good', 'like_new', 'new']
        condition_scores = {'poor': 0.2, 'fair': 0.4, 'good': 0.6, 'like_new': 0.8, 'new': 1.0}
        
        product_idx = condition_order.index(product_condition) if product_condition in condition_order else 0
        min_idx = condition_order.index(min_condition) if min_condition in condition_order else 0
        
        if product_idx >= min_idx:
            base_score = condition_scores.get(product_condition, 0.5)
            bonus = min(0.3, (product_idx - min_idx) * 0.1)
            return min(1.0, base_score + bonus)
        else:
            gap = min_idx - product_idx
            penalty = gap * 0.2
            return max(0.0, condition_scores.get(product_condition, 0.5) - penalty)
    
    def calculate_personality_score(self,
                                      buyer_personality: PersonalityType,
                                      seller_personality: PersonalityType) -> float:
        compatibility_matrix = {
            (PersonalityType.STINGY, PersonalityType.STINGY): 0.3,
            (PersonalityType.STINGY, PersonalityType.GENEROUS): 0.9,
            (PersonalityType.STINGY, PersonalityType.RATIONAL): 0.6,
            (PersonalityType.STINGY, PersonalityType.IMPULSIVE): 0.5,
            
            (PersonalityType.GENEROUS, PersonalityType.STINGY): 0.8,
            (PersonalityType.GENEROUS, PersonalityType.GENEROUS): 0.7,
            (PersonalityType.GENEROUS, PersonalityType.RATIONAL): 0.8,
            (PersonalityType.GENEROUS, PersonalityType.IMPULSIVE): 0.9,
            
            (PersonalityType.RATIONAL, PersonalityType.STINGY): 0.5,
            (PersonalityType.RATIONAL, PersonalityType.GENEROUS): 0.8,
            (PersonalityType.RATIONAL, PersonalityType.RATIONAL): 0.9,
            (PersonalityType.RATIONAL, PersonalityType.IMPULSIVE): 0.4,
            
            (PersonalityType.IMPULSIVE, PersonalityType.STINGY): 0.4,
            (PersonalityType.IMPULSIVE, PersonalityType.GENEROUS): 0.9,
            (PersonalityType.IMPULSIVE, PersonalityType.RATIONAL): 0.5,
            (PersonalityType.IMPULSIVE, PersonalityType.IMPULSIVE): 0.6,
        }
        
        return compatibility_matrix.get((buyer_personality, seller_personality), 0.5)
    
    def calculate_urgency_score(self,
                                 buyer_urgency: float,
                                 seller_urgency: float) -> float:
        urgency_diff = abs(buyer_urgency - seller_urgency)
        base_score = 1.0 - (urgency_diff * 0.5)
        
        if buyer_urgency > 0.7 and seller_urgency > 0.7:
            base_score += 0.2
        elif buyer_urgency < 0.3 and seller_urgency < 0.3:
            base_score += 0.1
        
        return max(0.0, min(1.0, base_score))
    
    def calculate_total_score(self,
                               price_score: float,
                               category_score: float,
                               condition_score: float,
                               personality_score: float,
                               urgency_score: float) -> float:
        total_weight = (
            self.weights.price_weight +
            self.weights.category_weight +
            self.weights.condition_weight +
            self.weights.personality_weight +
            self.weights.urgency_weight
        )
        
        normalized_price_w = self.weights.price_weight / total_weight
        normalized_category_w = self.weights.category_weight / total_weight
        normalized_condition_w = self.weights.condition_weight / total_weight
        normalized_personality_w = self.weights.personality_weight / total_weight
        normalized_urgency_w = self.weights.urgency_weight / total_weight
        
        total_score = (
            price_score * normalized_price_w +
            category_score * normalized_category_w +
            condition_score * normalized_condition_w +
            personality_score * normalized_personality_w +
            urgency_score * normalized_urgency_w
        )
        
        return round(total_score, 4)
    
    def get_detailed_scores(self,
                           buyer_budget: float,
                           product: Product,
                           preferred_categories: list,
                           min_condition: str,
                           buyer_personality: PersonalityType,
                           seller_personality: PersonalityType,
                           buyer_urgency: float = 0.5,
                           seller_urgency: float = 0.5) -> Dict[str, float]:
        price_score = self.calculate_price_score(
            buyer_budget, product.listed_price, product.market_price
        )
        
        category_score = self.calculate_category_score(
            preferred_categories, product.category
        )
        
        condition_score = self.calculate_condition_score(
            min_condition, product.condition.value
        )
        
        personality_score = self.calculate_personality_score(
            buyer_personality, seller_personality
        )
        
        urgency_score = self.calculate_urgency_score(
            buyer_urgency, seller_urgency
        )
        
        total_score = self.calculate_total_score(
            price_score, category_score, condition_score,
            personality_score, urgency_score
        )
        
        return {
            "price_score": price_score,
            "category_score": category_score,
            "condition_score": condition_score,
            "personality_score": personality_score,
            "urgency_score": urgency_score,
            "total_score": total_score
        }
