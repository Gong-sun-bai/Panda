"""
Analysis and report generation helpers.
"""

from datetime import date, datetime, timedelta
from io import BytesIO
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from config import FOOD_LABELS_CN
from models.feeding import FeedingSession


def parse_date_start(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed_date = date.fromisoformat(value)
        return datetime.combine(parsed_date, datetime.min.time())
    except ValueError:
        return None


def parse_date_end(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed_date = date.fromisoformat(value) + timedelta(days=1)
        return datetime.combine(parsed_date, datetime.min.time())
    except ValueError:
        return None


def build_report_payload(
    db: Session,
    report_type: str = "weekly",
    ref_date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    food_class: Optional[str] = None,
):
    start, end = resolve_report_range(
        report_type=report_type,
        ref_date=ref_date,
        start_date=start_date,
        end_date=end_date,
    )
    start_dt = datetime.combine(start, datetime.min.time())
    end_dt = datetime.combine(end + timedelta(days=1), datetime.min.time())

    query = (
        db.query(
            func.date(FeedingSession.start_time).label("day"),
            FeedingSession.food_class,
            func.sum(FeedingSession.duration_seconds).label("total_seconds"),
            func.count(FeedingSession.id).label("count"),
        )
        .filter(FeedingSession.start_time >= start_dt)
        .filter(FeedingSession.start_time < end_dt)
    )
    if food_class:
        query = query.filter(FeedingSession.food_class == food_class)

    rows = (
        query.group_by(func.date(FeedingSession.start_time), FeedingSession.food_class)
        .order_by(func.date(FeedingSession.start_time).asc())
        .all()
    )

    data = [
        {
            "date": str(row.day),
            "food_class": row.food_class,
            "food_label": FOOD_LABELS_CN.get(row.food_class, row.food_class),
            "total_seconds": round(row.total_seconds or 0, 1),
            "count": row.count,
        }
        for row in rows
    ]

    totals_map = {}
    total_seconds = 0.0
    total_sessions = 0
    for item in data:
        food_key = item["food_class"]
        if food_key not in totals_map:
            totals_map[food_key] = {
                "food_class": food_key,
                "food_label": FOOD_LABELS_CN.get(food_key, food_key),
                "total_seconds": 0.0,
                "count": 0,
            }
        totals_map[food_key]["total_seconds"] += item["total_seconds"]
        totals_map[food_key]["count"] += item["count"]
        total_seconds += item["total_seconds"]
        total_sessions += item["count"]

    food_totals = [
        {
            "food_class": value["food_class"],
            "food_label": value["food_label"],
            "total_seconds": round(value["total_seconds"], 1),
            "count": value["count"],
        }
        for value in totals_map.values()
    ]
    food_totals.sort(key=lambda item: item["total_seconds"], reverse=True)

    return {
        "report_type": report_type,
        "start_date": str(start),
        "end_date": str(end),
        "food_class": food_class,
        "data": data,
        "food_totals": food_totals,
        "total_seconds": round(total_seconds, 1),
        "total_sessions": total_sessions,
    }


def build_report_pdf(report_payload: dict) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ModuleNotFoundError as exc:
        raise RuntimeError("reportlab_missing") from exc

    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ChineseTitle",
        parent=styles["Title"],
        fontName="STSong-Light",
        fontSize=18,
        leading=24,
    )
    body_style = ParagraphStyle(
        "ChineseBody",
        parent=styles["BodyText"],
        fontName="STSong-Light",
        fontSize=10.5,
        leading=16,
    )

    report_title = "周报" if report_payload["report_type"] == "weekly" else "月报"
    period_text = f"{report_payload['start_date']} 至 {report_payload['end_date']}"
    food_text = (
        FOOD_LABELS_CN.get(report_payload["food_class"], report_payload["food_class"])
        if report_payload.get("food_class")
        else "全部食物"
    )

    elements = [
        Paragraph(f"熊猫进食{report_title}", title_style),
        Spacer(1, 6 * mm),
        Paragraph(f"统计范围：{period_text}", body_style),
        Paragraph(f"筛选食物：{food_text}", body_style),
        Paragraph(
            "总进食时长："
            f"{report_payload['total_seconds']:.1f} 秒　"
            f"总进食次数：{report_payload['total_sessions']} 次",
            body_style,
        ),
        Spacer(1, 6 * mm),
    ]

    summary_rows = [["食物", "累计时长(秒)", "进食次数"]]
    if report_payload["food_totals"]:
        for item in report_payload["food_totals"]:
            summary_rows.append(
                [
                    item["food_label"],
                    f"{item['total_seconds']:.1f}",
                    str(item["count"]),
                ]
            )
    else:
        summary_rows.append(["暂无数据", "0", "0"])

    summary_table = Table(summary_rows, colWidths=[56 * mm, 42 * mm, 28 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "STSong-Light"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF2FF")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )

    elements.append(Paragraph("食物汇总", body_style))
    elements.append(Spacer(1, 2 * mm))
    elements.append(summary_table)
    elements.append(Spacer(1, 6 * mm))

    detail_rows = [["日期", "食物", "总进食时长(秒)", "进食次数"]]
    if report_payload["data"]:
        for item in report_payload["data"]:
            detail_rows.append(
                [
                    item["date"],
                    item["food_label"],
                    f"{item['total_seconds']:.1f}",
                    str(item["count"]),
                ]
            )
    else:
        detail_rows.append(["-", "暂无数据", "0", "0"])

    detail_table = Table(detail_rows, colWidths=[36 * mm, 42 * mm, 42 * mm, 28 * mm])
    detail_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "STSong-Light"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF2FF")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(Paragraph("日报明细", body_style))
    elements.append(Spacer(1, 2 * mm))
    elements.append(detail_table)

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def resolve_report_range(
    report_type: str = "weekly",
    ref_date: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
):
    start_dt = parse_date_start(start_date)
    end_dt = parse_date_end(end_date)

    if start_dt or end_dt:
        if start_dt and end_dt:
            start = start_dt.date()
            end = (end_dt - timedelta(days=1)).date()
        elif start_dt:
            start = start_dt.date()
            end = start
        else:
            start = (end_dt - timedelta(days=1)).date()
            end = start

        if end < start:
            start, end = end, start
        return start, end

    if ref_date:
        try:
            base = date.fromisoformat(ref_date)
        except ValueError:
            base = date.today()
    else:
        base = date.today()

    if report_type == "monthly":
        start = base.replace(day=1)
        if base.month == 12:
            end = base.replace(year=base.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end = base.replace(month=base.month + 1, day=1) - timedelta(days=1)
        return start, end

    start = base - timedelta(days=base.weekday())
    end = start + timedelta(days=6)
    return start, end
