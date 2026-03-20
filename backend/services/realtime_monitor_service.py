"""
Background camera monitoring service.

For live camera sources we keep a backend worker running independently from any
single WebSocket connection. This lets detection continue after the page closes
and allows later viewers to reattach to the same processed stream.
"""

import base64
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional

import cv2

from config import WS_JPEG_QUALITY, WS_TARGET_FPS
from database import SessionLocal
from models.detection import DetectionRecord
from models.feeding import FeedingSession
from services.detection_service import DetectionService, annotate_frame, build_status_text
from services.feeding_tracker import FeedingTracker


class CameraMonitorWorker:
    def __init__(self, source: str):
        self.source = source
        self.camera_id = int(source)
        self.camera_open_target = source
        self.stop_event = threading.Event()
        self.ready_event = threading.Event()
        self.lock = threading.Lock()
        self.thread = threading.Thread(
            target=self._run,
            name=f"camera-monitor-{source}",
            daemon=True,
        )

        self.running = False
        self.last_error: Optional[str] = None
        self.video_fps = 25.0
        self.total_frames = -1
        self.is_live = True

        self.latest_payload: Optional[dict] = None
        self.frame_version = 0
        self.frame_idx = 0

        self._detection_batch = []
        self._pending_detection_row: Optional[dict] = None
        self._last_detection_flush_monotonic = time.monotonic()
        self._tracker: Optional[FeedingTracker] = None
        self._persisted_session_ids = []
        self._last_session_signature = None

    def start(self):
        if not self.thread.is_alive():
            self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread.is_alive():
            self.thread.join(timeout=3)

    def wait_until_ready(self, timeout: float = 5.0) -> bool:
        return self.ready_event.wait(timeout=timeout)

    def get_info(self) -> dict:
        return {
            "type": "info",
            "video_fps": round(self.video_fps or 0, 2),
            "total_frames": self.total_frames,
            "is_live": self.is_live,
            "source": self.source,
            "open_target": self.camera_open_target,
        }

    def get_snapshot(self) -> Optional[dict]:
        with self.lock:
            return dict(self.latest_payload) if self.latest_payload else None

    def _run(self):
        cap = None
        detector = None
        encode_params = [cv2.IMWRITE_JPEG_QUALITY, WS_JPEG_QUALITY]
        target_interval = 1.0 / max(WS_TARGET_FPS, 1)
        last_loop_time = time.monotonic()

        try:
            cap = self._open_camera_capture()
            if cap is None or not cap.isOpened():
                self.last_error = f"无法打开摄像头: {self.camera_id}"
                return

            self.video_fps = cap.get(cv2.CAP_PROP_FPS)
            if self.video_fps <= 1e-3:
                self.video_fps = 25.0

            detector = DetectionService.get_instance()
            self._tracker = FeedingTracker(fps=self.video_fps)
            self.running = True
            self.ready_event.set()

            while not self.stop_event.is_set():
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.1)
                    continue

                loop_start = time.monotonic()
                now = datetime.now()

                detections, primary_detection = detector.detect_frame(frame)
                self._tracker.process_frame(
                    self.frame_idx,
                    [primary_detection] if primary_detection else [],
                    frame_time=now,
                )
                feeding_status = self._tracker.get_status()

                if primary_detection:
                    self._buffer_detection(primary_detection, now)
                else:
                    self._flush_pending_detection()

                self._sync_closed_sessions()

                annotated = annotate_frame(
                    frame,
                    primary_detection=primary_detection,
                    status_text=build_status_text(feeding_status),
                )
                ok_enc, jpeg_buf = cv2.imencode(".jpg", annotated, encode_params)
                if ok_enc:
                    b64_str = base64.b64encode(jpeg_buf.tobytes()).decode("ascii")
                    payload = {
                        "type": "frame",
                        "timestamp": now.isoformat(),
                        "frame_index": self.frame_idx,
                        "fps": round(1.0 / max(loop_start - last_loop_time, 0.001), 1),
                        "image": f"data:image/jpeg;base64,{b64_str}",
                        "detections": [primary_detection] if primary_detection else [],
                        "feeding_status": feeding_status,
                        "video_fps": round(self.video_fps, 2),
                        "total_frames": self.total_frames,
                        "is_live": self.is_live,
                        "source": self.source,
                        "version": self.frame_version + 1,
                    }
                    with self.lock:
                        self.frame_version += 1
                        payload["version"] = self.frame_version
                        self.latest_payload = payload

                self.frame_idx += 1
                last_loop_time = loop_start
                self._flush_detection_batch_if_needed(force=False)

                elapsed = time.monotonic() - loop_start
                sleep_time = target_interval - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)

        except Exception as exc:
            self.last_error = str(exc)
        finally:
            self.running = False
            self.ready_event.set()
            if self._tracker is not None:
                self._tracker.finalize()
                self._sync_closed_sessions()
            self._flush_detection_batch_if_needed(force=True)
            if cap is not None:
                cap.release()

    def _camera_candidates(self):
        candidates = []
        video_device = Path(f"/dev/video{self.camera_id}")
        if video_device.exists():
            candidates.append((str(video_device), str(video_device)))
        candidates.append((self.camera_id, str(self.camera_id)))
        return candidates

    def _open_camera_capture(self):
        attempted = []
        for target, label in self._camera_candidates():
            attempted.append(label)
            cap = cv2.VideoCapture(target)
            if cap.isOpened():
                self.camera_open_target = label
                self.last_error = None
                return cap
            cap.release()

        self.last_error = f"无法打开摄像头 {self.camera_id}，已尝试: {', '.join(attempted)}"
        return None

    def _buffer_detection(self, detection: dict, frame_time: datetime):
        frame_duration = round(1.0 / self.video_fps, 4)
        start_time = frame_time
        end_time = frame_time + timedelta(seconds=frame_duration)
        confidence = float(detection["confidence"])

        if (
            self._pending_detection_row
            and self._pending_detection_row["food_class"] == detection["class"]
        ):
            previous_end = self._pending_detection_row["end_time"]
            max_gap = timedelta(seconds=frame_duration * 2)
            if start_time - previous_end <= max_gap:
                previous_frames = self._pending_detection_row["frame_count"]
                total_frames = previous_frames + 1
                previous_conf = self._pending_detection_row["avg_confidence"] or 0.0
                self._pending_detection_row["end_time"] = end_time
                self._pending_detection_row["duration_seconds"] = round(
                    (
                        self._pending_detection_row["end_time"]
                        - self._pending_detection_row["start_time"]
                    ).total_seconds(),
                    4,
                )
                self._pending_detection_row["avg_confidence"] = round(
                    ((previous_conf * previous_frames) + confidence) / total_frames,
                    4,
                )
                self._pending_detection_row["frame_count"] = total_frames
                if total_frames >= 200:
                    self._flush_pending_detection()
                return

        self._flush_pending_detection()
        self._pending_detection_row = {
            "source_type": "realtime",
            "source_id": self.camera_id,
            "food_class": detection["class"],
            "start_time": start_time,
            "end_time": end_time,
            "duration_seconds": frame_duration,
            "avg_confidence": confidence,
            "frame_count": 1,
        }

    def _flush_pending_detection(self):
        if not self._pending_detection_row:
            return
        self._detection_batch.append(self._pending_detection_row)
        self._pending_detection_row = None

    def _flush_detection_batch_if_needed(self, force: bool):
        if force:
            self._flush_pending_detection()
        if not self._detection_batch:
            return
        if (
            not force
            and len(self._detection_batch) < 20
            and time.monotonic() - self._last_detection_flush_monotonic < 15
        ):
            return

        rows = list(self._detection_batch)
        self._detection_batch.clear()

        db = SessionLocal()
        try:
            db.bulk_insert_mappings(DetectionRecord, rows)
            db.commit()
            self._last_detection_flush_monotonic = time.monotonic()
        finally:
            db.close()

    def _sync_closed_sessions(self):
        if self._tracker is None or not self._tracker.sessions:
            return

        needs_insert = len(self._persisted_session_ids) < len(self._tracker.sessions)
        last_record = self._tracker.sessions[-1]
        last_signature = (
            last_record.food_class,
            last_record.start_time,
            last_record.end_time,
            last_record.duration_seconds,
            last_record.frame_count,
        )
        needs_update = (
            bool(self._persisted_session_ids)
            and last_signature != self._last_session_signature
        )
        if not needs_insert and not needs_update:
            return

        db = SessionLocal()
        try:
            while len(self._persisted_session_ids) < len(self._tracker.sessions):
                record = self._tracker.sessions[len(self._persisted_session_ids)]
                row = FeedingSession(
                    food_class=record.food_class,
                    start_time=record.start_time,
                    end_time=record.end_time,
                    duration_seconds=record.duration_seconds,
                    source_type="realtime",
                    source_id=self.camera_id,
                )
                db.add(row)
                db.commit()
                db.refresh(row)
                self._persisted_session_ids.append(row.id)

            if self._persisted_session_ids:
                last_idx = len(self._persisted_session_ids) - 1
                record = self._tracker.sessions[last_idx]
                if last_signature != self._last_session_signature:
                    row = (
                        db.query(FeedingSession)
                        .filter(FeedingSession.id == self._persisted_session_ids[last_idx])
                        .first()
                    )
                    if row is not None:
                        row.food_class = record.food_class
                        row.start_time = record.start_time
                        row.end_time = record.end_time
                        row.duration_seconds = record.duration_seconds
                        row.source_id = self.camera_id
                        db.commit()
                    self._last_session_signature = last_signature
        finally:
            db.close()


class RealtimeMonitorManager:
    def __init__(self):
        self._workers: Dict[str, CameraMonitorWorker] = {}
        self._lock = threading.Lock()

    def ensure_camera_worker(self, source: str) -> CameraMonitorWorker:
        with self._lock:
            worker = self._workers.get(source)
            if worker and worker.running:
                return worker

            worker = CameraMonitorWorker(source)
            self._workers[source] = worker
            worker.start()
            return worker

    def stop_camera_worker(self, source: str):
        with self._lock:
            worker = self._workers.pop(source, None)
        if worker:
            worker.stop()

    def get_worker(self, source: str) -> Optional[CameraMonitorWorker]:
        with self._lock:
            worker = self._workers.get(source)
            if worker and worker.running:
                return worker
            return worker

    def get_status(self) -> dict:
        with self._lock:
            active_sources = [
                source
                for source, worker in self._workers.items()
                if worker.running
            ]
        return {
            "active_workers": len(active_sources),
            "sources": active_sources,
        }

    def shutdown(self):
        with self._lock:
            workers = list(self._workers.items())
            self._workers.clear()
        for _, worker in workers:
            worker.stop()


monitor_manager = RealtimeMonitorManager()
