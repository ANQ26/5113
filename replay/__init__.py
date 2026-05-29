"""
历史谈判全程回放模块
记录完整谈判过程，支持逐步回放、关键节点分析、策略复盘
"""
import uuid
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum
from copy import deepcopy

logger = logging.getLogger(__name__)


class ReplayEventType(str, Enum):
    SESSION_START = "session_start"
    OFFER_MADE = "offer_made"
    COUNTER_OFFER = "counter_offer"
    CONCESSION = "concession"
    REJECTION = "rejection"
    ACCEPTANCE = "acceptance"
    STRATEGY_CHANGE = "strategy_change"
    EMOTION_SHIFT = "emotion_shift"
    DEAL_REACHED = "deal_reached"
    DEAL_FAILED = "deal_failed"
    SESSION_END = "session_end"
    ANNOTATION = "annotation"


class ReplayEvent:
    def __init__(self, event_type: ReplayEventType, actor_id: str,
                 actor_name: str, actor_role: str):
        self.event_id: str = str(uuid.uuid4())
        self.event_type = event_type
        self.actor_id = actor_id
        self.actor_name = actor_name
        self.actor_role = actor_role
        self.timestamp: datetime = datetime.now()
        self.round_number: int = 0
        self.price: Optional[float] = None
        self.message: str = ""
        self.strategy: str = ""
        self.emotion: str = ""
        self.metadata: Dict[str, Any] = {}
        self.annotation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "actor_id": self.actor_id,
            "actor_name": self.actor_name,
            "actor_role": self.actor_role,
            "timestamp": self.timestamp.isoformat(),
            "round_number": self.round_number,
            "price": self.price,
            "message": self.message,
            "strategy": self.strategy,
            "emotion": self.emotion,
            "metadata": self.metadata,
            "annotation": self.annotation
        }


class NegotiationSnapshot:
    def __init__(self, round_number: int):
        self.round_number = round_number
        self.buyer_price: Optional[float] = None
        self.seller_price: Optional[float] = None
        self.price_gap: Optional[float] = None
        self.buyer_message: str = ""
        self.seller_message: str = ""
        self.buyer_strategy: str = ""
        self.seller_strategy: str = ""
        self.buyer_emotion: str = "neutral"
        self.seller_emotion: str = "neutral"
        self.timestamp: datetime = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "round_number": self.round_number,
            "buyer_price": self.buyer_price,
            "seller_price": self.seller_price,
            "price_gap": self.price_gap,
            "buyer_message": self.buyer_message,
            "seller_message": self.seller_message,
            "buyer_strategy": self.buyer_strategy,
            "seller_strategy": self.seller_strategy,
            "buyer_emotion": self.buyer_emotion,
            "seller_emotion": self.seller_emotion,
            "timestamp": self.timestamp.isoformat()
        }


class TurningPoint:
    def __init__(self, round_number: int, description: str,
                 impact: str, significance: float):
        self.round_number = round_number
        self.description = description
        self.impact = impact
        self.significance = significance

    def to_dict(self) -> Dict[str, Any]:
        return {
            "round_number": self.round_number,
            "description": self.description,
            "impact": self.impact,
            "significance": self.significance
        }


class NegotiationRecording:
    def __init__(self, negotiation_id: str, product_id: str,
                 product_name: str, buyer_id: str, buyer_name: str,
                 seller_id: str, seller_name: str,
                 initial_price: float):
        self.recording_id: str = str(uuid.uuid4())
        self.negotiation_id = negotiation_id
        self.product_id = product_id
        self.product_name = product_name
        self.buyer_id = buyer_id
        self.buyer_name = buyer_name
        self.seller_id = seller_id
        self.seller_name = seller_name
        self.initial_price = initial_price
        self.final_price: Optional[float] = None
        self.success: bool = False
        self.events: List[ReplayEvent] = []
        self.snapshots: List[NegotiationSnapshot] = []
        self.turning_points: List[TurningPoint] = []
        self.total_rounds: int = 0
        self.duration_seconds: float = 0
        self.started_at: datetime = datetime.now()
        self.ended_at: Optional[datetime] = None
        self.buyer_personality: str = ""
        self.seller_personality: str = ""
        self.analysis: Dict[str, Any] = {}

    def add_event(self, event: ReplayEvent):
        self.events.append(event)

    def add_snapshot(self, snapshot: NegotiationSnapshot):
        self.snapshots.append(snapshot)
        if snapshot.buyer_price and snapshot.seller_price:
            snapshot.price_gap = snapshot.seller_price - snapshot.buyer_price

    def finalize(self, success: bool, final_price: Optional[float] = None):
        self.success = success
        self.final_price = final_price
        self.ended_at = datetime.now()
        self.duration_seconds = (self.ended_at - self.started_at).total_seconds()
        self.total_rounds = len(self.snapshots)
        self._detect_turning_points()
        self._generate_analysis()

    def _detect_turning_points(self):
        self.turning_points = []
        if len(self.snapshots) < 2:
            return

        for i in range(1, len(self.snapshots)):
            curr = self.snapshots[i]
            prev = self.snapshots[i - 1]

            if curr.buyer_price and prev.buyer_price and curr.seller_price and prev.seller_price:
                buyer_concession = curr.buyer_price - prev.buyer_price
                seller_concession = prev.seller_price - curr.seller_price

                if buyer_concession > self.initial_price * 0.1:
                    self.turning_points.append(TurningPoint(
                        round_number=curr.round_number,
                        description=f"买家大幅让步: +{buyer_concession:.0f}元",
                        impact="买方主动靠近",
                        significance=buyer_concession / self.initial_price
                    ))

                if seller_concession > self.initial_price * 0.1:
                    self.turning_points.append(TurningPoint(
                        round_number=curr.round_number,
                        description=f"卖家大幅让步: -{seller_concession:.0f}元",
                        impact="卖方主动降价",
                        significance=seller_concession / self.initial_price
                    ))

                curr_gap = curr.price_gap or 0
                prev_gap = prev.price_gap or float('inf')
                if prev_gap > 0 and curr_gap > 0:
                    gap_reduction = (prev_gap - curr_gap) / prev_gap
                    if gap_reduction > 0.4:
                        self.turning_points.append(TurningPoint(
                            round_number=curr.round_number,
                            description=f"价差急剧缩小: {gap_reduction:.0%}",
                            impact="双方快速接近",
                            significance=gap_reduction
                        ))

    def _generate_analysis(self):
        self.analysis = {
            "total_rounds": self.total_rounds,
            "success": self.success,
            "duration_seconds": self.duration_seconds,
            "initial_price": self.initial_price,
            "final_price": self.final_price,
            "discount_rate": (self.initial_price - self.final_price) / self.initial_price if self.final_price else None,
            "turning_points_count": len(self.turning_points),
            "avg_concession_per_round": self._calc_avg_concession(),
            "negotiation_intensity": self._calc_intensity(),
            "buyer_strategy_summary": self._summarize_strategy("buyer"),
            "seller_strategy_summary": self._summarize_strategy("seller"),
        }

    def _calc_avg_concession(self) -> float:
        if len(self.snapshots) < 2:
            return 0.0
        total_movement = 0.0
        for i in range(1, len(self.snapshots)):
            curr = self.snapshots[i]
            prev = self.snapshots[i - 1]
            if curr.buyer_price and prev.buyer_price:
                total_movement += abs(curr.buyer_price - prev.buyer_price)
            if curr.seller_price and prev.seller_price:
                total_movement += abs(curr.seller_price - prev.seller_price)
        return total_movement / (len(self.snapshots) - 1)

    def _calc_intensity(self) -> str:
        if self.total_rounds <= 3:
            return "低（快速成交）"
        elif self.total_rounds <= 6:
            return "中（适度博弈）"
        else:
            return "高（激烈谈判）"

    def _summarize_strategy(self, role: str) -> str:
        role_events = [e for e in self.events if e.actor_role == role and e.strategy]
        if not role_events:
            return "未记录"
        strategies = [e.strategy for e in role_events]
        most_common = max(set(strategies), key=strategies.count)
        return most_common

    def get_replay_timeline(self) -> List[Dict[str, Any]]:
        timeline = []
        for event in self.events:
            timeline.append({
                "time_offset": (event.timestamp - self.started_at).total_seconds(),
                "round": event.round_number,
                "type": event.event_type.value,
                "actor": event.actor_name,
                "role": event.actor_role,
                "price": event.price,
                "message": event.message[:100] if event.message else "",
                "annotation": event.annotation
            })
        return timeline

    def get_step(self, step_index: int) -> Optional[Dict[str, Any]]:
        if 0 <= step_index < len(self.events):
            event = self.events[step_index]
            snapshot = None
            if event.round_number > 0 and event.round_number <= len(self.snapshots):
                snapshot = self.snapshots[event.round_number - 1].to_dict()
            return {
                "event": event.to_dict(),
                "snapshot": snapshot,
                "step": step_index,
                "total_steps": len(self.events),
                "progress": (step_index + 1) / len(self.events)
            }
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "recording_id": self.recording_id,
            "negotiation_id": self.negotiation_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "buyer": {"id": self.buyer_id, "name": self.buyer_name, "personality": self.buyer_personality},
            "seller": {"id": self.seller_id, "name": self.seller_name, "personality": self.seller_personality},
            "initial_price": self.initial_price,
            "final_price": self.final_price,
            "success": self.success,
            "total_rounds": self.total_rounds,
            "duration_seconds": self.duration_seconds,
            "turning_points": [tp.to_dict() for tp in self.turning_points],
            "analysis": self.analysis,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None
        }


class NegotiationReplayEngine:
    def __init__(self):
        self._recordings: Dict[str, NegotiationRecording] = {}
        self._negotiation_map: Dict[str, str] = {}
        self._active_recordings: Dict[str, NegotiationRecording] = {}

    def start_recording(self, negotiation_id: str, product_id: str,
                        product_name: str, buyer_id: str, buyer_name: str,
                        seller_id: str, seller_name: str,
                        initial_price: float,
                        buyer_personality: str = "",
                        seller_personality: str = "") -> NegotiationRecording:
        recording = NegotiationRecording(
            negotiation_id=negotiation_id,
            product_id=product_id,
            product_name=product_name,
            buyer_id=buyer_id,
            buyer_name=buyer_name,
            seller_id=seller_id,
            seller_name=seller_name,
            initial_price=initial_price
        )
        recording.buyer_personality = buyer_personality
        recording.seller_personality = seller_personality

        start_event = ReplayEvent(
            event_type=ReplayEventType.SESSION_START,
            actor_id="system",
            actor_name="系统",
            actor_role="system"
        )
        start_event.price = initial_price
        start_event.message = f"谈判开始: {product_name}, 挂牌价 {initial_price}元"
        recording.add_event(start_event)

        self._active_recordings[negotiation_id] = recording
        self._negotiation_map[negotiation_id] = recording.recording_id

        logger.info(f"[回放] 开始录制谈判: {negotiation_id} - {product_name}")
        return recording

    def record_offer(self, negotiation_id: str, actor_id: str,
                     actor_name: str, actor_role: str,
                     price: float, message: str,
                     round_number: int, strategy: str = "",
                     is_counter: bool = False):
        recording = self._active_recordings.get(negotiation_id)
        if not recording:
            return

        event_type = ReplayEventType.COUNTER_OFFER if is_counter else ReplayEventType.OFFER_MADE
        event = ReplayEvent(
            event_type=event_type,
            actor_id=actor_id,
            actor_name=actor_name,
            actor_role=actor_role
        )
        event.round_number = round_number
        event.price = price
        event.message = message
        event.strategy = strategy
        recording.add_event(event)

    def record_round_snapshot(self, negotiation_id: str, round_number: int,
                              buyer_price: float, seller_price: float,
                              buyer_message: str, seller_message: str,
                              buyer_strategy: str = "",
                              seller_strategy: str = ""):
        recording = self._active_recordings.get(negotiation_id)
        if not recording:
            return

        snapshot = NegotiationSnapshot(round_number)
        snapshot.buyer_price = buyer_price
        snapshot.seller_price = seller_price
        snapshot.buyer_message = buyer_message
        snapshot.seller_message = seller_message
        snapshot.buyer_strategy = buyer_strategy
        snapshot.seller_strategy = seller_strategy
        recording.add_snapshot(snapshot)

    def record_deal(self, negotiation_id: str, final_price: float,
                    winner: str = ""):
        recording = self._active_recordings.get(negotiation_id)
        if not recording:
            return

        event = ReplayEvent(
            event_type=ReplayEventType.DEAL_REACHED,
            actor_id="system",
            actor_name="系统",
            actor_role="system"
        )
        event.price = final_price
        event.message = f"交易达成! 最终价格: {final_price}元"
        event.metadata = {"winner": winner}
        recording.add_event(event)

        recording.finalize(success=True, final_price=final_price)
        self._finalize_recording(negotiation_id)

    def record_failure(self, negotiation_id: str, reason: str = ""):
        recording = self._active_recordings.get(negotiation_id)
        if not recording:
            return

        event = ReplayEvent(
            event_type=ReplayEventType.DEAL_FAILED,
            actor_id="system",
            actor_name="系统",
            actor_role="system"
        )
        event.message = f"谈判失败: {reason}"
        recording.add_event(event)

        recording.finalize(success=False)
        self._finalize_recording(negotiation_id)

    def _finalize_recording(self, negotiation_id: str):
        recording = self._active_recordings.pop(negotiation_id, None)
        if recording:
            self._recordings[recording.recording_id] = recording
            logger.info(f"[回放] 录制完成: {negotiation_id}, "
                       f"共{recording.total_rounds}轮, "
                       f"{'成功' if recording.success else '失败'}")

    def get_recording(self, recording_id: str) -> Optional[NegotiationRecording]:
        return self._recordings.get(recording_id)

    def get_recording_by_negotiation(self, negotiation_id: str) -> Optional[NegotiationRecording]:
        rec_id = self._negotiation_map.get(negotiation_id)
        if rec_id:
            return self._recordings.get(rec_id)
        return self._active_recordings.get(negotiation_id)

    def replay_step_by_step(self, recording_id: str) -> List[Dict[str, Any]]:
        recording = self._recordings.get(recording_id)
        if not recording:
            return []
        steps = []
        for i in range(len(recording.events)):
            step = recording.get_step(i)
            if step:
                steps.append(step)
        return steps

    def get_replay_summary(self, recording_id: str) -> Optional[Dict[str, Any]]:
        recording = self._recordings.get(recording_id)
        if not recording:
            return None
        return recording.to_dict()

    def get_turning_points(self, recording_id: str) -> List[Dict[str, Any]]:
        recording = self._recordings.get(recording_id)
        if not recording:
            return []
        return [tp.to_dict() for tp in recording.turning_points]

    def list_recordings(self, limit: int = 50,
                        product_id: Optional[str] = None,
                        buyer_id: Optional[str] = None,
                        seller_id: Optional[str] = None,
                        success_only: bool = False) -> List[Dict[str, Any]]:
        recordings = list(self._recordings.values())

        if product_id:
            recordings = [r for r in recordings if r.product_id == product_id]
        if buyer_id:
            recordings = [r for r in recordings if r.buyer_id == buyer_id]
        if seller_id:
            recordings = [r for r in recordings if r.seller_id == seller_id]
        if success_only:
            recordings = [r for r in recordings if r.success]

        recordings.sort(key=lambda r: r.started_at, reverse=True)
        return [r.to_dict() for r in recordings[:limit]]

    def get_statistics(self) -> Dict[str, Any]:
        total = len(self._recordings)
        successful = sum(1 for r in self._recordings.values() if r.success)
        avg_rounds = 0
        avg_duration = 0
        total_turning_points = 0

        if total > 0:
            avg_rounds = sum(r.total_rounds for r in self._recordings.values()) / total
            avg_duration = sum(r.duration_seconds for r in self._recordings.values()) / total
            total_turning_points = sum(len(r.turning_points) for r in self._recordings.values())

        return {
            "total_recordings": total,
            "active_recordings": len(self._active_recordings),
            "successful_negotiations": successful,
            "success_rate": successful / max(1, total),
            "avg_rounds": round(avg_rounds, 1),
            "avg_duration_seconds": round(avg_duration, 1),
            "total_turning_points": total_turning_points,
            "avg_turning_points": round(total_turning_points / max(1, total), 1)
        }


replay_engine = NegotiationReplayEngine()
