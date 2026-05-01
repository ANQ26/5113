from enum import Enum
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
import uuid
from datetime import datetime


class ProductCategory(str, Enum):
    ELECTRONICS = "electronics"
    CLOTHING = "clothing"
    HOME = "home"
    BOOKS = "books"
    VEHICLES = "vehicles"
    FURNITURE = "furniture"
    TOYS = "toys"
    SPORTS = "sports"
    OTHER = "other"


class ProductCondition(str, Enum):
    NEW = "new"
    LIKE_NEW = "like_new"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"


class ProductStatus(str, Enum):
    AVAILABLE = "available"
    NEGOTIATING = "negotiating"
    SOLD = "sold"
    REMOVED = "removed"


class Product(BaseModel):
    product_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str
    category: ProductCategory = ProductCategory.OTHER
    
    base_price: float = Field(gt=0.0)
    listed_price: float = Field(gt=0.0)
    market_price: float = Field(gt=0.0)
    
    condition: ProductCondition = ProductCondition.GOOD
    status: ProductStatus = ProductStatus.AVAILABLE
    
    seller_id: Optional[str] = None
    seller_name: Optional[str] = None
    
    images: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    
    views: int = 0
    favorite_count: int = 0
    
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: Optional[datetime] = None
    sold_at: Optional[datetime] = None
    
    def get_condition_factor(self) -> float:
        condition_factors = {
            ProductCondition.NEW: 1.0,
            ProductCondition.LIKE_NEW: 0.9,
            ProductCondition.GOOD: 0.8,
            ProductCondition.FAIR: 0.6,
            ProductCondition.POOR: 0.4
        }
        return condition_factors.get(self.condition, 0.5)
    
    def get_category_factor(self) -> float:
        category_factors = {
            ProductCategory.ELECTRONICS: 1.2,
            ProductCategory.VEHICLES: 1.5,
            ProductCategory.FURNITURE: 0.9,
            ProductCategory.CLOTHING: 0.8,
            ProductCategory.HOME: 0.85,
            ProductCategory.BOOKS: 0.7,
            ProductCategory.TOYS: 0.75,
            ProductCategory.SPORTS: 0.85,
            ProductCategory.OTHER: 1.0
        }
        return category_factors.get(self.category, 1.0)
    
    def calculate_estimated_value(self) -> float:
        condition_factor = self.get_condition_factor()
        category_factor = self.get_category_factor()
        
        age_days = (datetime.now() - self.created_at).days
        age_factor = max(0.5, 1.0 - (age_days * 0.001))
        
        estimated_value = self.base_price * condition_factor * category_factor * age_factor
        
        return round(estimated_value, 2)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "product_id": self.product_id,
            "name": self.name,
            "description": self.description,
            "category": self.category.value,
            "base_price": self.base_price,
            "listed_price": self.listed_price,
            "market_price": self.market_price,
            "condition": self.condition.value,
            "status": self.status.value,
            "seller_id": self.seller_id,
            "seller_name": self.seller_name,
            "images": self.images,
            "tags": self.tags,
            "views": self.views,
            "favorite_count": self.favorite_count,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "sold_at": self.sold_at.isoformat() if self.sold_at else None,
            "estimated_value": self.calculate_estimated_value()
        }
    
    def mark_as_sold(self, sold_price: float, buyer_id: str):
        self.status = ProductStatus.SOLD
        self.sold_at = datetime.now()
        self.updated_at = datetime.now()
