"""
多模式交易引擎 - 拍卖模式
支持英式拍卖（逐步加价）、荷兰式拍卖（逐步降价）、密封拍卖（暗标出价）
"""
import uuid
import asyncio
import logging
import random
from typing import Dict, Any, Optional, List, Callable
from datetime import datetime, timedelta
from enum import Enum
from collections import defaultdict

from config.settings import settings


logger = logging.getLogger(__name__)


class BidIncrementSchedule:
    """阶梯加价规则：根据当前价格区间确定最低加价金额"""
    DEFAULT_BRACKETS = [
        (0, 500, 20),
        (500, 1000, 50),
        (1000, 5000, 100),
        (5000, 20000, 200),
        (20000, float('inf'), 500),
    ]

    def __init__(self, brackets: Optional[List[tuple]] = None):
        self.brackets = brackets or self.DEFAULT_BRACKETS

    def get_min_increment(self, current_price: float) -> float:
        for low, high, step in self.brackets:
            if low <= current_price < high:
                return step
        return self.brackets[-1][2]


class AuctionType(str, Enum):
    ENGLISH = "english"
    DUTCH = "dutch"
    SEALED = "sealed"


class AuctionStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    BIDDING = "bidding"
    SETTLING = "settling"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Bid:
    def __init__(self, bidder_id: str, bidder_name: str,
                 amount: float, bid_round: int,
                 is_auto: bool = False):
        self.bid_id: str = str(uuid.uuid4())
        self.bidder_id = bidder_id
        self.bidder_name = bidder_name
        self.amount = amount
        self.bid_round = bid_round
        self.is_auto = is_auto
        self.timestamp: datetime = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "bid_id": self.bid_id,
            "bidder_id": self.bidder_id,
            "bidder_name": self.bidder_name,
            "amount": self.amount,
            "bid_round": self.bid_round,
            "is_auto": self.is_auto,
            "timestamp": self.timestamp.isoformat()
        }


class AuctionSession:
    def __init__(self, product_id: str, product_name: str,
                 seller_id: str, seller_name: str,
                 starting_price: float, reserve_price: float,
                 auction_type: AuctionType = AuctionType.ENGLISH,
                 max_rounds: int = 20,
                 dutch_decrement: float = 0.05,
                 min_increment: float = 0.02,
                 duration_seconds: int = 300,
                 anti_snipe_window: int = 30,
                 anti_snipe_extension: int = 30):
        self.auction_id: str = str(uuid.uuid4())
        self.product_id = product_id
        self.product_name = product_name
        self.seller_id = seller_id
        self.seller_name = seller_name
        self.starting_price = starting_price
        self.reserve_price = reserve_price
        self.auction_type = auction_type
        self.max_rounds = max_rounds
        self.dutch_decrement = dutch_decrement
        self.min_increment = min_increment
        self.duration_seconds = duration_seconds
        self.anti_snipe_window = anti_snipe_window
        self.anti_snipe_extension = anti_snipe_extension
        self.bid_increment_schedule = BidIncrementSchedule()

        self.status: AuctionStatus = AuctionStatus.PENDING
        self.current_price: float = starting_price
        self.current_round: int = 0
        self.bids: List[Bid] = []
        self.registered_bidders: Dict[str, Dict[str, Any]] = {}
        self.winner_id: Optional[str] = None
        self.winner_name: Optional[str] = None
        self.final_price: Optional[float] = None
        self.created_at: datetime = datetime.now()
        self.started_at: Optional[datetime] = None
        self.ended_at: Optional[datetime] = None

    def register_bidder(self, bidder_id: str, bidder_name: str,
                        budget: float, personality: str = "rational") -> bool:
        if self.status not in (AuctionStatus.PENDING, AuctionStatus.ACTIVE):
            return False
        if bidder_id == self.seller_id:
            return False
        self.registered_bidders[bidder_id] = {
            "bidder_id": bidder_id,
            "bidder_name": bidder_name,
            "budget": budget,
            "personality": personality,
            "registered_at": datetime.now().isoformat()
        }
        logger.info(f"[拍卖] 买家 {bidder_name} 注册参与拍卖 {self.product_name}")
        return True

    def start(self) -> bool:
        if self.status != AuctionStatus.PENDING:
            return False
        if not self.registered_bidders:
            logger.warning(f"[拍卖] 无法启动，无注册买家")
            return False
        self.status = AuctionStatus.ACTIVE
        self.started_at = datetime.now()
        self.current_round = 1
        if self.auction_type == AuctionType.DUTCH:
            self.current_price = self.starting_price
        logger.info(f"[拍卖] 开始拍卖: {self.product_name}, 类型={self.auction_type.value}, 起拍价={self.starting_price}")
        return True

    def place_bid(self, bidder_id: str, amount: float) -> Optional[Bid]:
        if self.status != AuctionStatus.ACTIVE:
            return None
        if bidder_id not in self.registered_bidders:
            return None

        bidder = self.registered_bidders[bidder_id]
        if amount > bidder["budget"]:
            logger.debug(f"[拍卖] {bidder['bidder_name']} 出价 {amount} 超出预算 {bidder['budget']}")
            return None

        if self.auction_type == AuctionType.ENGLISH:
            abs_increment = self.bid_increment_schedule.get_min_increment(self.current_price)
            min_bid = self.current_price + abs_increment
            if amount < min_bid and self.bids:
                logger.debug(f"[拍卖] 出价 {amount} 低于最低加价 {min_bid}（当前价{self.current_price}+阶梯{abs_increment}）")
                return None
        elif self.auction_type == AuctionType.SEALED:
            pass
        elif self.auction_type == AuctionType.DUTCH:
            if amount > self.current_price:
                return None

        bid = Bid(
            bidder_id=bidder_id,
            bidder_name=bidder["bidder_name"],
            amount=amount,
            bid_round=self.current_round
        )
        self.bids.append(bid)
        self.current_price = amount

        if self.auction_type == AuctionType.ENGLISH and self.started_at:
            elapsed = (datetime.now() - self.started_at).total_seconds()
            remaining = self.duration_seconds - elapsed
            if 0 < remaining <= self.anti_snipe_window:
                self.duration_seconds += self.anti_snipe_extension
                logger.info(f"[拍卖] 防狙击延时：剩余{remaining:.0f}秒内出价，延长{self.anti_snipe_extension}秒")

        logger.info(f"[拍卖] {bidder['bidder_name']} 出价 {amount} 元 (第{self.current_round}轮)")
        return bid

    def advance_round(self) -> bool:
        if self.status != AuctionStatus.ACTIVE:
            return False
        self.current_round += 1

        if self.auction_type == AuctionType.DUTCH:
            self.current_price = self.starting_price * (1 - self.dutch_decrement * (self.current_round - 1))
            if self.current_price <= self.reserve_price * 0.5:
                self.status = AuctionStatus.FAILED
                self.ended_at = datetime.now()
                logger.info(f"[荷兰拍卖] 价格降至 {self.current_price:.0f}，拍卖失败")
                return False

        if self.current_round > self.max_rounds:
            self._settle()
            return False
        return True

    def _settle(self):
        self.status = AuctionStatus.SETTLING

        if self.auction_type == AuctionType.SEALED:
            if not self.bids:
                self.status = AuctionStatus.FAILED
                self.ended_at = datetime.now()
                return
            highest_bid = max(self.bids, key=lambda b: b.amount)
            if highest_bid.amount >= self.reserve_price:
                self.winner_id = highest_bid.bidder_id
                self.winner_name = highest_bid.bidder_name
                second_highest = sorted([b.amount for b in self.bids], reverse=True)
                self.final_price = second_highest[1] if len(second_highest) > 1 else highest_bid.amount
            else:
                self.status = AuctionStatus.FAILED
                self.ended_at = datetime.now()
                return
        else:
            if not self.bids:
                self.status = AuctionStatus.FAILED
                self.ended_at = datetime.now()
                return
            highest_bid = max(self.bids, key=lambda b: (b.amount, -b.timestamp.timestamp()))
            if highest_bid.amount >= self.reserve_price:
                self.winner_id = highest_bid.bidder_id
                self.winner_name = highest_bid.bidder_name
                self.final_price = highest_bid.amount
            else:
                self.status = AuctionStatus.FAILED
                self.ended_at = datetime.now()
                logger.info(f"[拍卖] 最高出价 {highest_bid.amount} 未达保留价 {self.reserve_price}")
                return

        self.status = AuctionStatus.COMPLETED
        self.ended_at = datetime.now()
        logger.info(f"[拍卖] 成交! {self.winner_name} 以 {self.final_price} 元拍得 {self.product_name}")

    def check_timeout(self) -> bool:
        if not self.started_at:
            return False
        elapsed = (datetime.now() - self.started_at).total_seconds()
        if elapsed >= self.duration_seconds:
            self._settle()
            return True
        return False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "auction_id": self.auction_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "seller_id": self.seller_id,
            "seller_name": self.seller_name,
            "auction_type": self.auction_type.value,
            "starting_price": self.starting_price,
            "reserve_price": self.reserve_price,
            "current_price": self.current_price,
            "current_round": self.current_round,
            "max_rounds": self.max_rounds,
            "status": self.status.value,
            "registered_bidders": len(self.registered_bidders),
            "total_bids": len(self.bids),
            "winner_id": self.winner_id,
            "winner_name": self.winner_name,
            "final_price": self.final_price,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None
        }


class AuctionEngine:
    def __init__(self):
        self._sessions: Dict[str, AuctionSession] = {}
        self._completed: List[AuctionSession] = []
        self._lock: asyncio.Lock = asyncio.Lock()

    async def create_auction(self, product_id: str, product_name: str,
                              seller_id: str, seller_name: str,
                              starting_price: float, reserve_price: Optional[float] = None,
                              auction_type: AuctionType = AuctionType.ENGLISH,
                              **kwargs) -> AuctionSession:
        async with self._lock:
            session = AuctionSession(
                product_id=product_id,
                product_name=product_name,
                seller_id=seller_id,
                seller_name=seller_name,
                starting_price=starting_price,
                reserve_price=reserve_price or starting_price * 0.8,
                auction_type=auction_type,
                **kwargs
            )
            self._sessions[session.auction_id] = session
            return session

    async def register_bidder(self, auction_id: str, bidder_id: str,
                               bidder_name: str, budget: float,
                               personality: str = "rational") -> bool:
        async with self._lock:
            session = self._sessions.get(auction_id)
            if not session:
                return False
            return session.register_bidder(bidder_id, bidder_name, budget, personality)

    async def place_bid(self, auction_id: str, bidder_id: str, amount: float) -> Optional[Dict[str, Any]]:
        async with self._lock:
            session = self._sessions.get(auction_id)
            if not session:
                return None
            bid = session.place_bid(bidder_id, amount)
            if bid:
                return {
                    "bid": bid.to_dict(),
                    "current_price": session.current_price,
                    "status": session.status.value,
                    "winner": session.winner_name if session.status == AuctionStatus.COMPLETED else None,
                    "final_price": session.final_price
                }
            return None

    async def run_auction_simulation(self, auction_id: str) -> Optional[AuctionSession]:
        async with self._lock:
            session = self._sessions.get(auction_id)
            if not session:
                return None

        session.start()

        max_rounds = session.max_rounds
        for round_num in range(max_rounds):
            if session.status != AuctionStatus.ACTIVE:
                break

            if session.check_timeout():
                break

            if session.auction_type == AuctionType.ENGLISH:
                for bidder_id, bidder_info in list(session.registered_bidders.items()):
                    personality = bidder_info.get("personality", "rational")
                    budget = bidder_info.get("budget", 0)
                    abs_increment = session.bid_increment_schedule.get_min_increment(session.current_price)
                    min_bid = (session.current_price + abs_increment) if session.bids else session.current_price

                    willingness = self._calculate_bid_willingness(
                        personality, round_num, max_rounds, session.current_price, budget
                    )

                    if willingness > 0.3 and min_bid <= budget:
                        bid_amount = min_bid * (1 + random.uniform(0, 0.05))
                        bid_amount = min(bid_amount, budget)
                        bid_amount = round(bid_amount, 2)
                        session.place_bid(bidder_id, bid_amount)

            elif session.auction_type == AuctionType.DUTCH:
                current_price = session.current_price
                for bidder_id, bidder_info in list(session.registered_bidders.items()):
                    budget = bidder_info.get("budget", 0)
                    personality = bidder_info.get("personality", "rational")

                    if current_price <= budget and current_price <= budget * 0.9:
                        willingness = self._calculate_bid_willingness(
                            personality, round_num, max_rounds, current_price, budget
                        )
                        if willingness > 0.5:
                            session.place_bid(bidder_id, current_price)
                            break

            elif session.auction_type == AuctionType.SEALED:
                for bidder_id, bidder_info in list(session.registered_bidders.items()):
                    budget = bidder_info.get("budget", 0)
                    personality = bidder_info.get("personality", "rational")

                    if budget >= session.reserve_price:
                        bid_factor = {
                            "stingy": 0.6,
                            "generous": 0.85,
                            "rational": 0.75,
                            "impulsive": random.uniform(0.7, 1.0)
                        }.get(personality, 0.75)
                        bid_amount = round(budget * bid_factor * random.uniform(0.8, 1.0), 2)
                        session.place_bid(bidder_id, bid_amount)

            if session.auction_type == AuctionType.SEALED and round_num >= 0:
                session._settle()
                break

            if not session.advance_round():
                break

        if session.status == AuctionStatus.ACTIVE:
            session._settle()

        async with self._lock:
            if auction_id in self._sessions:
                self._completed.append(session)
                del self._sessions[auction_id]

        return session

    def _calculate_bid_willingness(self, personality: str, round_num: int,
                                    max_rounds: int, current_price: float,
                                    budget: float) -> float:
        base = 0.5

        personality_factor = {
            "stingy": -0.2,
            "generous": +0.15,
            "rational": 0.0,
            "impulsive": random.uniform(-0.1, +0.2)
        }.get(personality, 0.0)
        base += personality_factor

        round_progress = round_num / max(max_rounds, 1)
        if round_progress > 0.7:
            base += 0.2

        if budget > 0 and current_price > 0:
            affordability = budget / current_price
            if affordability >= 2.0:
                base += 0.2
            elif affordability >= 1.3:
                base += 0.1
            elif affordability <= 1.1:
                base -= 0.2

        return max(0.0, min(1.0, base))

    async def get_statistics(self) -> Dict[str, Any]:
        async with self._lock:
            completed = list(self._completed)

        total = len(completed)
        successful = sum(1 for s in completed if s.status == AuctionStatus.COMPLETED)

        type_stats = defaultdict(lambda: {"total": 0, "successful": 0})
        for s in completed:
            t = s.auction_type.value
            type_stats[t]["total"] += 1
            if s.status == AuctionStatus.COMPLETED:
                type_stats[t]["successful"] += 1

        avg_premium = 0.0
        if successful > 0:
            premiums = [
                (s.final_price / s.starting_price - 1.0)
                for s in completed
                if s.status == AuctionStatus.COMPLETED and s.final_price and s.starting_price
            ]
            avg_premium = sum(premiums) / len(premiums) if premiums else 0.0

        return {
            "total_auctions": total,
            "successful_auctions": successful,
            "success_rate": round(successful / max(1, total), 4),
            "by_type": dict(type_stats),
            "avg_price_premium": round(avg_premium, 4),
            "active_auctions": len(self._sessions)
        }


auction_engine = AuctionEngine()
