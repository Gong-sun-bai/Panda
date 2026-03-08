from sqlalchemy import Column, Integer, String, Float, Date, Time, DateTime, Text, Enum
from sqlalchemy.sql import func
from database import Base


class VideoTask(Base):
    __tablename__ = "video_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size_mb = Column(Float)
    target_date = Column(Date, nullable=True)
    time_range_start = Column(Time, nullable=True)
    time_range_end = Column(Time, nullable=True)
    status = Column(
        Enum("pending", "processing", "done", "failed", name="task_status"),
        default="pending",
        nullable=False,
    )
    progress = Column(Integer, default=0)
    total_frames = Column(Integer, nullable=True)
    processed_frames = Column(Integer, default=0)
    model_path = Column(String(500), nullable=True)
    error_message = Column(Text, nullable=True)
    result_video_path = Column(String(500), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    finished_at = Column(DateTime, nullable=True)
