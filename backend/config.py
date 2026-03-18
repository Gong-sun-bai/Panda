"""
Panda Detection System - Configuration
"""

import os
from pathlib import Path

# ── 路径 ──────────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent  # Panda/
BACKEND_ROOT = Path(__file__).resolve().parent  # Panda/backend/
UPLOAD_DIR = BACKEND_ROOT / "uploads"
RESULT_DIR = BACKEND_ROOT / "results"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
RESULT_DIR.mkdir(parents=True, exist_ok=True)

# ── 数据库 ────────────────────────────────────────────────────────────────────
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_USER = os.getenv("DB_USER", "panda")
DB_PASSWORD = os.getenv("DB_PASSWORD", "panda123")
DB_NAME = os.getenv("DB_NAME", "panda_detection")

DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"

# ── YOLO 模型 ─────────────────────────────────────────────────────────────────
DEFAULT_MODEL_PATH = str(PROJECT_ROOT / "runs" / "yolo26n_exp" / "weights" / "best.pt")
YOLO_CONF = 0.25
YOLO_IOU = 0.7
YOLO_IMGSZ = 640
YOLO_DEVICE = os.getenv("YOLO_DEVICE", "auto")

# ── 进食追踪 ──────────────────────────────────────────────────────────────────
FEEDING_HISTORY_SECONDS = 5.0  # 滑窗长度：用最近 5 秒稳定当前进食状态
FEEDING_START_SECONDS = 2.0  # 至少累计 2 秒观测后才允许进入稳定进食
FEEDING_START_RATIO = 0.6  # 滑窗内同一食物占比达到 60% → 开始进食
FEEDING_SWITCH_RATIO = 0.85  # 滑窗内另一食物占比达到 85% → 切换食物
FEEDING_STOP_RATIO = 0.9  # 滑窗内无检测占比达到 90% → 结束进食
FEEDING_MIN_DETECTED_RATIO = 0.25  # 滑窗内至少 25% 帧检测到目标才允许开始进食
FEEDING_MIN_DURATION = 5.0  # 低于 5 秒的进食记录丢弃

# ── WebSocket 实时检测 ────────────────────────────────────────────────────────
WS_TARGET_FPS = 15  # 推送帧率上限
WS_JPEG_QUALITY = 70  # JPEG 编码质量

# ── 视频处理 ──────────────────────────────────────────────────────────────────
MAX_VIDEO_WORKERS = 2  # ProcessPoolExecutor 最大工作进程

# ── 认证 ──────────────────────────────────────────────────────────────────────
FIXED_USERNAME = "admin"
FIXED_PASSWORD = "panda2026"
SECRET_KEY = os.getenv("SECRET_KEY", "panda-detection-secret-key-2026")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 小时

# ── 食物类别 ──────────────────────────────────────────────────────────────────
FOOD_CLASSES = ["feeds", "Bamboo", "Bamboo_leaves", "shoot"]
FOOD_LABELS_CN = {
    "feeds": "饲料",
    "Bamboo": "竹子",
    "Bamboo_leaves": "竹叶",
    "shoot": "竹笋",
}
