from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from datetime import datetime, timedelta
import json
import threading
from collections import defaultdict

import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np

from products.product import ProductCategory
from config.settings import settings


class TransactionData(BaseModel):
    transaction_id: str
    product_id: str
    product_name: str
    product_category: ProductCategory
    
    buyer_id: str
    buyer_personality: str
    
    seller_id: str
    seller_personality: str
    
    initial_price: float
    final_price: float
    price_difference: float
    price_discount_percent: float
    
    negotiation_rounds: int
    negotiation_duration_seconds: float
    
    timestamp: datetime
    
    buyer_state: Optional[str] = None
    seller_state: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "transaction_id": self.transaction_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "product_category": self.product_category.value,
            "buyer_id": self.buyer_id,
            "buyer_personality": self.buyer_personality,
            "seller_id": self.seller_id,
            "seller_personality": self.seller_personality,
            "initial_price": self.initial_price,
            "final_price": self.final_price,
            "price_difference": self.price_difference,
            "price_discount_percent": self.price_discount_percent,
            "negotiation_rounds": self.negotiation_rounds,
            "negotiation_duration_seconds": self.negotiation_duration_seconds,
            "timestamp": self.timestamp.isoformat(),
            "buyer_state": self.buyer_state,
            "seller_state": self.seller_state
        }


class HeatmapConfig(BaseModel):
    grid_size_x: int = Field(default=20, ge=5, le=100)
    grid_size_y: int = Field(default=15, ge=5, le=100)
    
    time_bucket_minutes: int = Field(default=60, ge=1, le=1440)
    price_bucket_count: int = Field(default=10, ge=3, le=50)
    
    opacity: float = Field(default=0.7, ge=0.1, le=1.0)
    colorscale: str = Field(default="Viridis")
    
    show_annotations: bool = Field(default=True)
    annotation_threshold: float = Field(default=0.5)
    
    max_data_points: int = Field(default=10000, ge=1000)


class HeatmapGenerator:
    def __init__(self, config: Optional[HeatmapConfig] = None):
        self.config = config or HeatmapConfig()
        self._transactions: List[TransactionData] = []
        self._lock = threading.RLock()
        
        self._category_stats = defaultdict(lambda: {
            "count": 0,
            "total_volume": 0.0,
            "avg_discount": 0.0,
            "avg_rounds": 0.0
        })
        
        self._personality_stats = defaultdict(lambda: defaultdict(lambda: {
            "count": 0,
            "win_rate": 0.0,
            "avg_discount": 0.0
        }))
    
    def add_transaction(self, transaction: TransactionData):
        with self._lock:
            self._transactions.append(transaction)
            
            category = transaction.product_category.value
            self._category_stats[category]["count"] += 1
            self._category_stats[category]["total_volume"] += transaction.final_price
            self._category_stats[category]["avg_discount"] = (
                (self._category_stats[category]["avg_discount"] * 
                 (self._category_stats[category]["count"] - 1) + 
                 transaction.price_discount_percent) / 
                self._category_stats[category]["count"]
            )
            self._category_stats[category]["avg_rounds"] = (
                (self._category_stats[category]["avg_rounds"] * 
                 (self._category_stats[category]["count"] - 1) + 
                 transaction.negotiation_rounds) / 
                self._category_stats[category]["count"]
            )
            
            buyer_p = transaction.buyer_personality
            seller_p = transaction.seller_personality
            
            if transaction.winner == "buyer":
                self._personality_stats[buyer_p][seller_p]["count"] += 1
                wins = self._personality_stats[buyer_p][seller_p].get("wins", 0) + 1
                self._personality_stats[buyer_p][seller_p]["wins"] = wins
                self._personality_stats[buyer_p][seller_p]["win_rate"] = (
                    wins / self._personality_stats[buyer_p][seller_p]["count"]
                )
            else:
                self._personality_stats[seller_p][buyer_p]["count"] += 1
                wins = self._personality_stats[seller_p][buyer_p].get("wins", 0) + 1
                self._personality_stats[seller_p][buyer_p]["wins"] = wins
                self._personality_stats[seller_p][buyer_p]["win_rate"] = (
                    wins / self._personality_stats[seller_p][buyer_p]["count"]
                )
    
    def add_transactions_batch(self, transactions: List[TransactionData]):
        for t in transactions:
            self.add_transaction(t)
    
    def get_recent_transactions(self, hours: int = 24) -> List[TransactionData]:
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        with self._lock:
            recent = [t for t in self._transactions if t.timestamp >= cutoff_time]
        
        return recent
    
    def generate_price_time_heatmap(self, hours: int = 24) -> Dict[str, Any]:
        recent = self.get_recent_transactions(hours)
        
        if not recent:
            return {"error": "No transaction data available"}
        
        df = pd.DataFrame([{
            "timestamp": t.timestamp,
            "final_price": t.final_price,
            "category": t.product_category.value,
            "discount": t.price_discount_percent,
            "rounds": t.negotiation_rounds
        } for t in recent])
        
        df["hour"] = df["timestamp"].dt.hour
        df["day"] = df["timestamp"].dt.day
        
        price_bins = pd.cut(df["final_price"], bins=self.config.price_bucket_count)
        df["price_bucket"] = price_bins.apply(lambda x: x.mid)
        
        pivot = df.pivot_table(
            index="price_bucket",
            columns="hour",
            values="final_price",
            aggfunc="count",
            fill_value=0
        )
        
        fig = go.Figure(data=go.Heatmap(
            z=pivot.values,
            x=pivot.columns,
            y=pivot.index,
            colorscale=self.config.colorscale,
            opacity=self.config.opacity,
            colorbar=dict(title="交易数量")
        ))
        
        fig.update_layout(
            title=f"交易价格-时间热力图 (过去{hours}小时)",
            xaxis_title="小时",
            yaxis_title="价格区间",
            template="plotly_white"
        )
        
        return {
            "figure": fig.to_dict(),
            "data": {
                "total_transactions": len(recent),
                "time_range_hours": hours,
                "price_buckets": len(pivot.index),
                "time_buckets": len(pivot.columns)
            }
        }
    
    def generate_category_heatmap(self) -> Dict[str, Any]:
        with self._lock:
            categories = list(self._category_stats.keys())
        
        if not categories:
            return {"error": "No category data available"}
        
        category_list = []
        for cat in categories:
            stats = self._category_stats[cat]
            category_list.append({
                "category": cat,
                "count": stats["count"],
                "volume": stats["total_volume"],
                "avg_discount": stats["avg_discount"],
                "avg_rounds": stats["avg_rounds"]
            })
        
        df = pd.DataFrame(category_list)
        
        fig = go.Figure(data=go.Heatmap(
            z=[df["count"].values, df["avg_discount"].values],
            x=df["category"],
            y=["交易数量", "平均折扣率"],
            colorscale=self.config.colorscale,
            opacity=self.config.opacity
        ))
        
        fig.update_layout(
            title="商品分类交易热力图",
            xaxis_title="商品分类",
            yaxis_title="指标",
            template="plotly_white"
        )
        
        return {
            "figure": fig.to_dict(),
            "data": category_list
        }
    
    def generate_personality_heatmap(self) -> Dict[str, Any]:
        personalities = ["stingy", "generous", "rational", "impulsive"]
        
        win_rate_matrix = []
        for buyer_p in personalities:
            row = []
            for seller_p in personalities:
                stats = self._personality_stats[buyer_p][seller_p]
                row.append(stats.get("win_rate", 0.5))
            win_rate_matrix.append(row)
        
        fig = go.Figure(data=go.Heatmap(
            z=win_rate_matrix,
            x=personalities,
            y=personalities,
            colorscale="RdYlGn",
            opacity=self.config.opacity,
            colorbar=dict(title="买家胜率")
        ))
        
        fig.update_layout(
            title="性格类型博弈热力图",
            xaxis_title="卖家性格",
            yaxis_title="买家性格",
            template="plotly_white"
        )
        
        annotations = []
        for i, buyer_p in enumerate(personalities):
            for j, seller_p in enumerate(personalities):
                stats = self._personality_stats[buyer_p][seller_p]
                count = stats.get("count", 0)
                win_rate = stats.get("win_rate", 0.5)
                
                if count > self.config.annotation_threshold:
                    annotations.append(dict(
                        x=seller_p,
                        y=buyer_p,
                        text=f"{win_rate:.1%}<br>({count}场)",
                        showarrow=False,
                        font=dict(color="black")
                    ))
        
        if self.config.show_annotations:
            fig.update_layout(annotations=annotations)
        
        return {
            "figure": fig.to_dict(),
            "personalities": personalities,
            "matrix": win_rate_matrix
        }
    
    def generate_price_distribution_chart(self) -> Dict[str, Any]:
        with self._lock:
            transactions = self._transactions.copy()
        
        if not transactions:
            return {"error": "No transaction data available"}
        
        df = pd.DataFrame([{
            "final_price": t.final_price,
            "initial_price": t.initial_price,
            "category": t.product_category.value,
            "discount": t.price_discount_percent
        } for t in transactions])
        
        fig = px.histogram(
            df,
            x="final_price",
            color="category",
            nbins=30,
            title="成交价格分布图",
            labels={"final_price": "成交价格", "count": "交易数量"},
            template="plotly_white"
        )
        
        return {
            "figure": fig.to_dict(),
            "stats": {
                "avg_price": float(df["final_price"].mean()),
                "median_price": float(df["final_price"].median()),
                "min_price": float(df["final_price"].min()),
                "max_price": float(df["final_price"].max()),
                "total_transactions": len(df)
            }
        }
    
    def get_statistics(self) -> Dict[str, Any]:
        with self._lock:
            total = len(self._transactions)
            categories = dict(self._category_stats)
        
        if total == 0:
            return {
                "total_transactions": 0,
                "category_stats": {},
                "personality_stats": {}
            }
        
        with self._lock:
            personality_stats = {k: dict(v) for k, v in self._personality_stats.items()}
        
        return {
            "total_transactions": total,
            "category_stats": categories,
            "personality_stats": personality_stats
        }
    
    def clear_data(self):
        with self._lock:
            self._transactions.clear()
            self._category_stats.clear()
            self._personality_stats.clear()


heatmap_generator = HeatmapGenerator()
