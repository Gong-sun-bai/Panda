"""
System initialization and reset helpers.
"""

import shutil
from pathlib import Path
from typing import Dict

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from database import Base, SessionLocal, engine
from config import (
    ALLOW_CPU_FALLBACK,
    APP_VERSION,
    ASSET_RUNS_DIR,
    ASSET_VIDEO_DIR,
    DB_HOST,
    DB_NAME,
    DB_PORT,
    DB_USER,
    DEFAULT_MODEL_PATH,
    FOOD_CLASSES,
    FRONTEND_DIST_DIR,
    FRONTEND_INDEX_FILE,
    PANDA_RUNTIME_MODE,
    REQUIRE_GPU,
    RESULT_DIR,
    UPLOAD_DIR,
    YOLO_DEVICE,
)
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


def _read_torch_info() -> Dict:
    info = {
        "installed": False,
        "version": None,
        "cuda_version": None,
        "cuda_available": False,
        "device_count": 0,
        "device_name": None,
        "error": None,
    }

    try:
        import torch
    except Exception as exc:
        info["error"] = str(exc)
        return info

    info["installed"] = True
    info["version"] = getattr(torch, "__version__", None)
    info["cuda_version"] = getattr(getattr(torch, "version", None), "cuda", None)

    try:
        cuda_available = bool(torch.cuda.is_available())
    except Exception as exc:
        info["error"] = str(exc)
        return info

    info["cuda_available"] = cuda_available
    if cuda_available:
        try:
            info["device_count"] = torch.cuda.device_count()
            if info["device_count"] > 0:
                info["device_name"] = torch.cuda.get_device_name(0)
        except Exception as exc:
            info["error"] = str(exc)

    return info


def get_database_status() -> Dict:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {
            "reachable": True,
            "host": DB_HOST,
            "port": DB_PORT,
            "name": DB_NAME,
            "user": DB_USER,
            "error": None,
        }
    except Exception as exc:
        return {
            "reachable": False,
            "host": DB_HOST,
            "port": DB_PORT,
            "name": DB_NAME,
            "user": DB_USER,
            "error": str(exc),
        }


def get_resolved_yolo_device() -> str:
    from services.detection_service import resolve_yolo_device

    return resolve_yolo_device(YOLO_DEVICE)


def get_runtime_info() -> Dict:
    torch_info = _read_torch_info()
    resolved_device = get_resolved_yolo_device()
    model_path = Path(DEFAULT_MODEL_PATH)

    return {
        "app_version": APP_VERSION,
        "runtime_mode": PANDA_RUNTIME_MODE,
        "frontend_dist_dir": str(FRONTEND_DIST_DIR),
        "frontend_dist_ready": FRONTEND_INDEX_FILE.exists(),
        "upload_dir": str(UPLOAD_DIR),
        "result_dir": str(RESULT_DIR),
        "asset_video_dir": str(ASSET_VIDEO_DIR),
        "asset_runs_dir": str(ASSET_RUNS_DIR),
        "default_model_path": str(model_path),
        "default_model_exists": model_path.exists(),
        "configured_yolo_device": YOLO_DEVICE,
        "resolved_yolo_device": resolved_device,
        "allow_cpu_fallback": ALLOW_CPU_FALLBACK,
        "require_gpu": REQUIRE_GPU,
        "database": get_database_status(),
        "torch": torch_info,
    }


def get_health_status() -> Dict:
    runtime = get_runtime_info()
    db_status = runtime["database"]
    model_ready = runtime["default_model_exists"]
    gpu_requirement_ok = not REQUIRE_GPU or runtime["resolved_yolo_device"] != "cpu"

    overall_status = "ok"
    if not db_status["reachable"] or not model_ready or not gpu_requirement_ok:
        overall_status = "degraded"

    return {
        "status": overall_status,
        "service": "Panda Detection System",
        "version": APP_VERSION,
        "runtime_mode": PANDA_RUNTIME_MODE,
        "frontend_dist_ready": runtime["frontend_dist_ready"],
        "default_model_exists": model_ready,
        "configured_yolo_device": YOLO_DEVICE,
        "resolved_yolo_device": runtime["resolved_yolo_device"],
        "allow_cpu_fallback": ALLOW_CPU_FALLBACK,
        "database": db_status,
        "torch": runtime["torch"],
    }
