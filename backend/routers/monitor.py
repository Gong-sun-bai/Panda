"""
Monitor router — WebSocket real-time detection endpoint.
"""

import asyncio
import base64
import json
import time
from datetime import datetime

import cv2
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from config import WS_JPEG_QUALITY, WS_TARGET_FPS
from services.detection_service import DetectionService, annotate_frame, build_status_text
from services.feeding_tracker import FeedingTracker
from services.realtime_monitor_service import monitor_manager

router = APIRouter()

_active_ws = set()


@router.websocket("/ws")
async def monitor_websocket(
    websocket: WebSocket,
    source: str = Query(default="0", description="视频源: 摄像头编号或视频文件路径"),
):
    await websocket.accept()
    _active_ws.add(websocket)

    try:
        if source.isdigit():
            await _stream_camera_source(websocket, source)
        else:
            await _stream_file_source(websocket, source)
    finally:
        _active_ws.discard(websocket)


async def _stream_camera_source(websocket: WebSocket, source: str):
    worker = monitor_manager.ensure_camera_worker(source)
    if not worker.wait_until_ready(timeout=5):
        await websocket.send_text(
            json.dumps({"type": "error", "message": f"摄像头 {source} 启动超时"})
        )
        return

    if worker.last_error:
        monitor_manager.stop_camera_worker(source)
        await websocket.send_text(
            json.dumps({"type": "error", "message": worker.last_error})
        )
        return

    await websocket.send_text(json.dumps(worker.get_info()))
    last_version = -1

    try:
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.05)
                ctrl = json.loads(msg)
                if ctrl.get("type") == "control" and ctrl.get("action") == "stop":
                    monitor_manager.stop_camera_worker(source)
                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "ended",
                                "message": f"摄像头 {source} 后台检测已停止",
                            }
                        )
                    )
                    break
            except asyncio.TimeoutError:
                pass

            snapshot = worker.get_snapshot()
            if snapshot and snapshot.get("version") != last_version:
                last_version = snapshot["version"]
                if websocket.client_state == WebSocketState.CONNECTED:
                    await websocket.send_text(json.dumps(snapshot))

            if not worker.running:
                if worker.last_error:
                    await websocket.send_text(
                        json.dumps({"type": "error", "message": worker.last_error})
                    )
                elif websocket.client_state == WebSocketState.CONNECTED:
                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "ended",
                                "message": f"摄像头 {source} 检测已结束",
                            }
                        )
                    )
                break
    except WebSocketDisconnect:
        pass


async def _stream_file_source(websocket: WebSocket, source: str):
    video_source = source
    cap = None
    paused = False
    detector = None

    try:
        cap = cv2.VideoCapture(video_source)
        if not cap.isOpened():
            await websocket.send_text(
                json.dumps({"type": "error", "message": f"无法打开视频源: {source}"})
            )
            return

        video_fps = cap.get(cv2.CAP_PROP_FPS)
        if video_fps <= 1e-3:
            video_fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        detector = DetectionService.get_instance()
        tracker = FeedingTracker(fps=video_fps)

        await websocket.send_text(
            json.dumps(
                {
                    "type": "info",
                    "video_fps": video_fps,
                    "total_frames": total_frames,
                    "is_live": False,
                    "source": source,
                }
            )
        )

        frame_idx = 0
        target_interval = 1.0 / WS_TARGET_FPS
        encode_params = [cv2.IMWRITE_JPEG_QUALITY, WS_JPEG_QUALITY]

        while True:
            loop_start = time.time()

            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.001)
                ctrl = json.loads(msg)
                if ctrl.get("type") == "control":
                    action = ctrl.get("action")
                    if action == "stop":
                        break
                    if action == "pause":
                        paused = True
                        continue
                    if action == "resume":
                        paused = False
            except asyncio.TimeoutError:
                pass

            if paused:
                await asyncio.sleep(0.05)
                continue

            ok, frame = cap.read()
            if not ok:
                tracker.finalize()
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "ended",
                            "message": "视频播放结束",
                            "feeding_summary": tracker.get_status(),
                        }
                    )
                )
                break

            detections, primary_detection = detector.detect_frame(frame)
            now = datetime.now()
            tracker.process_frame(
                frame_idx,
                [primary_detection] if primary_detection else [],
                frame_time=now,
            )
            feeding_status = tracker.get_status()
            annotated = annotate_frame(
                frame,
                primary_detection=primary_detection,
                status_text=build_status_text(feeding_status),
            )

            ok_enc, jpeg_buf = cv2.imencode(".jpg", annotated, encode_params)
            if not ok_enc:
                frame_idx += 1
                continue
            b64_str = base64.b64encode(jpeg_buf.tobytes()).decode("ascii")

            message = {
                "type": "frame",
                "timestamp": now.isoformat(),
                "frame_index": frame_idx,
                "fps": round(1.0 / max(time.time() - loop_start, 0.001), 1),
                "image": f"data:image/jpeg;base64,{b64_str}",
                "detections": [primary_detection] if primary_detection else [],
                "feeding_status": feeding_status,
            }

            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.send_text(json.dumps(message))

            frame_idx += 1

            elapsed = time.time() - loop_start
            sleep_time = target_interval - elapsed
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.send_text(
                    json.dumps({"type": "error", "message": str(exc)})
                )
        except Exception:
            pass
    finally:
        if cap is not None:
            cap.release()


@router.get("/status")
async def monitor_status():
    status = monitor_manager.get_status()
    return {
        "active_connections": len(_active_ws),
        **status,
    }
