"""
Video router — upload, task management, progress tracking.
"""

import os
import shutil
from functools import partial
from datetime import date, time, datetime
from typing import Optional, List

from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from config import (
    UPLOAD_DIR,
    RESULT_DIR,
    DEFAULT_MODEL_PATH,
    DATABASE_URL,
    FOOD_LABELS_CN,
)
from database import get_db
from models.feeding import FeedingSession
from models.video_task import VideoTask
from services.video_processor import (
    build_result_video_url,
    ensure_browser_playable_result,
    get_result_video_mime_type,
    mark_task_failed,
    process_video_task,
)

router = APIRouter()


# ── Schemas ───────────────────────────────────────────────────────────────────
class TaskOut(BaseModel):
    id: int
    filename: str
    file_size_mb: Optional[float]
    target_date: Optional[date]
    time_range_start: Optional[time]
    time_range_end: Optional[time]
    status: str
    progress: int
    total_frames: Optional[int]
    processed_frames: int
    error_message: Optional[str]
    result_video_path: Optional[str]
    result_video_url: Optional[str]
    result_video_mime_type: Optional[str]
    created_at: Optional[datetime]
    finished_at: Optional[datetime]

    class Config:
        from_attributes = True


class TaskStatusOut(BaseModel):
    id: int
    status: str
    progress: int
    processed_frames: int
    total_frames: Optional[int]
    error_message: Optional[str] = None


class TaskFoodSummaryItem(BaseModel):
    food_class: str
    food_label: str
    total_seconds: float
    session_count: int
    first_start_time: Optional[datetime]
    last_end_time: Optional[datetime]


class TaskResultOut(BaseModel):
    task_id: int
    filename: str
    result_video_url: Optional[str]
    result_video_mime_type: Optional[str]
    total_food_types: int
    total_sessions: int
    total_seconds: float
    food_summary: List[TaskFoodSummaryItem]


def serialize_task(task: VideoTask):
    return TaskOut(
        id=task.id,
        filename=task.filename,
        file_size_mb=task.file_size_mb,
        target_date=task.target_date,
        time_range_start=task.time_range_start,
        time_range_end=task.time_range_end,
        status=task.status,
        progress=task.progress,
        total_frames=task.total_frames,
        processed_frames=task.processed_frames or 0,
        error_message=task.error_message,
        result_video_path=task.result_video_path,
        result_video_url=build_result_video_url(task.result_video_path, RESULT_DIR),
        result_video_mime_type=get_result_video_mime_type(task.result_video_path),
        created_at=task.created_at,
        finished_at=task.finished_at,
    )


def ensure_task_result_media(task: VideoTask, db: Session):
    if not task.result_video_path:
        return None, None

    original_path = task.result_video_path
    try:
        playable_path = ensure_browser_playable_result(original_path)
    except FileNotFoundError:
        return None, None
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc

    if playable_path != original_path:
        task.result_video_path = playable_path
        db.add(task)
        db.commit()
        db.refresh(task)
        if os.path.exists(original_path):
            os.remove(original_path)

    return (
        build_result_video_url(playable_path, RESULT_DIR),
        get_result_video_mime_type(playable_path),
    )


# ── Upload endpoint ───────────────────────────────────────────────────────────
@router.post("/upload", response_model=TaskOut)
async def upload_video(
    request: Request,
    file: UploadFile = File(...),
    target_date: Optional[str] = Form(None),
    time_range_start: Optional[str] = Form(None),
    time_range_end: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """Upload a video file and start detection task."""
    # Validate file type
    allowed = {".mp4", ".avi", ".mov", ".mkv", ".wmv", ".flv", ".m4v"}
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in allowed:
        raise HTTPException(400, f"不支持的视频格式: {ext}")

    # Save uploaded file
    save_dir = UPLOAD_DIR / datetime.now().strftime("%Y%m%d")
    save_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%H%M%S")
    safe_name = f"{timestamp}_{file.filename}"
    file_path = save_dir / safe_name

    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    file_size = os.path.getsize(file_path) / (1024 * 1024)  # MB

    # Parse dates
    td = None
    trs = None
    tre = None
    if target_date:
        try:
            td = date.fromisoformat(target_date)
        except ValueError:
            pass
    if time_range_start:
        try:
            trs = time.fromisoformat(time_range_start)
        except ValueError:
            pass
    if time_range_end:
        try:
            tre = time.fromisoformat(time_range_end)
        except ValueError:
            pass

    # Create DB record
    task = VideoTask(
        filename=file.filename,
        file_path=str(file_path),
        file_size_mb=round(file_size, 2),
        target_date=td,
        time_range_start=trs,
        time_range_end=tre,
        status="pending",
        progress=0,
        model_path=DEFAULT_MODEL_PATH,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit to process pool
    pool = request.app.state.process_pool
    futures = request.app.state.video_task_futures
    try:
        future = pool.submit(
            process_video_task,
            task.id,
            str(file_path),
            DEFAULT_MODEL_PATH,
            DATABASE_URL,
            str(RESULT_DIR),
            target_date,
            time_range_start,
        )
    except Exception as exc:
        mark_task_failed(task.id, DATABASE_URL, f"提交视频处理任务失败: {exc}")
        raise HTTPException(500, f"提交视频处理任务失败: {exc}") from exc

    futures[task.id] = future
    future.add_done_callback(
        partial(request.app.state.video_task_future_handler, task.id)
    )

    return serialize_task(task)


# ── Task list ─────────────────────────────────────────────────────────────────
@router.get("/tasks", response_model=List[TaskOut])
async def list_tasks(
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
):
    offset = (page - 1) * page_size
    tasks = (
        db.query(VideoTask)
        .order_by(VideoTask.id.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )
    return [serialize_task(task) for task in tasks]


# ── Task detail ───────────────────────────────────────────────────────────────
@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(VideoTask).filter(VideoTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "任务不存在")
    return serialize_task(task)


# ── Lightweight status (for polling) ──────────────────────────────────────────
@router.get("/tasks/{task_id}/status", response_model=TaskStatusOut)
async def get_task_status(task_id: int, db: Session = Depends(get_db)):
    task = db.query(VideoTask).filter(VideoTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "任务不存在")
    return TaskStatusOut(
        id=task.id,
        status=task.status,
        progress=task.progress,
        processed_frames=task.processed_frames or 0,
        total_frames=task.total_frames,
        error_message=task.error_message,
    )


# ── Result video ──────────────────────────────────────────────────────────────
@router.get("/tasks/{task_id}/result-video")
async def get_result_video(task_id: int, db: Session = Depends(get_db)):
    task = db.query(VideoTask).filter(VideoTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.status != "done" or not task.result_video_path:
        raise HTTPException(400, "任务尚未完成或无结果视频")
    _, mime_type = ensure_task_result_media(task, db)
    if not os.path.exists(task.result_video_path):
        raise HTTPException(404, "结果视频文件不存在")
    return FileResponse(
        task.result_video_path,
        media_type=mime_type or "application/octet-stream",
    )


@router.get("/tasks/{task_id}/result", response_model=TaskResultOut)
async def get_task_result(task_id: int, db: Session = Depends(get_db)):
    task = db.query(VideoTask).filter(VideoTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.status != "done" or not task.result_video_path:
        raise HTTPException(400, "任务尚未完成或无结果视频")

    result_video_url, mime_type = ensure_task_result_media(task, db)
    if not result_video_url:
        raise HTTPException(404, "结果视频文件不存在")

    rows = (
        db.query(
            FeedingSession.food_class,
            func.sum(FeedingSession.duration_seconds).label("total_seconds"),
            func.count(FeedingSession.id).label("session_count"),
            func.min(FeedingSession.start_time).label("first_start_time"),
            func.max(FeedingSession.end_time).label("last_end_time"),
        )
        .filter(FeedingSession.source_type == "upload")
        .filter(FeedingSession.source_id == task_id)
        .group_by(FeedingSession.food_class)
        .order_by(func.sum(FeedingSession.duration_seconds).desc())
        .all()
    )

    summary = [
        TaskFoodSummaryItem(
            food_class=row.food_class,
            food_label=FOOD_LABELS_CN.get(row.food_class, row.food_class),
            total_seconds=round(row.total_seconds or 0, 1),
            session_count=row.session_count,
            first_start_time=row.first_start_time,
            last_end_time=row.last_end_time,
        )
        for row in rows
    ]

    return TaskResultOut(
        task_id=task.id,
        filename=task.filename,
        result_video_url=result_video_url,
        result_video_mime_type=mime_type,
        total_food_types=len(summary),
        total_sessions=sum(item.session_count for item in summary),
        total_seconds=round(sum(item.total_seconds for item in summary), 1),
        food_summary=summary,
    )


# ── Delete task ───────────────────────────────────────────────────────────────
@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(VideoTask).filter(VideoTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "任务不存在")
    # Clean up files
    if task.file_path and os.path.exists(task.file_path):
        os.remove(task.file_path)
    if task.result_video_path and os.path.exists(task.result_video_path):
        os.remove(task.result_video_path)
    db.delete(task)
    db.commit()
    return {"message": "任务已删除"}
