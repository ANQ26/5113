"""
交易评价口碑体系
支持买卖双方互评、多维评分、口碑积累、评价标签
"""
import uuid
import asyncio
import logging
import random
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum
from collections import defaultdict

from config.settings import settings


logger = logging.getLogger(__name__)


class RatingDimension(str, Enum):
    PRODUCT_QUALITY = "product_quality"
    DESCRIPTION_ACCURACY = "description_accuracy"
    COMMUNICATION = "communication"
    DELIVERY_SPEED = "delivery_speed"
    PRICE_FAIRNESS = "price_fairness"
    OVERALL = "overall"


class ReviewTag(str, Enum):
    HONEST_SELLER = "诚实卖家"
    FAST_DELIVERY = "发货迅速"
    GOOD_QUALITY = "品质优良"
    DESC_ACCURATE = "描述准确"
    PATIENT_SELLER = "耐心沟通"
    GOOD_BUYER = "优质买家"
    PROMPT_PAYMENT = "付款及时"
    PRICE_FAIR = "价格公道"
    UNREASONABLE = "不太合理"
    SLOW_RESPONSE = "回复缓慢"
    OVERPRICED = "定价偏高"
    QUALITY_ISSUE = "品质问题"
    DESC_MISMATCH = "描述不符"


class Review:
    def __init__(self, transaction_id: str, reviewer_id: str, reviewer_name: str,
                 reviewee_id: str, reviewee_name: str,
                 ratings: Dict[str, float], tags: List[str],
                 comment: str, reviewer_role: str = "buyer"):
        self.review_id: str = str(uuid.uuid4())
        self.transaction_id = transaction_id
        self.reviewer_id = reviewer_id
        self.reviewer_name = reviewer_name
        self.reviewee_id = reviewee_id
        self.reviewee_name = reviewee_name
        self.reviewer_role = reviewer_role
        self.ratings = ratings
        self.tags = tags
        self.comment = comment
        self.created_at: datetime = datetime.now()

    @property
    def overall_rating(self) -> float:
        return self.ratings.get(RatingDimension.OVERALL.value,
                                self.ratings.get("overall", 3.0))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "review_id": self.review_id,
            "transaction_id": self.transaction_id,
            "reviewer_id": self.reviewer_id,
            "reviewer_name": self.reviewer_name,
            "reviewee_id": self.reviewee_id,
            "reviewee_name": self.reviewee_name,
            "reviewer_role": self.reviewer_role,
            "ratings": self.ratings,
            "tags": self.tags,
            "comment": self.comment,
            "overall_rating": self.overall_rating,
            "created_at": self.created_at.isoformat()
        }


class AgentReputation:
    def __init__(self, agent_id: str, agent_name: str):
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.total_reviews: int = 0
        self.total_as_seller: int = 0
        self.total_as_buyer: int = 0
        self.rating_sum: float = 0.0
        self.rating_sum_as_seller: float = 0.0
        self.rating_sum_as_buyer: float = 0.0
        self.dimension_sums: Dict[str, float] = defaultdict(float)
        self.dimension_counts: Dict[str, int] = defaultdict(int)
        self.tag_counts: Dict[str, int] = defaultdict(int)
        self.recent_ratings: List[float] = []
        self.reputation_trend: str = "stable"
        self.level: str = "newcomer"

    @property
    def average_rating(self) -> float:
        return round(self.rating_sum / max(1, self.total_reviews), 2)

    @property
    def seller_rating(self) -> float:
        return round(self.rating_sum_as_seller / max(1, self.total_as_seller), 2)

    @property
    def buyer_rating(self) -> float:
        return round(self.rating_sum_as_buyer / max(1, self.total_as_buyer), 2)

    def add_review(self, review: Review):
        self.total_reviews += 1
        overall = review.overall_rating
        self.rating_sum += overall
        self.recent_ratings.append(overall)
        if len(self.recent_ratings) > 20:
            self.recent_ratings = self.recent_ratings[-20:]

        if review.reviewer_role == "buyer":
            self.total_as_seller += 1
            self.rating_sum_as_seller += overall
        else:
            self.total_as_buyer += 1
            self.rating_sum_as_buyer += overall

        for dim_name, value in review.ratings.items():
            self.dimension_sums[dim_name] += value
            self.dimension_counts[dim_name] += 1

        for tag in review.tags:
            self.tag_counts[tag] += 1

        self._update_trend()
        self._update_level()

    def _update_trend(self):
        if len(self.recent_ratings) < 3:
            self.reputation_trend = "stable"
            return
        recent_avg = sum(self.recent_ratings[-5:]) / len(self.recent_ratings[-5:])
        older_avg = sum(self.recent_ratings[:-5]) / max(1, len(self.recent_ratings[:-5]))
        if recent_avg > older_avg + 0.3:
            self.reputation_trend = "rising"
        elif recent_avg < older_avg - 0.3:
            self.reputation_trend = "declining"
        else:
            self.reputation_trend = "stable"

    def _update_level(self):
        avg = self.average_rating
        count = self.total_reviews
        if count < 3:
            self.level = "newcomer"
        elif avg >= 4.5 and count >= 20:
            self.level = "legendary"
        elif avg >= 4.0 and count >= 10:
            self.level = "trusted"
        elif avg >= 3.5:
            self.level = "established"
        elif avg >= 2.5:
            self.level = "average"
        else:
            self.level = "warning"

    def get_top_tags(self, n: int = 5) -> List[Dict[str, Any]]:
        sorted_tags = sorted(self.tag_counts.items(), key=lambda x: x[1], reverse=True)
        return [{"tag": tag, "count": count} for tag, count in sorted_tags[:n]]

    def get_dimension_averages(self) -> Dict[str, float]:
        result = {}
        for dim in self.dimension_sums:
            count = self.dimension_counts[dim]
            if count > 0:
                result[dim] = round(self.dimension_sums[dim] / count, 2)
        return result

    def get_trust_score(self) -> float:
        avg = self.average_rating
        count_factor = min(1.0, self.total_reviews / 20.0)
        trend_bonus = {"rising": 0.3, "stable": 0.0, "declining": -0.3}.get(self.reputation_trend, 0.0)
        level_bonus = {
            "legendary": 0.5, "trusted": 0.3, "established": 0.1,
            "average": 0.0, "warning": -0.3, "newcomer": -0.1
        }.get(self.level, 0.0)

        score = (avg / 5.0) * 0.6 + count_factor * 0.2 + (trend_bonus + level_bonus) * 0.1
        return round(max(0.0, min(1.0, score)), 4)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "average_rating": self.average_rating,
            "seller_rating": self.seller_rating,
            "buyer_rating": self.buyer_rating,
            "total_reviews": self.total_reviews,
            "total_as_seller": self.total_as_seller,
            "total_as_buyer": self.total_as_buyer,
            "reputation_trend": self.reputation_trend,
            "level": self.level,
            "trust_score": self.get_trust_score(),
            "top_tags": self.get_top_tags(),
            "dimension_averages": self.get_dimension_averages()
        }


class ReviewSystem:
    def __init__(self):
        self._reviews: Dict[str, Review] = {}
        self._reputations: Dict[str, AgentReputation] = {}
        self._transaction_reviews: Dict[str, List[str]] = defaultdict(list)
        self._lock: asyncio.Lock = asyncio.Lock()

    async def submit_review(self, transaction_id: str, reviewer_id: str,
                             reviewer_name: str, reviewee_id: str, reviewee_name: str,
                             ratings: Dict[str, float], tags: Optional[List[str]] = None,
                             comment: str = "", reviewer_role: str = "buyer") -> Optional[Review]:
        async with self._lock:
            existing = self._transaction_reviews.get(transaction_id, [])
            for rid in existing:
                review = self._reviews.get(rid)
                if review and review.reviewer_id == reviewer_id:
                    logger.warning(f"[评价] 交易 {transaction_id} 已有来自 {reviewer_name} 的评价")
                    return None

            for dim_name, value in ratings.items():
                ratings[dim_name] = max(1.0, min(5.0, value))

            review = Review(
                transaction_id=transaction_id,
                reviewer_id=reviewer_id,
                reviewer_name=reviewer_name,
                reviewee_id=reviewee_id,
                reviewee_name=reviewee_name,
                ratings=ratings,
                tags=tags or [],
                comment=comment,
                reviewer_role=reviewer_role
            )

            self._reviews[review.review_id] = review
            self._transaction_reviews[transaction_id].append(review.review_id)

            if reviewee_id not in self._reputations:
                self._reputations[reviewee_id] = AgentReputation(reviewee_id, reviewee_name)

            self._reputations[reviewee_id].add_review(review)

            logger.info(f"[评价] {reviewer_name} 评价 {reviewee_name}: {review.overall_rating}星")
            return review

    async def get_agent_reputation(self, agent_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            rep = self._reputations.get(agent_id)
            return rep.to_dict() if rep else None

    async def get_transaction_reviews(self, transaction_id: str) -> List[Dict[str, Any]]:
        async with self._lock:
            review_ids = self._transaction_reviews.get(transaction_id, [])
            reviews = []
            for rid in review_ids:
                review = self._reviews.get(rid)
                if review:
                    reviews.append(review.to_dict())
            return reviews

    async def get_agent_reviews(self, agent_id: str, role: Optional[str] = None,
                                 limit: int = 20) -> List[Dict[str, Any]]:
        async with self._lock:
            reviews = []
            for review in self._reviews.values():
                if review.reviewee_id == agent_id:
                    if role and review.reviewer_role != role:
                        continue
                    reviews.append(review.to_dict())

            reviews.sort(key=lambda r: r.get("created_at", ""), reverse=True)
            return reviews[:limit]

    async def generate_auto_review(self, transaction_id: str, reviewer_id: str,
                                    reviewer_name: str, reviewee_id: str, reviewee_name: str,
                                    transaction_data: Dict[str, Any],
                                    reviewer_role: str = "buyer") -> Optional[Review]:
        negotiation_rounds = transaction_data.get("negotiation_rounds", 1)
        final_price_ratio = transaction_data.get("final_price_ratio", 1.0)
        was_successful = transaction_data.get("successful", True)
        delivery_days = transaction_data.get("delivery_days", 3)
        product_condition_match = transaction_data.get("condition_match", True)
        description_match = transaction_data.get("description_match", True)

        # 价格公平度
        if final_price_ratio <= 0.8:
            price_fairness = 4.5 if reviewer_role == "buyer" else 2.5
        elif final_price_ratio <= 1.0:
            price_fairness = 4.0
        elif final_price_ratio <= 1.1:
            price_fairness = 3.0
        else:
            price_fairness = 2.0 if reviewer_role == "buyer" else 4.5

        # 沟通评分
        communication = max(1.0, min(5.0, 5.0 - negotiation_rounds * 0.3))

        # 商品品质
        if product_condition_match:
            product_quality = round(random.uniform(3.8, 5.0), 1)
        else:
            product_quality = round(random.uniform(1.5, 3.0), 1)

        # 描述准确度
        if description_match:
            description_accuracy = round(random.uniform(4.0, 5.0), 1)
        else:
            description_accuracy = round(random.uniform(1.5, 3.0), 1)

        # 发货速度
        if delivery_days <= 1:
            delivery_speed = 5.0
        elif delivery_days <= 3:
            delivery_speed = 4.0
        elif delivery_days <= 7:
            delivery_speed = 3.0
        else:
            delivery_speed = max(1.0, 5.0 - delivery_days * 0.4)

        # 加权计算总分
        weights = {
            "price_fairness": 0.25,
            "communication": 0.15,
            "product_quality": 0.25,
            "description_accuracy": 0.15,
            "delivery_speed": 0.10,
        }
        weighted_sum = (
            price_fairness * weights["price_fairness"] +
            communication * weights["communication"] +
            product_quality * weights["product_quality"] +
            description_accuracy * weights["description_accuracy"] +
            delivery_speed * weights["delivery_speed"]
        )
        overall = weighted_sum / sum(weights.values())

        if not was_successful:
            overall = max(1.0, overall - 1.5)

        overall = round(max(1.0, min(5.0, overall + random.uniform(-0.2, 0.2))), 1)

        ratings = {
            RatingDimension.PRICE_FAIRNESS.value: round(price_fairness, 1),
            RatingDimension.COMMUNICATION.value: round(communication, 1),
            RatingDimension.PRODUCT_QUALITY.value: round(product_quality, 1),
            RatingDimension.DESCRIPTION_ACCURACY.value: round(description_accuracy, 1),
            RatingDimension.DELIVERY_SPEED.value: round(delivery_speed, 1),
            RatingDimension.OVERALL.value: overall
        }

        # 生成标签
        tags = []
        if price_fairness >= 4.0:
            tags.append(ReviewTag.PRICE_FAIR if reviewer_role == "buyer" else ReviewTag.GOOD_BUYER)
        if communication >= 4.0:
            tags.append(ReviewTag.PATIENT_SELLER if reviewer_role == "buyer" else ReviewTag.PROMPT_PAYMENT)
        if product_quality >= 4.0:
            tags.append(ReviewTag.GOOD_QUALITY)
        if description_accuracy >= 4.0:
            tags.append(ReviewTag.DESC_ACCURATE)
        if delivery_speed >= 4.5:
            tags.append(ReviewTag.FAST_DELIVERY)
        if overall >= 4.5:
            tags.append(ReviewTag.HONEST_SELLER if reviewer_role == "buyer" else ReviewTag.GOOD_BUYER)
        if negotiation_rounds > 8:
            tags.append(ReviewTag.SLOW_RESPONSE)
        if not description_match:
            tags.append(ReviewTag.DESC_MISMATCH)
        if not product_condition_match:
            tags.append(ReviewTag.QUALITY_ISSUE)

        # 生成多维度文字评价
        comments = []
        if overall >= 4.5:
            comments.append("非常满意的一次交易")
        elif overall >= 4.0:
            comments.append("交易愉快")
        elif overall >= 3.0:
            comments.append("整体还行")
        else:
            comments.append("体验一般")

        if price_fairness >= 4.0:
            comments.append("价格合理")
        elif price_fairness < 2.5:
            comments.append("价格偏高")

        if communication >= 4.0 and negotiation_rounds <= 3:
            comments.append("沟通高效")
        elif negotiation_rounds > 8:
            comments.append("沟通成本较高")

        if product_quality >= 4.0:
            comments.append("商品品质不错")
        elif product_quality < 3.0:
            comments.append("品质不太满意")

        if delivery_speed >= 4.5:
            comments.append("发货很快")
        elif delivery_speed < 3.0:
            comments.append("发货较慢")

        if not description_match:
            comments.append("实物与描述有出入")

        comment = "，".join(comments) + "。"

        return await self.submit_review(
            transaction_id=transaction_id,
            reviewer_id=reviewer_id,
            reviewer_name=reviewer_name,
            reviewee_id=reviewee_id,
            reviewee_name=reviewee_name,
            ratings=ratings,
            tags=tags,
            comment=comment,
            reviewer_role=reviewer_role
        )

    async def get_detailed_review_summary(self, agent_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            rep = self._reputations.get(agent_id)
            if not rep:
                return None

            reviews = [r for r in self._reviews.values() if r.reviewee_id == agent_id]

        dim_averages = rep.get_dimension_averages()
        dim_details = {}
        for dim in RatingDimension:
            dim_name = dim.value
            avg = dim_averages.get(dim_name, 0.0)
            if avg >= 4.5:
                verdict = "优秀"
            elif avg >= 3.5:
                verdict = "良好"
            elif avg >= 2.5:
                verdict = "一般"
            elif avg > 0:
                verdict = "较差"
            else:
                verdict = "暂无评价"
            dim_details[dim_name] = {
                "average": avg,
                "verdict": verdict,
                "count": rep.dimension_counts.get(dim_name, 0)
            }

        recent_comments = []
        sorted_reviews = sorted(reviews, key=lambda r: r.created_at, reverse=True)
        for r in sorted_reviews[:10]:
            if r.comment:
                recent_comments.append({
                    "from": r.reviewer_name,
                    "role": r.reviewer_role,
                    "comment": r.comment,
                    "rating": r.overall_rating,
                    "date": r.created_at.isoformat()
                })

        return {
            "agent_id": agent_id,
            "agent_name": rep.agent_name,
            "overall_summary": {
                "average_rating": rep.average_rating,
                "total_reviews": rep.total_reviews,
                "level": rep.level,
                "trend": rep.reputation_trend,
                "trust_score": rep.get_trust_score()
            },
            "dimension_breakdown": dim_details,
            "top_tags": rep.get_top_tags(8),
            "recent_comments": recent_comments,
            "role_breakdown": {
                "as_seller": {"count": rep.total_as_seller, "rating": rep.seller_rating},
                "as_buyer": {"count": rep.total_as_buyer, "rating": rep.buyer_rating}
            }
        }

    async def get_leaderboard(self, sort_by: str = "rating", limit: int = 10) -> List[Dict[str, Any]]:
        async with self._lock:
            reputations = list(self._reputations.values())

        if sort_by == "trust":
            reputations.sort(key=lambda r: r.get_trust_score(), reverse=True)
        elif sort_by == "reviews":
            reputations.sort(key=lambda r: r.total_reviews, reverse=True)
        else:
            reputations.sort(key=lambda r: r.average_rating, reverse=True)

        return [r.to_dict() for r in reputations[:limit]]

    async def get_statistics(self) -> Dict[str, Any]:
        async with self._lock:
            total_reviews = len(self._reviews)
            total_agents = len(self._reputations)

        avg_rating = 0.0
        if total_agents > 0:
            ratings = [r.average_rating for r in self._reputations.values()]
            avg_rating = round(sum(ratings) / len(ratings), 2)

        level_dist = defaultdict(int)
        for r in self._reputations.values():
            level_dist[r.level] += 1

        return {
            "total_reviews": total_reviews,
            "total_rated_agents": total_agents,
            "average_rating": avg_rating,
            "level_distribution": dict(level_dist)
        }


review_system = ReviewSystem()
