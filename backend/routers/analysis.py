"""
Analysis router — feeding data query & statistics.
"""

from datetime import date, datetime, timedelta
from io import BytesIO
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models.feeding import FeedingSession
from services.analysis_service import (
    build_report_payload,
    build_report_pdf,
    parse_date_end,
    parse_date_start,
)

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
            food_class=row.food_class,
            total_seconds=round(row.total_seconds or 0, 1),
            session_count=row.session_count,
        )
        for row in rows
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
    q = db.query(FeedingSession)

    start_dt = parse_date_start(start_date)
    end_dt = parse_date_end(end_date)

    if start_dt:
        q = q.filter(FeedingSession.start_time >= start_dt)
    if end_dt:
        q = q.filter(FeedingSession.start_time < end_dt)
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
    start_date: Optional[str] = Query(None, description="自定义开始日期 YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="自定义结束日期 YYYY-MM-DD"),
    food_class: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    return build_report_payload(
        db=db,
        report_type=report_type,
        ref_date=ref_date,
        start_date=start_date,
        end_date=end_date,
        food_class=food_class,
    )


@router.get("/report/pdf")
async def get_report_pdf(
    report_type: str = Query("weekly", description="weekly/monthly"),
    ref_date: Optional[str] = Query(None, description="参考日期 YYYY-MM-DD"),
    start_date: Optional[str] = Query(None, description="自定义开始日期 YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="自定义结束日期 YYYY-MM-DD"),
    food_class: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    report_payload = build_report_payload(
        db=db,
        report_type=report_type,
        ref_date=ref_date,
        start_date=start_date,
        end_date=end_date,
        food_class=food_class,
    )
    try:
        pdf_bytes = build_report_pdf(report_payload)
    except RuntimeError as exc:
        if str(exc) == "reportlab_missing":
            raise HTTPException(
                503,
                "缺少 reportlab 依赖，请先执行 pip install -r backend/requirements.txt",
            ) from exc
        raise
    filename = (
        f"panda-{report_type}-report-"
        f"{report_payload['start_date']}-to-{report_payload['end_date']}.pdf"
    )
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )
