"""Privacy-by-design module. Face blur uses OpenCV Haar cascade (implemented).
License-plate blur requires a dedicated plate model — if absent we report
'License Plate Model Not Installed'. We do NOT claim COCO YOLO detects plates."""
import cv2, numpy as np, time
from app.config import settings

class PrivacyEngine:
    def __init__(self):
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        self.plate_model = None
        try:
            from ultralytics import YOLO
            self.plate_model = YOLO(settings.LICENSE_PLATE_MODEL_PATH)
        except Exception:
            self.plate_model = None

    @property
    def plate_status(self):
        return "ONLINE" if self.plate_model else "License Plate Model Not Installed"

    def process(self, frame: np.ndarray, blur_strength=35):
        t0 = time.time()
        faces = plates = 0
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        for (x, y, w, h) in self.face_cascade.detectMultiScale(gray, 1.1, 5):
            frame = self._blur(frame, x, y, w, h, blur_strength); faces += 1
        if self.plate_model:
            for r in self.plate_model.predict(frame, verbose=False):
                for b in r.boxes:
                    x1, y1, x2, y2 = map(int, b.xyxy[0])
                    frame = self._blur(frame, x1, y1, x2-x1, y2-y1, blur_strength)
                    plates += 1
        return frame, faces, plates, (time.time() - t0) * 1000

    def _blur(self, frame, x, y, w, h, k):
        x, y = max(0, x), max(0, y)
        roi = frame[y:y+h, x:x+w]
        if roi.size:
            frame[y:y+h, x:x+w] = cv2.GaussianBlur(roi, (k, k), 30)
        return frame
