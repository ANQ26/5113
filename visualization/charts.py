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

    def generate_replay_price_chart(self, price_history: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not price_history:
            return {"error": "No price history data"}

        buyer_prices = [(i, p["price"]) for i, p in enumerate(price_history) if p.get("speaker_role") == "buyer"]
        seller_prices = [(i, p["price"]) for i, p in enumerate(price_history) if p.get("speaker_role") == "seller"]

        fig = go.Figure()

        if seller_prices:
            fig.add_trace(go.Scatter(
                x=[p[0] for p in seller_prices],
                y=[p[1] for p in seller_prices],
                mode="lines+markers",
                name="卖家报价",
                line=dict(color="#d62728", width=2),
                marker=dict(size=8, symbol="triangle-up")
            ))

        if buyer_prices:
            fig.add_trace(go.Scatter(
                x=[p[0] for p in buyer_prices],
                y=[p[1] for p in buyer_prices],
                mode="lines+markers",
                name="买家出价",
                line=dict(color="#1f77b4", width=2),
                marker=dict(size=8, symbol="triangle-down")
            ))

        fig.update_layout(
            title="谈判价格收敛图",
            xaxis_title="报价轮次",
            yaxis_title="价格（元）",
            template="plotly_white",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )

        all_prices = [p["price"] for p in price_history]
        return {
            "figure": fig.to_dict(),
            "stats": {
                "total_price_points": len(price_history),
                "start_spread": (seller_prices[0][1] - buyer_prices[0][1]) if seller_prices and buyer_prices else 0,
                "final_spread": abs(all_prices[-1] - all_prices[-2]) if len(all_prices) >= 2 else 0,
                "price_range": {"min": min(all_prices), "max": max(all_prices)}
            }
        }

    def generate_replay_timeline_chart(self, events: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not events:
            return {"error": "No event data"}

        color_map = {
            "opening": "#2ca02c",
            "offer": "#1f77b4",
            "counter_offer": "#ff7f0e",
            "acceptance": "#2ca02c",
            "rejection": "#d62728",
            "concession": "#9467bd",
            "threat": "#e377c2",
            "deadline": "#7f7f7f",
            "emotion": "#bcbd22",
            "strategy_change": "#17becf",
            "walk_away": "#d62728",
            "closing": "#2ca02c",
        }

        x_vals = []
        y_vals = []
        colors = []
        texts = []
        sizes = []

        for i, event in enumerate(events):
            event_type = event.get("event_type", "unknown")
            speaker = event.get("speaker_name", "")
            role = event.get("speaker_role", "")

            x_vals.append(i)
            y_vals.append(1 if role == "seller" else 0)
            colors.append(color_map.get(event_type, "#7f7f7f"))
            content = event.get("content", "")
            texts.append(f"{speaker}: {content[:30]}..." if len(content) > 30 else f"{speaker}: {content}")
            sizes.append(14 if event_type in ("acceptance", "rejection", "walk_away", "threat") else 10)

        fig = go.Figure()

        fig.add_trace(go.Scatter(
            x=x_vals,
            y=y_vals,
            mode="markers+text",
            marker=dict(size=sizes, color=colors, line=dict(width=1, color="black")),
            text=[f"#{i}" for i in range(len(events))],
            textposition="top center",
            hovertext=texts,
            hoverinfo="text"
        ))

        fig.update_layout(
            title="谈判事件时间轴",
            xaxis_title="事件序号",
            yaxis=dict(
                tickmode="array",
                tickvals=[0, 1],
                ticktext=["买家", "卖家"],
                range=[-0.5, 1.5]
            ),
            template="plotly_white",
            showlegend=False,
            height=300
        )

        event_type_counts = {}
        for e in events:
            t = e.get("event_type", "unknown")
            event_type_counts[t] = event_type_counts.get(t, 0) + 1

        return {
            "figure": fig.to_dict(),
            "stats": {
                "total_events": len(events),
                "event_type_distribution": event_type_counts
            }
        }

    def generate_replay_sentiment_chart(self, sentiment_history: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not sentiment_history:
            return {"error": "No sentiment data"}

        buyer_sentiments = [(i, s["sentiment"]) for i, s in enumerate(sentiment_history) if s.get("speaker_role") == "buyer"]
        seller_sentiments = [(i, s["sentiment"]) for i, s in enumerate(sentiment_history) if s.get("speaker_role") == "seller"]

        fig = go.Figure()

        if buyer_sentiments:
            fig.add_trace(go.Scatter(
                x=[s[0] for s in buyer_sentiments],
                y=[s[1] for s in buyer_sentiments],
                mode="lines+markers",
                name="买家情绪",
                line=dict(color="#1f77b4", width=2),
                marker=dict(size=6),
                fill="tozeroy",
                fillcolor="rgba(31,119,180,0.1)"
            ))

        if seller_sentiments:
            fig.add_trace(go.Scatter(
                x=[s[0] for s in seller_sentiments],
                y=[s[1] for s in seller_sentiments],
                mode="lines+markers",
                name="卖家情绪",
                line=dict(color="#d62728", width=2),
                marker=dict(size=6),
                fill="tozeroy",
                fillcolor="rgba(214,39,40,0.1)"
            ))

        fig.add_hline(y=0.5, line_dash="dash", line_color="gray", annotation_text="中性线")

        fig.update_layout(
            title="谈判情绪变化图",
            xaxis_title="事件序号",
            yaxis_title="情绪值（0=消极, 1=积极）",
            yaxis=dict(range=[0, 1]),
            template="plotly_white",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )

        all_sentiments = [s["sentiment"] for s in sentiment_history]
        return {
            "figure": fig.to_dict(),
            "stats": {
                "avg_sentiment": round(sum(all_sentiments) / len(all_sentiments), 3),
                "min_sentiment": min(all_sentiments),
                "max_sentiment": max(all_sentiments),
                "sentiment_volatility": round(
                    sum(abs(all_sentiments[i] - all_sentiments[i-1]) for i in range(1, len(all_sentiments))) / max(1, len(all_sentiments)-1), 3
                ) if len(all_sentiments) > 1 else 0
            }
        }


chart_generator = ChartGenerator()
