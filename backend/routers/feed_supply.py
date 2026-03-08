"""
Feed supply router — CRUD for feeding records & inventory.
"""

from datetime import date, datetime
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models.feed_supply import FeedSupply
from models.inventory import Inventory

router = APIRouter()


# ── Schemas ───────────────────────────────────────────────────────────────────
class FeedSupplyCreate(BaseModel):
    supply_date: date
    food_class: str
    quantity_kg: float
    waste_kg: float = 0
    operator_name: Optional[str] = None
    notes: Optional[str] = None


class FeedSupplyOut(BaseModel):
    id: int
    supply_date: date
    food_class: str
    quantity_kg: float
    waste_kg: float
    operator_name: Optional[str]
    notes: Optional[str]
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


class InventoryOut(BaseModel):
    id: int
    food_class: str
    current_stock_kg: float
    low_threshold_kg: float

    class Config:
        from_attributes = True


# ── Feed supply CRUD ──────────────────────────────────────────────────────────
@router.get("/records", response_model=List[FeedSupplyOut])
async def list_records(
    supply_date: Optional[str] = None,
    food_class: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(FeedSupply)
    if supply_date:
        try:
            d = date.fromisoformat(supply_date)
            q = q.filter(FeedSupply.supply_date == d)
        except ValueError:
            pass
    if food_class:
        q = q.filter(FeedSupply.food_class == food_class)
    return q.order_by(FeedSupply.supply_date.desc()).limit(100).all()


@router.post("/records", response_model=FeedSupplyOut)
async def create_record(data: FeedSupplyCreate, db: Session = Depends(get_db)):
    record = FeedSupply(**data.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.put("/records/{record_id}", response_model=FeedSupplyOut)
async def update_record(
    record_id: int, data: FeedSupplyCreate, db: Session = Depends(get_db)
):
    record = db.query(FeedSupply).filter(FeedSupply.id == record_id).first()
    if not record:
        raise HTTPException(404, "记录不存在")
    for k, v in data.model_dump().items():
        setattr(record, k, v)
    db.commit()
    db.refresh(record)
    return record


@router.delete("/records/{record_id}")
async def delete_record(record_id: int, db: Session = Depends(get_db)):
    record = db.query(FeedSupply).filter(FeedSupply.id == record_id).first()
    if not record:
        raise HTTPException(404, "记录不存在")
    db.delete(record)
    db.commit()
    return {"message": "已删除"}


# ── Inventory ─────────────────────────────────────────────────────────────────
@router.get("/inventory", response_model=List[InventoryOut])
async def get_inventory(db: Session = Depends(get_db)):
    items = db.query(Inventory).all()
    return items


@router.put("/inventory/{food_class}", response_model=InventoryOut)
async def update_inventory(
    food_class: str,
    current_stock_kg: float,
    low_threshold_kg: float = 50,
    db: Session = Depends(get_db),
):
    item = db.query(Inventory).filter(Inventory.food_class == food_class).first()
    if not item:
        item = Inventory(
            food_class=food_class,
            current_stock_kg=current_stock_kg,
            low_threshold_kg=low_threshold_kg,
        )
        db.add(item)
    else:
        item.current_stock_kg = current_stock_kg
        item.low_threshold_kg = low_threshold_kg
    db.commit()
    db.refresh(item)
    return item
