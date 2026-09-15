"""YOLOv8 vehicle detection with honest model-status handling."""
from ultralytics import YOLO
from app.config import settings
import numpy as np

CLASS_MAP = {2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck", 0: "Pedestrian"}

class VehicleDetector:
    def __init__(self, model_path: str = None, model_size: str = "n"):
        self.model = None
        self.status = "NOT INSTALLED"
        try:
            path = model_path or settings.MODEL_PATH
            self.model = YOLO(path)
            self.status = "ONLINE"
        except Exception:
            # Fallback: try auto-download of yolov8n (official weights)
            try:
                self.model = YOLO(f"yolov8{model_size}.pt")
                self.status = "ONLINE (auto-downloaded yolov8n)"
            except Exception:
                self.status = "UNAVAILABLE"

    def detect(self, frame: np.ndarray, conf: float, iou: float):
        if self.model is None:
            return []
        res = self.model.predict(frame, conf=conf, iou=iou, verbose=False)[0]
        out = []
        for b in res.boxes:
            cls_id = int(b.cls[0])
            if cls_id not in CLASS_MAP:
                continue
            x1, y1, x2, y2 = map(float, b.xyxy[0])
            out.append({"cls": CLASS_MAP[cls_id], "conf": float(b.conf[0]),
                        "box": (x1, y1, x2, y2)})
        return out
