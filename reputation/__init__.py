"""
交易评价与口碑体系
支持多维度评分、文字评价、口碑计算、信用影响
"""
import uuid
import logging
import random
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class ReviewRating(int, Enum):
    TERRIBLE = 1
    POOR = 2
    AVERAGE = 3
    GOOD = 4
    EXCELLENT = 5


class ReviewDimension(str, Enum):
    PRODUCT_QUALITY = "product_quality"
    PRICE_FAIRNESS = "price_fairness"
    NEGOTIATION_ATTITUDE = "negotiation_attitude"
    DELIVERY_SPEED = "delivery_speed"
    DESCRIPTION_ACCURACY = "description_accuracy"
    COMMUNICATION = "communication"


class Review:
    def __init__(self, reviewer_id: str, reviewer_name: str,
                 reviewee_id: str, reviewee_name: str,
                 transaction_id: str, product_id: str,
                 product_name: str, role: str):
        self.review_id: str = str(uuid.uuid4())
        self.reviewer_id = reviewer_id
        self.reviewer_name = reviewer_name
        self.reviewee_id = reviewee_id
        self.reviewee_name = reviewee_name
        self.transaction_id = transaction_id
        self.product_id = product_id
        self.product_name = product_name
        self.role = role
        self.overall_rating: ReviewRating = ReviewRating.GOOD
        self.dimension_ratings: Dict[str, int] = {}
        self.comment: str = ""
        self.tags: List[str] = []
        self.is_anonymous: bool = False
        self.created_at: datetime = datetime.now()
        self.helpful_votes: int = 0
        self.report_count: int = 0

    def set_ratings(self, overall: int, dimensions: Dict[str, int]):
        self.overall_rating = ReviewRating(max(1, min(5, overall)))
        for dim, rating in dimensions.items():
            self.dimension_ratings[dim] = max(1, min(5, rating))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "review_id": self.review_id,
            "reviewer_id": self.reviewer_id,
            "reviewer_name": self.reviewer_name if not self.is_anonymous else "匿名用户",
            "reviewee_id": self.reviewee_id,
            "reviewee_name": self.reviewee_name,
            "transaction_id": self.transaction_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "role": self.role,
            "overall_rating": self.overall_rating.value,
            "dimension_ratings": self.dimension_ratings,
            "comment": self.comment,
            "tags": self.tags,
            "created_at": self.created_at.isoformat(),
            "helpful_votes": self.helpful_votes,
            "report_count": self.report_count
        }


class ReputationProfile:
    def __init__(self, agent_id: str, agent_name: str):
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.total_reviews: int = 0
        self.reviews_received: List[Review] = []
        self.reviews_given: List[Review] = []
        self.overall_score: float = 0.0
        self.dimension_scores: Dict[str, float] = {}
        self.reputation_level: str = "新手"
        self.reputation_points: int = 0
        self.positive_rate: float = 0.0
        self.badges: List[str] = []
        self.last_updated: datetime = datetime.now()

    def add_review(self, review: Review):
        self.reviews_received.append(review)
        self.total_reviews += 1
        self._recalculate()

    def _recalculate(self):
        if not self.reviews_received:
            return

        ratings = [r.overall_rating.value for r in self.reviews_received]
        self.overall_score = sum(ratings) / len(ratings)

        positive = sum(1 for r in ratings if r >= 4)
        self.positive_rate = positive / len(ratings)

        dim_totals: Dict[str, List[int]] = {}
        for review in self.reviews_received:
            for dim, rating in review.dimension_ratings.items():
                if dim not in dim_totals:
                    dim_totals[dim] = []
                dim_totals[dim].append(rating)

        self.dimension_scores = {
            dim: sum(vals) / len(vals) for dim, vals in dim_totals.items()
        }

        self.reputation_points = int(self.overall_score * 20 * self.total_reviews)
        self._update_level()
        self._update_badges()
        self.last_updated = datetime.now()

    def _update_level(self):
        if self.reputation_points >= 1000:
            self.reputation_level = "金牌卖家"
        elif self.reputation_points >= 500:
            self.reputation_level = "银牌卖家"
        elif self.reputation_points >= 200:
            self.reputation_level = "铜牌卖家"
        elif self.reputation_points >= 50:
            self.reputation_level = "普通卖家"
        else:
            self.reputation_level = "新手"

    def _update_badges(self):
        self.badges = []
        if self.positive_rate >= 0.95 and self.total_reviews >= 10:
            self.badges.append("好评如潮")
        if self.total_reviews >= 50:
            self.badges.append("交易达人")
        if self.dimension_scores.get(ReviewDimension.COMMUNICATION.value, 0) >= 4.5:
            self.badges.append("沟通高手")
        if self.dimension_scores.get(ReviewDimension.PRICE_FAIRNESS.value, 0) >= 4.5:
            self.badges.append("公道价格")
        if self.dimension_scores.get(ReviewDimension.DESCRIPTION_ACCURACY.value, 0) >= 4.5:
            self.badges.append("描述精准")
        if self.overall_score >= 4.8 and self.total_reviews >= 20:
            self.badges.append("口碑之星")

    def get_summary(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "overall_score": round(self.overall_score, 2),
            "total_reviews": self.total_reviews,
            "positive_rate": round(self.positive_rate, 3),
            "reputation_level": self.reputation_level,
            "reputation_points": self.reputation_points,
            "dimension_scores": {k: round(v, 2) for k, v in self.dimension_scores.items()},
            "badges": self.badges,
            "last_updated": self.last_updated.isoformat()
        }


POSITIVE_COMMENTS = [
    "卖家很好沟通，价格公道，商品质量也不错！",
    "交易很愉快，商品和描述一致，推荐！",
    "发货快，包装好，商品状态令人满意。",
    "耐心沟通，最终达成了双方满意的价格。",
    "靠谱卖家，商品品质有保证！",
    "谈判过程很顺利，对方态度很好。",
    "物超所值，比预期要好很多！",
    "真实可靠，没有任何虚假描述。",
]

NEUTRAL_COMMENTS = [
    "一般般，商品还行，价格中规中矩。",
    "交易正常完成，没什么特别的。",
    "商品符合描述，但也不算特别惊喜。",
    "价格略高，但商品本身还可以。",
]

NEGATIVE_COMMENTS = [
    "商品有些小问题没有提前说明。",
    "谈判过程不太愉快，对方态度强硬。",
    "实物和描述有差距，稍微失望。",
    "价格偏高，不太值这个价。",
]


class ReputationEngine:
    def __init__(self):
        self._profiles: Dict[str, ReputationProfile] = {}
        self._reviews: Dict[str, Review] = {}
        self._transaction_reviews: Dict[str, List[str]] = {}

    def get_or_create_profile(self, agent_id: str, agent_name: str) -> ReputationProfile:
        if agent_id not in self._profiles:
            self._profiles[agent_id] = ReputationProfile(agent_id, agent_name)
        return self._profiles[agent_id]

    def submit_review(self, reviewer_id: str, reviewer_name: str,
                      reviewee_id: str, reviewee_name: str,
                      transaction_id: str, product_id: str,
                      product_name: str, role: str,
                      overall_rating: int,
                      dimension_ratings: Optional[Dict[str, int]] = None,
                      comment: str = "",
                      tags: Optional[List[str]] = None) -> Review:
        review = Review(
            reviewer_id=reviewer_id,
            reviewer_name=reviewer_name,
            reviewee_id=reviewee_id,
            reviewee_name=reviewee_name,
            transaction_id=transaction_id,
            product_id=product_id,
            product_name=product_name,
            role=role
        )

        if dimension_ratings is None:
            base = overall_rating
            dimension_ratings = {
                ReviewDimension.PRODUCT_QUALITY.value: max(1, min(5, base + random.randint(-1, 1))),
                ReviewDimension.PRICE_FAIRNESS.value: max(1, min(5, base + random.randint(-1, 1))),
                ReviewDimension.NEGOTIATION_ATTITUDE.value: max(1, min(5, base + random.randint(-1, 0))),
                ReviewDimension.DESCRIPTION_ACCURACY.value: max(1, min(5, base + random.randint(-1, 1))),
                ReviewDimension.COMMUNICATION.value: max(1, min(5, base + random.randint(0, 1))),
            }

        review.set_ratings(overall_rating, dimension_ratings)

        if not comment:
            if overall_rating >= 4:
                comment = random.choice(POSITIVE_COMMENTS)
            elif overall_rating >= 3:
                comment = random.choice(NEUTRAL_COMMENTS)
            else:
                comment = random.choice(NEGATIVE_COMMENTS)
        review.comment = comment
        review.tags = tags or []

        self._reviews[review.review_id] = review
        if transaction_id not in self._transaction_reviews:
            self._transaction_reviews[transaction_id] = []
        self._transaction_reviews[transaction_id].append(review.review_id)

        profile = self.get_or_create_profile(reviewee_id, reviewee_name)
        profile.add_review(review)

        reviewer_profile = self.get_or_create_profile(reviewer_id, reviewer_name)
        reviewer_profile.reviews_given.append(review)

        logger.info(f"[评价] {reviewer_name} 评价 {reviewee_name}: "
                   f"{'★' * overall_rating}{'☆' * (5 - overall_rating)} "
                   f"({review.comment[:30]}...)")

        return review

    def generate_auto_review(self, transaction_id: str,
                             buyer_id: str, buyer_name: str,
                             seller_id: str, seller_name: str,
                             product_id: str, product_name: str,
                             final_price: float, asking_price: float,
                             rounds: int, success: bool) -> List[Review]:
        reviews = []

        if not success:
            return reviews

        discount_rate = (asking_price - final_price) / asking_price if asking_price > 0 else 0

        buyer_satisfaction = 3
        if discount_rate > 0.2:
            buyer_satisfaction = 5
        elif discount_rate > 0.1:
            buyer_satisfaction = 4
        elif discount_rate < 0.05:
            buyer_satisfaction = random.choice([3, 4])

        if rounds <= 3:
            buyer_satisfaction = min(5, buyer_satisfaction + 1)

        buyer_review = self.submit_review(
            reviewer_id=buyer_id,
            reviewer_name=buyer_name,
            reviewee_id=seller_id,
            reviewee_name=seller_name,
            transaction_id=transaction_id,
            product_id=product_id,
            product_name=product_name,
            role="buyer",
            overall_rating=buyer_satisfaction
        )
        reviews.append(buyer_review)

        seller_satisfaction = 3
        if discount_rate < 0.1:
            seller_satisfaction = 5
        elif discount_rate < 0.2:
            seller_satisfaction = 4
        elif discount_rate > 0.3:
            seller_satisfaction = random.choice([2, 3])

        seller_review = self.submit_review(
            reviewer_id=seller_id,
            reviewer_name=seller_name,
            reviewee_id=buyer_id,
            reviewee_name=buyer_name,
            transaction_id=transaction_id,
            product_id=product_id,
            product_name=product_name,
            role="seller",
            overall_rating=seller_satisfaction
        )
        reviews.append(seller_review)

        return reviews

    def get_agent_reputation(self, agent_id: str) -> Optional[Dict[str, Any]]:
        profile = self._profiles.get(agent_id)
        if profile:
            return profile.get_summary()
        return None

    def get_agent_reviews(self, agent_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        profile = self._profiles.get(agent_id)
        if not profile:
            return []
        return [r.to_dict() for r in profile.reviews_received[-limit:]]

    def get_transaction_reviews(self, transaction_id: str) -> List[Dict[str, Any]]:
        review_ids = self._transaction_reviews.get(transaction_id, [])
        return [self._reviews[rid].to_dict() for rid in review_ids if rid in self._reviews]

    def get_reputation_ranking(self, top_n: int = 20) -> List[Dict[str, Any]]:
        profiles = sorted(
            self._profiles.values(),
            key=lambda p: (p.overall_score * p.total_reviews),
            reverse=True
        )
        return [p.get_summary() for p in profiles[:top_n]]

    def get_statistics(self) -> Dict[str, Any]:
        total_reviews = len(self._reviews)
        total_profiles = len(self._profiles)
        avg_score = 0
        if self._profiles:
            scores = [p.overall_score for p in self._profiles.values() if p.total_reviews > 0]
            avg_score = sum(scores) / len(scores) if scores else 0

        rating_dist = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        for review in self._reviews.values():
            rating_dist[review.overall_rating.value] += 1

        return {
            "total_reviews": total_reviews,
            "total_profiles": total_profiles,
            "avg_score": round(avg_score, 2),
            "rating_distribution": rating_dist,
            "total_transactions_reviewed": len(self._transaction_reviews)
        }


reputation_engine = ReputationEngine()
