"""
DetectionService — YOLO model singleton + inference utilities.

The detector is responsible for raw frame inference only.
Temporal food-state stabilization is handled by FeedingTracker.
"""

import sys
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np

# Ensure ultralytics is importable
_ULTRA_ROOT = Path(__file__).resolve().parent.parent.parent / "ultralytics"
if _ULTRA_ROOT.exists() and str(_ULTRA_ROOT) not in sys.path:
    sys.path.insert(0, str(_ULTRA_ROOT))

from config import (
    ALLOW_CPU_FALLBACK,
    DEFAULT_MODEL_PATH,
    YOLO_CONF,
    YOLO_DEVICE,
    YOLO_IOU,
    YOLO_IMGSZ,
)

BOX_COLOR = (57, 201, 100)
STATUS_BG = (15, 23, 42)
STATUS_TEXT = (255, 255, 255)


def resolve_yolo_device(preferred: str = YOLO_DEVICE) -> str:
    """Prefer CUDA when available, otherwise fall back to CPU."""
    try:
        import torch
    except Exception:
        return "cpu"

    if preferred in {"", "auto", None}:
        return "cuda:0" if torch.cuda.is_available() else "cpu"
    if preferred == "cpu":
        return "cpu"
    if preferred.isdigit() or preferred.startswith("cuda"):
        return preferred if torch.cuda.is_available() else "cpu"
    return preferred


def is_cuda_device(device: Optional[str]) -> bool:
    device = str(device or "").strip().lower()
    return bool(device) and (device.isdigit() or device.startswith("cuda"))


def should_retry_on_cpu(exc: Exception, device: Optional[str]) -> bool:
    if not is_cuda_device(device):
        return False

    message = str(exc).lower()
    cuda_markers = (
        "cuda",
        "cudnn",
        "nvidia",
        "nvml",
        "driver",
        "invalid device ordinal",
        "not compiled with cuda",
        "no kernel image",
    )
    return any(marker in message for marker in cuda_markers)


def predict_with_fallback(
    model,
    source,
    device: Optional[str],
    conf: Optional[float] = None,
    iou: Optional[float] = None,
    imgsz: Optional[int] = None,
):
    active_device = device or "cpu"

    try:
        results = model.predict(
            source=source,
            imgsz=imgsz or YOLO_IMGSZ,
            conf=conf or YOLO_CONF,
            iou=iou or YOLO_IOU,
            device=active_device,
            verbose=False,
        )
        return results, active_device
    except Exception as exc:
        if not ALLOW_CPU_FALLBACK or not should_retry_on_cpu(exc, active_device):
            raise

        print(
            "⚠️ CUDA 推理失败，自动回落到 CPU："
            f"{active_device} -> cpu，原因: {exc}"
        )
        results = model.predict(
            source=source,
            imgsz=imgsz or YOLO_IMGSZ,
            conf=conf or YOLO_CONF,
            iou=iou or YOLO_IOU,
            device="cpu",
            verbose=False,
        )
        return results, "cpu"


def parse_yolo_detections(result, class_names: dict) -> List[Dict]:
    detections: List[Dict] = []
    boxes = result.boxes
    if boxes is None or len(boxes) == 0:
        return detections

    for i in range(len(boxes)):
        cls_id = int(boxes.cls[i].item())
        detections.append(
            {
                "class": class_names.get(cls_id, str(cls_id)),
                "class_id": cls_id,
                "confidence": round(float(boxes.conf[i].item()), 4),
                "bbox": [round(float(v), 1) for v in boxes.xyxy[i].tolist()],
            }
        )

    return detections


def select_primary_detection(detections: List[Dict]) -> Optional[Dict]:
    if not detections:
        return None
    return max(detections, key=lambda item: item["confidence"])


def build_status_text(feeding_status: Optional[dict]) -> str:
    feeding_status = feeding_status or {}
    current_food = feeding_status.get("current_food")
    candidate_food = feeding_status.get("candidate_food")
    state = feeding_status.get("state")

    if state == "EATING" and current_food:
        return f"eating {current_food}"
    if state == "CONFIRMING" and candidate_food:
        return f"tracking {candidate_food}"
    return "idle"


def annotate_frame(
    frame: np.ndarray,
    primary_detection: Optional[Dict] = None,
    status_text: str = "",
) -> np.ndarray:
    annotated = frame.copy()

    if primary_detection:
        x1, y1, x2, y2 = [int(v) for v in primary_detection["bbox"]]
        cv2.rectangle(annotated, (x1, y1), (x2, y2), BOX_COLOR, 2)

    if status_text:
        _draw_status_text(annotated, status_text)

    return annotated


def _draw_status_text(frame: np.ndarray, text: str):
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 0.85
    thickness = 2
    padding_x = 14
    padding_y = 10

    text_size, baseline = cv2.getTextSize(text, font, font_scale, thickness)
    text_width, text_height = text_size
    box_width = text_width + padding_x * 2
    box_height = text_height + padding_y * 2

    frame_width = frame.shape[1]
    x1 = max(frame_width - box_width - 24, 12)
    y1 = 20
    x2 = x1 + box_width
    y2 = y1 + box_height

    cv2.rectangle(frame, (x1, y1), (x2, y2), STATUS_BG, -1)
    cv2.putText(
        frame,
        text,
        (x1 + padding_x, y2 - padding_y - baseline),
        font,
        font_scale,
        STATUS_TEXT,
        thickness,
        cv2.LINE_AA,
    )


class DetectionService:
    """Singleton-style YOLO inference wrapper."""

    _instance: Optional["DetectionService"] = None
    _model = None
    _device = None

    @classmethod
    def get_instance(cls) -> "DetectionService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self, model_path: str = None):
        if DetectionService._model is None:
            from ultralytics import YOLO

            path = model_path or DEFAULT_MODEL_PATH
            DetectionService._device = resolve_yolo_device()
            print(f"🔧 Loading YOLO model: {path}")
            print(f"🚀 YOLO inference device: {DetectionService._device}")
            DetectionService._model = YOLO(path)
            print("✅ YOLO model loaded")

    @property
    def model(self):
        return DetectionService._model

    @property
    def device(self) -> str:
        return DetectionService._device or "cpu"

    @property
    def class_names(self) -> dict:
        return self.model.names

    def detect_frame(
        self,
        frame: np.ndarray,
        conf: float = None,
        iou: float = None,
        imgsz: int = None,
    ) -> tuple:
        """
        Run detection on a single frame.

        Returns:
            (detections, primary_detection)
        """
        results, active_device = predict_with_fallback(
            self.model,
            frame,
            device=self.device,
            conf=conf,
            iou=iou,
            imgsz=imgsz,
        )
        if active_device != self.device:
            DetectionService._device = active_device

        result = results[0]

        detections = parse_yolo_detections(result, self.class_names)
        primary_detection = select_primary_detection(detections)
        return detections, primary_detection


def load_model_in_subprocess(model_path: str = None):
    """Load a fresh YOLO model inside a subprocess (for ProcessPoolExecutor)."""
    from ultralytics import YOLO

    path = model_path or DEFAULT_MODEL_PATH
    return YOLO(path)
