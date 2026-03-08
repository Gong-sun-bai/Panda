"""
Alerts router — alert list & acknowledge.
"""

from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db
from models.alert import Alert

router = APIRouter()


class AlertOut(BaseModel):
    id: int
    alert_type: str
    message: str
    is_read: bool
    triggered_at: Optional[datetime]
    acknowledged_at: Optional[datetime]

    class Config:
        from_attributes = True


@router.get("", response_model=List[AlertOut])
async def list_alerts(
    is_read: Optional[bool] = Query(None),
    alert_type: Optional[str] = Query(None),
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
):
    q = db.query(Alert)
    if is_read is not None:
        q = q.filter(Alert.is_read == is_read)
    if alert_type:
        q = q.filter(Alert.alert_type == alert_type)
    offset = (page - 1) * page_size
    return q.order_by(Alert.triggered_at.desc()).offset(offset).limit(page_size).all()


@router.put("/{alert_id}/acknowledge")
async def acknowledge_alert(alert_id: int, db: Session = Depends(get_db)):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(404, "预警不存在")
    alert.is_read = True
    alert.acknowledged_at = datetime.now()
    db.commit()
    return {"message": "已确认"}


@router.get("/unread-count")
async def unread_count(db: Session = Depends(get_db)):
    count = db.query(func.count(Alert.id)).filter(Alert.is_read == False).scalar()
    return {"count": count or 0}
