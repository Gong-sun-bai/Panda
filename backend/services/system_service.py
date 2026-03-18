"""
System initialization and reset helpers.
"""

import shutil
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from database import Base, SessionLocal, engine
from config import FOOD_CLASSES, RESULT_DIR, UPLOAD_DIR
from models.inventory import Inventory
from models.video_task import VideoTask

DEFAULT_STOCK_KG = 100
DEFAULT_LOW_THRESHOLD_KG = 20
ACTIVE_TASK_STATUSES = ("pending", "processing")


def _import_models():
    import models  # noqa: F401


def create_tables():
    _import_models()
    Base.metadata.create_all(bind=engine)
    apply_schema_updates()


def apply_schema_updates():
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    if "feed_supply" in table_names:
        columns = {column["name"] for column in inspector.get_columns("feed_supply")}
        with engine.begin() as conn:
            if "operation_type" not in columns:
                conn.execute(
                    text(
                        "ALTER TABLE feed_supply "
                        "ADD COLUMN operation_type VARCHAR(20) NOT NULL DEFAULT 'feeding'"
                    )
                )
            conn.execute(
                text(
                    "UPDATE feed_supply "
                    "SET operation_type = CASE "
                    "WHEN waste_kg > 0 AND quantity_kg <= 0 THEN 'waste' "
                    "WHEN operation_type = 'feed' THEN 'feeding' "
                    "WHEN operation_type IS NULL OR operation_type = '' THEN 'feeding' "
                    "ELSE operation_type "
                    "END"
                )
            )


def _clear_directory(directory: Path) -> int:
    removed = 0
    directory.mkdir(parents=True, exist_ok=True)

    for child in directory.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
        removed += 1

    return removed


def clean_generated_artifacts():
    return {
        "uploads_removed": _clear_directory(UPLOAD_DIR),
        "results_removed": _clear_directory(RESULT_DIR),
    }


def seed_inventory():
    db = SessionLocal()
    created = 0

    try:
        existing = {
            row.food_class
            for row in db.query(Inventory.food_class).all()
        }

        for food in FOOD_CLASSES:
            if food in existing:
                continue

            db.add(
                Inventory(
                    food_class=food,
                    current_stock_kg=DEFAULT_STOCK_KG,
                    low_threshold_kg=DEFAULT_LOW_THRESHOLD_KG,
                )
            )
            created += 1

        db.commit()
        return created
    finally:
        db.close()


def ensure_reset_allowed():
    db = SessionLocal()
    try:
        try:
            active_count = (
                db.query(VideoTask)
                .filter(VideoTask.status.in_(ACTIVE_TASK_STATUSES))
                .count()
            )
        except SQLAlchemyError:
            active_count = 0
    finally:
        db.close()

    if active_count:
        raise RuntimeError("存在处理中或排队中的视频任务，请等待任务结束后再初始化")


def initialize_system(reset=False, clean_artifacts=False):
    if reset:
        ensure_reset_allowed()
        _import_models()
        Base.metadata.drop_all(bind=engine)

    create_tables()
    seeded_count = seed_inventory()

    artifact_result = {"uploads_removed": 0, "results_removed": 0}
    if clean_artifacts:
        artifact_result = clean_generated_artifacts()

    return {
        "reset": reset,
        "clean_artifacts": clean_artifacts,
        "inventory_seeded": seeded_count,
        **artifact_result,
    }
