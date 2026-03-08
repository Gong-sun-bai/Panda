from sqlalchemy import Column, Integer, String, Float, DateTime
from sqlalchemy.sql import func
from database import Base


class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, autoincrement=True)
    food_class = Column(String(50), nullable=False, unique=True)
    current_stock_kg = Column(Float, nullable=False, default=0)
    low_threshold_kg = Column(Float, default=50)
    last_updated = Column(DateTime, server_default=func.now(), onupdate=func.now())
