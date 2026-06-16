from typing import Dict, Any, Optional, List
from datetime import datetime
import asyncio
from concurrent.futures import ThreadPoolExecutor
import threading

from .product import Product, ProductCategory, ProductCondition, ProductStatus


class ProductManager:
    def __init__(self):
        self._products: Dict[str, Product] = {}
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=10)
    
    def create_product(self, 
                       name: str,
                       description: str,
                       base_price: float,
                       listed_price: float,
                       market_price: Optional[float] = None,
                       category: ProductCategory = ProductCategory.OTHER,
                       condition: ProductCondition = ProductCondition.GOOD,
                       seller_id: Optional[str] = None,
                       seller_name: Optional[str] = None,
                       tags: Optional[List[str]] = None) -> Product:
        
        if market_price is None:
            market_price = listed_price
        
        product = Product(
            name=name,
            description=description,
            base_price=base_price,
            listed_price=listed_price,
            market_price=market_price,
            category=category,
            condition=condition,
            seller_id=seller_id,
            seller_name=seller_name,
            tags=tags or []
        )
        
        with self._lock:
            self._products[product.product_id] = product
        
        return product
    
    def get_product(self, product_id: str) -> Optional[Product]:
        with self._lock:
            return self._products.get(product_id)
    
    def update_product(self, product_id: str, **kwargs) -> Optional[Product]:
        with self._lock:
            product = self._products.get(product_id)
            if not product:
                return None
            
            for key, value in kwargs.items():
                if hasattr(product, key) and key != 'product_id':
                    setattr(product, key, value)
            
            product.updated_at = datetime.now()
            return product
    
    def remove_product(self, product_id: str) -> bool:
        with self._lock:
            product = self._products.get(product_id)
            if not product:
                return False
            
            product.status = ProductStatus.REMOVED
            product.updated_at = datetime.now()
            return True
    
    def list_products(self, 
                      category: Optional[ProductCategory] = None,
                      status: Optional[ProductStatus] = None,
                      min_price: Optional[float] = None,
                      max_price: Optional[float] = None,
                      seller_id: Optional[str] = None,
                      limit: int = 100,
                      offset: int = 0) -> List[Product]:
        
        with self._lock:
            products = list(self._products.values())
        
        filtered = []
        for product in products:
            if category and product.category != category:
                continue
            if status and product.status != status:
                continue
            if min_price is not None and product.listed_price < min_price:
                continue
            if max_price is not None and product.listed_price > max_price:
                continue
            if seller_id and product.seller_id != seller_id:
                continue
            
            filtered.append(product)
        
        filtered.sort(key=lambda p: p.created_at, reverse=True)
        return filtered[offset:offset + limit]
    
    def search_products(self, 
                        query: str,
                        category: Optional[ProductCategory] = None,
                        min_price: Optional[float] = None,
                        max_price: Optional[float] = None,
                        limit: int = 50) -> List[Product]:
        
        query_lower = query.lower()
        
        with self._lock:
            products = list(self._products.values())
        
        results = []
        for product in products:
            if product.status != ProductStatus.AVAILABLE:
                continue
            
            score = 0
            name_match = query_lower in product.name.lower()
            desc_match = query_lower in product.description.lower()
            tag_match = any(query_lower in tag.lower() for tag in product.tags)
            
            if name_match:
                score += 3
            if desc_match:
                score += 1
            if tag_match:
                score += 2
            
            if score == 0:
                continue
            
            if category and product.category != category:
                continue
            if min_price is not None and product.listed_price < min_price:
                continue
            if max_price is not None and product.listed_price > max_price:
                continue
            
            results.append((product, score))
        
        results.sort(key=lambda x: (x[1], x[0].views), reverse=True)
        return [p[0] for p in results[:limit]]
    
    def get_statistics(self) -> Dict[str, Any]:
        with self._lock:
            products = list(self._products.values())
        
        total = len(products)
        available = sum(1 for p in products if p.status == ProductStatus.AVAILABLE)
        sold = sum(1 for p in products if p.status == ProductStatus.SOLD)
        negotiating = sum(1 for p in products if p.status == ProductStatus.NEGOTIATING)
        
        avg_price = 0
        if available > 0:
            avg_price = sum(p.listed_price for p in products if p.status == ProductStatus.AVAILABLE) / available
        
        category_stats = {}
        for category in ProductCategory:
            category_stats[category.value] = sum(
                1 for p in products 
                if p.category == category and p.status == ProductStatus.AVAILABLE
            )
        
        return {
            "total_products": total,
            "available": available,
            "sold": sold,
            "negotiating": negotiating,
            "average_price": round(avg_price, 2),
            "category_distribution": category_stats
        }
    
    def get_hot_products(self, limit: int = 10) -> List[Product]:
        with self._lock:
            products = [p for p in self._products.values() 
                       if p.status == ProductStatus.AVAILABLE]
        
        products.sort(key=lambda p: (p.views, p.favorite_count), reverse=True)
        return products[:limit]
    
    def increment_view(self, product_id: str) -> bool:
        with self._lock:
            product = self._products.get(product_id)
            if product:
                product.views += 1
                return True
            return False
    
    def set_negotiating(self, product_id: str) -> bool:
        with self._lock:
            product = self._products.get(product_id)
            if product and product.status == ProductStatus.AVAILABLE:
                product.status = ProductStatus.NEGOTIATING
                product.updated_at = datetime.now()
                return True
            return False
    
    def set_available(self, product_id: str) -> bool:
        with self._lock:
            product = self._products.get(product_id)
            if product and product.status == ProductStatus.NEGOTIATING:
                product.status = ProductStatus.AVAILABLE
                product.updated_at = datetime.now()
                return True
            return False
    
    def mark_as_sold(self, product_id: str, sold_price: float, buyer_id: str) -> bool:
        with self._lock:
            product = self._products.get(product_id)
            if product:
                product.mark_as_sold(sold_price, buyer_id)
                return True
            return False
    
    def clear_all(self):
        with self._lock:
            self._products.clear()


product_manager = ProductManager()
