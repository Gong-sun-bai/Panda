"""
Feed supply router — CRUD for feeding records & inventory.
"""

from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models.feed_supply import FeedSupply
from models.inventory import Inventory
from services.alert_service import create_waste_alert_if_needed, sync_stock_low_alert

router = APIRouter()

VALID_OPERATION_TYPES = {"purchase", "feeding", "waste"}
DEFAULT_LOW_THRESHOLD_KG = 20.0


class FeedSupplyCreate(BaseModel):
    supply_date: date
    food_class: str
    operation_type: str
    amount_kg: float
    operator_name: Optional[str] = None
    notes: Optional[str] = None


class FeedSupplyOut(BaseModel):
    id: int
    supply_date: date
    food_class: str
    operation_type: str
    amount_kg: float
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


def normalize_operation_type(operation_type: Optional[str]) -> str:
    if operation_type in {None, "", "feed"}:
        return "feeding"
    return operation_type


def validate_record_payload(data: FeedSupplyCreate):
    data.operation_type = normalize_operation_type(data.operation_type)
    if data.operation_type not in VALID_OPERATION_TYPES:
        raise HTTPException(400, "操作类型仅支持 purchase / feeding / waste")
    if data.amount_kg <= 0:
        raise HTTPException(400, "数量必须大于 0")


def get_record_amount(record: FeedSupply) -> float:
    operation_type = normalize_operation_type(record.operation_type)
    if operation_type == "waste":
        return round(record.waste_kg or 0, 1)
    return round(abs(record.quantity_kg or 0), 1)


def inventory_delta(operation_type: str, amount_kg: float) -> float:
    return amount_kg if operation_type == "purchase" else -amount_kg


def ensure_inventory_item(db: Session, food_class: str) -> Inventory:
    item = db.query(Inventory).filter(Inventory.food_class == food_class).first()
    if item:
        return item

    item = Inventory(
        food_class=food_class,
        current_stock_kg=0,
        low_threshold_kg=DEFAULT_LOW_THRESHOLD_KG,
    )
    db.add(item)
    db.flush()
    return item


def apply_inventory_change(item: Inventory, delta: float):
    new_stock = round(item.current_stock_kg + delta, 1)
    if new_stock < 0:
        raise HTTPException(
            400,
            f"{item.food_class} 当前库存不足，无法执行该操作",
        )
    item.current_stock_kg = new_stock


def serialize_record(record: FeedSupply) -> FeedSupplyOut:
    return FeedSupplyOut(
        id=record.id,
        supply_date=record.supply_date,
        food_class=record.food_class,
        operation_type=normalize_operation_type(record.operation_type),
        amount_kg=get_record_amount(record),
        operator_name=record.operator_name,
        notes=record.notes,
        created_at=record.created_at,
    )


def sync_inventory_alerts(db: Session, *items: Inventory):
    seen = set()
    for item in items:
        if item.food_class in seen:
            continue
        sync_stock_low_alert(db, item)
        seen.add(item.food_class)


@router.get("/records", response_model=List[FeedSupplyOut])
async def list_records(
    supply_date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    food_class: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(FeedSupply)

    if supply_date:
        try:
            q = q.filter(FeedSupply.supply_date == date.fromisoformat(supply_date))
        except ValueError:
            pass
    else:
        if start_date:
            try:
                q = q.filter(FeedSupply.supply_date >= date.fromisoformat(start_date))
            except ValueError:
                pass
        if end_date:
            try:
                q = q.filter(FeedSupply.supply_date <= date.fromisoformat(end_date))
            except ValueError:
                pass

    if food_class:
        q = q.filter(FeedSupply.food_class == food_class)

    records = (
        q.order_by(FeedSupply.supply_date.desc(), FeedSupply.created_at.desc())
        .limit(200)
        .all()
    )
    return [serialize_record(record) for record in records]


@router.post("/records", response_model=FeedSupplyOut)
async def create_record(data: FeedSupplyCreate, db: Session = Depends(get_db)):
    validate_record_payload(data)

    record = FeedSupply(
        supply_date=data.supply_date,
        food_class=data.food_class,
        operation_type=data.operation_type,
        quantity_kg=data.amount_kg if data.operation_type != "waste" else 0,
        waste_kg=data.amount_kg if data.operation_type == "waste" else 0,
        operator_name=data.operator_name,
        notes=data.notes,
    )

    item = ensure_inventory_item(db, data.food_class)
    apply_inventory_change(item, inventory_delta(data.operation_type, data.amount_kg))
    sync_inventory_alerts(db, item)

    db.add(record)
    if data.operation_type == "waste":
        create_waste_alert_if_needed(db, data.food_class, data.amount_kg, data.supply_date)

    db.commit()
    db.refresh(record)
    return serialize_record(record)


@router.put("/records/{record_id}", response_model=FeedSupplyOut)
async def update_record(
    record_id: int,
    data: FeedSupplyCreate,
    db: Session = Depends(get_db),
):
    validate_record_payload(data)

    record = db.query(FeedSupply).filter(FeedSupply.id == record_id).first()
    if not record:
        raise HTTPException(404, "记录不存在")

    old_operation = normalize_operation_type(record.operation_type)
    old_amount = get_record_amount(record)
    old_item = ensure_inventory_item(db, record.food_class)

    if record.food_class == data.food_class:
        candidate_stock = round(
            old_item.current_stock_kg
            - inventory_delta(old_operation, old_amount)
            + inventory_delta(data.operation_type, data.amount_kg),
            1,
        )
        if candidate_stock < 0:
            raise HTTPException(400, f"{data.food_class} 当前库存不足，无法保存修改")
        old_item.current_stock_kg = candidate_stock
        sync_inventory_alerts(db, old_item)
    else:
        new_item = ensure_inventory_item(db, data.food_class)

        reverted_old_stock = round(
            old_item.current_stock_kg - inventory_delta(old_operation, old_amount),
            1,
        )
        applied_new_stock = round(
            new_item.current_stock_kg + inventory_delta(data.operation_type, data.amount_kg),
            1,
        )
        if reverted_old_stock < 0 or applied_new_stock < 0:
            raise HTTPException(400, "库存不足，无法保存修改")

        old_item.current_stock_kg = reverted_old_stock
        new_item.current_stock_kg = applied_new_stock
        sync_inventory_alerts(db, old_item, new_item)

    record.supply_date = data.supply_date
    record.food_class = data.food_class
    record.operation_type = data.operation_type
    record.quantity_kg = data.amount_kg if data.operation_type != "waste" else 0
    record.waste_kg = data.amount_kg if data.operation_type == "waste" else 0
    record.operator_name = data.operator_name
    record.notes = data.notes

    if data.operation_type == "waste":
        create_waste_alert_if_needed(db, data.food_class, data.amount_kg, data.supply_date)

    db.commit()
    db.refresh(record)
    return serialize_record(record)


@router.delete("/records/{record_id}")
async def delete_record(record_id: int, db: Session = Depends(get_db)):
    record = db.query(FeedSupply).filter(FeedSupply.id == record_id).first()
    if not record:
        raise HTTPException(404, "记录不存在")

    item = ensure_inventory_item(db, record.food_class)
    reverted_stock = round(
        item.current_stock_kg
        - inventory_delta(normalize_operation_type(record.operation_type), get_record_amount(record)),
        1,
    )
    if reverted_stock < 0:
        raise HTTPException(400, "当前库存状态无法直接删除这条记录，请先调整库存")

    item.current_stock_kg = reverted_stock
    sync_inventory_alerts(db, item)

    db.delete(record)
    db.commit()
    return {"message": "已删除"}


@router.get("/inventory", response_model=List[InventoryOut])
async def get_inventory(db: Session = Depends(get_db)):
    return db.query(Inventory).order_by(Inventory.food_class.asc()).all()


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

    sync_inventory_alerts(db, item)
    db.commit()
    db.refresh(item)
    return item
