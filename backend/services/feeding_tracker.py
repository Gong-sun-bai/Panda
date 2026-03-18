"""
FeedingTracker — sliding-window feeding state analysis.

Design goals:
  - Duration is always computed from frame indices, not wall-clock time.
  - Per-frame food classification is separated from temporal feeding state.
  - A stable food state is inferred from recent history, so brief misses or
    misclassifications do not immediately interrupt feeding.
"""

from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Deque, List, Optional

from config import (
    FEEDING_HISTORY_SECONDS,
    FEEDING_START_SECONDS,
    FEEDING_START_RATIO,
    FEEDING_SWITCH_RATIO,
    FEEDING_STOP_RATIO,
    FEEDING_MIN_DETECTED_RATIO,
    FEEDING_MIN_DURATION,
)


@dataclass
class FeedingRecord:
    food_class: str
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    avg_confidence: float = 0.0
    frame_count: int = 0


@dataclass
class FrameObservation:
    frame_idx: int
    frame_time: datetime
    food_class: Optional[str]
    confidence: float = 0.0


class FeedingTracker:
    """
    Sliding-window feeding tracker.

    The tracker works in two layers:
      1. Detection layer: keep only the highest-confidence detection per frame.
      2. State layer: use a recent history window to stabilize the eating food.
    """

    def __init__(self, fps: float = 25.0):
        self.fps = max(fps, 1e-3)
        self.window_frames = max(int(FEEDING_HISTORY_SECONDS * self.fps), 1)
        self.start_min_frames = max(int(FEEDING_START_SECONDS * self.fps), 1)
        self.merge_gap_seconds = FEEDING_HISTORY_SECONDS * 2
        self.start_ratio = FEEDING_START_RATIO
        self.switch_ratio = FEEDING_SWITCH_RATIO
        self.stop_ratio = FEEDING_STOP_RATIO
        self.min_detected_ratio = FEEDING_MIN_DETECTED_RATIO
        self.min_duration = FEEDING_MIN_DURATION

        self.history: Deque[FrameObservation] = deque(maxlen=self.window_frames)
        self.sessions: List[FeedingRecord] = []
        self.today_totals: dict = {}

        self.state = "IDLE"
        self.current_food: Optional[str] = None
        self.candidate_food: Optional[str] = None

        self.current_start_frame: Optional[int] = None
        self.current_start_time: Optional[datetime] = None
        self.current_conf_sum = 0.0
        self.current_conf_count = 0
        self.current_last_counted_frame = -1

        self.last_frame_idx = -1
        self.last_frame_time: Optional[datetime] = None
        self.base_time: Optional[datetime] = None

    def process_frame(
        self,
        frame_idx: int,
        detections: list,
        frame_time: Optional[datetime] = None,
    ):
        primary = self._get_primary_detection(detections)
        resolved_time = self._resolve_frame_time(frame_idx, frame_time)
        observation = FrameObservation(
            frame_idx=frame_idx,
            frame_time=resolved_time,
            food_class=primary["class"] if primary else None,
            confidence=primary["confidence"] if primary else 0.0,
        )

        self.history.append(observation)
        self.last_frame_idx = frame_idx
        self.last_frame_time = resolved_time

        summary = self._summarize_history()

        if self.current_food:
            self._update_active_state(summary, observation)
        else:
            self._update_idle_state(summary)

        self._append_current_confidence(primary, frame_idx)

    def finalize(self) -> List[FeedingRecord]:
        """Call when video/stream ends to close any open session safely."""
        if self.current_food and self.last_frame_idx >= 0 and self.last_frame_time:
            self._close_current_session(self.last_frame_idx, self.last_frame_time)

        self._set_idle_state(None)
        return self.sessions

    def get_status(self) -> dict:
        """Return current stabilized feeding status for UI and overlays."""
        duration_so_far = round(self._current_session_duration(), 1)
        summary = dict(self.today_totals)
        if self.current_food:
            summary[self.current_food] = summary.get(self.current_food, 0.0) + duration_so_far

        display_food = self.current_food or self.candidate_food
        return {
            "state": self.state,
            "current_food": self.current_food,
            "candidate_food": self.candidate_food,
            "display_food": display_food,
            "duration_so_far": duration_so_far,
            "today_summary": [
                {"food": food, "total_seconds": round(total_seconds, 1)}
                for food, total_seconds in summary.items()
            ],
        }

    def _resolve_frame_time(
        self,
        frame_idx: int,
        frame_time: Optional[datetime],
    ) -> datetime:
        if frame_time is not None:
            if self.base_time is None:
                self.base_time = frame_time - timedelta(seconds=frame_idx / self.fps)
            return frame_time

        if self.base_time is None:
            self.base_time = datetime.now() - timedelta(seconds=frame_idx / self.fps)
        return self.base_time + timedelta(seconds=frame_idx / self.fps)

    def _update_idle_state(self, summary: dict):
        dominant_food = summary["dominant_food"]
        if (
            dominant_food
            and summary["window_size"] >= self.start_min_frames
            and summary["dominant_ratio"] >= self.start_ratio
            and summary["detected_ratio"] >= self.min_detected_ratio
        ):
            start_obs = self._find_earliest_observation(dominant_food)
            if start_obs is not None:
                self._start_session(dominant_food, start_obs)
                return

        if dominant_food:
            self.state = "CONFIRMING"
            self.candidate_food = dominant_food
        else:
            self._set_idle_state(None)

    def _update_active_state(self, summary: dict, observation: FrameObservation):
        dominant_food = summary["dominant_food"]

        if summary["none_ratio"] >= self.stop_ratio:
            self._close_current_session(observation.frame_idx, observation.frame_time)
            self._set_idle_state(None)
            return

        if (
            dominant_food
            and dominant_food != self.current_food
            and summary["food_ratios"].get(dominant_food, 0.0) >= self.switch_ratio
        ):
            switch_obs = self._find_earliest_observation(dominant_food)
            if switch_obs is not None:
                end_frame = max((self.current_start_frame or 0), switch_obs.frame_idx - 1)
                end_time = self._frame_time_before(switch_obs.frame_idx)
                if end_time is None:
                    end_time = switch_obs.frame_time - timedelta(seconds=1 / self.fps)
                self._close_current_session(end_frame, end_time)
                self._start_session(dominant_food, switch_obs)
                return

        self.state = "EATING"
        self.candidate_food = None

    def _start_session(self, food_class: str, start_obs: FrameObservation):
        self.state = "EATING"
        self.current_food = food_class
        self.candidate_food = None
        self.current_start_frame = start_obs.frame_idx
        self.current_start_time = start_obs.frame_time
        self.current_conf_sum = 0.0
        self.current_conf_count = 0

        for obs in self.history:
            if obs.frame_idx >= start_obs.frame_idx and obs.food_class == food_class:
                self.current_conf_sum += obs.confidence
                self.current_conf_count += 1

        self.current_last_counted_frame = self.history[-1].frame_idx if self.history else start_obs.frame_idx

    def _close_current_session(self, end_frame: int, end_time: datetime):
        if (
            not self.current_food
            or self.current_start_frame is None
            or self.current_start_time is None
        ):
            self._clear_current_session()
            return

        end_frame = max(end_frame, self.current_start_frame)
        duration_seconds = round((end_frame - self.current_start_frame + 1) / self.fps, 1)
        if end_time < self.current_start_time:
            end_time = self.current_start_time + timedelta(seconds=duration_seconds)

        if duration_seconds >= self.min_duration:
            record = FeedingRecord(
                food_class=self.current_food,
                start_time=self.current_start_time,
                end_time=end_time,
                duration_seconds=duration_seconds,
                avg_confidence=round(
                    self.current_conf_sum / max(self.current_conf_count, 1),
                    4,
                ),
                frame_count=end_frame - self.current_start_frame + 1,
            )
            self._store_session(record)

        self._clear_current_session()

    def _set_idle_state(self, candidate_food: Optional[str]):
        self.state = "CONFIRMING" if candidate_food else "IDLE"
        self.candidate_food = candidate_food
        self.current_food = None

    def _clear_current_session(self):
        self.current_food = None
        self.current_start_frame = None
        self.current_start_time = None
        self.current_conf_sum = 0.0
        self.current_conf_count = 0
        self.current_last_counted_frame = -1

    def _append_current_confidence(self, primary: Optional[dict], frame_idx: int):
        if (
            not self.current_food
            or primary is None
            or primary["class"] != self.current_food
            or frame_idx <= self.current_last_counted_frame
        ):
            return

        self.current_conf_sum += primary["confidence"]
        self.current_conf_count += 1
        self.current_last_counted_frame = frame_idx

    def _current_session_duration(self) -> float:
        if self.current_start_frame is None or self.last_frame_idx < self.current_start_frame:
            return 0.0
        return (self.last_frame_idx - self.current_start_frame + 1) / self.fps

    def _frame_time_before(self, frame_idx: int) -> Optional[datetime]:
        previous = None
        for obs in self.history:
            if obs.frame_idx < frame_idx:
                previous = obs.frame_time
        return previous

    def _store_session(self, record: FeedingRecord):
        if self.sessions:
            previous = self.sessions[-1]
            gap_seconds = (record.start_time - previous.end_time).total_seconds()
            if (
                previous.food_class == record.food_class
                and gap_seconds <= self.merge_gap_seconds
            ):
                old_duration = previous.duration_seconds
                total_frames = previous.frame_count + record.frame_count
                if total_frames > 0:
                    previous.avg_confidence = round(
                        (
                            previous.avg_confidence * previous.frame_count
                            + record.avg_confidence * record.frame_count
                        )
                        / total_frames,
                        4,
                    )
                previous.end_time = max(previous.end_time, record.end_time)
                previous.duration_seconds = round(
                    max(
                        (previous.end_time - previous.start_time).total_seconds(),
                        previous.duration_seconds + record.duration_seconds,
                    ),
                    1,
                )
                previous.frame_count = total_frames
                self.today_totals[previous.food_class] = (
                    self.today_totals.get(previous.food_class, 0.0)
                    + previous.duration_seconds
                    - old_duration
                )
                return

        self.sessions.append(record)
        self.today_totals[record.food_class] = (
            self.today_totals.get(record.food_class, 0.0)
            + record.duration_seconds
        )

    def _find_earliest_observation(self, food_class: str) -> Optional[FrameObservation]:
        for obs in self.history:
            if obs.food_class == food_class:
                return obs
        return None

    def _summarize_history(self) -> dict:
        food_counts = Counter(
            obs.food_class for obs in self.history if obs.food_class is not None
        )
        window_size = len(self.history)
        detected_frames = sum(food_counts.values())
        dominant_food = None
        dominant_count = 0

        if food_counts:
            dominant_food, dominant_count = max(food_counts.items(), key=lambda item: item[1])

        food_ratios = {
            food: count / max(window_size, 1)
            for food, count in food_counts.items()
        }

        return {
            "window_size": window_size,
            "dominant_food": dominant_food,
            "dominant_ratio": dominant_count / max(window_size, 1),
            "detected_ratio": detected_frames / max(window_size, 1),
            "none_ratio": (window_size - detected_frames) / max(window_size, 1),
            "food_ratios": food_ratios,
        }

    @staticmethod
    def _get_primary_detection(detections: list) -> Optional[dict]:
        if not detections:
            return None
        return max(detections, key=lambda item: item["confidence"])
