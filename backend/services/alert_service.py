"""
Alert generation helpers.
"""

from datetime import datetime, timedelta

from config import (
    ALERT_STOCK_LOW_REPEAT_HOURS,
    ALERT_WASTE_REPEAT_HOURS,
    ALERT_WASTE_THRESHOLD_KG,
    FOOD_LABELS_CN,
)
from models.alert import Alert


def _find_unread_alerts(db, alert_type: str, prefix: str):
    return (
        db.query(Alert)
        .filter(Alert.alert_type == alert_type)
        .filter(Alert.is_read == False)
        .filter(Alert.message.like(f"{prefix}%"))
        .all()
    )


def _find_recent_alert(db, alert_type: str, prefix: str):
    return (
        db.query(Alert)
        .filter(Alert.alert_type == alert_type)
        .filter(Alert.message.like(f"{prefix}%"))
        .order_by(Alert.triggered_at.desc(), Alert.id.desc())
        .first()
    )


def _within_repeat_window(alert: Alert, repeat_hours: int) -> bool:
    if not alert or not alert.triggered_at:
        return False
    return alert.triggered_at >= datetime.now() - timedelta(hours=repeat_hours)


def sync_stock_low_alert(db, inventory_item):
    food_label = FOOD_LABELS_CN.get(inventory_item.food_class, inventory_item.food_class)
    prefix = f"{food_label} 库存不足"
    existing_alerts = _find_unread_alerts(db, "stock_low", prefix)
    recent_alert = _find_recent_alert(db, "stock_low", prefix)

    if inventory_item.current_stock_kg <= inventory_item.low_threshold_kg:
        message = (
            f"{prefix}：当前 {inventory_item.current_stock_kg:.1f} kg，"
            f"阈值 {inventory_item.low_threshold_kg:.1f} kg"
        )
        if existing_alerts:
            for alert in existing_alerts:
                alert.message = message
        else:
            if _within_repeat_window(recent_alert, ALERT_STOCK_LOW_REPEAT_HOURS):
                return
            db.add(Alert(alert_type="stock_low", message=message))
        return

    for alert in existing_alerts:
        alert.is_read = True
        alert.acknowledged_at = datetime.now()


def create_waste_alert_if_needed(db, food_class: str, waste_kg: float, supply_date):
    if waste_kg < ALERT_WASTE_THRESHOLD_KG:
        return

    food_label = FOOD_LABELS_CN.get(food_class, food_class)
    prefix = f"{food_label} 单次废弃"
    recent_alert = _find_recent_alert(db, "waste_too_much", prefix)
    if _within_repeat_window(recent_alert, ALERT_WASTE_REPEAT_HOURS):
        return

    message = (
        f"{prefix} {waste_kg:.1f} kg，"
        f"已达到预警阈值 {ALERT_WASTE_THRESHOLD_KG:.1f} kg（日期 {supply_date}）"
    )
    db.add(Alert(alert_type="waste_too_much", message=message))
