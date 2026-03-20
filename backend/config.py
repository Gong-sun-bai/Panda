"""
Panda Detection System - Configuration
"""

import os
from pathlib import Path

# ── 路径 ──────────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent  # Panda/
BACKEND_ROOT = Path(__file__).resolve().parent  # Panda/backend/
FRONTEND_ROOT = PROJECT_ROOT / "frontend"

UPLOAD_DIR = Path(os.getenv("PANDA_UPLOAD_DIR", str(BACKEND_ROOT / "uploads")))
RESULT_DIR = Path(os.getenv("PANDA_RESULT_DIR", str(BACKEND_ROOT / "results")))
ASSET_VIDEO_DIR = Path(
    os.getenv("PANDA_ASSET_VIDEO_DIR", str(PROJECT_ROOT / "video"))
)
ASSET_RUNS_DIR = Path(os.getenv("PANDA_ASSET_RUNS_DIR", str(PROJECT_ROOT / "runs")))
FRONTEND_DIST_DIR = Path(
    os.getenv("PANDA_FRONTEND_DIST_DIR", str(FRONTEND_ROOT / "dist"))
)
FRONTEND_INDEX_FILE = FRONTEND_DIST_DIR / "index.html"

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
DEFAULT_MODEL_PATH = os.getenv(
    "PANDA_DEFAULT_MODEL_PATH",
    str(ASSET_RUNS_DIR / "yolo26n_exp" / "weights" / "best.pt"),
)
YOLO_CONF = 0.25
YOLO_IOU = 0.7
YOLO_IMGSZ = 640
YOLO_DEVICE = os.getenv("YOLO_DEVICE", "auto")
ALLOW_CPU_FALLBACK = os.getenv("ALLOW_CPU_FALLBACK", "1").lower() in {
    "1",
    "true",
    "yes",
    "on",
}
REQUIRE_GPU = os.getenv("REQUIRE_GPU", "0").lower() in {"1", "true", "yes", "on"}
PANDA_RUNTIME_MODE = os.getenv("PANDA_RUNTIME_MODE", "local")
APP_VERSION = os.getenv("APP_VERSION", "0.3.0")

# ── 进食追踪 ──────────────────────────────────────────────────────────────────
FEEDING_HISTORY_SECONDS = 3.0  # 滑窗长度：用最近 3 秒稳定当前进食状态，默认5秒
FEEDING_START_SECONDS = 0.5  # 至少累计 0.5 秒观测后才允许进入稳定进食，默认2秒
FEEDING_START_RATIO = 0.3  # 滑窗内同一食物占比达到 50% → 开始进食，默认0.6
FEEDING_SWITCH_RATIO = 0.60  # 滑窗内另一食物占比达到 60% → 切换食物,默认85%
FEEDING_STOP_RATIO = 0.9  # 滑窗内无检测占比达到 90% → 结束进食
FEEDING_MIN_DETECTED_RATIO = 0.05  # 滑窗内至少 10% 帧检测到目标才允许开始进食，默认0.25
FEEDING_MIN_DURATION = 0.5  # 低于 0.5 秒的进食记录丢弃，默认5秒

# ── WebSocket 实时检测 ────────────────────────────────────────────────────────
WS_TARGET_FPS = 15  # 推送帧率上限
WS_JPEG_QUALITY = 70  # JPEG 编码质量

# ── 视频处理 ──────────────────────────────────────────────────────────────────
MAX_VIDEO_WORKERS = 2  # ProcessPoolExecutor 最大工作进程
VIDEO_PROCESS_START_METHOD = os.getenv("PANDA_VIDEO_MP_START_METHOD", "spawn")

# ── 预警阈值 ──────────────────────────────────────────────────────────────────
ALERT_NO_EATING_HOURS = 6  # 预留：连续未进食超过 6 小时
ALERT_EATING_TOO_SHORT_SECONDS = 300  # 预留：单次进食低于 5 分钟
ALERT_EATING_TOO_LONG_SECONDS = 7200  # 预留：单次进食超过 2 小时
ALERT_WASTE_THRESHOLD_KG = 10.0  # 单次废弃量达到 10kg 触发预警
ALERT_VIDEO_GAP_MINUTES = 30  # 预留：监控缺失超过 30 分钟
ALERT_STOCK_LOW_REPEAT_HOURS = 12  # 同类库存不足预警去重窗口
ALERT_WASTE_REPEAT_HOURS = 6  # 同类废弃量过多预警去重窗口
ALERT_FEEDING_REMINDER_TIMES = ["08:00", "14:00", "20:00"]  # 预留：喂养提醒时间点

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
