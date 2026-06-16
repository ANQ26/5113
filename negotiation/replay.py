"""
历史谈判全程回放
支持谈判过程录制、回放、分析、时间轴导航
"""
import uuid
import asyncio
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum
from collections import defaultdict

from config.settings import settings


logger = logging.getLogger(__name__)


class ReplayEventType(str, Enum):
    OPENING = "opening"
    OFFER = "offer"
    COUNTER_OFFER = "counter_offer"
    ACCEPTANCE = "acceptance"
    REJECTION = "rejection"
    CONCESSION = "concession"
    THREAT = "threat"
    DEADLINE = "deadline"
    EMOTION = "emotion"
    STRATEGY_CHANGE = "strategy_change"
    QUESTION = "question"
    ANSWER = "answer"
    CLOSING = "closing"
    WALK_AWAY = "walk_away"


class ReplayEvent:
    def __init__(self, event_type: ReplayEventType, speaker_id: str,
                 speaker_name: str, speaker_role: str,
                 content: str, metadata: Optional[Dict[str, Any]] = None):
        self.event_id: str = str(uuid.uuid4())
        self.event_type = event_type
        self.speaker_id = speaker_id
        self.speaker_name = speaker_name
        self.speaker_role = speaker_role
        self.content = content
        self.metadata = metadata or {}
        self.timestamp: datetime = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "speaker_id": self.speaker_id,
            "speaker_name": self.speaker_name,
            "speaker_role": self.speaker_role,
            "content": self.content,
            "metadata": self.metadata,
            "timestamp": self.timestamp.isoformat()
        }


class NegotiationRecording:
    def __init__(self, product_id: str, product_name: str,
                 buyer_id: str, buyer_name: str,
                 seller_id: str, seller_name: str,
                 max_events: int = 0):
        self.recording_id: str = str(uuid.uuid4())
        self.product_id = product_id
        self.product_name = product_name
        self.buyer_id = buyer_id
        self.buyer_name = buyer_name
        self.seller_id = seller_id
        self.seller_name = seller_name
        self.events: List[ReplayEvent] = []
        self.price_history: List[Dict[str, Any]] = []
        self.sentiment_history: List[Dict[str, Any]] = []
        self.round_details: List[Dict[str, Any]] = []
        self.started_at: datetime = datetime.now()
        self.ended_at: Optional[datetime] = None
        self.outcome: str = "ongoing"
        self.final_price: Optional[float] = None
        self.max_events: int = max_events
        self._paused: bool = False

    def add_event(self, event_type: ReplayEventType, speaker_id: str,
                   speaker_name: str, speaker_role: str,
                   content: str, price: Optional[float] = None,
                   sentiment: Optional[float] = None,
                   metadata: Optional[Dict[str, Any]] = None):
        if self._paused:
            return

        event = ReplayEvent(event_type, speaker_id, speaker_name, speaker_role, content, metadata)
        self.events.append(event)

        if price is not None:
            self.price_history.append({
                "timestamp": event.timestamp.isoformat(),
                "event_index": len(self.events) - 1,
                "price": price,
                "speaker_role": speaker_role,
                "speaker_name": speaker_name
            })

        if sentiment is not None:
            self.sentiment_history.append({
                "timestamp": event.timestamp.isoformat(),
                "event_index": len(self.events) - 1,
                "sentiment": sentiment,
                "speaker_role": speaker_role
            })

    def record_round_detail(self, round_number: int,
                             buyer_price: Optional[float] = None,
                             seller_price: Optional[float] = None,
                             buyer_argument: str = "",
                             seller_argument: str = "",
                             buyer_strategy: str = "",
                             seller_strategy: str = "",
                             buyer_sentiment: Optional[float] = None,
                             seller_sentiment: Optional[float] = None,
                             concession_side: str = "",
                             metadata: Optional[Dict[str, Any]] = None):
        if self._paused:
            return

        prev_buyer_price = None
        prev_seller_price = None
        if self.round_details:
            last = self.round_details[-1]
            prev_buyer_price = last.get("buyer_price")
            prev_seller_price = last.get("seller_price")

        buyer_delta = None
        seller_delta = None
        if buyer_price is not None and prev_buyer_price is not None:
            buyer_delta = buyer_price - prev_buyer_price
        if seller_price is not None and prev_seller_price is not None:
            seller_delta = seller_price - prev_seller_price

        spread = None
        if buyer_price is not None and seller_price is not None:
            spread = seller_price - buyer_price

        concession_ratio = None
        if spread is not None and self.round_details:
            prev_spread = self.round_details[-1].get("spread")
            if prev_spread and prev_spread > 0:
                concession_ratio = round(1.0 - spread / prev_spread, 4)

        detail = {
            "round_number": round_number,
            "timestamp": datetime.now().isoformat(),
            "buyer_price": buyer_price,
            "seller_price": seller_price,
            "buyer_delta": buyer_delta,
            "seller_delta": seller_delta,
            "spread": spread,
            "concession_ratio": concession_ratio,
            "buyer_argument": buyer_argument,
            "seller_argument": seller_argument,
            "buyer_strategy": buyer_strategy,
            "seller_strategy": seller_strategy,
            "buyer_sentiment": buyer_sentiment,
            "seller_sentiment": seller_sentiment,
            "concession_side": concession_side,
            "metadata": metadata or {}
        }
        self.round_details.append(detail)

    def get_full_round_history(self) -> List[Dict[str, Any]]:
        return list(self.round_details)

    def get_round_at(self, round_number: int) -> Optional[Dict[str, Any]]:
        for detail in self.round_details:
            if detail["round_number"] == round_number:
                return detail
        return None

    def get_round_count(self) -> int:
        return len(self.round_details)

    def end_recording(self, outcome: str, final_price: Optional[float] = None):
        self.outcome = outcome
        self.final_price = final_price
        self.ended_at = datetime.now()
        self._paused = True

    def get_duration_seconds(self) -> float:
        end = self.ended_at or datetime.now()
        return (end - self.started_at).total_seconds()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "recording_id": self.recording_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "buyer_id": self.buyer_id,
            "buyer_name": self.buyer_name,
            "seller_id": self.seller_id,
            "seller_name": self.seller_name,
            "events": [e.to_dict() for e in self.events],
            "price_history": self.price_history,
            "sentiment_history": self.sentiment_history,
            "round_details": self.round_details,
            "total_rounds": len(self.round_details),
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "outcome": self.outcome,
            "final_price": self.final_price,
            "total_events": len(self.events),
            "duration_seconds": round(self.get_duration_seconds(), 2)
        }


class NegotiationReplay:
    def __init__(self, recording: NegotiationRecording):
        self.recording = recording
        self._current_index: int = 0
        self._current_round: int = 0
        self._playback_speed: float = 1.0
        self._bookmarks: Dict[int, str] = {}

    @property
    def current_position(self) -> int:
        return self._current_index

    @property
    def current_round(self) -> int:
        return self._current_round

    @property
    def total_events(self) -> int:
        return len(self.recording.events)

    @property
    def total_rounds(self) -> int:
        return len(self.recording.round_details)

    @property
    def is_at_start(self) -> bool:
        return self._current_index == 0

    @property
    def is_at_end(self) -> bool:
        return self._current_index >= len(self.recording.events) - 1

    def get_current_event(self) -> Optional[Dict[str, Any]]:
        if 0 <= self._current_index < len(self.recording.events):
            return self.recording.events[self._current_index].to_dict()
        return None

    def next_event(self) -> Optional[Dict[str, Any]]:
        if self._current_index < len(self.recording.events) - 1:
            self._current_index += 1
            return self.get_current_event()
        return None

    def previous_event(self) -> Optional[Dict[str, Any]]:
        if self._current_index > 0:
            self._current_index -= 1
            return self.get_current_event()
        return None

    def jump_to(self, index: int) -> Optional[Dict[str, Any]]:
        if 0 <= index < len(self.recording.events):
            self._current_index = index
            return self.get_current_event()
        return None

    def jump_to_event_type(self, event_type: ReplayEventType) -> Optional[Dict[str, Any]]:
        for i in range(self._current_index + 1, len(self.recording.events)):
            if self.recording.events[i].event_type == event_type:
                self._current_index = i
                return self.get_current_event()
        return None

    def jump_to_round(self, round_number: int) -> Optional[Dict[str, Any]]:
        if not self.recording.round_details:
            return None
        if round_number < 1 or round_number > len(self.recording.round_details):
            return None
        self._current_round = round_number
        return self.recording.round_details[round_number - 1]

    def next_round(self) -> Optional[Dict[str, Any]]:
        if self._current_round < len(self.recording.round_details):
            self._current_round += 1
            return self.recording.round_details[self._current_round - 1]
        return None

    def previous_round(self) -> Optional[Dict[str, Any]]:
        if self._current_round > 1:
            self._current_round -= 1
            return self.recording.round_details[self._current_round - 1]
        return None

    def get_current_round_detail(self) -> Optional[Dict[str, Any]]:
        if 1 <= self._current_round <= len(self.recording.round_details):
            return self.recording.round_details[self._current_round - 1]
        return None

    def get_round_range(self, start: int, end: int) -> List[Dict[str, Any]]:
        details = self.recording.round_details
        start_idx = max(0, start - 1)
        end_idx = min(len(details), end)
        return details[start_idx:end_idx]

    def set_playback_speed(self, speed: float):
        self._playback_speed = max(0.25, min(10.0, speed))

    def add_bookmark(self, index: int, label: str):
        if 0 <= index < len(self.recording.events):
            self._bookmarks[index] = label

    def get_bookmarks(self) -> Dict[int, str]:
        return dict(self._bookmarks)

    def get_timeline(self) -> List[Dict[str, Any]]:
        timeline = []
        for i, event in enumerate(self.recording.events):
            timeline.append({
                "index": i,
                "event_type": event.event_type.value,
                "speaker_name": event.speaker_name,
                "timestamp": event.timestamp.isoformat(),
                "content_preview": event.content[:50] + "..." if len(event.content) > 50 else event.content,
                "is_bookmarked": i in self._bookmarks
            })
        return timeline

    def get_round_timeline(self) -> List[Dict[str, Any]]:
        timeline = []
        for detail in self.recording.round_details:
            timeline.append({
                "round": detail["round_number"],
                "buyer_price": detail.get("buyer_price"),
                "seller_price": detail.get("seller_price"),
                "spread": detail.get("spread"),
                "concession_ratio": detail.get("concession_ratio"),
                "concession_side": detail.get("concession_side"),
                "buyer_strategy": detail.get("buyer_strategy"),
                "seller_strategy": detail.get("seller_strategy"),
            })
        return timeline

    def get_price_chart_data(self) -> List[Dict[str, Any]]:
        return list(self.recording.price_history)

    def get_sentiment_chart_data(self) -> List[Dict[str, Any]]:
        return list(self.recording.sentiment_history)


class ReplayAnalyzer:
    def analyze_recording(self, recording: NegotiationRecording) -> Dict[str, Any]:
        events = recording.events
        if not events:
            return {"error": "无事件记录"}

        buyer_events = [e for e in events if e.speaker_role == "buyer"]
        seller_events = [e for e in events if e.speaker_role == "seller"]

        event_type_dist = defaultdict(int)
        for e in events:
            event_type_dist[e.event_type.value] += 1

        price_changes = len(recording.price_history)
        price_range = {"min": None, "max": None}
        if recording.price_history:
            prices = [p["price"] for p in recording.price_history]
            price_range = {"min": min(prices), "max": max(prices)}

        concessions = [e for e in events if e.event_type == ReplayEventType.CONCESSION]
        buyer_concessions = [e for e in concessions if e.speaker_role == "buyer"]
        seller_concessions = [e for e in concessions if e.speaker_role == "seller"]

        sentiment_data = recording.sentiment_history
        avg_sentiment = 0.5
        if sentiment_data:
            avg_sentiment = sum(s["sentiment"] for s in sentiment_data) / len(sentiment_data)

        strategy_changes = [e for e in events if e.event_type == ReplayEventType.STRATEGY_CHANGE]
        key_moments = self._identify_key_moments(recording)

        return {
            "total_events": len(events),
            "buyer_events": len(buyer_events),
            "seller_events": len(seller_events),
            "event_type_distribution": dict(event_type_dist),
            "price_changes": price_changes,
            "price_range": price_range,
            "buyer_concessions": len(buyer_concessions),
            "seller_concessions": len(seller_concessions),
            "avg_sentiment": round(avg_sentiment, 3),
            "strategy_changes": len(strategy_changes),
            "key_moments": key_moments,
            "duration_seconds": recording.get_duration_seconds(),
            "outcome": recording.outcome
        }

    def _identify_key_moments(self, recording: NegotiationRecording) -> List[Dict[str, Any]]:
        moments = []

        for i, event in enumerate(recording.events):
            if event.event_type == ReplayEventType.STRATEGY_CHANGE:
                moments.append({
                    "index": i,
                    "type": "strategy_change",
                    "description": f"{event.speaker_name} 改变策略",
                    "importance": "high"
                })
            elif event.event_type == ReplayEventType.THREAT:
                moments.append({
                    "index": i,
                    "type": "threat",
                    "description": f"{event.speaker_name} 发出威胁/施压",
                    "importance": "high"
                })
            elif event.event_type == ReplayEventType.WALK_AWAY:
                moments.append({
                    "index": i,
                    "type": "walk_away",
                    "description": f"{event.speaker_name} 威胁离开",
                    "importance": "critical"
                })

        if recording.price_history and len(recording.price_history) >= 2:
            biggest_drop_index = 0
            biggest_drop = 0
            for i in range(1, len(recording.price_history)):
                drop = recording.price_history[i - 1]["price"] - recording.price_history[i]["price"]
                if drop > biggest_drop:
                    biggest_drop = drop
                    biggest_drop_index = i

            if biggest_drop > 0:
                moments.append({
                    "index": recording.price_history[biggest_drop_index]["event_index"],
                    "type": "major_concession",
                    "description": f"最大价格让步: {biggest_drop:.0f}元",
                    "importance": "high"
                })

        return sorted(moments, key=lambda m: m["index"])


class NegotiationReplayManager:
    def __init__(self):
        self._recordings: Dict[str, NegotiationRecording] = {}
        self._agent_recordings: Dict[str, List[str]] = defaultdict(list)
        self._product_recordings: Dict[str, List[str]] = defaultdict(list)
        self._active_recordings: Dict[str, NegotiationRecording] = {}
        self._lock: asyncio.Lock = asyncio.Lock()
        self._analyzer = ReplayAnalyzer()

    async def start_recording(self, product_id: str, product_name: str,
                               buyer_id: str, buyer_name: str,
                               seller_id: str, seller_name: str,
                               negotiation_id: Optional[str] = None) -> NegotiationRecording:
        async with self._lock:
            recording = NegotiationRecording(
                product_id=product_id,
                product_name=product_name,
                buyer_id=buyer_id,
                buyer_name=buyer_name,
                seller_id=seller_id,
                seller_name=seller_name
            )

            if negotiation_id:
                recording.recording_id = negotiation_id

            self._recordings[recording.recording_id] = recording
            self._active_recordings[recording.recording_id] = recording
            self._agent_recordings[buyer_id].append(recording.recording_id)
            self._agent_recordings[seller_id].append(recording.recording_id)
            self._product_recordings[product_id].append(recording.recording_id)

            logger.info(f"[回放] 开始录制谈判: {buyer_name} vs {seller_name} ({product_name})")
            return recording

    async def record_event(self, negotiation_id: str, event_type: ReplayEventType,
                            speaker_id: str, speaker_name: str, speaker_role: str,
                            content: str, price: Optional[float] = None,
                            sentiment: Optional[float] = None,
                            metadata: Optional[Dict[str, Any]] = None):
        async with self._lock:
            recording = self._active_recordings.get(negotiation_id)
            if not recording:
                recording = self._recordings.get(negotiation_id)
            if not recording:
                logger.warning(f"[回放] 未找到录制: {negotiation_id}")
                return

            recording.add_event(
                event_type=event_type,
                speaker_id=speaker_id,
                speaker_name=speaker_name,
                speaker_role=speaker_role,
                content=content,
                price=price,
                sentiment=sentiment,
                metadata=metadata
            )

    async def record_round(self, negotiation_id: str, round_number: int,
                            buyer_price: Optional[float] = None,
                            seller_price: Optional[float] = None,
                            buyer_argument: str = "",
                            seller_argument: str = "",
                            buyer_strategy: str = "",
                            seller_strategy: str = "",
                            buyer_sentiment: Optional[float] = None,
                            seller_sentiment: Optional[float] = None,
                            concession_side: str = "",
                            metadata: Optional[Dict[str, Any]] = None):
        async with self._lock:
            recording = self._active_recordings.get(negotiation_id)
            if not recording:
                recording = self._recordings.get(negotiation_id)
            if not recording:
                logger.warning(f"[回放] 未找到录制: {negotiation_id}")
                return

            recording.record_round_detail(
                round_number=round_number,
                buyer_price=buyer_price,
                seller_price=seller_price,
                buyer_argument=buyer_argument,
                seller_argument=seller_argument,
                buyer_strategy=buyer_strategy,
                seller_strategy=seller_strategy,
                buyer_sentiment=buyer_sentiment,
                seller_sentiment=seller_sentiment,
                concession_side=concession_side,
                metadata=metadata
            )

    async def end_recording(self, negotiation_id: str, outcome: str,
                             final_price: Optional[float] = None):
        async with self._lock:
            recording = self._active_recordings.pop(negotiation_id, None)
            if recording:
                recording.end_recording(outcome, final_price)
                logger.info(f"[回放] 结束录制: {negotiation_id}, 结果: {outcome}")

    async def get_recording(self, negotiation_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            recording = self._recordings.get(negotiation_id)
            return recording.to_dict() if recording else None

    async def create_replay(self, negotiation_id: str) -> Optional[NegotiationReplay]:
        async with self._lock:
            recording = self._recordings.get(negotiation_id)
            if not recording:
                return None
            return NegotiationReplay(recording)

    async def analyze_recording(self, negotiation_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            recording = self._recordings.get(negotiation_id)
            if not recording:
                return None
            return self._analyzer.analyze_recording(recording)

    async def get_agent_negotiations(self, agent_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        async with self._lock:
            recording_ids = self._agent_recordings.get(agent_id, [])
            results = []
            for rid in recording_ids[-limit:]:
                recording = self._recordings.get(rid)
                if recording:
                    results.append({
                        "recording_id": recording.recording_id,
                        "product_name": recording.product_name,
                        "buyer_name": recording.buyer_name,
                        "seller_name": recording.seller_name,
                        "outcome": recording.outcome,
                        "final_price": recording.final_price,
                        "total_events": len(recording.events),
                        "started_at": recording.started_at.isoformat()
                    })
            return results

    async def search_recordings(self, keyword: str = "",
                                 agent_id: str = "",
                                 outcome: str = "",
                                 limit: int = 20) -> List[Dict[str, Any]]:
        async with self._lock:
            results = []
            for recording in self._recordings.values():
                if keyword and keyword.lower() not in recording.product_name.lower():
                    continue
                if agent_id and agent_id not in (recording.buyer_id, recording.seller_id):
                    continue
                if outcome and recording.outcome != outcome:
                    continue

                results.append({
                    "recording_id": recording.recording_id,
                    "product_name": recording.product_name,
                    "buyer_name": recording.buyer_name,
                    "seller_name": recording.seller_name,
                    "outcome": recording.outcome,
                    "final_price": recording.final_price,
                    "total_events": len(recording.events),
                    "started_at": recording.started_at.isoformat()
                })

            results.sort(key=lambda r: r["started_at"], reverse=True)
            return results[:limit]

    async def get_statistics(self) -> Dict[str, Any]:
        async with self._lock:
            total = len(self._recordings)
            completed = sum(1 for r in self._recordings.values() if r.ended_at)

        outcome_dist = defaultdict(int)
        for r in self._recordings.values():
            outcome_dist[r.outcome] += 1

        return {
            "total_recordings": total,
            "completed_recordings": completed,
            "active_recordings": len(self._active_recordings),
            "outcome_distribution": dict(outcome_dist)
        }

    async def generate_replay_visualization(self, negotiation_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            recording = self._recordings.get(negotiation_id)
            if not recording:
                return None

        from visualization.charts import chart_generator

        price_chart = chart_generator.generate_replay_price_chart(recording.price_history)
        timeline_chart = chart_generator.generate_replay_timeline_chart(
            [e.to_dict() for e in recording.events]
        )
        sentiment_chart = chart_generator.generate_replay_sentiment_chart(recording.sentiment_history)

        analysis = self._analyzer.analyze_recording(recording)

        return {
            "negotiation_id": negotiation_id,
            "product_name": recording.product_name,
            "buyer_name": recording.buyer_name,
            "seller_name": recording.seller_name,
            "outcome": recording.outcome,
            "final_price": recording.final_price,
            "total_rounds": recording.get_round_count(),
            "total_events": len(recording.events),
            "duration_seconds": recording.get_duration_seconds(),
            "round_details": recording.get_full_round_history(),
            "charts": {
                "price_convergence": price_chart,
                "event_timeline": timeline_chart,
                "sentiment_flow": sentiment_chart
            },
            "analysis": analysis
        }


negotiation_replay_manager = NegotiationReplayManager()
