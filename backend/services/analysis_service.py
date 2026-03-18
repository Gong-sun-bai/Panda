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

PDF_FOOD_COLORS = {
    "feeds": "#409eff",
    "Bamboo": "#67c23a",
    "Bamboo_leaves": "#e6a23c",
    "shoot": "#f56c6c",
}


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
        from reportlab.graphics.charts.barcharts import VerticalBarChart
        from reportlab.graphics.charts.legends import Legend
        from reportlab.graphics.charts.piecharts import Pie
        from reportlab.graphics.shapes import Drawing, String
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
            f"{format_duration_human(report_payload['total_seconds'])}　"
            f"总进食次数：{report_payload['total_sessions']} 次",
            body_style,
        ),
        Spacer(1, 6 * mm),
    ]

    elements.append(Paragraph("图表概览", body_style))
    elements.append(Spacer(1, 2 * mm))
    elements.append(
        _build_trend_chart(
            report_payload,
            Drawing=Drawing,
            Legend=Legend,
            String=String,
            VerticalBarChart=VerticalBarChart,
            colors=colors,
        )
    )
    elements.append(Spacer(1, 6 * mm))
    elements.append(
        _build_pie_chart(
            report_payload,
            Drawing=Drawing,
            Legend=Legend,
            Pie=Pie,
            String=String,
            colors=colors,
        )
    )
    elements.append(Spacer(1, 8 * mm))

    summary_rows = [["食物", "累计时长", "进食次数"]]
    if report_payload["food_totals"]:
        for item in report_payload["food_totals"]:
            summary_rows.append(
                [
                    item["food_label"],
                    format_duration_human(item["total_seconds"]),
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

    detail_rows = [["日期", "食物", "总进食时长", "进食次数"]]
    if report_payload["data"]:
        for item in report_payload["data"]:
            detail_rows.append(
                [
                    item["date"],
                    item["food_label"],
                    format_duration_human(item["total_seconds"]),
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


def _build_trend_chart(report_payload, Drawing, Legend, String, VerticalBarChart, colors):
    max_seconds = max((item["total_seconds"] or 0) for item in report_payload["data"]) if report_payload["data"] else 0
    unit = choose_chart_unit(max_seconds)
    drawing = Drawing(505, 220)
    drawing.add(
        String(
            0,
            204,
            f"进食时长柱状图（{unit['label']}）",
            fontName="STSong-Light",
            fontSize=12,
            fillColor=colors.HexColor("#1F2937"),
        )
    )

    if not report_payload["data"]:
        drawing.add(
            String(
                210,
                110,
                "暂无趋势数据",
                fontName="STSong-Light",
                fontSize=11,
                fillColor=colors.HexColor("#6B7280"),
            )
        )
        return drawing

    date_map = {}
    for item in report_payload["data"]:
        date_map.setdefault(item["date"], {})[item["food_class"]] = item["total_seconds"]

    dates = sorted(date_map.keys())
    foods = [item["food_class"] for item in report_payload["food_totals"]]
    if not foods:
        foods = sorted({item["food_class"] for item in report_payload["data"]})

    chart = VerticalBarChart()
    chart.x = 42
    chart.y = 38
    chart.width = 330
    chart.height = 130
    chart.data = [
        tuple(
            round(convert_duration_for_unit((date_map[day].get(food) or 0), unit), 1)
            for day in dates
        )
        for food in foods
    ]
    chart.categoryAxis.categoryNames = [day[5:] if len(day) >= 10 else day for day in dates]
    chart.categoryAxis.labels.fontName = "STSong-Light"
    chart.categoryAxis.labels.fontSize = 7
    chart.categoryAxis.labels.angle = 20
    chart.categoryAxis.labels.boxAnchor = "ne"
    chart.categoryAxis.strokeColor = colors.HexColor("#CBD5E1")
    chart.valueAxis.labels.fontName = "STSong-Light"
    chart.valueAxis.labels.fontSize = 8
    chart.valueAxis.strokeColor = colors.HexColor("#CBD5E1")
    chart.valueAxis.visibleGrid = True
    chart.valueAxis.gridStrokeColor = colors.HexColor("#E5E7EB")
    chart.groupSpacing = 10
    chart.barSpacing = 2

    max_value = max(
        (max(series) if series else 0)
        for series in chart.data
    )
    max_value = max(max_value, 1)
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = max_value * 1.2
    chart.valueAxis.valueStep = max(1, round(chart.valueAxis.valueMax / 4))

    for index, food in enumerate(foods):
        chart.bars[index].fillColor = colors.HexColor(PDF_FOOD_COLORS.get(food, "#94A3B8"))
        chart.bars[index].strokeColor = colors.white

    drawing.add(chart)

    legend = Legend()
    legend.x = 390
    legend.y = 138
    legend.dx = 8
    legend.dy = 8
    legend.fontName = "STSong-Light"
    legend.fontSize = 8
    legend.alignment = "right"
    legend.columnMaximum = 4
    legend.colorNamePairs = [
        (
            colors.HexColor(PDF_FOOD_COLORS.get(food, "#94A3B8")),
            FOOD_LABELS_CN.get(food, food),
        )
        for food in foods
    ]
    drawing.add(legend)
    return drawing


def _build_pie_chart(report_payload, Drawing, Legend, Pie, String, colors):
    drawing = Drawing(505, 240)
    drawing.add(
        String(
            0,
            224,
            "食物占比饼图",
            fontName="STSong-Light",
            fontSize=12,
            fillColor=colors.HexColor("#1F2937"),
        )
    )

    food_totals = [
        item for item in report_payload["food_totals"]
        if (item.get("total_seconds") or 0) > 0
    ]
    if not food_totals:
        drawing.add(
            String(
                210,
                120,
                "暂无占比数据",
                fontName="STSong-Light",
                fontSize=11,
                fillColor=colors.HexColor("#6B7280"),
            )
        )
        return drawing

    pie = Pie()
    pie.x = 38
    pie.y = 36
    pie.width = 170
    pie.height = 170
    pie.data = [item["total_seconds"] for item in food_totals]
    pie.labels = ["" for _ in food_totals]
    pie.sideLabels = False
    pie.simpleLabels = False

    for index, item in enumerate(food_totals):
        pie.slices[index].fillColor = colors.HexColor(
            PDF_FOOD_COLORS.get(item["food_class"], "#94A3B8")
        )
        pie.slices[index].strokeColor = colors.white
        pie.slices[index].strokeWidth = 1

    drawing.add(pie)

    total_seconds = sum(item["total_seconds"] for item in food_totals) or 1
    legend = Legend()
    legend.x = 250
    legend.y = 154
    legend.dx = 8
    legend.dy = 8
    legend.fontName = "STSong-Light"
    legend.fontSize = 8
    legend.alignment = "right"
    legend.columnMaximum = 8
    legend.colorNamePairs = [
        (
            colors.HexColor(PDF_FOOD_COLORS.get(item["food_class"], "#94A3B8")),
            (
                f"{item['food_label']}  "
                f"{format_duration_human(item['total_seconds'])}  "
                f"{item['total_seconds'] / total_seconds * 100:.1f}%"
            ),
        )
        for item in food_totals
    ]
    drawing.add(legend)
    return drawing


def choose_chart_unit(max_seconds: float) -> dict:
    if max_seconds >= 3600:
        return {"key": "hour", "label": "小时", "divisor": 3600}
    if max_seconds >= 60:
        return {"key": "minute", "label": "分钟", "divisor": 60}
    return {"key": "second", "label": "秒", "divisor": 1}


def convert_duration_for_unit(value: float, unit: dict) -> float:
    return value / unit["divisor"] if unit["divisor"] else value


def format_duration_human(seconds: float) -> str:
    seconds = round(seconds or 0, 1)
    if seconds <= 0:
        return "0秒"

    if seconds >= 3600:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        remain_seconds = int(round(seconds % 60))
        parts = [f"{hours}时"]
        if minutes > 0:
            parts.append(f"{minutes}分")
        if remain_seconds > 0:
            parts.append(f"{remain_seconds}秒")
        return "".join(parts)

    if seconds >= 60:
        minutes = int(seconds // 60)
        remain_seconds = int(round(seconds % 60))
        if remain_seconds > 0:
            return f"{minutes}分{remain_seconds}秒"
        return f"{minutes}分"

    if float(seconds).is_integer():
        return f"{int(seconds)}秒"
    return f"{seconds:.1f}秒"
