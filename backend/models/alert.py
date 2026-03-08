from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, Enum, Index
from sqlalchemy.sql import func
from database import Base


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    alert_type = Column(
        Enum(
            "no_eating_long",
            "eating_duration_abnormal",
            "waste_too_much",
            "stock_low",
            "video_gap",
            "feeding_reminder",
            name="alert_type",
        ),
        nullable=False,
    )
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    triggered_at = Column(DateTime, server_default=func.now())
    acknowledged_at = Column(DateTime, nullable=True)

    __table_args__ = (Index("idx_alert_unread", "is_read", "triggered_at"),)
