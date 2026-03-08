from sqlalchemy import Column, Integer, String, Float, DateTime, Enum, Index
from sqlalchemy.sql import func
from database import Base


class DetectionRecord(Base):
    __tablename__ = "detection_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_type = Column(Enum("upload", "realtime", name="source_type"), nullable=False)
    source_id = Column(Integer, nullable=True)
    food_class = Column(String(50), nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    duration_seconds = Column(Float, nullable=False)
    avg_confidence = Column(Float, nullable=True)
    frame_count = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_det_date", "start_time"),
        Index("idx_det_food", "food_class"),
    )
