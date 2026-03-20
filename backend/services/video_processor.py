"""
Video processor — runs inside subprocess via ProcessPoolExecutor.

This module is imported in child processes. It loads its own YOLO model
and writes progress/results to the database directly.
"""

import sys
import time
import traceback
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

import cv2

# Ensure ultralytics is importable in subprocess
_ULTRA_ROOT = Path(__file__).resolve().parent.parent.parent / "ultralytics"
if _ULTRA_ROOT.exists() and str(_ULTRA_ROOT) not in sys.path:
    sys.path.insert(0, str(_ULTRA_ROOT))

RESULT_VIDEO_FORMATS = [
    {"fourcc": "avc1", "suffix": ".mp4", "mime_type": "video/mp4"},
    {"fourcc": "VP80", "suffix": ".webm", "mime_type": "video/webm"},
    {"fourcc": "VP90", "suffix": ".webm", "mime_type": "video/webm"},
    {"fourcc": "mp4v", "suffix": ".mp4", "mime_type": "video/mp4"},
]
WEBM_RESULT_FORMATS = [
    {"fourcc": "VP80", "suffix": ".webm", "mime_type": "video/webm"},
    {"fourcc": "VP90", "suffix": ".webm", "mime_type": "video/webm"},
]


def get_result_video_mime_type(video_path: Optional[str]) -> Optional[str]:
    if not video_path:
        return None

    suffix = Path(video_path).suffix.lower()
    return {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
    }.get(suffix, "application/octet-stream")


def build_result_video_url(video_path: Optional[str], result_dir: Path) -> Optional[str]:
    if not video_path:
        return None

    path = Path(video_path).resolve()
    try:
        relative = path.relative_to(result_dir.resolve())
    except ValueError:
        return None

    return f"/results/{relative.as_posix()}"


def _cleanup_partial_output(path: Path):
    if path.exists():
        path.unlink()


def create_compatible_writer(
    output_dir: Path,
    output_stem: str,
    fps: float,
    width: int,
    height: int,
    formats=None,
):
    formats = formats or RESULT_VIDEO_FORMATS

    for item in formats:
        output_path = output_dir / f"{output_stem}{item['suffix']}"
        writer = cv2.VideoWriter(
            str(output_path),
            cv2.VideoWriter_fourcc(*item["fourcc"]),
            fps,
            (width, height),
        )
        if writer.isOpened():
            return writer, str(output_path), item

        writer.release()
        _cleanup_partial_output(output_path)

    raise RuntimeError("无法创建兼容浏览器播放的结果视频")


def _header_contains(video_path: Path, marker: bytes) -> bool:
    with open(video_path, "rb") as f:
        return marker in f.read(512 * 1024)


def needs_browser_conversion(video_path: str) -> bool:
    path = Path(video_path)
    suffix = path.suffix.lower()

    if suffix == ".webm":
        return False
    if suffix != ".mp4":
        return True

    return _header_contains(path, b"mp4v")


def transcode_result_to_webm(video_path: str) -> str:
    source_path = Path(video_path)
    if not source_path.exists():
        raise FileNotFoundError(f"结果视频不存在: {video_path}")

    target_path = source_path.with_suffix(".webm")
    if target_path.exists() and target_path.stat().st_size > 0:
        return str(target_path)

    cap = cv2.VideoCapture(str(source_path))
    if not cap.isOpened():
        raise RuntimeError(f"无法读取结果视频: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 1e-3:
        fps = 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    writer = None
    try:
        writer, output_path, selected = create_compatible_writer(
            output_dir=target_path.parent,
            output_stem=target_path.stem,
            fps=fps,
            width=width,
            height=height,
            formats=WEBM_RESULT_FORMATS,
        )

        while True:
            ok, frame = cap.read()
            if not ok:
                break
            writer.write(frame)

        print(
            f"♻️ Converted legacy result to browser format: "
            f"{source_path.name} -> {Path(output_path).name} ({selected['fourcc']})"
        )
        return output_path
    except Exception:
        _cleanup_partial_output(target_path)
        raise
    finally:
        cap.release()
        if writer is not None:
            writer.release()


def ensure_browser_playable_result(video_path: Optional[str]) -> Optional[str]:
    if not video_path:
        return None

    if not needs_browser_conversion(video_path):
        return video_path

    return transcode_result_to_webm(video_path)


def mark_task_failed(task_id: int, db_url: str, message: str):
    from sqlalchemy import create_engine, text

    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            conn.execute(
                text(
                    "UPDATE video_tasks SET status='failed', error_message=:msg, "
                    "finished_at=NOW() WHERE id=:id"
                ),
                {"msg": message[:2000], "id": task_id},
            )
            conn.commit()
    finally:
        engine.dispose()


def reconcile_incomplete_tasks(db_url: str):
    from sqlalchemy import create_engine, text

    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            conn.execute(
                text(
                    "UPDATE video_tasks SET status='failed', "
                    "error_message='服务重启导致任务中断，请重新提交', finished_at=NOW() "
                    "WHERE status IN ('pending', 'processing')"
                )
            )
            conn.commit()
    finally:
        engine.dispose()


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
    from services.detection_service import (
        annotate_frame,
        build_status_text,
        parse_yolo_detections,
        predict_with_fallback,
        select_primary_detection,
    )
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
        mark_task_failed(task_id, db_url, msg)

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
        writer, out_path, selected_format = create_compatible_writer(
            output_dir=result_path,
            output_stem=f"task_{task_id}_result",
            fps=fps,
            width=width,
            height=height,
        )
        print(
            f"🎞️ Task {task_id} result writer: "
            f"{selected_format['fourcc']} -> {Path(out_path).name}"
        )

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
            results, active_device = predict_with_fallback(
                model,
                frame,
                device=yolo_device,
                conf=YOLO_CONF,
                iou=YOLO_IOU,
                imgsz=YOLO_IMGSZ,
            )
            if active_device != yolo_device:
                print(f"⚠️ Task {task_id} 切换推理设备: {yolo_device} -> {active_device}")
                yolo_device = active_device
            result = results[0]

            # Parse detections and keep only the highest-confidence box
            detections = parse_yolo_detections(result, model.names)
            primary_detection = select_primary_detection(detections)

            # Frame timestamp
            frame_time = base_time + timedelta(seconds=frame_idx / fps)

            # Update tracker
            tracker.process_frame(
                frame_idx,
                [primary_detection] if primary_detection else [],
                frame_time=frame_time,
            )
            feeding_status = tracker.get_status()

            # Buffer detection_records rows (batched DB write)
            if primary_detection:
                frame_end_time = frame_time + timedelta(seconds=1.0 / fps)
                frame_duration = round(1.0 / fps, 4)
                detection_batch.append(
                    {
                        "sid": task_id,
                        "fc": primary_detection["class"],
                        "st": frame_time,
                        "et": frame_end_time,
                        "ds": frame_duration,
                        "ac": float(primary_detection["confidence"]),
                        "fcnt": 1,
                    }
                )
                if len(detection_batch) >= 1000:
                    flush_detection_batch(detection_batch)
                    detection_batch.clear()

            # Write annotated frame
            annotated = annotate_frame(
                frame,
                primary_detection=primary_detection,
                status_text=build_status_text(feeding_status),
            )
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
        traceback.print_exc()
        update_error(str(e))
        raise
    finally:
        engine.dispose()
