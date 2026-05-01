from typing import Dict, Any, Optional, List
from enum import Enum
from datetime import datetime, timedelta
import threading

import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np

from negotiation.engine import negotiation_engine, NegotiationResult
from products.manager import product_manager


class ChartType(str, Enum):
    LINE = "line"
    BAR = "bar"
    PIE = "pie"
    SCATTER = "scatter"
    BOX = "box"
    HEATMAP = "heatmap"
    AREA = "area"


class ChartGenerator:
    def __init__(self):
        self._lock = threading.RLock()
    
    def generate_price_trend_chart(self, hours: int = 24) -> Dict[str, Any]:
        with self._lock:
            completed = negotiation_engine.get_completed_negotiations(limit=1000)
        
        if not completed:
            return {"error": "No negotiation data available"}
        
        df = pd.DataFrame([{
            "timestamp": r.started_at,
            "initial_price": r.buyer_final_price if r.buyer_final_price else 0,
            "final_price": r.final_price if r.final_price else 0,
            "success": r.success,
            "rounds": r.total_rounds
        } for r in completed if r.started_at > datetime.now() - timedelta(hours=hours)])
        
        if df.empty:
            return {"error": "No data in the specified time range"}
        
        df = df.sort_values("timestamp")
        df["hour"] = df["timestamp"].dt.floor("H")
        
        hourly_stats = df.groupby("hour").agg({
            "final_price": ["mean", "median", "count"],
            "success": "mean"
        }).reset_index()
        
        hourly_stats.columns = ["hour", "avg_price", "median_price", "count", "success_rate"]
        
        fig = go.Figure()
        
        fig.add_trace(go.Scatter(
            x=hourly_stats["hour"],
            y=hourly_stats["avg_price"],
            mode="lines+markers",
            name="平均成交价",
            line=dict(color="#1f77b4", width=2),
            marker=dict(size=8)
        ))
        
        fig.add_trace(go.Scatter(
            x=hourly_stats["hour"],
            y=hourly_stats["median_price"],
            mode="lines+markers",
            name="中位数价格",
            line=dict(color="#ff7f0e", width=2, dash="dash"),
            marker=dict(size=8)
        ))
        
        fig.update_layout(
            title=f"价格趋势图 (过去{hours}小时)",
            xaxis_title="时间",
            yaxis_title="价格",
            template="plotly_white",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )
        
        return {
            "figure": fig.to_dict(),
            "stats": {
                "total_transactions": len(df),
                "avg_price": float(df["final_price"].mean()),
                "median_price": float(df["final_price"].median()),
                "success_rate": float(df["success"].mean())
            }
        }
    
    def generate_negotiation_rounds_chart(self) -> Dict[str, Any]:
        with self._lock:
            completed = negotiation_engine.get_completed_negotiations(limit=1000)
        
        if not completed:
            return {"error": "No negotiation data available"}
        
        df = pd.DataFrame([{
            "rounds": r.total_rounds,
            "success": r.success,
            "duration": r.duration_seconds or 0
        } for r in completed])
        
        fig = go.Figure()
        
        success_df = df[df["success"]]
        failed_df = df[~df["success"]]
        
        fig.add_trace(go.Histogram(
            x=success_df["rounds"],
            name="成功谈判",
            marker_color="#2ca02c",
            opacity=0.7
        ))
        
        fig.add_trace(go.Histogram(
            x=failed_df["rounds"],
            name="失败谈判",
            marker_color="#d62728",
            opacity=0.7
        ))
        
        fig.update_layout(
            title="谈判轮次分布图",
            xaxis_title="谈判轮次",
            yaxis_title="数量",
            barmode="overlay",
            template="plotly_white"
        )
        
        return {
            "figure": fig.to_dict(),
            "stats": {
                "avg_rounds": float(df["rounds"].mean()),
                "max_rounds": int(df["rounds"].max()),
                "min_rounds": int(df["rounds"].min())
            }
        }
    
    def generate_success_rate_chart(self) -> Dict[str, Any]:
        with self._lock:
            completed = negotiation_engine.get_completed_negotiations(limit=1000)
        
        if not completed:
            return {"error": "No negotiation data available"}
        
        success_count = sum(1 for r in completed if r.success)
        failed_count = len(completed) - success_count
        
        fig = go.Figure(data=[go.Pie(
            labels=["成功", "失败"],
            values=[success_count, failed_count],
            textinfo="label+percent",
            marker_colors=["#2ca02c", "#d62728"],
            hole=0.4
        )])
        
        fig.update_layout(
            title="谈判成功率",
            template="plotly_white"
        )
        
        return {
            "figure": fig.to_dict(),
            "stats": {
                "total": len(completed),
                "success": success_count,
                "failed": failed_count,
                "success_rate": success_count / len(completed) if completed else 0
            }
        }
    
    def generate_category_distribution_chart(self) -> Dict[str, Any]:
        stats = product_manager.get_statistics()
        category_dist = stats.get("category_distribution", {})
        
        if not category_dist:
            return {"error": "No product data available"}
        
        categories = list(category_dist.keys())
        counts = list(category_dist.values())
        
        fig = go.Figure(data=[go.Bar(
            x=categories,
            y=counts,
            marker_color=px.colors.qualitative.Plotly,
            text=counts,
            textposition="auto"
        )])
        
        fig.update_layout(
            title="商品分类分布图",
            xaxis_title="分类",
            yaxis_title="数量",
            template="plotly_white"
        )
        
        return {
            "figure": fig.to_dict(),
            "stats": category_dist
        }
    
    def generate_price_comparison_chart(self) -> Dict[str, Any]:
        with self._lock:
            completed = negotiation_engine.get_completed_negotiations(limit=1000)
        
        if not completed:
            return {"error": "No negotiation data available"}
        
        successful = [r for r in completed if r.success]
        
        if not successful:
            return {"error": "No successful negotiations"}
        
        df = pd.DataFrame([{
            "initial_price": r.buyer_final_price if r.buyer_final_price else 0,
            "final_price": r.final_price if r.final_price else 0,
            "discount": (r.buyer_final_price - r.final_price) / r.buyer_final_price * 100 
            if r.buyer_final_price and r.final_price and r.buyer_final_price > 0 else 0
        } for r in successful if r.buyer_final_price and r.final_price])
        
        if df.empty:
            return {"error": "No valid price data"}
        
        fig = go.Figure()
        
        fig.add_trace(go.Scatter(
            x=df["initial_price"],
            y=df["final_price"],
            mode="markers",
            marker=dict(
                size=10,
                color=df["discount"],
                colorscale="RdYlGn",
                showscale=True,
                colorbar=dict(title="折扣率 (%)")
            ),
            text=df["discount"].apply(lambda x: f"折扣: {x:.1f}%")
        ))
        
        fig.add_trace(go.Scatter(
            x=[df["initial_price"].min(), df["initial_price"].max()],
            y=[df["initial_price"].min(), df["initial_price"].max()],
            mode="lines",
            line=dict(color="black", dash="dash"),
            name="无折扣线"
        ))
        
        fig.update_layout(
            title="初始价格 vs 成交价格",
            xaxis_title="初始价格",
            yaxis_title="成交价格",
            template="plotly_white"
        )
        
        return {
            "figure": fig.to_dict(),
            "stats": {
                "avg_discount": float(df["discount"].mean()),
                "max_discount": float(df["discount"].max()),
                "min_discount": float(df["discount"].min())
            }
        }
    
    def generate_market_dashboard(self) -> Dict[str, Any]:
        product_stats = product_manager.get_statistics()
        negotiation_stats = negotiation_engine.get_statistics()
        
        return {
            "product_stats": product_stats,
            "negotiation_stats": negotiation_stats,
            "charts": {
                "price_trend": self.generate_price_trend_chart(),
                "success_rate": self.generate_success_rate_chart(),
                "category_distribution": self.generate_category_distribution_chart()
            }
        }


chart_generator = ChartGenerator()
