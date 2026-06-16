"""
动态价格趋势预测模块 - 异步安全版本
基于历史交易数据预测价格走势，帮助智能体做出更明智的谈判决策

重要：使用 asyncio.Lock 确保异步环境下的线程安全
"""
from typing import Dict, Any, Optional, List, Tuple
from pydantic import BaseModel, Field
from datetime import datetime, timedelta
from collections import defaultdict, deque
import asyncio
import logging
import math
import random
from enum import Enum

from config.settings import settings


logger = logging.getLogger(__name__)


class PriceTrend(str, Enum):
    RISING = "rising"
    FALLING = "falling"
    STABLE = "stable"
    UNKNOWN = "unknown"


class TransactionType(str, Enum):
    SALE = "sale"
    NEGOTIATION = "negotiation"
    LISTING = "listing"


class HistoricalPricePoint(BaseModel):
    timestamp: datetime
    price: float
    product_category: str
    product_id: Optional[str] = None
    transaction_type: TransactionType
    was_successful: Optional[bool] = None
    discount_rate: Optional[float] = None
    negotiation_rounds: Optional[int] = None


class PricePredictionResult(BaseModel):
    category: str
    current_avg_price: float
    predicted_price_1h: float
    predicted_price_6h: float
    predicted_price_24h: float
    trend: PriceTrend
    trend_strength: float
    confidence: float
    volatility: float
    recommendation: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "current_avg_price": round(self.current_avg_price, 2),
            "predicted_price_1h": round(self.predicted_price_1h, 2),
            "predicted_price_6h": round(self.predicted_price_6h, 2),
            "predicted_price_24h": round(self.predicted_price_24h, 2),
            "trend": self.trend,
            "trend_strength": round(self.trend_strength, 4),
            "confidence": round(self.confidence, 2),
            "volatility": round(self.volatility, 4),
            "recommendation": self.recommendation
        }


class MovingAverageAnalyzer:
    def __init__(self, window_size: int = 10):
        self.window_size = window_size
        self._values: deque = deque(maxlen=window_size)
    
    def add(self, value: float) -> float:
        self._values.append(value)
        return self.get_average()
    
    def get_average(self) -> float:
        if not self._values:
            return 0.0
        return sum(self._values) / len(self._values)
    
    def get_slope(self) -> float:
        if len(self._values) < 2:
            return 0.0
        
        values = list(self._values)
        n = len(values)
        
        x_sum = sum(range(n))
        y_sum = sum(values)
        xy_sum = sum(i * v for i, v in enumerate(values))
        x2_sum = sum(i * i for i in range(n))
        
        denominator = n * x2_sum - x_sum * x_sum
        if denominator == 0:
            return 0.0
        
        slope = (n * xy_sum - x_sum * y_sum) / denominator
        return slope
    
    def get_std_dev(self) -> float:
        if len(self._values) < 2:
            return 0.0
        
        values = list(self._values)
        avg = self.get_average()
        variance = sum((v - avg) ** 2 for v in values) / len(values)
        return math.sqrt(variance)
    
    def has_enough_data(self) -> bool:
        return len(self._values) >= self.window_size // 2


class ExponentialSmoothingPredictor:
    def __init__(self, alpha: float = 0.3, beta: float = 0.1):
        self.alpha = alpha
        self.beta = beta
        self._last_level: Optional[float] = None
        self._last_trend: Optional[float] = None
    
    def update(self, value: float) -> float:
        if self._last_level is None:
            self._last_level = value
            self._last_trend = 0.0
            return value
        
        new_level = self.alpha * value + (1 - self.alpha) * (self._last_level + self._last_trend)
        new_trend = self.beta * (new_level - self._last_level) + (1 - self.beta) * self._last_trend
        
        self._last_level = new_level
        self._last_trend = new_trend
        
        return new_level + new_trend
    
    def predict(self, steps: int = 1) -> float:
        if self._last_level is None:
            return 0.0
        
        return self._last_level + steps * (self._last_trend or 0.0)


class AsyncDynamicPricePredictor:
    def __init__(self):
        self._historical_data: Dict[str, List[HistoricalPricePoint]] = defaultdict(list)
        self._all_transactions: List[HistoricalPricePoint] = []
        self._ma_analyzers: Dict[str, MovingAverageAnalyzer] = {}
        self._es_predictors: Dict[str, ExponentialSmoothingPredictor] = {}
        
        self._lock: asyncio.Lock = asyncio.Lock()
        
        self._min_points_for_prediction = 5
        self._max_history_points = 1000
        
        self._category_base_prices: Dict[str, float] = {
            "electronics": 2500.0,
            "furniture": 800.0,
            "clothing": 150.0,
            "books": 30.0,
            "home_appliances": 500.0,
            "toys": 50.0,
            "sports_equipment": 300.0,
            "collectibles": 1000.0,
            "vehicles": 50000.0,
            "other": 200.0
        }
        
        self._category_seasonal_factors: Dict[str, Dict[int, float]] = {
            "electronics": {11: 1.2, 12: 1.3, 1: 0.9},
            "clothing": {3: 0.8, 6: 0.9, 9: 0.8, 12: 1.2},
            "home_appliances": {5: 1.1, 10: 1.1},
            "toys": {11: 1.3, 12: 1.4, 6: 1.2},
        }
    
    async def record_transaction(self,
                                   price: float,
                                   product_category: str,
                                   product_id: Optional[str] = None,
                                   transaction_type: TransactionType = TransactionType.SALE,
                                   was_successful: Optional[bool] = None,
                                   discount_rate: Optional[float] = None,
                                   negotiation_rounds: Optional[int] = None) -> bool:
        
        try:
            async with self._lock:
                point = HistoricalPricePoint(
                    timestamp=datetime.now(),
                    price=price,
                    product_category=product_category,
                    product_id=product_id,
                    transaction_type=transaction_type,
                    was_successful=was_successful,
                    discount_rate=discount_rate,
                    negotiation_rounds=negotiation_rounds
                )
                
                self._historical_data[product_category].append(point)
                self._all_transactions.append(point)
                
                if len(self._historical_data[product_category]) > self._max_history_points:
                    self._historical_data[product_category] = self._historical_data[product_category][-self._max_history_points:]
                
                if len(self._all_transactions) > self._max_history_points:
                    self._all_transactions = self._all_transactions[-self._max_history_points:]
                
                if product_category not in self._ma_analyzers:
                    self._ma_analyzers[product_category] = MovingAverageAnalyzer(window_size=20)
                    self._es_predictors[product_category] = ExponentialSmoothingPredictor(alpha=0.3, beta=0.1)
                
                self._ma_analyzers[product_category].add(price)
                self._es_predictors[product_category].update(price)
                
                logger.debug(f"记录价格数据: {product_category} - ¥{price:.2f}")
                
                return True
                
        except Exception as e:
            logger.error(f"记录交易价格失败: {e}", exc_info=True)
            return False
    
    async def get_category_stats(self, category: str) -> Dict[str, Any]:
        async with self._lock:
            points = self._historical_data.get(category, [])
            
            if not points:
                return {
                    "category": category,
                    "has_data": False,
                    "sample_size": 0
                }
            
            prices = [p.price for p in points]
            
            return {
                "category": category,
                "has_data": True,
                "sample_size": len(points),
                "min_price": min(prices),
                "max_price": max(prices),
                "avg_price": sum(prices) / len(prices),
                "median_price": self._calculate_median(prices),
                "last_price": prices[-1] if prices else None,
                "first_price": prices[0] if prices else None,
                "time_span_hours": (points[-1].timestamp - points[0].timestamp).total_seconds() / 3600 if len(points) > 1 else 0
            }
    
    def _calculate_median(self, values: List[float]) -> float:
        sorted_values = sorted(values)
        n = len(sorted_values)
        if n % 2 == 0:
            return (sorted_values[n//2 - 1] + sorted_values[n//2]) / 2
        return sorted_values[n//2]
    
    async def predict_price_trend(self, category: str) -> PricePredictionResult:
        async with self._lock:
            points = self._historical_data.get(category, [])
            base_price = self._category_base_prices.get(category, 200.0)
            
            if len(points) < self._min_points_for_prediction:
                current_month = datetime.now().month
                seasonal_factor = self._category_seasonal_factors.get(category, {}).get(current_month, 1.0)
                
                return PricePredictionResult(
                    category=category,
                    current_avg_price=base_price * seasonal_factor,
                    predicted_price_1h=base_price * seasonal_factor,
                    predicted_price_6h=base_price * seasonal_factor,
                    predicted_price_24h=base_price * seasonal_factor,
                    trend=PriceTrend.UNKNOWN,
                    trend_strength=0.0,
                    confidence=0.3,
                    volatility=0.1,
                    recommendation="数据不足，使用基准价格"
                )
            
            recent_points = points[-20:]
            recent_prices = [p.price for p in recent_points]
            
            ma_analyzer = self._ma_analyzers.get(category, MovingAverageAnalyzer(window_size=20))
            es_predictor = self._es_predictors.get(category, ExponentialSmoothingPredictor())
            
            for price in recent_prices:
                ma_analyzer.add(price)
                es_predictor.update(price)
            
            current_avg = sum(recent_prices) / len(recent_prices)
            
            slope = ma_analyzer.get_slope()
            std_dev = ma_analyzer.get_std_dev()
            
            if current_avg > 0:
                volatility = std_dev / current_avg
            else:
                volatility = 0.1
            
            predicted_1h = es_predictor.predict(steps=1)
            predicted_6h = es_predictor.predict(steps=6)
            predicted_24h = es_predictor.predict(steps=24)
            
            if len(points) >= 10:
                older_prices = [p.price for p in points[-10:-5]]
                newer_prices = [p.price for p in points[-5:]]
                older_avg = sum(older_prices) / len(older_prices)
                newer_avg = sum(newer_prices) / len(newer_prices)
                
                if older_avg > 0:
                    actual_change = (newer_avg - older_avg) / older_avg
                    predicted_1h = predicted_1h * (1 + actual_change * 0.3)
                    predicted_6h = predicted_6h * (1 + actual_change * 0.5)
                    predicted_24h = predicted_24h * (1 + actual_change * 0.7)
            
            if abs(slope) < 0.01 * current_avg:
                trend = PriceTrend.STABLE
                trend_strength = 0.1
                recommendation = "价格稳定，可按当前价格谈判"
            elif slope > 0:
                trend = PriceTrend.RISING
                trend_strength = min(1.0, slope / current_avg * 10)
                recommendation = "价格呈上涨趋势，建议尽快成交"
            else:
                trend = PriceTrend.FALLING
                trend_strength = min(1.0, abs(slope) / current_avg * 10)
                recommendation = "价格呈下跌趋势，可以观望或争取更好价格"
            
            confidence = min(0.9, 0.4 + len(recent_points) * 0.03)
            
            current_month = datetime.now().month
            seasonal_factor = self._category_seasonal_factors.get(category, {}).get(current_month, 1.0)
            
            predicted_1h = predicted_1h * seasonal_factor
            predicted_6h = predicted_6h * seasonal_factor
            predicted_24h = predicted_24h * seasonal_factor
            
            return PricePredictionResult(
                category=category,
                current_avg_price=current_avg,
                predicted_price_1h=predicted_1h,
                predicted_price_6h=predicted_6h,
                predicted_price_24h=predicted_24h,
                trend=trend,
                trend_strength=trend_strength,
                confidence=confidence,
                volatility=volatility,
                recommendation=recommendation
            )
    
    async def get_market_overview(self) -> Dict[str, Any]:
        async with self._lock:
            categories = list(self._historical_data.keys())
        
        predictions = {}
        for category in categories:
            cat_prediction = await self.predict_price_trend(category)
            predictions[category] = cat_prediction.to_dict()
        
        overall_stats = {
            "total_transactions": len(self._all_transactions),
            "categories_tracked": len(categories),
            "predictions": predictions
        }
        
        if self._all_transactions:
            all_prices = [p.price for p in self._all_transactions]
            overall_stats["overall_avg_price"] = sum(all_prices) / len(all_prices)
            overall_stats["overall_min_price"] = min(all_prices)
            overall_stats["overall_max_price"] = max(all_prices)
        
        return overall_stats
    
    async def get_price_bands(self, category: str, price: float) -> Dict[str, Any]:
        stats = await self.get_category_stats(category)
        
        if not stats.get("has_data"):
            base_price = self._category_base_prices.get(category, 200.0)
            return {
                "category": category,
                "reference_price": base_price,
                "price_ratio": price / base_price,
                "is_below_market": price < base_price * 0.8,
                "is_above_market": price > base_price * 1.2,
                "market_position": "unknown",
                "suggested_negotiation_margin": 0.1
            }
        
        avg_price = stats["avg_price"]
        min_price = stats["min_price"]
        max_price = stats["max_price"]
        
        price_ratio = price / avg_price if avg_price > 0 else 1.0
        
        if price_ratio < 0.8:
            market_position = "very_low"
            is_below_market = True
            is_above_market = False
            margin = 0.05
        elif price_ratio < 0.95:
            market_position = "low"
            is_below_market = True
            is_above_market = False
            margin = 0.08
        elif price_ratio <= 1.05:
            market_position = "fair"
            is_below_market = False
            is_above_market = False
            margin = 0.1
        elif price_ratio <= 1.2:
            market_position = "high"
            is_below_market = False
            is_above_market = True
            margin = 0.15
        else:
            market_position = "very_high"
            is_below_market = False
            is_above_market = True
            margin = 0.2
        
        return {
            "category": category,
            "reference_price": avg_price,
            "reference_min": min_price,
            "reference_max": max_price,
            "current_price": price,
            "price_ratio": round(price_ratio, 4),
            "is_below_market": is_below_market,
            "is_above_market": is_above_market,
            "market_position": market_position,
            "suggested_negotiation_margin": margin,
            "sample_size": stats.get("sample_size", 0)
        }
    
    async def suggest_negotiation_strategy(self,
                                             category: str,
                                             current_price: float,
                                             is_buyer: bool) -> Dict[str, Any]:
        
        price_bands = await self.get_price_bands(category, current_price)
        prediction = await self.predict_price_trend(category)
        
        base_strategy = {
            "target_price": current_price,
            "initial_offer": current_price,
            "walk_away_price": current_price,
            "aggressiveness": 0.5,
            "should_wait": False,
            "recommendation": "按正常策略谈判",
            "price_bands": price_bands,
            "prediction": prediction.to_dict()
        }
        
        if price_bands["sample_size"] < self._min_points_for_prediction:
            if is_buyer:
                base_strategy["initial_offer"] = current_price * 0.8
                base_strategy["walk_away_price"] = current_price * 1.1
            else:
                base_strategy["initial_offer"] = current_price * 1.1
                base_strategy["walk_away_price"] = current_price * 0.9
            
            return base_strategy
        
        market_position = price_bands["market_position"]
        margin = price_bands["suggested_negotiation_margin"]
        
        if is_buyer:
            if market_position == "very_low":
                base_strategy["target_price"] = current_price * 0.95
                base_strategy["initial_offer"] = current_price * 0.9
                base_strategy["walk_away_price"] = current_price * 1.05
                base_strategy["aggressiveness"] = 0.3
                base_strategy["recommendation"] = "价格偏低，可快速成交"
            elif market_position == "low":
                base_strategy["target_price"] = current_price * 0.9
                base_strategy["initial_offer"] = current_price * 0.85
                base_strategy["walk_away_price"] = current_price * 1.1
                base_strategy["aggressiveness"] = 0.4
                base_strategy["recommendation"] = "价格合理，可以适度还价"
            elif market_position == "fair":
                base_strategy["target_price"] = current_price * (1 - margin)
                base_strategy["initial_offer"] = current_price * (1 - margin * 1.5)
                base_strategy["walk_away_price"] = current_price * 1.05
                base_strategy["aggressiveness"] = 0.5
                base_strategy["recommendation"] = "价格公允，争取适度折扣"
            elif market_position == "high":
                base_strategy["target_price"] = current_price * 0.85
                base_strategy["initial_offer"] = current_price * 0.75
                base_strategy["walk_away_price"] = current_price * 0.95
                base_strategy["aggressiveness"] = 0.7
                base_strategy["recommendation"] = "价格偏高，应大幅还价或等待"
            else:
                base_strategy["target_price"] = current_price * 0.8
                base_strategy["initial_offer"] = current_price * 0.7
                base_strategy["walk_away_price"] = current_price * 0.9
                base_strategy["aggressiveness"] = 0.8
                base_strategy["recommendation"] = "价格过高，考虑放弃或大幅压价"
        else:
            if market_position == "very_low":
                base_strategy["target_price"] = current_price * 1.1
                base_strategy["initial_offer"] = current_price * 1.15
                base_strategy["walk_away_price"] = current_price * 1.0
                base_strategy["aggressiveness"] = 0.7
                base_strategy["recommendation"] = "定价偏低，可提高报价"
            elif market_position == "low":
                base_strategy["target_price"] = current_price * 1.05
                base_strategy["initial_offer"] = current_price * 1.1
                base_strategy["walk_away_price"] = current_price * 0.95
                base_strategy["aggressiveness"] = 0.6
                base_strategy["recommendation"] = "定价略低，可适度提高"
            elif market_position == "fair":
                base_strategy["target_price"] = current_price
                base_strategy["initial_offer"] = current_price * (1 + margin)
                base_strategy["walk_away_price"] = current_price * 0.95
                base_strategy["aggressiveness"] = 0.5
                base_strategy["recommendation"] = "定价合理，可坚持报价"
            elif market_position == "high":
                base_strategy["target_price"] = current_price * 0.95
                base_strategy["initial_offer"] = current_price * 1.0
                base_strategy["walk_away_price"] = current_price * 0.9
                base_strategy["aggressiveness"] = 0.4
                base_strategy["recommendation"] = "定价偏高，准备适度让步"
            else:
                base_strategy["target_price"] = current_price * 0.9
                base_strategy["initial_offer"] = current_price * 0.95
                base_strategy["walk_away_price"] = current_price * 0.85
                base_strategy["aggressiveness"] = 0.3
                base_strategy["recommendation"] = "定价过高，建议大幅降价"
        
        if prediction.trend == PriceTrend.RISING:
            if is_buyer:
                base_strategy["should_wait"] = False
                base_strategy["aggressiveness"] = max(0.3, base_strategy["aggressiveness"] - 0.15)
                base_strategy["walk_away_price"] *= 1.02
                base_strategy["recommendation"] += "（价格上涨，建议尽快成交）"
            else:
                base_strategy["should_wait"] = True
                base_strategy["aggressiveness"] = min(0.9, base_strategy["aggressiveness"] + 0.15)
                base_strategy["initial_offer"] *= 1.03
                base_strategy["recommendation"] += "（价格上涨，可待价而沽）"
        
        elif prediction.trend == PriceTrend.FALLING:
            if is_buyer:
                base_strategy["should_wait"] = True
                base_strategy["aggressiveness"] = min(0.9, base_strategy["aggressiveness"] + 0.15)
                base_strategy["target_price"] *= 0.98
                base_strategy["recommendation"] += "（价格下跌，可以观望）"
            else:
                base_strategy["should_wait"] = False
                base_strategy["aggressiveness"] = max(0.3, base_strategy["aggressiveness"] - 0.15)
                base_strategy["walk_away_price"] *= 0.98
                base_strategy["recommendation"] += "（价格下跌，建议尽快成交）"
        
        return base_strategy
    
    async def export_data(self) -> Dict[str, Any]:
        async with self._lock:
            return {
                "categories": {
                    cat: [
                        {
                            "timestamp": p.timestamp.isoformat(),
                            "price": p.price,
                            "product_category": p.product_category,
                            "product_id": p.product_id,
                            "transaction_type": p.transaction_type,
                            "was_successful": p.was_successful,
                            "discount_rate": p.discount_rate,
                            "negotiation_rounds": p.negotiation_rounds
                        }
                        for p in points
                    ]
                    for cat, points in self._historical_data.items()
                },
                "all_transactions": [
                    {
                        "timestamp": p.timestamp.isoformat(),
                        "price": p.price,
                        "product_category": p.product_category,
                        "product_id": p.product_id,
                        "transaction_type": p.transaction_type,
                        "was_successful": p.was_successful
                    }
                    for p in self._all_transactions
                ],
                "exported_at": datetime.now().isoformat()
            }
    
    async def import_data(self, data: Dict[str, Any]) -> int:
        imported = 0
        
        async with self._lock:
            try:
                for category, points_data in data.get("categories", {}).items():
                    for pd in points_data:
                        try:
                            point = HistoricalPricePoint(
                                timestamp=datetime.fromisoformat(pd["timestamp"]),
                                price=pd["price"],
                                product_category=pd["product_category"],
                                product_id=pd.get("product_id"),
                                transaction_type=pd.get("transaction_type", TransactionType.SALE),
                                was_successful=pd.get("was_successful"),
                                discount_rate=pd.get("discount_rate"),
                                negotiation_rounds=pd.get("negotiation_rounds")
                            )
                            
                            self._historical_data[category].append(point)
                            imported += 1
                            
                        except Exception:
                            continue
                
                for pd in data.get("all_transactions", []):
                    try:
                        point = HistoricalPricePoint(
                            timestamp=datetime.fromisoformat(pd["timestamp"]),
                            price=pd["price"],
                            product_category=pd["product_category"],
                            product_id=pd.get("product_id"),
                            transaction_type=pd.get("transaction_type", TransactionType.SALE),
                            was_successful=pd.get("was_successful")
                        )
                        self._all_transactions.append(point)
                    except Exception:
                        continue
                
                logger.info(f"导入了 {imported} 条价格历史记录")
                
            except Exception as e:
                logger.error(f"导入价格数据失败: {e}")
        
        return imported


price_predictor = AsyncDynamicPricePredictor()
