from sqlalchemy import Column, Integer, String, Float, DateTime, Enum, Index
from sqlalchemy.sql import func
from database import Base


class FeedingSession(Base):
    __tablename__ = "feeding_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    food_class = Column(String(50), nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    duration_seconds = Column(Float, nullable=False)
    source_type = Column(
        Enum("upload", "realtime", name="feed_source_type"), nullable=False
    )
    source_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_feed_date", "start_time"),
        Index("idx_feed_food_date", "food_class", "start_time"),
    )
