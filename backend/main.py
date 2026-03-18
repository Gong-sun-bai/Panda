"""
Panda Detection System - FastAPI Main Entry
"""

import sys
from pathlib import Path
from contextlib import asynccontextmanager
from concurrent.futures import ProcessPoolExecutor

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Ensure project imports work
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import UPLOAD_DIR, RESULT_DIR, MAX_VIDEO_WORKERS
from database import init_db
from routers import auth, monitor, video, analysis, feed_supply, alerts, system
from services.realtime_monitor_service import monitor_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup / shutdown lifecycle."""
    # ── Startup ──
    print("🐼 Panda Detection System starting...")
    init_db()
    print("✅ Database tables ready")

    # Process pool for video tasks
    app.state.process_pool = ProcessPoolExecutor(max_workers=MAX_VIDEO_WORKERS)
    print(f"✅ ProcessPool ready (max_workers={MAX_VIDEO_WORKERS})")

    yield

    # ── Shutdown ──
    monitor_manager.shutdown()
    app.state.process_pool.shutdown(wait=False)
    print("🐼 Panda Detection System stopped.")


app = FastAPI(
    title="🐼 Panda Detection System",
    description="面向熊猫饲喂场景的食物分类检测系统",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ──
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Static file serving for uploaded / result videos ──
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
app.mount("/results", StaticFiles(directory=str(RESULT_DIR)), name="results")

# ── Routers ──
app.include_router(auth.router, prefix="/api/auth", tags=["认证"])
app.include_router(monitor.router, prefix="/api/monitor", tags=["实时监控"])
app.include_router(video.router, prefix="/api/video", tags=["视频检测"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["数据分析"])
app.include_router(feed_supply.router, prefix="/api/feed-supply", tags=["进料管理"])
app.include_router(alerts.router, prefix="/api/alerts", tags=["预警中心"])
app.include_router(system.router, prefix="/api/system", tags=["系统维护"])


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "service": "Panda Detection System"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
