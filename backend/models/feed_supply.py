from sqlalchemy import Column, Integer, String, Float, Date, DateTime, Text, Index
from sqlalchemy.sql import func
from database import Base


class FeedSupply(Base):
    __tablename__ = "feed_supply"

    id = Column(Integer, primary_key=True, autoincrement=True)
    supply_date = Column(Date, nullable=False)
    food_class = Column(String(50), nullable=False)
    operation_type = Column(String(20), nullable=False, default="feeding")
    quantity_kg = Column(Float, nullable=False)
    waste_kg = Column(Float, default=0)
    operator_name = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (Index("idx_supply_date", "supply_date"),)
