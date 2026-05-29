"""
议价交易模式
支持买卖双方多轮出价、让步策略、最终妥协达成交易
"""
import uuid
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class BargainingStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    DEAL_REACHED = "deal_reached"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BargainingOffer:
    def __init__(self, agent_id: str, agent_name: str, role: str,
                 price: float, message: str, round_num: int):
        self.offer_id: str = str(uuid.uuid4())
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.role = role
        self.price = price
        self.message = message
        self.round_num = round_num
        self.timestamp: datetime = datetime.now()
        self.is_final: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "offer_id": self.offer_id,
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "role": self.role,
            "price": self.price,
            "message": self.message,
            "round_num": self.round_num,
            "timestamp": self.timestamp.isoformat(),
            "is_final": self.is_final
        }


class BargainingSession:
    def __init__(self, product_id: str, product_name: str,
                 seller_id: str, seller_name: str,
                 buyer_id: str, buyer_name: str,
                 asking_price: float, max_rounds: int = 15):
        self.session_id: str = str(uuid.uuid4())
        self.product_id = product_id
        self.product_name = product_name
        self.seller_id = seller_id
        self.seller_name = seller_name
        self.buyer_id = buyer_id
        self.buyer_name = buyer_name
        self.asking_price = asking_price
        self.max_rounds = max_rounds
        self.current_round: int = 0
        self.status: BargainingStatus = BargainingStatus.PENDING
        self.offers: List[BargainingOffer] = []
        self.final_price: Optional[float] = None
        self.created_at: datetime = datetime.now()
        self.completed_at: Optional[datetime] = None
        self.buyer_walk_away_price: float = asking_price * 0.5
        self.seller_floor_price: float = asking_price * 0.7
        self.concession_history: List[Dict[str, float]] = []

    def start(self) -> bool:
        if self.status != BargainingStatus.PENDING:
            return False
        self.status = BargainingStatus.ACTIVE
        self.current_round = 1
        return True

    def submit_offer(self, agent_id: str, agent_name: str, role: str,
                     price: float, message: str, is_final: bool = False) -> BargainingOffer:
        offer = BargainingOffer(
            agent_id=agent_id,
            agent_name=agent_name,
            role=role,
            price=price,
            message=message,
            round_num=self.current_round
        )
        offer.is_final = is_final
        self.offers.append(offer)

        if len(self.offers) >= 2 and len(self.offers) % 2 == 0:
            last_buyer = self._get_last_offer("buyer")
            last_seller = self._get_last_offer("seller")
            if last_buyer and last_seller:
                self.concession_history.append({
                    "round": self.current_round,
                    "buyer_price": last_buyer.price,
                    "seller_price": last_seller.price,
                    "gap": last_seller.price - last_buyer.price,
                    "gap_percent": (last_seller.price - last_buyer.price) / self.asking_price
                })

        return offer

    def check_deal(self) -> bool:
        last_buyer = self._get_last_offer("buyer")
        last_seller = self._get_last_offer("seller")

        if not last_buyer or not last_seller:
            return False

        if last_buyer.price >= last_seller.price:
            self.final_price = (last_buyer.price + last_seller.price) / 2
            self.status = BargainingStatus.DEAL_REACHED
            self.completed_at = datetime.now()
            return True

        if last_buyer.is_final and last_seller.is_final:
            gap = last_seller.price - last_buyer.price
            if gap / self.asking_price < 0.05:
                self.final_price = (last_buyer.price + last_seller.price) / 2
                self.status = BargainingStatus.DEAL_REACHED
                self.completed_at = datetime.now()
                return True

        return False

    def advance_round(self) -> bool:
        if self.status != BargainingStatus.ACTIVE:
            return False
        self.current_round += 1
        if self.current_round > self.max_rounds:
            self.status = BargainingStatus.FAILED
            self.completed_at = datetime.now()
            return False
        return True

    def _get_last_offer(self, role: str) -> Optional[BargainingOffer]:
        for offer in reversed(self.offers):
            if offer.role == role:
                return offer
        return None

    def get_price_gap(self) -> Optional[float]:
        last_buyer = self._get_last_offer("buyer")
        last_seller = self._get_last_offer("seller")
        if last_buyer and last_seller:
            return last_seller.price - last_buyer.price
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "seller": {"id": self.seller_id, "name": self.seller_name},
            "buyer": {"id": self.buyer_id, "name": self.buyer_name},
            "asking_price": self.asking_price,
            "max_rounds": self.max_rounds,
            "current_round": self.current_round,
            "status": self.status.value,
            "offers": [o.to_dict() for o in self.offers],
            "final_price": self.final_price,
            "concession_history": self.concession_history,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None
        }


class BargainingEngine:
    def __init__(self):
        self._sessions: Dict[str, BargainingSession] = {}
        self._completed: List[BargainingSession] = []

    def create_session(self, product_id: str, product_name: str,
                       seller_id: str, seller_name: str,
                       buyer_id: str, buyer_name: str,
                       asking_price: float, max_rounds: int = 15) -> BargainingSession:
        session = BargainingSession(
            product_id=product_id,
            product_name=product_name,
            seller_id=seller_id,
            seller_name=seller_name,
            buyer_id=buyer_id,
            buyer_name=buyer_name,
            asking_price=asking_price,
            max_rounds=max_rounds
        )
        self._sessions[session.session_id] = session
        session.start()
        logger.info(f"[议价] 创建议价会话: {session.session_id} - {product_name}")
        return session

    def submit_offer(self, session_id: str, agent_id: str, agent_name: str,
                     role: str, price: float, message: str,
                     is_final: bool = False) -> Optional[Dict[str, Any]]:
        session = self._sessions.get(session_id)
        if not session or session.status != BargainingStatus.ACTIVE:
            return None

        offer = session.submit_offer(agent_id, agent_name, role, price, message, is_final)

        deal_reached = session.check_deal()

        if deal_reached:
            self._completed.append(session)
            del self._sessions[session_id]
            logger.info(f"[议价] 达成交易: {session.product_name} @ {session.final_price}元")

        return {
            "offer": offer.to_dict(),
            "deal_reached": deal_reached,
            "final_price": session.final_price,
            "current_round": session.current_round,
            "price_gap": session.get_price_gap()
        }

    def advance_round(self, session_id: str) -> bool:
        session = self._sessions.get(session_id)
        if not session:
            return False
        result = session.advance_round()
        if not result and session.status == BargainingStatus.FAILED:
            self._completed.append(session)
            del self._sessions[session_id]
            logger.info(f"[议价] 谈判失败(超时): {session.product_name}")
        return result

    def get_session(self, session_id: str) -> Optional[BargainingSession]:
        return self._sessions.get(session_id)

    def get_statistics(self) -> Dict[str, Any]:
        total = len(self._completed)
        successful = sum(1 for s in self._completed if s.status == BargainingStatus.DEAL_REACHED)
        avg_rounds = 0
        avg_discount = 0
        if successful > 0:
            success_sessions = [s for s in self._completed if s.status == BargainingStatus.DEAL_REACHED]
            avg_rounds = sum(s.current_round for s in success_sessions) / successful
            avg_discount = sum(
                (s.asking_price - s.final_price) / s.asking_price
                for s in success_sessions if s.final_price
            ) / successful

        return {
            "active_sessions": len(self._sessions),
            "total_completed": total,
            "successful": successful,
            "success_rate": successful / max(1, total),
            "avg_rounds_to_deal": round(avg_rounds, 1),
            "avg_discount_rate": round(avg_discount, 3)
        }


bargaining_engine = BargainingEngine()
