"""
AI Traffic Analytics Pipeline
YOLOv8 + ByteTrack
Vehicle ID + Direction + Speed + Violations
"""

import cv2
import time
import math
import threading
import logging
from collections import defaultdict, deque

from ultralytics import YOLO



logger = logging.getLogger(__name__)


# ============================================================
# YOLO COCO CLASS NAMES
# ============================================================

VEHICLE_CLASSES = {
    2: "CAR",
    3: "MOTORCYCLE",
    5: "BUS",
    7: "TRUCK",
}

PERSON_CLASS = 0


# ============================================================
# CONGESTION
# ============================================================

def classify_congestion(vehicle_count: int) -> str:
    if vehicle_count <= 5:
        return "LOW"
    elif vehicle_count <= 12:
        return "MEDIUM"
    elif vehicle_count <= 20:
        return "HIGH"
    else:
        return "SEVERE"


# ============================================================
# DIRECTION
# ============================================================

def calculate_direction(history):
    """
    Determine direction using the movement of the tracked vehicle.
    """

    if len(history) < 5:
        return "STATIONARY", "•"

    x1, y1 = history[0]
    x2, y2 = history[-1]

    dx = x2 - x1
    dy = y2 - y1

    distance = math.sqrt(dx * dx + dy * dy)

    if distance < 8:
        return "STATIONARY", "•"

    # Horizontal movement is dominant
    if abs(dx) > abs(dy):

        if dx > 0:
            return "EAST", "→"
        else:
            return "WEST", "←"

    # Vertical movement
    if dy > 0:
        return "SOUTH", "↓"
    else:
        return "NORTH", "↑"


# ============================================================
# PIPELINE
# ============================================================

class Pipeline:

    def __init__(self):

        self.running = False
        self.paused = False

        self.thread = None

        self.source = None

        self.model = None

        self.current_frame = None

        self.status_data = {
            "running": False,
            "paused": False,
            "vehicles": 0,
            "persons": 0,
            "cars": 0,
            "motorcycles": 0,
            "buses": 0,
            "trucks": 0,
            "average_speed": 0.0,
            "congestion": "LOW",
            "fps": 0.0,
            "source_fps": 0.0,
        }

        # ----------------------------------------------------
        # Persistent tracker history
        # ----------------------------------------------------

        self.track_history = defaultdict(
            lambda: deque(maxlen=30)
        )

        self.speed_history = defaultdict(
            lambda: deque(maxlen=10)
        )

        self.previous_positions = {}

        self.previous_time = {}

        self.track_last_seen = {}

        self.vehicle_types = {}

        self.vehicle_confidence = {}

        self.wrong_way_tracks = set()

        self.lock = threading.Lock()

        # ----------------------------------------------------
        # Configuration
        # ----------------------------------------------------

        self.speed_limit = 60.0

        # Change this depending on your camera.
        # Approximate pixels -> meters calibration.
        self.pixel_to_meter = 0.05

        self.frame_counter = 0

    # ========================================================
    # START
    # ========================================================

    def start(self, source):

        if self.running:
            return False

        self.source = source

        self.running = True
        self.paused = False

        self.status_data["running"] = True
        self.status_data["paused"] = False

        self.thread = threading.Thread(
            target=self._run,
            daemon=True
        )

        self.thread.start()

        return True

    # ========================================================
    # STOP
    # ========================================================

    def stop(self):

        self.running = False
        self.paused = False

        self.status_data["running"] = False
        self.status_data["paused"] = False

        return True

    # ========================================================
    # PAUSE
    # ========================================================

    def pause(self):

        self.paused = True
        self.status_data["paused"] = True

        return True

    # ========================================================
    # RESUME
    # ========================================================

    def resume(self):

        self.paused = False
        self.status_data["paused"] = False

        return True

    # ========================================================
    # STATUS
    # ========================================================

    def get_status(self):

        with self.lock:
            return dict(self.status_data)

    # ========================================================
    # RUN
    # ========================================================

    def _run(self):

        cap = None

        try:

            # ------------------------------------------------
            # Video source
            # ------------------------------------------------

            if isinstance(self.source, str):

                if self.source.isdigit():
                    source = int(self.source)
                else:
                    source = self.source

            else:
                source = self.source

            cap = cv2.VideoCapture(source)

            if not cap.isOpened():

                logger.error(
                    "Could not open video source: %s",
                    source
                )

                self.running = False
                return

            source_fps = cap.get(
                cv2.CAP_PROP_FPS
            )

            if source_fps <= 0:
                source_fps = 25.0

            self.status_data["source_fps"] = source_fps

            # ------------------------------------------------
            # Load YOLO
            # ------------------------------------------------

            if self.model is None:

                self.model = YOLO(
                    "yolov8n.pt"
                )

            previous_frame_time = time.time()

            # =================================================
            # FRAME LOOP
            # =================================================

            while self.running:

                if self.paused:

                    time.sleep(0.1)
                    continue

                ret, frame = cap.read()

                if not ret:

                    logger.info(
                        "Video source ended."
                    )

                    break

                now = time.time()

                # ------------------------------------------------
                # FPS
                # ------------------------------------------------

                elapsed = now - previous_frame_time

                if elapsed > 0:
                    current_fps = 1.0 / elapsed
                else:
                    current_fps = 0.0

                previous_frame_time = now

                # ------------------------------------------------
                # YOLO TRACKING
                # ------------------------------------------------

                results = self.model.track(
                    frame,
                    persist=True,
                    tracker="bytetrack.yaml",
                    conf=0.35,
                    iou=0.5,
                    verbose=False,
                )

                if not results:

                    continue

                result = results[0]

                annotated = frame.copy()

                vehicle_count = 0
                person_count = 0

                class_counts = {
                    "CAR": 0,
                    "MOTORCYCLE": 0,
                    "BUS": 0,
                    "TRUCK": 0,
                }

                vehicle_speeds = []

                # =================================================
                # DETECTIONS
                # =================================================

                if result.boxes is not None:

                    boxes = result.boxes

                    for i in range(len(boxes)):

                        # -----------------------------------------
                        # Class
                        # -----------------------------------------

                        cls_id = int(
                            boxes.cls[i].item()
                        )

                        confidence = float(
                            boxes.conf[i].item()
                        )

                        # -----------------------------------------
                        # Bounding box
                        # -----------------------------------------

                        x1, y1, x2, y2 = map(
                            int,
                            boxes.xyxy[i].tolist()
                        )

                        # -----------------------------------------
                        # TRACK ID
                        # -----------------------------------------

                        if boxes.id is not None:

                            track_id = int(
                                boxes.id[i].item()
                            )

                        else:

                            # Fallback only if tracker ID unavailable
                            track_id = i + 1

                        # -----------------------------------------
                        # CENTER
                        # -----------------------------------------

                        cx = int(
                            (x1 + x2) / 2
                        )

                        cy = int(
                            (y1 + y2) / 2
                        )

                        # -----------------------------------------
                        # PERSON
                        # -----------------------------------------

                        if cls_id == PERSON_CLASS:

                            person_count += 1

                            self._draw_person(
                                annotated,
                                x1,
                                y1,
                                x2,
                                y2,
                                confidence,
                            )

                            continue

                        # -----------------------------------------
                        # VEHICLE
                        # -----------------------------------------

                        if cls_id not in VEHICLE_CLASSES:
                            continue

                        vehicle_name = VEHICLE_CLASSES[
                            cls_id
                        ]

                        vehicle_count += 1

                        class_counts[
                            vehicle_name
                        ] += 1

                        self.vehicle_types[
                            track_id
                        ] = vehicle_name

                        self.vehicle_confidence[
                            track_id
                        ] = confidence

                        # -----------------------------------------
                        # Track history
                        # -----------------------------------------

                        history = self.track_history[
                            track_id
                        ]

                        history.append(
                            (cx, cy)
                        )

                        # -----------------------------------------
                        # Direction
                        # -----------------------------------------

                        direction, arrow = (
                            calculate_direction(
                                history
                            )
                        )

                        # -----------------------------------------
                        # Speed
                        # -----------------------------------------

                        speed = self._calculate_speed(
                            track_id,
                            cx,
                            cy,
                            now,
                            source_fps,
                        )

                        if speed > 0:
                            vehicle_speeds.append(
                                speed
                            )

                        # -----------------------------------------
                        # Wrong way
                        # -----------------------------------------

                        wrong_way = (
                            self._detect_wrong_way(
                                direction
                            )
                        )

                        if wrong_way:

                            self.wrong_way_tracks.add(
                                track_id
                            )

                        # -----------------------------------------
                        # Overspeed
                        # -----------------------------------------

                        overspeed = (
                            speed > self.speed_limit
                        )

                        # -----------------------------------------
                        # Bounding box
                        # -----------------------------------------

                        if wrong_way or overspeed:

                            box_color = (
                                0,
                                0,
                                255
                            )

                        else:

                            box_color = (
                                0,
                                255,
                                0
                            )

                        cv2.rectangle(
                            annotated,
                            (x1, y1),
                            (x2, y2),
                            box_color,
                            2,
                        )

                        # -----------------------------------------
                        # Tracking trail
                        # -----------------------------------------

                        self._draw_trail(
                            annotated,
                            history
                        )

                        # -----------------------------------------
                        # LABEL
                        # -----------------------------------------

                        label_y = max(
                            25,
                            y1 - 65
                        )

                        # Main ID + type
                        cv2.putText(
                            annotated,
                            f"ID:{track_id} {vehicle_name}",
                            (x1, label_y),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.55,
                            box_color,
                            2,
                            cv2.LINE_AA,
                        )

                        # Direction
                        cv2.putText(
                            annotated,
                            f"{arrow} {direction}",
                            (
                                x1,
                                label_y + 20
                            ),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.50,
                            (255, 255, 0),
                            2,
                            cv2.LINE_AA,
                        )

                        # Speed
                        cv2.putText(
                            annotated,
                            f"Speed: {speed:.1f} km/h",
                            (
                                x1,
                                label_y + 40
                            ),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.48,
                            (255, 255, 255),
                            2,
                            cv2.LINE_AA,
                        )

                        # Confidence
                        cv2.putText(
                            annotated,
                            f"Conf: {confidence * 100:.0f}%",
                            (
                                x1,
                                label_y + 60
                            ),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.45,
                            (220, 220, 220),
                            1,
                            cv2.LINE_AA,
                        )

                        # -----------------------------------------
                        # VIOLATION
                        # -----------------------------------------

                        if wrong_way:

                            cv2.putText(
                                annotated,
                                "WRONG WAY",
                                (
                                    x1,
                                    min(
                                        frame.shape[0] - 10,
                                        y2 + 20
                                    )
                                ),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.60,
                                (0, 0, 255),
                                2,
                                cv2.LINE_AA,
                            )

                        elif overspeed:

                            cv2.putText(
                                annotated,
                                "OVERSPEED",
                                (
                                    x1,
                                    min(
                                        frame.shape[0] - 10,
                                        y2 + 20
                                    )
                                ),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.60,
                                (0, 0, 255),
                                2,
                                cv2.LINE_AA,
                            )

                # =================================================
                # TRAFFIC STATISTICS
                # =================================================

                average_speed = (
                    sum(vehicle_speeds)
                    / len(vehicle_speeds)
                    if vehicle_speeds
                    else 0.0
                )

                congestion = classify_congestion(
                    vehicle_count
                )

                # =================================================
                # TOP INFORMATION PANEL
                # =================================================

                self._draw_information_panel(
                    annotated,
                    vehicle_count,
                    person_count,
                    class_counts,
                    average_speed,
                    congestion,
                    current_fps,
                )

                # =================================================
                # UPDATE STATE
                # =================================================

                with self.lock:

                    self.current_frame = annotated

                    self.status_data = {
                        "running": True,
                        "paused": False,
                        "vehicles": vehicle_count,
                        "persons": person_count,
                        "cars": class_counts["CAR"],
                        "motorcycles": class_counts[
                            "MOTORCYCLE"
                        ],
                        "buses": class_counts["BUS"],
                        "trucks": class_counts["TRUCK"],
                        "average_speed": round(
                            average_speed,
                            2
                        ),
                        "congestion": congestion,
                        "fps": round(
                            current_fps,
                            2
                        ),
                        "source_fps": round(
                            source_fps,
                            2
                        ),
                    }

                self.frame_counter += 1

            # =================================================
            # CLEANUP
            # =================================================

        except Exception as e:

            logger.exception(
                "Pipeline error: %s",
                e
            )

        finally:

            if cap is not None:
                cap.release()

            self.running = False

            self.status_data[
                "running"
            ] = False

    # ========================================================
    # SPEED
    # ========================================================

    def _calculate_speed(
        self,
        track_id,
        cx,
        cy,
        now,
        source_fps,
    ):

        speed = 0.0

        if track_id in self.previous_positions:

            px, py = self.previous_positions[
                track_id
            ]

            previous_time = self.previous_time.get(
                track_id,
                now
            )

            dt = now - previous_time

            if dt <= 0:

                dt = 1.0 / max(
                    source_fps,
                    1.0
                )

            pixel_distance = math.sqrt(
                (cx - px) ** 2
                + (cy - py) ** 2
            )

            # pixels -> meters
            distance_meters = (
                pixel_distance
                * self.pixel_to_meter
            )

            meters_per_second = (
                distance_meters / dt
            )

            speed = (
                meters_per_second
                * 3.6
            )

            # Prevent extreme unstable readings
            speed = min(
                max(speed, 0.0),
                180.0
            )

        self.previous_positions[
            track_id
        ] = (cx, cy)

        self.previous_time[
            track_id
        ] = now

        # Smooth speed
        self.speed_history[
            track_id
        ].append(speed)

        if self.speed_history[track_id]:

            speed = (
                sum(
                    self.speed_history[
                        track_id
                    ]
                )
                /
                len(
                    self.speed_history[
                        track_id
                    ]
                )
            )

        return speed

    # ========================================================
    # WRONG WAY
    # ========================================================

    def _detect_wrong_way(
        self,
        direction,
    ):

        """
        Default camera assumption:

        EAST / WEST are treated as normal horizontal traffic.

        For real deployment, configure the allowed direction
        according to the camera's road geometry.
        """

        # ----------------------------------------------------
        # IMPORTANT:
        # Do not flag stationary objects.
        # ----------------------------------------------------

        if direction == "STATIONARY":
            return False

        # ----------------------------------------------------
        # Example configuration:
        #
        # Allowed traffic direction = EAST
        #
        # Change to your road's direction.
        # ----------------------------------------------------

        allowed_direction = "EAST"

        if direction != allowed_direction:
            return True

        return False

    # ========================================================
    # DRAW TRAIL
    # ========================================================

    def _draw_trail(
        self,
        frame,
        history,
    ):

        if len(history) < 2:
            return

        points = list(history)

        for i in range(
            1,
            len(points)
        ):

            p1 = points[i - 1]
            p2 = points[i]

            cv2.line(
                frame,
                p1,
                p2,
                (255, 180, 0),
                2,
            )

    # ========================================================
    # DRAW PERSON
    # ========================================================

    def _draw_person(
        self,
        frame,
        x1,
        y1,
        x2,
        y2,
        confidence,
    ):

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            (255, 0, 255),
            2,
        )

        cv2.putText(
            frame,
            f"PERSON {confidence * 100:.0f}%",
            (
                x1,
                max(20, y1 - 8)
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (255, 0, 255),
            2,
            cv2.LINE_AA,
        )

    # ========================================================
    # INFORMATION PANEL
    # ========================================================

    def _draw_information_panel(
        self,
        frame,
        vehicle_count,
        person_count,
        class_counts,
        average_speed,
        congestion,
        fps,
    ):

        height, width = frame.shape[:2]

        panel_height = 125

        # Background
        overlay = frame.copy()

        cv2.rectangle(
            overlay,
            (0, 0),
            (
                width,
                panel_height
            ),
            (15, 15, 15),
            -1,
        )

        cv2.addWeighted(
            overlay,
            0.85,
            frame,
            0.15,
            0,
            frame,
        )

        # Title
        cv2.putText(
            frame,
            "AI TRAFFIC ANALYTICS",
            (20, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.70,
            (0, 255, 255),
            2,
            cv2.LINE_AA,
        )

        # Counts
        cv2.putText(
            frame,
            f"Vehicles: {vehicle_count}",
            (20, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        cv2.putText(
            frame,
            f"Cars: {class_counts['CAR']}",
            (180, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        cv2.putText(
            frame,
            f"Bikes: {class_counts['MOTORCYCLE']}",
            (280, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        cv2.putText(
            frame,
            f"Buses: {class_counts['BUS']}",
            (420, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        cv2.putText(
            frame,
            f"Trucks: {class_counts['TRUCK']}",
            (530, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        # Speed
        cv2.putText(
            frame,
            f"Avg Speed: {average_speed:.1f} km/h",
            (20, 90),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 255, 255),
            2,
            cv2.LINE_AA,
        )

        # Pedestrians
        cv2.putText(
            frame,
            f"Pedestrians: {person_count}",
            (230, 90),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        # Congestion
        cv2.putText(
            frame,
            f"Traffic: {congestion}",
            (430, 90),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 255, 255),
            2,
            cv2.LINE_AA,
        )

        # FPS
        cv2.putText(
            frame,
            f"FPS: {fps:.1f}",
            (650, 90),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (200, 200, 200),
            2,
            cv2.LINE_AA,
        )

        # Legend
        cv2.putText(
            frame,
            "ID = tracked vehicle | Arrow = direction | Speed = estimated",
            (
                20,
                115
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.40,
            (180, 180, 180),
            1,
            cv2.LINE_AA,
        )


# ============================================================
# GLOBAL PIPELINE INSTANCE
# ============================================================

pipeline = Pipeline()

pipeline_manager = pipeline