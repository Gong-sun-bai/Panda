"""
FeedingTracker — State machine for feeding duration analysis.

Rules:
  - Continuous 3s detection → confirm feeding start
  - Continuous 3s absence   → confirm feeding end
  - Sessions < 5s discarded
  - Single food at a time (highest confidence wins)
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional

from config import FEEDING_CONFIRM_SECONDS, FEEDING_ABSENT_SECONDS, FEEDING_MIN_DURATION


@dataclass
class FeedingRecord:
    food_class: str
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    avg_confidence: float = 0.0
    frame_count: int = 0


class FeedingTracker:
    """
    Frame-by-frame state machine.

    States:
        IDLE        — no food detected recently
        CONFIRMING  — candidate food being confirmed (counting up to confirm_frames)
        EATING      — confirmed eating, tracking duration
    """

    def __init__(self, fps: float = 25.0):
        self.fps = fps
        self.confirm_frames = int(FEEDING_CONFIRM_SECONDS * fps)
        self.absent_frames = int(FEEDING_ABSENT_SECONDS * fps)
        self.min_duration = FEEDING_MIN_DURATION

        # State
        self.state = "IDLE"
        self.current_food: Optional[str] = None
        self.candidate_food: Optional[str] = None
        self.confirm_count = 0
        self.absent_count = 0
        self.eating_start_frame = 0
        self.eating_start_time: Optional[datetime] = None

        # Confidence tracking
        self._conf_sum = 0.0
        self._conf_count = 0

        # Output
        self.sessions: List[FeedingRecord] = []

        # Today summary (food_class → total_seconds)
        self.today_totals: dict = {}

    def process_frame(
        self,
        frame_idx: int,
        detections: list,
        frame_time: Optional[datetime] = None,
    ):
        """
        Process one frame's detections.

        Args:
            frame_idx: sequential frame number
            detections: list of dicts with 'class' and 'confidence'
            frame_time: real timestamp (for DB records); if None, estimated from frame_idx
        """
        best = self._get_dominant_food(detections)

        if self.state == "IDLE":
            if best:
                self.state = "CONFIRMING"
                self.candidate_food = best["class"]
                self.confirm_count = 1
                self._conf_sum = best["confidence"]
                self._conf_count = 1

        elif self.state == "CONFIRMING":
            if best and best["class"] == self.candidate_food:
                self.confirm_count += 1
                self._conf_sum += best["confidence"]
                self._conf_count += 1
                if self.confirm_count >= self.confirm_frames:
                    # Confirmed → transition to EATING
                    self.state = "EATING"
                    self.current_food = self.candidate_food
                    self.eating_start_frame = frame_idx - self.confirm_frames
                    if frame_time:
                        self.eating_start_time = frame_time - timedelta(
                            seconds=FEEDING_CONFIRM_SECONDS
                        )
                    else:
                        self.eating_start_time = None
                    self.absent_count = 0
            else:
                # Interrupted → reset
                self._reset_to_idle()

        elif self.state == "EATING":
            if best and best["class"] == self.current_food:
                self.absent_count = 0
                self._conf_sum += best["confidence"]
                self._conf_count += 1
            else:
                self.absent_count += 1
                if self.absent_count >= self.absent_frames:
                    # Feeding ended
                    end_frame = frame_idx - self.absent_frames
                    duration = (end_frame - self.eating_start_frame) / self.fps
                    if duration >= self.min_duration:
                        end_time = (
                            frame_time - timedelta(seconds=FEEDING_ABSENT_SECONDS)
                            if frame_time
                            else None
                        )
                        record = FeedingRecord(
                            food_class=self.current_food,
                            start_time=self.eating_start_time or datetime.now(),
                            end_time=end_time or datetime.now(),
                            duration_seconds=round(duration, 1),
                            avg_confidence=round(
                                self._conf_sum / max(self._conf_count, 1), 4
                            ),
                            frame_count=end_frame - self.eating_start_frame,
                        )
                        self.sessions.append(record)
                        # Update today totals
                        self.today_totals[record.food_class] = (
                            self.today_totals.get(record.food_class, 0.0)
                            + record.duration_seconds
                        )
                    self._reset_to_idle()

    def finalize(self) -> List[FeedingRecord]:
        """Call when video/stream ends to close any open session."""
        if self.state == "EATING" and self.current_food:
            # Close with what we have
            duration = self.absent_count > 0 and (self.absent_count / self.fps) or 0
            # Approximate: use last known info
            if self._conf_count > 0:
                record = FeedingRecord(
                    food_class=self.current_food,
                    start_time=self.eating_start_time or datetime.now(),
                    end_time=datetime.now(),
                    duration_seconds=round(
                        max(
                            (
                                datetime.now()
                                - (self.eating_start_time or datetime.now())
                            ).total_seconds(),
                            0,
                        ),
                        1,
                    ),
                    avg_confidence=round(self._conf_sum / self._conf_count, 4),
                    frame_count=self._conf_count,
                )
                if record.duration_seconds >= self.min_duration:
                    self.sessions.append(record)
                    self.today_totals[record.food_class] = (
                        self.today_totals.get(record.food_class, 0.0)
                        + record.duration_seconds
                    )
        self._reset_to_idle()
        return self.sessions

    def get_status(self) -> dict:
        """Return current state for WebSocket status message."""
        duration_so_far = 0.0
        if self.state == "EATING" and self.eating_start_time:
            duration_so_far = round(
                (datetime.now() - self.eating_start_time).total_seconds(), 1
            )
        return {
            "state": self.state,
            "current_food": self.current_food,
            "duration_so_far": duration_so_far,
            "today_summary": [
                {"food": k, "total_seconds": round(v, 1)}
                for k, v in self.today_totals.items()
            ],
        }

    def _reset_to_idle(self):
        self.state = "IDLE"
        self.current_food = None
        self.candidate_food = None
        self.confirm_count = 0
        self.absent_count = 0
        self._conf_sum = 0.0
        self._conf_count = 0

    @staticmethod
    def _get_dominant_food(detections: list) -> Optional[dict]:
        """Pick highest-confidence detection (single food rule)."""
        if not detections:
            return None
        return max(detections, key=lambda d: d["confidence"])
