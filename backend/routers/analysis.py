"""
Analysis router — feeding data query & statistics.
"""

from datetime import date, datetime, timedelta
from typing import Optional, List

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db
from models.feeding import FeedingSession

router = APIRouter()


class FeedingSummaryItem(BaseModel):
    food_class: str
    total_seconds: float
    session_count: int


class FeedingSessionOut(BaseModel):
    id: int
    food_class: str
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    duration_seconds: float
    source_type: str
    source_id: Optional[int]

    class Config:
        from_attributes = True


@router.get("/today", response_model=List[FeedingSummaryItem])
async def today_summary(db: Session = Depends(get_db)):
    """Get today's feeding summary by food class."""
    today_start = datetime.combine(date.today(), datetime.min.time())
    today_end = today_start + timedelta(days=1)

    rows = (
        db.query(
            FeedingSession.food_class,
            func.sum(FeedingSession.duration_seconds).label("total_seconds"),
            func.count(FeedingSession.id).label("session_count"),
        )
        .filter(FeedingSession.start_time >= today_start)
        .filter(FeedingSession.start_time < today_end)
        .group_by(FeedingSession.food_class)
        .all()
    )
    return [
        FeedingSummaryItem(
            food_class=r.food_class,
            total_seconds=round(r.total_seconds or 0, 1),
            session_count=r.session_count,
        )
        for r in rows
    ]


@router.get("/history", response_model=List[FeedingSessionOut])
async def history_query(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    food_class: Optional[str] = Query(None),
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
):
    """Query historical feeding sessions."""
    q = db.query(FeedingSession)

    if start_date:
        try:
            sd = datetime.fromisoformat(start_date)
            q = q.filter(FeedingSession.start_time >= sd)
        except ValueError:
            pass
    if end_date:
        try:
            ed = datetime.fromisoformat(end_date) + timedelta(days=1)
            q = q.filter(FeedingSession.start_time < ed)
        except ValueError:
            pass
    if food_class:
        q = q.filter(FeedingSession.food_class == food_class)

    offset = (page - 1) * page_size
    sessions = (
        q.order_by(FeedingSession.start_time.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )
    return sessions


@router.get("/report")
async def get_report(
    report_type: str = Query("weekly", description="weekly/monthly"),
    ref_date: Optional[str] = Query(None, description="参考日期 YYYY-MM-DD"),
    db: Session = Depends(get_db),
):
    """Generate aggregated report data for charts."""
    if ref_date:
        try:
            base = date.fromisoformat(ref_date)
        except ValueError:
            base = date.today()
    else:
        base = date.today()

    if report_type == "weekly":
        start = base - timedelta(days=base.weekday())
        end = start + timedelta(days=7)
    else:
        start = base.replace(day=1)
        if base.month == 12:
            end = base.replace(year=base.year + 1, month=1, day=1)
        else:
            end = base.replace(month=base.month + 1, day=1)

    start_dt = datetime.combine(start, datetime.min.time())
    end_dt = datetime.combine(end, datetime.min.time())

    rows = (
        db.query(
            func.date(FeedingSession.start_time).label("day"),
            FeedingSession.food_class,
            func.sum(FeedingSession.duration_seconds).label("total_seconds"),
            func.count(FeedingSession.id).label("count"),
        )
        .filter(FeedingSession.start_time >= start_dt)
        .filter(FeedingSession.start_time < end_dt)
        .group_by(func.date(FeedingSession.start_time), FeedingSession.food_class)
        .all()
    )

    data = []
    for r in rows:
        data.append(
            {
                "date": str(r.day),
                "food_class": r.food_class,
                "total_seconds": round(r.total_seconds or 0, 1),
                "count": r.count,
            }
        )

    return {
        "report_type": report_type,
        "start_date": str(start),
        "end_date": str(end),
        "data": data,
    }
