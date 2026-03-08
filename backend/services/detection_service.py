"""
DetectionService — YOLO model singleton + inference utilities.

The model is loaded once and shared across the FastAPI process.
For subprocess workers (video tasks), each worker loads its own model.
"""

import sys
from pathlib import Path
from typing import List, Dict, Optional

import cv2
import numpy as np

# Ensure ultralytics is importable
_ULTRA_ROOT = Path(__file__).resolve().parent.parent.parent / "ultralytics"
if _ULTRA_ROOT.exists() and str(_ULTRA_ROOT) not in sys.path:
    sys.path.insert(0, str(_ULTRA_ROOT))

from config import DEFAULT_MODEL_PATH, YOLO_CONF, YOLO_IOU, YOLO_IMGSZ


class DetectionService:
    """Singleton-style YOLO inference wrapper."""

    _instance: Optional["DetectionService"] = None
    _model = None

    @classmethod
    def get_instance(cls) -> "DetectionService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self, model_path: str = None):
        if DetectionService._model is None:
            from ultralytics import YOLO

            path = model_path or DEFAULT_MODEL_PATH
            print(f"🔧 Loading YOLO model: {path}")
            DetectionService._model = YOLO(path)
            print("✅ YOLO model loaded")

    @property
    def model(self):
        return DetectionService._model

    @property
    def class_names(self) -> dict:
        """Return {class_id: class_name} mapping from the loaded model."""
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
            (annotated_frame, detections)
            detections: list of dict with keys:
                class, class_id, confidence, bbox [x1, y1, x2, y2]
        """
        results = self.model.predict(
            source=frame,
            imgsz=imgsz or YOLO_IMGSZ,
            conf=conf or YOLO_CONF,
            iou=iou or YOLO_IOU,
            verbose=False,
        )
        result = results[0]

        # Parse detections
        detections: List[Dict] = []
        boxes = result.boxes
        if boxes is not None and len(boxes) > 0:
            for i in range(len(boxes)):
                cls_id = int(boxes.cls[i].item())
                detections.append(
                    {
                        "class": self.class_names.get(cls_id, str(cls_id)),
                        "class_id": cls_id,
                        "confidence": round(float(boxes.conf[i].item()), 4),
                        "bbox": [round(float(v), 1) for v in boxes.xyxy[i].tolist()],
                    }
                )

        # Annotated frame
        annotated = result.plot(line_width=2)

        return annotated, detections


def load_model_in_subprocess(model_path: str = None):
    """Load a fresh YOLO model inside a subprocess (for ProcessPoolExecutor)."""
    from ultralytics import YOLO

    path = model_path or DEFAULT_MODEL_PATH
    return YOLO(path)
