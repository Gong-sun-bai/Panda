"""
Monitor router — WebSocket real-time detection endpoint.
"""

import asyncio
import base64
import json
import time
from datetime import datetime

import cv2
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from starlette.websockets import WebSocketState

from config import WS_TARGET_FPS, WS_JPEG_QUALITY
from services.detection_service import (
    DetectionService,
    annotate_frame,
    build_status_text,
)
from services.feeding_tracker import FeedingTracker

router = APIRouter()

# Track active monitor connections
_active_ws = set()


@router.websocket("/ws")
async def monitor_websocket(
    websocket: WebSocket,
    source: str = Query(default="0", description="视频源: 摄像头编号或视频文件路径"),
):
    """
    WebSocket endpoint for real-time detection.

    Query params:
        source: "0" (USB camera), or file path like "/path/to/video.mp4"

    Protocol:
        Server → Client (JSON text):
        {
            "type": "frame",
            "timestamp": "...",
            "frame_index": 123,
            "fps": 22.5,
            "image": "data:image/jpeg;base64,...",
            "detections": [...],
            "feeding_status": {...}
        }

        Client → Server (JSON text):
        {
            "type": "control",
            "action": "pause" | "resume" | "stop"
        }
    """
    await websocket.accept()
    _active_ws.add(websocket)

    # Determine video source
    video_source = int(source) if source.isdigit() else source

    cap = None
    paused = False
    detector = None

    try:
        # Open video source
        cap = cv2.VideoCapture(video_source)
        if not cap.isOpened():
            await websocket.send_text(
                json.dumps(
                    {
                        "type": "error",
                        "message": f"无法打开视频源: {source}",
                    }
                )
            )
            return

        # Get video properties
        video_fps = cap.get(cv2.CAP_PROP_FPS)
        if video_fps <= 1e-3:
            video_fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        is_live = total_frames <= 0 or source.isdigit()

        # Load detection service (singleton)
        detector = DetectionService.get_instance()

        # Feeding tracker for this session
        tracker = FeedingTracker(fps=video_fps)

        # Send initial info
        await websocket.send_text(
            json.dumps(
                {
                    "type": "info",
                    "video_fps": video_fps,
                    "total_frames": total_frames if not is_live else -1,
                    "is_live": is_live,
                    "source": source,
                }
            )
        )

        frame_idx = 0
        target_interval = 1.0 / WS_TARGET_FPS
        encode_params = [cv2.IMWRITE_JPEG_QUALITY, WS_JPEG_QUALITY]

        while True:
            loop_start = time.time()

            # Check for client messages (non-blocking)
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.001)
                ctrl = json.loads(msg)
                if ctrl.get("type") == "control":
                    action = ctrl.get("action")
                    if action == "stop":
                        break
                    elif action == "pause":
                        paused = True
                        continue
                    elif action == "resume":
                        paused = False
            except asyncio.TimeoutError:
                pass

            if paused:
                await asyncio.sleep(0.05)
                continue

            # Read frame
            ok, frame = cap.read()
            if not ok:
                if is_live:
                    await asyncio.sleep(0.1)
                    continue
                else:
                    # Video ended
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

            # Run detection
            detections, primary_detection = detector.detect_frame(frame)

            # Update feeding tracker with the primary detection only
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

            # Encode annotated frame to JPEG → base64
            ok_enc, jpeg_buf = cv2.imencode(".jpg", annotated, encode_params)
            if not ok_enc:
                frame_idx += 1
                continue
            b64_str = base64.b64encode(jpeg_buf.tobytes()).decode("ascii")

            # Build message
            message = {
                "type": "frame",
                "timestamp": now.isoformat(),
                "frame_index": frame_idx,
                "fps": round(1.0 / max(time.time() - loop_start, 0.001), 1),
                "image": f"data:image/jpeg;base64,{b64_str}",
                "detections": [primary_detection] if primary_detection else [],
                "feeding_status": feeding_status,
            }

            # Send
            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.send_text(json.dumps(message))

            frame_idx += 1

            # Frame rate throttling
            elapsed = time.time() - loop_start
            sleep_time = target_interval - elapsed
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "error",
                            "message": str(e),
                        }
                    )
                )
        except Exception:
            pass
    finally:
        if cap is not None:
            cap.release()
        _active_ws.discard(websocket)


@router.get("/status")
async def monitor_status():
    return {
        "active_connections": len(_active_ws),
    }
