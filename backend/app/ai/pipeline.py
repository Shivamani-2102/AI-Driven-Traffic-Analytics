"""
AI Traffic Analytics Pipeline
YOLOv8 + ByteTrack

Features
--------
- YOLOv8 vehicle/person detection
- ByteTrack persistent object IDs
- Vehicle classification
- Direction estimation
- Estimated speed
- Wrong-way detection
- Overspeed detection
- Illegal parking candidate detection
- Triple-riding candidate detection
- Traffic density
- Flow rate
- Congestion level
- Adaptive signal recommendation
- Privacy-preserving face blurring
- Annotated live frame generation
- Base64 JPEG WebSocket payload
- Compatible with existing camera_routes.py
"""

import base64
import cv2
import logging
import math
import os
import threading
import time
from collections import defaultdict, deque

from ultralytics import YOLO


logger = logging.getLogger(__name__)


# ============================================================
# YOLO COCO CLASSES
# ============================================================

VEHICLE_CLASSES = {
    2: "CAR",
    3: "MOTORCYCLE",
    5: "BUS",
    7: "TRUCK",
}

PERSON_CLASS = 0


# ============================================================
# OPTIONAL CUSTOM MODELS
# ============================================================

HELMET_MODEL_PATH = os.getenv(
    "TRAFFIC_HELMET_MODEL",
    ""
)

EMERGENCY_MODEL_PATH = os.getenv(
    "TRAFFIC_EMERGENCY_MODEL",
    ""
)

PLATE_MODEL_PATH = os.getenv(
    "TRAFFIC_PLATE_MODEL",
    ""
)


# ============================================================
# CONGESTION
# ============================================================

def classify_congestion(vehicle_count: int) -> str:

    if vehicle_count <= 5:
        return "LOW"

    if vehicle_count <= 12:
        return "MEDIUM"

    if vehicle_count <= 20:
        return "HIGH"

    return "SEVERE"


# ============================================================
# DIRECTION
# ============================================================

def calculate_direction(history):

    if len(history) < 5:
        return "STATIONARY", "•"

    x1, y1 = history[0]
    x2, y2 = history[-1]

    dx = x2 - x1
    dy = y2 - y1

    distance = math.hypot(dx, dy)

    if distance < 8:
        return "STATIONARY", "•"

    if abs(dx) >= abs(dy):

        if dx > 0:
            return "EAST", "→"

        return "WEST", "←"

    if dy > 0:
        return "SOUTH", "↓"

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
        self.camera_id = 1
        self.source_type = "UPLOAD"

        self.model = None

        self.current_frame = None

        self.lock = threading.RLock()

        # ----------------------------------------------------
        # Detection configuration
        # ----------------------------------------------------

        self.conf = 0.35
        self.iou = 0.45

        # ----------------------------------------------------
        # Speed configuration
        # ----------------------------------------------------

        self.speed_limit = 60.0

        # Approximate calibration.
        # Replace with calibrated value for real deployment.
        self.pixel_to_meter = 0.05

        # ----------------------------------------------------
        # Direction configuration
        # ----------------------------------------------------

        self.allowed_direction = "EAST"

        # ----------------------------------------------------
        # Privacy
        # ----------------------------------------------------

        self.privacy = True

        # ----------------------------------------------------
        # Illegal parking
        # ----------------------------------------------------

        self.parking_seconds = 15.0

        # ----------------------------------------------------
        # Tracking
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

        self.track_stationary_since = {}

        self.vehicle_types = {}

        self.vehicle_confidence = {}

        self.wrong_way_tracks = set()

        # ----------------------------------------------------
        # Runtime
        # ----------------------------------------------------

        self.frame_counter = 0

        self.latest_payload = {}

        self.status_data = self._empty_status()


    # ========================================================
    # INITIAL STATUS
    # ========================================================

    def _empty_status(self):

        return {

            "status": "IDLE",

            "running": False,

            "paused": False,

            "camera_id": self.camera_id,

            "vehicles": 0,

            "persons": 0,

            "cars": 0,

            "motorcycles": 0,

            "buses": 0,

            "trucks": 0,

            "average_speed": 0.0,

            "avg_speed": 0.0,

            "max_speed": 0.0,

            "congestion": "LOW",

            "density": 0.0,

            "flow_rate": 0,

            "fps": 0.0,

            "source_fps": 0.0,

            "wrong_way": 0,

            "overspeed": 0,

            "illegal_parking": 0,

            "no_helmet": 0,

            "triple_riding": 0,

            "emergency_vehicle": 0,

            "accident": 0,

            "speed_limit": self.speed_limit,

            "allowed_direction": self.allowed_direction,

            "signal_recommendation": "NORMAL CYCLE",

            "privacy": {

                "mode": self.privacy,

                "faces": 0,

                "plates": 0,

            },

            "tracked_objects": [],

            "timestamp": time.time(),

        }


    # ========================================================
    # RESET TRACKING
    # ========================================================

    def _reset_tracking(self):

        self.track_history.clear()

        self.speed_history.clear()

        self.previous_positions.clear()

        self.previous_time.clear()

        self.track_last_seen.clear()

        self.track_stationary_since.clear()

        self.vehicle_types.clear()

        self.vehicle_confidence.clear()

        self.wrong_way_tracks.clear()


    # ========================================================
    # START
    # ========================================================

    def start(
        self,
        source,
        camera_id=1,
        source_type="UPLOAD",
        camera=None,
        privacy=True,
        conf=0.35,
        iou=0.45,
        preprocess=None,
        privacy_on=None,
    ):

        if self.running:
            logger.warning(
                "Pipeline is already running."
            )

            return False


        # ----------------------------------------------------
        # Compatibility:
        #
        # start(source)
        #
        # OR
        #
        # start(camera_id, source, source_type, camera)
        # ----------------------------------------------------

        if (
            isinstance(source, int)
            and not isinstance(camera_id, int)
        ):

            source, camera_id = (
                camera_id,
                source,
            )


        self.source = source

        self.camera_id = int(
            camera_id or 1
        )

        self.source_type = (
            source_type or "UPLOAD"
        )


        if privacy_on is not None:
            privacy = privacy_on


        self.privacy = bool(
            privacy
        )

        self.conf = float(
            conf or 0.35
        )

        self.iou = float(
            iou or 0.45
        )
        self.preprocess = preprocess

        self._reset_tracking()


        self.running = True

        self.paused = False

        self.frame_counter = 0


        self.status_data = {
            **self._empty_status(),

            "status": "STARTING",

            "running": True,

            "camera_id": self.camera_id,

        }


        self.thread = threading.Thread(
            target=self._run,
            daemon=True,
        )


        self.thread.start()


        logger.info(
            "Camera %s pipeline started: %s",
            self.camera_id,
            self.source,
        )


        return True


    # ========================================================
    # STOP
    # ========================================================

    def stop(self, camera_id=None):

        self.running = False

        self.paused = False


        with self.lock:

            self.status_data[
                "running"
            ] = False

            self.status_data[
                "paused"
            ] = False

            self.status_data[
                "status"
            ] = "STOPPED"


        return True


    # ========================================================
    # PAUSE
    # ========================================================

    def pause(
        self,
        camera_id=None,
        paused=True,
    ):

        self.paused = bool(
            paused
        )


        with self.lock:

            self.status_data[
                "paused"
            ] = self.paused

            self.status_data[
                "status"
            ] = (
                "PAUSED"
                if self.paused
                else "RUNNING"
            )


        return True


    # ========================================================
    # RESUME
    # ========================================================

    def resume(
        self,
        camera_id=None,
    ):

        return self.pause(
            camera_id,
            False,
        )


    # ========================================================
    # STATUS
    # ========================================================

    def get_status(
        self,
        camera_id=None,
    ):

        with self.lock:

            result = dict(
                self.status_data
            )

            result[
                "camera_id"
            ] = self.camera_id

            return result


    def status(
        self,
        camera_id=None,
    ):

        return self.get_status(
            camera_id
        )


    # ========================================================
    # CURRENT FRAME
    # ========================================================

    def get_frame(
        self,
        camera_id=None,
    ):

        with self.lock:

            if self.current_frame is None:
                return None

            return self.current_frame.copy()


    # ========================================================
    # VIDEO WORKER
    # ========================================================

    def _run(self):

        cap = None


        try:

            # ------------------------------------------------
            # Source
            # ------------------------------------------------

            source = self.source


            if (
                isinstance(
                    source,
                    str
                )
                and source.strip().isdigit()
            ):

                source = int(
                    source.strip()
                )


            logger.info(
                "Opening video source: %s",
                source,
            )


            cap = cv2.VideoCapture(
                source
            )


            if not cap.isOpened():

                raise RuntimeError(
                    f"Could not open video source: {source}"
                )


            # ------------------------------------------------
            # FPS
            # ------------------------------------------------

            source_fps = cap.get(
                cv2.CAP_PROP_FPS
            )


            if (
                not source_fps
                or source_fps <= 0
            ):

                source_fps = 25.0


            # ------------------------------------------------
            # YOLO
            # ------------------------------------------------

            if self.model is None:

                logger.info(
                    "Loading YOLOv8 model..."
                )

                self.model = YOLO(
                    "yolov8n.pt"
                )

                logger.info(
                    "YOLOv8 loaded."
                )


            previous_frame_time = (
                time.perf_counter()
            )


            # =================================================
            # FRAME LOOP
            # =================================================

            while self.running:

                # ---------------------------------------------
                # Pause
                # ---------------------------------------------

                if self.paused:

                    time.sleep(
                        0.05
                    )

                    continue


                # ---------------------------------------------
                # Read frame
                # ---------------------------------------------

                ret, frame = cap.read()


                if not ret:

                    logger.info(
                        "Video source ended."
                    )

                    break


                # ---------------------------------------------
                # FPS
                # ---------------------------------------------

                now_perf = (
                    time.perf_counter()
                )

                elapsed = (
                    now_perf
                    - previous_frame_time
                )


                current_fps = (
                    1.0 / elapsed
                    if elapsed > 0
                    else 0.0
                )


                previous_frame_time = (
                    now_perf
                )


                now = time.time()


                # ---------------------------------------------
                # Optional preprocessing
                # ---------------------------------------------

                frame_for_ai = (
                    self._preprocess(
                        frame
                    )
                )


                # ---------------------------------------------
                # YOLO + ByteTrack
                # ---------------------------------------------

                try:

                    results = self.model.track(

                        frame_for_ai,

                        persist=True,

                        tracker="bytetrack.yaml",

                        conf=self.conf,

                        iou=self.iou,

                        classes=[
                            0,
                            2,
                            3,
                            5,
                            7,
                        ],

                        verbose=False,
                    )

                except Exception as exc:

                    logger.warning(
                        "ByteTrack failed: %s",
                        exc,
                    )

                    results = self.model.predict(

                        frame_for_ai,

                        conf=self.conf,

                        iou=self.iou,

                        classes=[
                            0,
                            2,
                            3,
                            5,
                            7,
                        ],

                        verbose=False,
                    )


                if not results:

                    continue


                result = results[0]


                annotated = frame.copy()


                # ---------------------------------------------
                # Counters
                # ---------------------------------------------

                vehicle_count = 0

                person_count = 0


                class_counts = {

                    "CAR": 0,

                    "MOTORCYCLE": 0,

                    "BUS": 0,

                    "TRUCK": 0,

                }


                vehicle_speeds = []

                persons = []

                tracked_objects = []


                wrong_way_count = 0

                overspeed_count = 0

                illegal_parking_count = 0

                triple_riding_count = 0


                # ---------------------------------------------
                # Detection processing
                # ---------------------------------------------

                boxes = result.boxes


                if boxes is not None:

                    for i in range(
                        len(boxes)
                    ):

                        cls_id = int(
                            boxes.cls[i].item()
                        )


                        confidence = float(
                            boxes.conf[i].item()
                        )


                        x1, y1, x2, y2 = map(
                            int,
                            boxes.xyxy[
                                i
                            ].tolist(),
                        )


                        # -------------------------------------
                        # Track ID
                        # -------------------------------------

                        if (
                            boxes.id
                            is not None
                        ):

                            track_id = int(
                                boxes.id[
                                    i
                                ].item()
                            )

                        else:

                            track_id = (
                                i + 1
                            )


                        # -------------------------------------
                        # Center
                        # -------------------------------------

                        cx = int(
                            (
                                x1 + x2
                            ) / 2
                        )

                        cy = int(
                            (
                                y1 + y2
                            ) / 2
                        )


                        # -------------------------------------
                        # Person
                        # -------------------------------------

                        if (
                            cls_id
                            == PERSON_CLASS
                        ):

                            person_count += 1


                            persons.append({

                                "track_id":
                                    track_id,

                                "bbox": [
                                    x1,
                                    y1,
                                    x2,
                                    y2,
                                ],

                                "center": [
                                    cx,
                                    cy,
                                ],

                                "confidence":
                                    round(
                                        confidence,
                                        3,
                                    ),
                            })


                            self._draw_person(
                                annotated,

                                x1,
                                y1,
                                x2,
                                y2,

                                confidence,

                                track_id,
                            )


                            continue


                        # -------------------------------------
                        # Vehicle
                        # -------------------------------------

                        if (
                            cls_id
                            not in VEHICLE_CLASSES
                        ):

                            continue


                        vehicle_name = (
                            VEHICLE_CLASSES[
                                cls_id
                            ]
                        )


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


                        # -------------------------------------
                        # Tracking history
                        # -------------------------------------

                        history = (
                            self.track_history[
                                track_id
                            ]
                        )


                        history.append(
                            (
                                cx,
                                cy,
                            )
                        )


                        # -------------------------------------
                        # Direction
                        # -------------------------------------

                        direction, arrow = (
                            calculate_direction(
                                history
                            )
                        )


                        # -------------------------------------
                        # Speed
                        # -------------------------------------

                        speed = (
                            self._calculate_speed(

                                track_id,

                                cx,
                                cy,

                                now,

                                source_fps,
                            )
                        )


                        if speed > 0:

                            vehicle_speeds.append(
                                speed
                            )


                        # -------------------------------------
                        # Violations
                        # -------------------------------------

                        wrong_way = (
                            self._detect_wrong_way(
                                direction
                            )
                        )


                        overspeed = (
                            speed
                            > self.speed_limit
                        )


                        illegal_parking = (
                            self._detect_illegal_parking(

                                track_id,

                                speed,
                            )
                        )


                        if wrong_way:

                            self.wrong_way_tracks.add(
                                track_id
                            )

                            wrong_way_count += 1


                        if overspeed:

                            overspeed_count += 1


                        if illegal_parking:

                            illegal_parking_count += 1


                        # -------------------------------------
                        # Object record
                        # -------------------------------------

                        tracked_objects.append({

                            "track_id":
                                track_id,

                            "class":
                                vehicle_name,

                            "confidence":
                                round(
                                    confidence,
                                    3,
                                ),

                            "bbox": [
                                x1,
                                y1,
                                x2,
                                y2,
                            ],

                            "center": [
                                cx,
                                cy,
                            ],

                            "speed":
                                round(
                                    speed,
                                    1,
                                ),

                            "direction":
                                direction,

                            "arrow":
                                arrow,

                            "wrong_way":
                                wrong_way,

                            "overspeed":
                                overspeed,

                            "illegal_parking":
                                illegal_parking,

                            "riders": 0,

                            "triple_riding":
                                False,

                        })


                        # -------------------------------------
                        # Box color
                        # -------------------------------------

                        if (
                            wrong_way
                            or overspeed
                            or illegal_parking
                        ):

                            box_color = (
                                0,
                                0,
                                255,
                            )

                        else:

                            box_color = (
                                0,
                                255,
                                0,
                            )


                        # -------------------------------------
                        # Bounding box
                        # -------------------------------------

                        cv2.rectangle(

                            annotated,

                            (
                                x1,
                                y1,
                            ),

                            (
                                x2,
                                y2,
                            ),

                            box_color,

                            2,
                        )


                        # -------------------------------------
                        # Trail
                        # -------------------------------------

                        self._draw_trail(

                            annotated,

                            history,
                        )


                        # -------------------------------------
                        # Label
                        # -------------------------------------

                        label_y = max(
                            25,
                            y1 - 65,
                        )


                        cv2.putText(

                            annotated,

                            (
                                f"ID:{track_id} "
                                f"{vehicle_name}"
                            ),

                            (
                                x1,
                                label_y,
                            ),

                            cv2.FONT_HERSHEY_SIMPLEX,

                            0.55,

                            box_color,

                            2,

                            cv2.LINE_AA,
                        )


                        cv2.putText(

                            annotated,

                            (
                                f"{arrow} "
                                f"{direction}"
                            ),

                            (
                                x1,
                                label_y + 20,
                            ),

                            cv2.FONT_HERSHEY_SIMPLEX,

                            0.50,

                            (
                                255,
                                255,
                                0,
                            ),

                            2,

                            cv2.LINE_AA,
                        )


                        cv2.putText(

                            annotated,

                            (
                                f"Speed: "
                                f"{speed:.1f} km/h"
                            ),

                            (
                                x1,
                                label_y + 40,
                            ),

                            cv2.FONT_HERSHEY_SIMPLEX,

                            0.48,

                            (
                                255,
                                255,
                                255,
                            ),

                            2,

                            cv2.LINE_AA,
                        )


                        cv2.putText(

                            annotated,

                            (
                                f"Conf: "
                                f"{confidence * 100:.0f}%"
                            ),

                            (
                                x1,
                                label_y + 60,
                            ),

                            cv2.FONT_HERSHEY_SIMPLEX,

                            0.45,

                            (
                                220,
                                220,
                                220,
                            ),

                            1,

                            cv2.LINE_AA,
                        )


                        # -------------------------------------
                        # Violation labels
                        # -------------------------------------

                        violation_y = min(
                            annotated.shape[0] - 10,
                            y2 + 22,
                        )


                        if wrong_way:

                            cv2.putText(

                                annotated,

                                "WRONG WAY",

                                (
                                    x1,
                                    violation_y,
                                ),

                                cv2.FONT_HERSHEY_SIMPLEX,

                                0.55,

                                (
                                    0,
                                    0,
                                    255,
                                ),

                                2,

                                cv2.LINE_AA,
                            )


                        elif overspeed:

                            cv2.putText(

                                annotated,

                                "OVERSPEED",

                                (
                                    x1,
                                    violation_y,
                                ),

                                cv2.FONT_HERSHEY_SIMPLEX,

                                0.55,

                                (
                                    0,
                                    0,
                                    255,
                                ),

                                2,

                                cv2.LINE_AA,
                            )


                # =================================================
                # TRIPLE RIDING
                # =================================================

                for vehicle in tracked_objects:

                    if (
                        vehicle["class"]
                        != "MOTORCYCLE"
                    ):
                        continue


                    x1, y1, x2, y2 = (
                        vehicle["bbox"]
                    )


                    width = max(
                        1,
                        x2 - x1,
                    )

                    height = max(
                        1,
                        y2 - y1,
                    )


                    expanded_x1 = (
                        x1
                        - int(
                            width * 0.30
                        )
                    )

                    expanded_x2 = (
                        x2
                        + int(
                            width * 0.30
                        )
                    )

                    expanded_y1 = (
                        y1
                        - int(
                            height * 0.90
                        )
                    )

                    expanded_y2 = (
                        y2
                        + int(
                            height * 0.20
                        )
                    )


                    riders = 0


                    for person in persons:

                        px, py = (
                            person["center"]
                        )


                        if (

                            expanded_x1
                            <= px
                            <= expanded_x2

                            and

                            expanded_y1
                            <= py
                            <= expanded_y2

                        ):

                            riders += 1


                    vehicle[
                        "riders"
                    ] = riders


                    if riders >= 3:

                        vehicle[
                            "triple_riding"
                        ] = True

                        triple_riding_count += 1


                # ---------------------------------------------
                # Draw motorcycle rider information
                # ---------------------------------------------

                for vehicle in tracked_objects:

                    if (
                        vehicle["class"]
                        != "MOTORCYCLE"
                    ):
                        continue


                    x1, y1, x2, y2 = (
                        vehicle["bbox"]
                    )


                    text_y = min(
                        annotated.shape[0] - 10,
                        y2 + 22,
                    )


                    if (
                        vehicle["riders"]
                        > 0
                    ):

                        cv2.putText(

                            annotated,

                            (
                                f"Riders: "
                                f"{vehicle['riders']}"
                            ),

                            (
                                x1,
                                text_y,
                            ),

                            cv2.FONT_HERSHEY_SIMPLEX,

                            0.50,

                            (
                                255,
                                255,
                                255,
                            ),

                            2,

                            cv2.LINE_AA,
                        )

                        text_y += 20


                    if vehicle[
                        "triple_riding"
                    ]:

                        cv2.putText(

                            annotated,

                            "TRIPLE RIDING",

                            (
                                x1,
                                min(
                                    annotated.shape[0] - 10,
                                    text_y,
                                ),
                            ),

                            cv2.FONT_HERSHEY_SIMPLEX,

                            0.55,

                            (
                                0,
                                0,
                                255,
                            ),

                            2,

                            cv2.LINE_AA,
                        )


                # =================================================
                # OPTIONAL CUSTOM MODELS
                # =================================================

                no_helmet_count = 0

                emergency_count = 0


                if (
                    HELMET_MODEL_PATH
                    and os.path.exists(
                        HELMET_MODEL_PATH
                    )
                ):

                    try:

                        no_helmet_count = (
                            self._helmet_detection(
                                annotated
                            )
                        )

                    except Exception as exc:

                        logger.debug(
                            "Helmet model error: %s",
                            exc,
                        )


                if (
                    EMERGENCY_MODEL_PATH
                    and os.path.exists(
                        EMERGENCY_MODEL_PATH
                    )
                ):

                    try:

                        emergency_count = (
                            self._emergency_detection(
                                annotated
                            )
                        )

                    except Exception as exc:

                        logger.debug(
                            "Emergency model error: %s",
                            exc,
                        )


                # =================================================
                # ANALYTICS
                # =================================================

                average_speed = (

                    sum(
                        vehicle_speeds
                    )
                    /
                    len(
                        vehicle_speeds
                    )

                    if vehicle_speeds

                    else 0.0

                )


                max_speed = (

                    max(
                        vehicle_speeds
                    )

                    if vehicle_speeds

                    else 0.0

                )


                congestion = (
                    classify_congestion(
                        vehicle_count
                    )
                )


                density = min(
                    vehicle_count / 40.0,
                    1.0,
                )


                flow_rate = int(

                    vehicle_count
                    * 3600
                    /
                    max(
                        source_fps,
                        1.0,
                    )

                )


                signal = (
                    self._signal_recommendation(
                        congestion
                    )
                )


                # =================================================
                # PRIVACY
                # =================================================

                face_count = 0


                if self.privacy:

                    annotated, face_count = (
                        self._blur_faces(
                            annotated
                        )
                    )


                # =================================================
                # TOP PANEL
                # =================================================

                self._draw_information_panel(

                    annotated,

                    vehicle_count,

                    person_count,

                    class_counts,

                    average_speed,

                    congestion,

                    current_fps,

                    wrong_way_count,

                    overspeed_count,

                    illegal_parking_count,

                    triple_riding_count,

                )


                # =================================================
                # ENCODE LIVE FRAME
                # =================================================

                success, buffer = (
                    cv2.imencode(

                        ".jpg",

                        annotated,

                        [
                            cv2.IMWRITE_JPEG_QUALITY,
                            72,
                        ],

                    )
                )


                frame_b64 = None


                if success:

                    frame_b64 = (
                        base64.b64encode(
                            buffer
                        ).decode(
                            "utf-8"
                        )
                    )


                # =================================================
                # LIVE PAYLOAD
                # =================================================

                payload = {

                    "status":
                        "RUNNING",

                    "running":
                        True,

                    "paused":
                        False,

                    "camera_id":
                        self.camera_id,

                    "vehicles":
                        vehicle_count,

                    "persons":
                        person_count,

                    "cars":
                        class_counts["CAR"],

                    "motorcycles":
                        class_counts[
                            "MOTORCYCLE"
                        ],

                    "buses":
                        class_counts["BUS"],

                    "trucks":
                        class_counts["TRUCK"],

                    "average_speed":
                        round(
                            average_speed,
                            2,
                        ),

                    "avg_speed":
                        round(
                            average_speed,
                            2,
                        ),

                    "max_speed":
                        round(
                            max_speed,
                            2,
                        ),

                    "congestion":
                        congestion,

                    "density":
                        round(
                            density,
                            3,
                        ),

                    "flow_rate":
                        flow_rate,

                    "fps":
                        round(
                            current_fps,
                            2,
                        ),

                    "source_fps":
                        round(
                            source_fps,
                            2,
                        ),

                    "wrong_way":
                        wrong_way_count,

                    "overspeed":
                        overspeed_count,

                    "illegal_parking":
                        illegal_parking_count,

                    "no_helmet":
                        no_helmet_count,

                    "triple_riding":
                        triple_riding_count,

                    "emergency_vehicle":
                        emergency_count,

                    # Accident detection requires a
                    # dedicated validated model.
                    "accident":
                        0,

                    "speed_limit":
                        self.speed_limit,

                    "allowed_direction":
                        self.allowed_direction,

                    "signal_recommendation":
                        signal,

                    "privacy": {

                        "mode":
                            self.privacy,

                        "faces":
                            face_count,

                        "plates":
                            0,

                    },

                    "model_status": {

                        "yolov8":
                            "Loaded",

                        "tracker":
                            "ByteTrack",

                        "helmet":
                            (
                                "Loaded"
                                if (
                                    HELMET_MODEL_PATH
                                    and
                                    os.path.exists(
                                        HELMET_MODEL_PATH
                                    )
                                )
                                else
                                "Not configured"
                            ),

                        "license_plate":
                            (
                                "Loaded"
                                if (
                                    PLATE_MODEL_PATH
                                    and
                                    os.path.exists(
                                        PLATE_MODEL_PATH
                                    )
                                )
                                else
                                "Not configured"
                            ),

                        "emergency_vehicle":
                            (
                                "Loaded"
                                if (
                                    EMERGENCY_MODEL_PATH
                                    and
                                    os.path.exists(
                                        EMERGENCY_MODEL_PATH
                                    )
                                )
                                else
                                "Not configured"
                            ),

                        "accident":
                            "Heuristic/model not configured",

                    },

                    "tracked_objects":
                        tracked_objects,

                    "timestamp":
                        time.time(),

                    "frame":
                        frame_b64,

                }


                # =================================================
                # SAVE STATE
                # =================================================

                with self.lock:

                    self.current_frame = (
                        annotated.copy()
                    )

                    self.status_data = (
                        payload
                    )

                    self.latest_payload = (
                        payload
                    )


                # =================================================
                # WEBSOCKET
                # =================================================

                self._broadcast(
                    payload
                )


                self.frame_counter += 1


        except Exception as exc:

            logger.exception(
                "Traffic pipeline error: %s",
                exc,
            )


            with self.lock:

                self.status_data = {

                    **self.status_data,

                    "status":
                        "ERROR",

                    "running":
                        False,

                    "error":
                        str(exc),

                }


        finally:

            if cap is not None:

                cap.release()


            self.running = False


            with self.lock:

                self.status_data[
                    "running"
                ] = False


                if (
                    self.status_data.get(
                        "status"
                    )
                    != "ERROR"
                ):

                    self.status_data[
                        "status"
                    ] = "FINISHED"


    # ========================================================
    # PREPROCESSING
    # ========================================================

def _preprocess(self, frame):

    try:
        if not self.preprocess:
            return frame

        mode = str(self.preprocess).lower()

        if mode in ["low_light", "night", "dark"]:
            lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)

            l, a, b = cv2.split(lab)

            clahe = cv2.createCLAHE(
                clipLimit=2.0,
                tileGridSize=(8, 8)
            )

            l = clahe.apply(l)

            enhanced = cv2.merge((l, a, b))

            frame = cv2.cvtColor(
                enhanced,
                cv2.COLOR_LAB2BGR
            )

        elif mode in ["clahe", "adverse"]:
            lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)

            l, a, b = cv2.split(lab)

            clahe = cv2.createCLAHE(
                clipLimit=2.0,
                tileGridSize=(8, 8)
            )

            l = clahe.apply(l)

            frame = cv2.cvtColor(
                cv2.merge((l, a, b)),
                cv2.COLOR_LAB2BGR
            )

        return frame

    except Exception:
        return frame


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


        if (
            track_id
            in self.previous_positions
        ):

            px, py = (
                self.previous_positions[
                    track_id
                ]
            )


            previous_time = (
                self.previous_time.get(
                    track_id,
                    now,
                )
            )


            dt = (
                now
                - previous_time
            )


            if dt <= 0:

                dt = (
                    1.0
                    /
                    max(
                        source_fps,
                        1.0,
                    )
                )


            pixel_distance = math.hypot(

                cx - px,

                cy - py,

            )


            distance_meters = (

                pixel_distance
                *
                self.pixel_to_meter

            )


            meters_per_second = (

                distance_meters
                /
                dt

            )


            speed = (

                meters_per_second
                * 3.6

            )


            speed = min(
                max(
                    speed,
                    0.0,
                ),
                180.0,
            )


        self.previous_positions[
            track_id
        ] = (
            cx,
            cy,
        )


        self.previous_time[
            track_id
        ] = now


        history = (
            self.speed_history[
                track_id
            ]
        )


        history.append(
            speed
        )


        return (

            sum(history)
            /
            len(history)

            if history

            else 0.0

        )


    # ========================================================
    # WRONG WAY
    # ========================================================

    def _detect_wrong_way(
        self,
        direction,
    ):

        if (
            direction
            == "STATIONARY"
        ):

            return False


        return (
            direction
            != self.allowed_direction
        )


    # ========================================================
    # ILLEGAL PARKING
    # ========================================================

    def _detect_illegal_parking(

        self,

        track_id,

        speed,

    ):

        now = time.time()


        if speed > 2.0:

            self.track_stationary_since.pop(
                track_id,
                None,
            )

            return False


        if (
            track_id
            not in self.track_stationary_since
        ):

            self.track_stationary_since[
                track_id
            ] = now

            return False


        duration = (

            now
            -
            self.track_stationary_since[
                track_id
            ]

        )


        return (
            duration
            >= self.parking_seconds
        )


    # ========================================================
    # SIGNAL
    # ========================================================

    def _signal_recommendation(
        self,
        congestion,
    ):

        if congestion == "SEVERE":

            return (
                "EXTEND GREEN - SEVERE TRAFFIC"
            )


        if congestion == "HIGH":

            return (
                "EXTEND GREEN - HIGH TRAFFIC"
            )


        if congestion == "MEDIUM":

            return (
                "NORMAL SIGNAL TIMING"
            )


        return "NORMAL CYCLE"


    # ========================================================
    # PRIVACY
    # ========================================================

    def _blur_faces(
        self,
        frame,
    ):

        count = 0


        try:

            cascade = (
                cv2.CascadeClassifier(

                    cv2.data.haarcascades
                    +
                    "haarcascade_frontalface_default.xml"

                )
            )


            if cascade.empty():

                return frame, 0


            gray = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2GRAY,
            )


            faces = (
                cascade.detectMultiScale(

                    gray,

                    scaleFactor=1.1,

                    minNeighbors=5,

                    minSize=(30, 30),

                )
            )


            for x, y, w, h in faces:

                roi = (
                    frame[
                        y:y+h,
                        x:x+w
                    ]
                )


                if roi.size:

                    frame[
                        y:y+h,
                        x:x+w
                    ] = cv2.GaussianBlur(

                        roi,

                        (31, 31),

                        0,

                    )


                    count += 1


        except Exception:

            pass


        return frame, count


    # ========================================================
    # OPTIONAL HELMET MODEL
    # ========================================================

    def _helmet_detection(
        self,
        frame,
    ):

        model = YOLO(
            HELMET_MODEL_PATH
        )


        result = model.predict(
            frame,
            conf=0.35,
            verbose=False,
        )[0]


        count = 0


        if result.boxes is not None:

            names = result.names


            for box in result.boxes:

                cls_id = int(
                    box.cls[0].item()
                )


                name = str(
                    names.get(
                        cls_id,
                        "",
                    )
                ).lower()


                if (
                    "no" in name
                    and
                    "helmet" in name
                ):

                    count += 1


        return count


    # ========================================================
    # OPTIONAL EMERGENCY MODEL
    # ========================================================

    def _emergency_detection(

        self,

        frame,

    ):

        model = YOLO(
            EMERGENCY_MODEL_PATH
        )


        result = model.predict(
            frame,
            conf=0.35,
            verbose=False,
        )[0]


        wanted = (

            "ambulance",

            "fire",

            "police",

            "emergency",

        )


        count = 0


        if result.boxes is not None:

            names = result.names


            for box in result.boxes:

                cls_id = int(
                    box.cls[0].item()
                )


                name = str(
                    names.get(
                        cls_id,
                        "",
                    )
                ).lower()


                if any(
                    item in name
                    for item in wanted
                ):

                    count += 1


        return count


    # ========================================================
    # TRAIL
    # ========================================================

    def _draw_trail(

        self,

        frame,

        history,

    ):

        if len(history) < 2:

            return


        points = list(
            history
        )


        for i in range(
            1,
            len(points),
        ):

            cv2.line(

                frame,

                points[
                    i - 1
                ],

                points[i],

                (
                    255,
                    180,
                    0,
                ),

                2,

            )


    # ========================================================
    # PERSON
    # ========================================================

    def _draw_person(

        self,

        frame,

        x1,

        y1,

        x2,

        y2,

        confidence,

        track_id,

    ):

        cv2.rectangle(

            frame,

            (
                x1,
                y1,
            ),

            (
                x2,
                y2,
            ),

            (
                255,
                0,
                255,
            ),

            2,

        )


        cv2.putText(

            frame,

            (
                f"PERSON "
                f"ID:{track_id} "
                f"{confidence * 100:.0f}%"
            ),

            (
                x1,
                max(
                    20,
                    y1 - 8,
                ),
            ),

            cv2.FONT_HERSHEY_SIMPLEX,

            0.45,

            (
                255,
                0,
                255,
            ),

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

        wrong_way,

        overspeed,

        illegal_parking,

        triple_riding,

    ):

        height, width = (
            frame.shape[:2]
        )


        panel_height = 155


        overlay = frame.copy()


        cv2.rectangle(

            overlay,

            (
                0,
                0,
            ),

            (
                width,
                panel_height,
            ),

            (
                15,
                15,
                15,
            ),

            -1,

        )


        cv2.addWeighted(

            overlay,

            0.84,

            frame,

            0.16,

            0,

            frame,

        )


        lines = [

            (
                "AI TRAFFIC ANALYTICS"
                " | LIVE"
            ),

            (
                f"Vehicles: {vehicle_count}  "
                f"Cars: {class_counts['CAR']}  "
                f"Bikes: {class_counts['MOTORCYCLE']}  "
                f"Buses: {class_counts['BUS']}  "
                f"Trucks: {class_counts['TRUCK']}"
            ),

            (
                f"Pedestrians: {person_count}  "
                f"Avg Speed: {average_speed:.1f} km/h"
            ),

            (
                f"Traffic: {congestion}  "
                f"Wrong-way: {wrong_way}  "
                f"Overspeed: {overspeed}"
            ),

            (
                f"Parking: {illegal_parking}  "
                f"Triple Riding: {triple_riding}"
            ),

            (
                f"Direction: {self.allowed_direction}  "
                f"Limit: {self.speed_limit:.0f} km/h"
            ),

            (
                f"FPS: {fps:.1f}"
            ),

        ]


        y = 25


        for index, text in enumerate(
            lines
        ):

            cv2.putText(

                frame,

                text,

                (
                    15,
                    y,
                ),

                cv2.FONT_HERSHEY_SIMPLEX,

                0.58
                if index == 0
                else 0.48,

                (
                    0,
                    255,
                    255,
                )
                if index in (
                    0,
                    3,
                    4,
                )
                else (
                    255,
                    255,
                    255,
                ),

                2,

                cv2.LINE_AA,

            )


            y += 21


    # ========================================================
    # WEBSOCKET BROADCAST
    # ========================================================

    def _broadcast(
        self,
        payload,
    ):

        try:

            from app.websocket_manager import (
                broadcast_sync
            )


            broadcast_sync(

                self.camera_id,

                payload,

            )


        except Exception as exc:

            # WebSocket must never stop YOLO processing.
            logger.debug(
                "WebSocket broadcast skipped: %s",
                exc,
            )


# ============================================================
# GLOBAL INSTANCE
# ============================================================

pipeline = Pipeline()

pipeline_manager = pipeline