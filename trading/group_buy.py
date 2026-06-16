"""
多模式交易引擎 - 团购模式
支持多人拼团、阶梯价格、自动成团、超时退款
"""
import uuid
import asyncio
import logging
import random
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from enum import Enum
from collections import defaultdict

from config.settings import settings


logger = logging.getLogger(__name__)


class GroupBuyStatus(str, Enum):
    PENDING = "pending"
    RECRUITING = "recruiting"
    GROUPED = "grouped"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class GroupBuyTier:
    def __init__(self, min_members: int, max_members: int,
                 discount_rate: float, tier_name: str = ""):
        self.min_members = min_members
        self.max_members = max_members
        self.discount_rate = discount_rate
        self.tier_name = tier_name or f"{min_members}人团"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "min_members": self.min_members,
            "max_members": self.max_members,
            "discount_rate": self.discount_rate,
            "tier_name": self.tier_name
        }


class GroupBuyParticipant:
    def __init__(self, agent_id: str, agent_name: str,
                 budget: float, personality: str = "rational"):
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.budget = budget
        self.personality = personality
        self.joined_at: datetime = datetime.now()
        self.committed: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "budget": self.budget,
            "personality": self.personality,
            "joined_at": self.joined_at.isoformat(),
            "committed": self.committed
        }


class GroupBuySession:
    def __init__(self, product_id: str, product_name: str,
                 seller_id: str, seller_name: str,
                 original_price: float,
                 tiers: List[GroupBuyTier],
                 max_participants: int = 50,
                 duration_hours: int = 24):
        self.group_id: str = str(uuid.uuid4())
        self.product_id = product_id
        self.product_name = product_name
        self.seller_id = seller_id
        self.seller_name = seller_name
        self.original_price = original_price
        self.tiers = sorted(tiers, key=lambda t: t.min_members)
        self.max_participants = max_participants
        self.duration_hours = duration_hours

        self.status: GroupBuyStatus = GroupBuyStatus.PENDING
        self.participants: Dict[str, GroupBuyParticipant] = {}
        self.current_tier: Optional[GroupBuyTier] = None
        self.current_price: float = original_price
        self.current_discount: float = 0.0
        self.final_price: Optional[float] = None
        self.achieved_tier: Optional[str] = None
        self.created_at: datetime = datetime.now()
        self.deadline: datetime = datetime.now() + timedelta(hours=duration_hours)
        self.completed_at: Optional[datetime] = None

    def join(self, agent_id: str, agent_name: str,
             budget: float, personality: str = "rational") -> bool:
        if self.status not in (GroupBuyStatus.PENDING, GroupBuyStatus.RECRUITING):
            return False
        if agent_id in self.participants:
            return False
        if len(self.participants) >= self.max_participants:
            return False
        if budget < self.current_price:
            return False

        participant = GroupBuyParticipant(agent_id, agent_name, budget, personality)
        self.participants[agent_id] = participant

        if self.status == GroupBuyStatus.PENDING:
            self.status = GroupBuyStatus.RECRUITING

        self._update_tier()
        logger.info(f"[团购] {agent_name} 加入团购 {self.product_name} (当前{len(self.participants)}人)")
        return True

    def leave(self, agent_id: str) -> bool:
        if agent_id not in self.participants:
            return False
        if self.status not in (GroupBuyStatus.PENDING, GroupBuyStatus.RECRUITING):
            return False

        del self.participants[agent_id]
        self._update_tier()
        logger.info(f"[团购] 有人退出团购 {self.product_name} (当前{len(self.participants)}人)")
        return True

    def _update_tier(self):
        count = len(self.participants)
        if not self.tiers:
            return

        old_tier = self.current_tier
        new_tier = None
        for tier in reversed(self.tiers):
            if count >= tier.min_members:
                new_tier = tier
                break

        self.current_tier = new_tier

        if new_tier is None:
            self.current_discount = 0.0
            self.current_price = self.original_price
            return

        tier_idx = self.tiers.index(new_tier)
        next_tier = self.tiers[tier_idx + 1] if tier_idx + 1 < len(self.tiers) else None

        if next_tier:
            span = next_tier.min_members - new_tier.min_members
            extra_people = count - new_tier.min_members
            per_person_bonus = (next_tier.discount_rate - new_tier.discount_rate) / span
            interpolated_discount = new_tier.discount_rate + extra_people * per_person_bonus
        else:
            extra_people = count - new_tier.min_members
            per_person_bonus = 0.005
            max_extra_discount = 0.05
            interpolated_discount = new_tier.discount_rate + min(extra_people * per_person_bonus, max_extra_discount)

        self.current_discount = round(interpolated_discount, 4)
        self.current_price = round(self.original_price * (1 - self.current_discount), 2)

        if old_tier is None or (new_tier and new_tier != old_tier):
            logger.info(f"[团购] 达成 {new_tier.tier_name}! 折扣: {self.current_discount:.1%}, 价格: {self.current_price:.0f}元")
        elif count > 1:
            logger.debug(f"[团购] 人数增加至{count}人，折扣渐进至{self.current_discount:.1%}, 价格: {self.current_price:.0f}元")

    def check_deadline(self) -> bool:
        if datetime.now() >= self.deadline:
            self._finalize()
            return True
        return False

    def force_complete(self) -> bool:
        if self.status not in (GroupBuyStatus.RECRUITING, GroupBuyStatus.GROUPED):
            return False
        self._finalize()
        return True

    def _finalize(self):
        count = len(self.participants)

        if self.current_tier and count >= self.current_tier.min_members:
            self.status = GroupBuyStatus.COMPLETED
            self.final_price = self.current_price
            self.achieved_tier = self.current_tier.tier_name
            self.completed_at = datetime.now()
            logger.info(f"[团购] 成团! {self.product_name}, {count}人, {self.achieved_tier}, 价格: {self.final_price:.0f}元")
        else:
            min_required = self.tiers[0].min_members if self.tiers else 999
            if count >= min_required:
                for tier in self.tiers:
                    if count >= tier.min_members:
                        self.current_tier = tier
                        self.current_discount = tier.discount_rate
                        self.current_price = self.original_price * (1 - tier.discount_rate)
                        break

                self.status = GroupBuyStatus.COMPLETED
                self.final_price = self.current_price
                self.achieved_tier = self.current_tier.tier_name if self.current_tier else None
                self.completed_at = datetime.now()
                logger.info(f"[团购] 成团! {self.product_name}, {count}人, 价格: {self.final_price:.0f}元")
            else:
                self.status = GroupBuyStatus.FAILED
                self.completed_at = datetime.now()
                logger.info(f"[团购] 拼团失败: {self.product_name}, 仅{count}人(需{min_required}人)")

    def get_progress(self) -> Dict[str, Any]:
        count = len(self.participants)
        next_tier = None
        for tier in self.tiers:
            if count < tier.min_members:
                next_tier = tier
                break

        return {
            "current_members": count,
            "max_participants": self.max_participants,
            "current_tier": self.current_tier.to_dict() if self.current_tier else None,
            "next_tier": next_tier.to_dict() if next_tier else None,
            "members_to_next_tier": (next_tier.min_members - count) if next_tier else 0,
            "current_price": round(self.current_price, 2),
            "current_discount": round(self.current_discount, 4),
            "time_remaining_hours": max(0, (self.deadline - datetime.now()).total_seconds() / 3600)
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "group_id": self.group_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "seller_id": self.seller_id,
            "seller_name": self.seller_name,
            "original_price": self.original_price,
            "current_price": round(self.current_price, 2),
            "tiers": [t.to_dict() for t in self.tiers],
            "status": self.status.value,
            "participant_count": len(self.participants),
            "max_participants": self.max_participants,
            "current_discount": round(self.current_discount, 4),
            "achieved_tier": self.achieved_tier,
            "final_price": round(self.final_price, 2) if self.final_price else None,
            "created_at": self.created_at.isoformat(),
            "deadline": self.deadline.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "progress": self.get_progress()
        }


class GroupBuyEngine:
    def __init__(self):
        self._sessions: Dict[str, GroupBuySession] = {}
        self._completed: List[GroupBuySession] = []
        self._lock: asyncio.Lock = asyncio.Lock()

        self._default_tiers = [
            GroupBuyTier(3, 5, 0.05, "3人团"),
            GroupBuyTier(5, 10, 0.10, "5人团"),
            GroupBuyTier(10, 20, 0.15, "10人团"),
            GroupBuyTier(20, 50, 0.20, "20人团"),
        ]

    async def create_group_buy(self, product_id: str, product_name: str,
                                seller_id: str, seller_name: str,
                                original_price: float,
                                tiers: Optional[List[GroupBuyTier]] = None,
                                max_participants: int = 50,
                                duration_hours: int = 24) -> GroupBuySession:
        async with self._lock:
            session = GroupBuySession(
                product_id=product_id,
                product_name=product_name,
                seller_id=seller_id,
                seller_name=seller_name,
                original_price=original_price,
                tiers=tiers or self._default_tiers,
                max_participants=max_participants,
                duration_hours=duration_hours
            )
            self._sessions[session.group_id] = session
            logger.info(f"[团购] 创建团购: {product_name}, 原价: {original_price}")
            return session

    async def join_group(self, group_id: str, agent_id: str,
                          agent_name: str, budget: float,
                          personality: str = "rational") -> bool:
        async with self._lock:
            session = self._sessions.get(group_id)
            if not session:
                return False
            return session.join(agent_id, agent_name, budget, personality)

    async def run_group_buy_simulation(self, group_id: str,
                                        potential_buyers: List[Dict[str, Any]]) -> Optional[GroupBuySession]:
        async with self._lock:
            session = self._sessions.get(group_id)
            if not session:
                return None

        for buyer_info in potential_buyers:
            if session.status not in (GroupBuyStatus.PENDING, GroupBuyStatus.RECRUITING):
                break

            personality = buyer_info.get("personality", "rational")
            budget = buyer_info.get("budget", 0)

            join_probability = self._calculate_join_probability(
                personality, session.current_discount, session.original_price, budget
            )

            if random.random() < join_probability:
                session.join(
                    agent_id=buyer_info["agent_id"],
                    agent_name=buyer_info["agent_name"],
                    budget=budget,
                    personality=personality
                )

        session.force_complete()

        async with self._lock:
            if group_id in self._sessions:
                self._completed.append(session)
                del self._sessions[group_id]

        return session

    def _calculate_join_probability(self, personality: str, discount: float,
                                     original_price: float, budget: float) -> float:
        base = 0.3

        base += discount * 2.0

        personality_factor = {
            "stingy": 0.2,
            "generous": -0.05,
            "rational": 0.1,
            "impulsive": random.uniform(-0.15, 0.15)
        }.get(personality, 0.0)
        base += personality_factor

        if budget >= original_price * 0.8:
            base += 0.15
        elif budget >= original_price * 0.5:
            base += 0.05

        return max(0.05, min(0.95, base))

    async def get_statistics(self) -> Dict[str, Any]:
        async with self._lock:
            completed = list(self._completed)

        total = len(completed)
        successful = sum(1 for s in completed if s.status == GroupBuyStatus.COMPLETED)

        tier_stats = defaultdict(lambda: {"count": 0, "total_savings": 0.0})
        for s in completed:
            if s.status == GroupBuyStatus.COMPLETED and s.achieved_tier:
                tier_stats[s.achieved_tier]["count"] += 1
                if s.final_price and s.original_price:
                    savings = (s.original_price - s.final_price) * len(s.participants)
                    tier_stats[s.achieved_tier]["total_savings"] += savings

        avg_discount = 0.0
        if successful > 0:
            discounts = [s.current_discount for s in completed if s.status == GroupBuyStatus.COMPLETED]
            avg_discount = sum(discounts) / len(discounts) if discounts else 0.0

        return {
            "total_group_buys": total,
            "successful_group_buys": successful,
            "success_rate": round(successful / max(1, total), 4),
            "avg_discount_rate": round(avg_discount, 4),
            "tier_distribution": dict(tier_stats),
            "active_group_buys": len(self._sessions)
        }


group_buy_engine = GroupBuyEngine()
