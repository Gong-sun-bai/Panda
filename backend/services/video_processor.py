"""
Video processor — runs inside subprocess via ProcessPoolExecutor.

This module is imported in child processes. It loads its own YOLO model
and writes progress/results to the database directly.
"""

import sys
import time
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

import cv2

# Ensure ultralytics is importable in subprocess
_ULTRA_ROOT = Path(__file__).resolve().parent.parent.parent / "ultralytics"
if _ULTRA_ROOT.exists() and str(_ULTRA_ROOT) not in sys.path:
    sys.path.insert(0, str(_ULTRA_ROOT))


def resolve_yolo_device(preferred: str) -> str:
    """Prefer CUDA when available, otherwise fall back to CPU."""
    try:
        import torch
    except Exception:
        return "cpu"

    if preferred in {"", "auto", None}:
        return "cuda:0" if torch.cuda.is_available() else "cpu"
    if preferred == "cpu":
        return "cpu"
    if preferred.isdigit() or preferred.startswith("cuda"):
        return preferred if torch.cuda.is_available() else "cpu"
    return preferred


def process_video_task(
    task_id: int,
    video_path: str,
    model_path: str,
    db_url: str,
    result_dir: str,
    target_date_str: Optional[str] = None,
    time_range_start_str: Optional[str] = None,
):
    """
    Entry point for video processing in a child process.

    Loads YOLO model, processes video frame-by-frame, tracks feeding,
    writes annotated output video, and saves results to DB.
    """
    from sqlalchemy import create_engine, text
    from ultralytics import YOLO

    # We import FeedingTracker here since child process needs its own copy
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from services.feeding_tracker import FeedingTracker
    from config import YOLO_CONF, YOLO_DEVICE, YOLO_IOU, YOLO_IMGSZ

    engine = create_engine(db_url)
    detection_batch = []

    def update_progress(progress, processed_frames=0, status="processing"):
        with engine.connect() as conn:
            conn.execute(
                text(
                    "UPDATE video_tasks SET progress=:p, processed_frames=:pf, "
                    "status=:s WHERE id=:id"
                ),
                {"p": progress, "pf": processed_frames, "s": status, "id": task_id},
            )
            conn.commit()

    def update_error(msg):
        with engine.connect() as conn:
            conn.execute(
                text(
                    "UPDATE video_tasks SET status='failed', error_message=:msg, "
                    "finished_at=NOW() WHERE id=:id"
                ),
                {"msg": msg, "id": task_id},
            )
            conn.commit()

    def flush_detection_batch(rows):
        if not rows:
            return
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO detection_records "
                    "(source_type, source_id, food_class, start_time, end_time, "
                    "duration_seconds, avg_confidence, frame_count) "
                    "VALUES ('upload', :sid, :fc, :st, :et, :ds, :ac, :fcnt)"
                ),
                rows,
            )
            conn.commit()

    try:
        update_progress(0, 0, "processing")

        # Load model
        yolo_device = resolve_yolo_device(YOLO_DEVICE)
        print(f"🚀 Task {task_id} inference device: {yolo_device}")
        model = YOLO(model_path)

        # Open video
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            update_error(f"无法打开视频文件: {video_path}")
            return

        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps <= 1e-3:
            fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        # Update total frames in DB
        with engine.connect() as conn:
            conn.execute(
                text("UPDATE video_tasks SET total_frames=:tf WHERE id=:id"),
                {"tf": total_frames, "id": task_id},
            )
            conn.commit()

        # Setup output video
        result_path = Path(result_dir)
        result_path.mkdir(parents=True, exist_ok=True)
        out_filename = f"task_{task_id}_result.mp4"
        out_path = str(result_path / out_filename)

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(out_path, fourcc, fps, (width, height))

        # Feeding tracker
        tracker = FeedingTracker(fps=fps)

        # Determine base time for frame timestamps
        if target_date_str and time_range_start_str:
            try:
                base_time = datetime.strptime(
                    f"{target_date_str} {time_range_start_str}", "%Y-%m-%d %H:%M:%S"
                )
            except ValueError:
                base_time = datetime.now()
        else:
            base_time = datetime.now()

        frame_idx = 0
        t0 = time.time()

        while True:
            ok, frame = cap.read()
            if not ok:
                break

            # YOLO inference
            results = model.predict(
                source=frame,
                imgsz=YOLO_IMGSZ,
                conf=YOLO_CONF,
                iou=YOLO_IOU,
                device=yolo_device,
                verbose=False,
            )
            result = results[0]

            # Parse detections
            detections = []
            boxes = result.boxes
            if boxes is not None and len(boxes) > 0:
                names = model.names
                for i in range(len(boxes)):
                    cls_id = int(boxes.cls[i].item())
                    detections.append(
                        {
                            "class": names.get(cls_id, str(cls_id)),
                            "class_id": cls_id,
                            "confidence": round(float(boxes.conf[i].item()), 4),
                        }
                    )

            # Frame timestamp
            frame_time = base_time + timedelta(seconds=frame_idx / fps)

            # Update tracker
            tracker.process_frame(frame_idx, detections, frame_time=frame_time)

            # Buffer detection_records rows (batched DB write)
            if detections:
                frame_end_time = frame_time + timedelta(seconds=1.0 / fps)
                frame_duration = round(1.0 / fps, 4)
                for det in detections:
                    detection_batch.append(
                        {
                            "sid": task_id,
                            "fc": det["class"],
                            "st": frame_time,
                            "et": frame_end_time,
                            "ds": frame_duration,
                            "ac": float(det["confidence"]),
                            "fcnt": 1,
                        }
                    )
                if len(detection_batch) >= 1000:
                    flush_detection_batch(detection_batch)
                    detection_batch.clear()

            # Write annotated frame
            annotated = result.plot(line_width=2)
            writer.write(annotated)

            frame_idx += 1

            # Update progress every 50 frames
            if frame_idx % 50 == 0:
                progress = min(int(frame_idx / max(total_frames, 1) * 100), 99)
                update_progress(progress, frame_idx)

        # Finalize
        cap.release()
        writer.release()

        sessions = tracker.finalize()

        # Flush any pending detection records
        if detection_batch:
            flush_detection_batch(detection_batch)
            detection_batch.clear()

        # Save feeding sessions to DB
        if sessions:
            with engine.connect() as conn:
                for s in sessions:
                    conn.execute(
                        text(
                            "INSERT INTO feeding_sessions "
                            "(food_class, start_time, end_time, duration_seconds, "
                            "source_type, source_id) "
                            "VALUES (:fc, :st, :et, :ds, 'upload', :sid)"
                        ),
                        {
                            "fc": s.food_class,
                            "st": s.start_time,
                            "et": s.end_time,
                            "ds": s.duration_seconds,
                            "sid": task_id,
                        },
                    )
                conn.commit()

        # Mark done
        with engine.connect() as conn:
            conn.execute(
                text(
                    "UPDATE video_tasks SET status='done', progress=100, "
                    "processed_frames=:pf, result_video_path=:rvp, "
                    "finished_at=NOW() WHERE id=:id"
                ),
                {"pf": frame_idx, "rvp": out_path, "id": task_id},
            )
            conn.commit()

        dt = time.time() - t0
        print(
            f"✅ Task {task_id} done: {frame_idx} frames in {dt:.1f}s "
            f"({frame_idx / dt:.1f} fps), {len(sessions)} feeding sessions"
        )

    except Exception as e:
        update_error(str(e))
        raise
