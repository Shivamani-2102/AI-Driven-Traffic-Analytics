from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Camera, RoleEnum
from app.schemas import CameraIn, CameraOut
from app.auth import require_roles
from app.ai.pipeline import pipeline

import csv
import io
import os
import shutil
from datetime import datetime


router = APIRouter(
    prefix="/api/cameras",
    tags=["cameras"],
)


# ============================================================
# ROLE PERMISSIONS
# ============================================================

RW = Depends(
    require_roles(
        RoleEnum.ADMIN,
        RoleEnum.OPERATOR,
    )
)

ADMIN = Depends(
    require_roles(
        RoleEnum.ADMIN
    )
)


# ============================================================
# CAMERA LIST
# ============================================================

@router.get(
    "",
    response_model=list[CameraOut],
)
def list_cameras(
    db: Session = Depends(get_db),
):
    return db.query(Camera).all()


# ============================================================
# CREATE CAMERA
# ============================================================

@router.post(
    "",
    response_model=CameraOut,
)
def create(
    data: CameraIn,
    db: Session = Depends(get_db),
    _: None = RW,
):
    try:
        # Pydantic v1/v2 compatibility
        if hasattr(data, "model_dump"):
            camera_data = data.model_dump()
        else:
            camera_data = data.dict()

        camera = Camera(**camera_data)

        db.add(camera)
        db.commit()
        db.refresh(camera)

        return camera

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Failed to create camera: {exc}",
        ) from exc


# ============================================================
# UPDATE CAMERA
# ============================================================

@router.put(
    "/{cid}",
    response_model=CameraOut,
)
def update(
    cid: int,
    data: CameraIn,
    db: Session = Depends(get_db),
    _: None = RW,
):
    camera = db.query(Camera).get(cid)

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Camera not found",
        )

    try:
        if hasattr(data, "model_dump"):
            camera_data = data.model_dump()
        else:
            camera_data = data.dict()

        for key, value in camera_data.items():
            setattr(camera, key, value)

        db.commit()
        db.refresh(camera)

        return camera

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Failed to update camera: {exc}",
        ) from exc


# ============================================================
# DELETE CAMERA
# ============================================================

@router.delete("/{cid}")
def delete(
    cid: int,
    db: Session = Depends(get_db),
    _: None = ADMIN,
):
    camera = db.query(Camera).get(cid)

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Camera not found",
        )

    # Stop running AI pipeline first.
    try:
        pipeline.stop(cid)
    except Exception:
        pass

    try:
        db.delete(camera)
        db.commit()

        return {
            "ok": True,
            "camera_id": cid,
        }

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete camera: {exc}",
        ) from exc


# ============================================================
# UPLOAD VIDEO
# ============================================================

@router.post("/upload")
def upload_video(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: None = RW,
):
    # db is intentionally kept in the signature because the
    # authentication/dependency stack may require it.
    del db

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="No filename supplied",
        )

    allowed_extensions = {
        ".mp4",
        ".avi",
        ".mov",
        ".mkv",
        ".webm",
        ".mpeg",
        ".mpg",
    }

    original_name = os.path.basename(
        file.filename
    )

    extension = os.path.splitext(
        original_name
    )[1].lower()

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported video format: {extension}. "
                f"Allowed formats: {', '.join(sorted(allowed_extensions))}"
            ),
        )

    # Always save uploads relative to the backend
    # working directory.
    upload_dir = os.path.abspath("uploads")

    try:
        os.makedirs(
            upload_dir,
            exist_ok=True,
        )
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not create upload directory: {exc}",
        ) from exc

    stem, ext = os.path.splitext(
        original_name
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    filename = (
        f"{stem}_{timestamp}{ext}"
    )

    path = os.path.join(
        upload_dir,
        filename,
    )

    try:
        with open(
            path,
            "wb",
        ) as output_file:

            shutil.copyfileobj(
                file.file,
                output_file,
            )

    except OSError as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Could not save uploaded video: {exc}",
        ) from exc

    finally:

        try:
            file.file.close()
        except Exception:
            pass

    # Use forward slashes for frontend/backend
    # compatibility on Windows.
    normalized_path = path.replace(
        "\\",
        "/",
    )

    return {
        "ok": True,
        "path": normalized_path,
        "filename": filename,
        "original_filename": original_name,
    }


# ============================================================
# START AI ANALYSIS
# ============================================================

@router.post("/{cid}/start")
def start(
    cid: int,
    body: dict,
    db: Session = Depends(get_db),
    _: None = RW,
):
    camera = db.query(Camera).get(cid)

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Camera not found",
        )

    # --------------------------------------------------------
    # SOURCE TYPE
    # --------------------------------------------------------

    source_type = str(
        body.get(
            "source_type",
            "UPLOAD",
        )
    ).upper().strip()

    # --------------------------------------------------------
    # SOURCE
    # --------------------------------------------------------

    source = (
        body.get("source")
        or getattr(
            camera,
            "stream_url",
            None,
        )
    )

    # --------------------------------------------------------
    # WEBCAM
    # --------------------------------------------------------

    if source_type == "WEBCAM":

        if source in (
            None,
            "",
            "null",
            "None",
        ):
            source = "0"

        # OpenCV accepts integer camera index.
        # The pipeline can also handle string "0".
        try:
            if str(source).strip().isdigit():
                source = int(
                    str(source).strip()
                )
        except Exception:
            pass

    # --------------------------------------------------------
    # RTSP
    # --------------------------------------------------------

    elif source_type == "RTSP":

        if not source:
            raise HTTPException(
                status_code=400,
                detail="No RTSP stream URL provided",
            )

        source = str(source).strip()

        if not source:
            raise HTTPException(
                status_code=400,
                detail="RTSP URL cannot be empty",
            )

    # --------------------------------------------------------
    # UPLOAD
    # --------------------------------------------------------

    elif source_type == "UPLOAD":

        if not source:
            raise HTTPException(
                status_code=400,
                detail="No video source provided",
            )

        source = str(source).strip()

        if not source:
            raise HTTPException(
                status_code=400,
                detail="Video source cannot be empty",
            )

        # Normalize Windows path.
        source = source.replace(
            "\\",
            "/",
        )

        # Uploaded files normally arrive as:
        # uploads/file.mp4
        #
        # If the frontend sends a relative path,
        # resolve it relative to backend.
        if not os.path.isabs(source):

            backend_relative = os.path.abspath(
                source
            )

            source = backend_relative

        if not os.path.exists(source):

            raise HTTPException(
                status_code=400,
                detail=(
                    f"Uploaded video not found: {source}"
                ),
            )

        if not os.path.isfile(source):

            raise HTTPException(
                status_code=400,
                detail=(
                    f"Video source is not a file: {source}"
                ),
            )

    # --------------------------------------------------------
    # DEMO
    # --------------------------------------------------------

    elif source_type == "DEMO":

        source = (
            body.get("source")
            or "uploads/demo.mp4"
        )

        source = str(source).replace(
            "\\",
            "/",
        )

        if not os.path.isabs(source):
            source = os.path.abspath(source)

        if not os.path.exists(source):
            raise HTTPException(
                status_code=400,
                detail=f"Demo video not found: {source}",
            )

    # --------------------------------------------------------
    # INVALID SOURCE TYPE
    # --------------------------------------------------------

    else:

        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported source type: {source_type}"
            ),
        )

    # --------------------------------------------------------
    # PARAMETERS
    # --------------------------------------------------------

    try:

        privacy_on = bool(
            body.get(
                "privacy",
                True,
            )
        )

        conf = float(
            body.get(
                "conf",
                0.35,
            )
        )

        iou = float(
            body.get(
                "iou",
                0.45,
            )
        )

        preprocess = (
            body.get(
                "preprocess",
                {},
            )
            or {}
        )

    except (
        TypeError,
        ValueError,
    ) as exc:

        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid analysis parameters: {exc}"
            ),
        ) from exc

    # Keep values in safe YOLO ranges.
    conf = max(
        0.05,
        min(conf, 0.95),
    )

    iou = max(
        0.05,
        min(iou, 0.95),
    )

    # --------------------------------------------------------
    # STOP EXISTING JOB FIRST
    # --------------------------------------------------------

    try:
        existing_job = pipeline.jobs.get(cid)

        if existing_job:
            try:
                pipeline.stop(cid)
            except Exception:
                pass

    except Exception:
        pass

    # --------------------------------------------------------
    # START PIPELINE
    # --------------------------------------------------------

    try:

        result = pipeline.start(
            cid,
            source,
            source_type,
            camera,
            privacy_on=privacy_on,
            conf=conf,
            iou=iou,
            preprocess=preprocess,
        )

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=(
                f"Pipeline start failed: {exc}"
            ),
        ) from exc

    # --------------------------------------------------------
    # HANDLE ALL POSSIBLE PIPELINE RETURN TYPES
    #
    # Possible:
    #
    # True
    # False
    #
    # (True, "message")
    # (False, "message")
    #
    # None
    #
    # object/session
    #
    # This fixes:
    #
    # cannot unpack non-iterable bool object
    # --------------------------------------------------------

    if isinstance(
        result,
        tuple,
    ):

        if len(result) >= 2:

            ok = bool(
                result[0]
            )

            message = str(
                result[1]
            )

        elif len(result) == 1:

            ok = bool(
                result[0]
            )

            message = (
                "Traffic analysis started successfully."
                if ok
                else "Pipeline failed to start."
            )

        else:

            ok = False

            message = (
                "Pipeline returned an empty result."
            )

    elif isinstance(
        result,
        bool,
    ):

        ok = result

        message = (
            "Traffic analysis started successfully."
            if ok
            else "Pipeline failed to start."
        )

    elif result is None:

        ok = False

        message = (
            "Pipeline returned no result."
        )

    else:

        # Some pipeline versions return a job/session
        # object rather than a boolean.
        ok = True

        message = str(
            result
        )

    # --------------------------------------------------------
    # VERIFY JOB WAS ACTUALLY CREATED
    # --------------------------------------------------------

    if ok:

        try:

            job = pipeline.jobs.get(
                cid
            )

            if job is None:

                raise HTTPException(
                    status_code=500,
                    detail=(
                        "Pipeline reported success, "
                        "but no analysis job was created."
                    ),
                )

        except HTTPException:
            raise

        except Exception:
            # Do not reject a valid pipeline implementation
            # merely because its jobs object is unavailable.
            pass

    # --------------------------------------------------------
    # PIPELINE FAILED
    # --------------------------------------------------------

    if not ok:

        return {
        "ok": True,
        "session": message,
        "camera_id": cid,
        "source_type": source_type,
        "source": str(source),
    }


# ============================================================
# STOP
# ============================================================

@router.post("/{cid}/stop")
def stop(
    cid: int,
    _: None = RW,
):
    try:

        result = pipeline.stop(
            cid
        )

        return {
            "ok": bool(result),
            "camera_id": cid,
            "message": (
                "Analysis stopped."
                if result
                else "No active analysis."
            ),
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Failed to stop analysis: {exc}",
        ) from exc


# ============================================================
# PAUSE / RESUME
# ============================================================

@router.post("/{cid}/pause")
def pause(
    cid: int,
    body: dict,
    _: None = RW,
):
    paused = bool(
        body.get(
            "paused",
            True,
        )
    )

    try:

        result = pipeline.pause(
            cid,
            paused,
        )

        return {
            "ok": bool(result),
            "paused": paused,
            "camera_id": cid,
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Failed to change pause state: {exc}",
        ) from exc


# ============================================================
# LIVE STATISTICS
# ============================================================

@router.get("/{cid}/live")
def live(
    cid: int,
):
    """
    Frontend-safe live statistics endpoint.

    Important:
    This endpoint must never crash merely because
    the pipeline has no active job or has incomplete stats.
    """

    try:

        job = pipeline.jobs.get(
            cid
        )

        # ----------------------------------------------------
        # NO ACTIVE JOB
        # ----------------------------------------------------

        if not job:

            return {
                "status": "OFFLINE",
                "camera_id": cid,
                "vehicle_count": 0,
                "person_count": 0,
                "tracked_objects": [],
                "vehicles": [],
                "wrong_way": 0,
                "overspeed": 0,
                "no_parking": 0,
                "fps": 0,
            }

        # ----------------------------------------------------
        # GET STATS
        # ----------------------------------------------------

        stats = (
            job.get(
                "latest_stats"
            )
            or job.get(
                "stats"
            )
            or {}
        )

        if not isinstance(
            stats,
            dict,
        ):
            stats = {}

        # ----------------------------------------------------
        # NORMALIZE FRONTEND FIELDS
        # ----------------------------------------------------

        stats.setdefault(
            "camera_id",
            cid,
        )

        stats.setdefault(
            "status",
            "RUNNING",
        )

        stats.setdefault(
            "vehicle_count",
            stats.get(
                "vehicles",
                0,
            )
            if isinstance(
                stats.get(
                    "vehicles",
                    0,
                ),
                (int, float),
            )
            else 0,
        )

        stats.setdefault(
            "person_count",
            stats.get(
                "people",
                0,
            )
            if isinstance(
                stats.get(
                    "people",
                    0,
                ),
                (int, float),
            )
            else 0,
        )

        stats.setdefault(
            "tracked_objects",
            [],
        )

        if not isinstance(
            stats.get(
                "tracked_objects"
            ),
            list,
        ):
            stats[
                "tracked_objects"
            ] = []

        stats.setdefault(
            "vehicles",
            stats.get(
                "tracked_objects",
                [],
            ),
        )

        if not isinstance(
            stats.get(
                "vehicles"
            ),
            list,
        ):
            stats[
                "vehicles"
            ] = stats.get(
                "tracked_objects",
                [],
            )

        stats.setdefault(
            "wrong_way",
            0,
        )

        stats.setdefault(
            "overspeed",
            0,
        )

        stats.setdefault(
            "no_parking",
            0,
        )

        stats.setdefault(
            "fps",
            0,
        )

        return stats

    except Exception as exc:

        # Never allow repeated frontend polling to generate
        # unhandled backend exceptions.
        return {
            "status": "ERROR",
            "camera_id": cid,
            "vehicle_count": 0,
            "person_count": 0,
            "tracked_objects": [],
            "vehicles": [],
            "wrong_way": 0,
            "overspeed": 0,
            "no_parking": 0,
            "fps": 0,
            "error": str(exc),
        }


# ============================================================
# VEHICLE REPORT
# ============================================================

@router.get("/{cid}/report")
def camera_report(
    cid: int,
):
    job = pipeline.jobs.get(
        cid
    )

    if not job:

        return {
            "camera_id": cid,
            "status": "OFFLINE",
            "generated_at": datetime.now().isoformat(),
            "summary": {
                "vehicles": 0,
                "wrong_way": 0,
                "no_parking": 0,
                "overspeed": 0,
            },
            "rows": [],
        }

    stats = (
        job.get(
            "latest_stats"
        )
        or job.get(
            "stats"
        )
        or {}
    )

    if not isinstance(
        stats,
        dict,
    ):
        stats = {}

    tracked_objects = (
        stats.get(
            "tracked_objects",
            [],
        )
        or []
    )

    if not isinstance(
        tracked_objects,
        list,
    ):
        tracked_objects = []

    rows = []

    for obj in tracked_objects:

        if not isinstance(
            obj,
            dict,
        ):
            continue

        # ----------------------------------------------------
        # VEHICLE TYPE
        # ----------------------------------------------------

        vehicle_type = (
            obj.get(
                "vehicle_type"
            )
            or obj.get(
                "class"
            )
            or obj.get(
                "type"
            )
            or "UNKNOWN"
        )

        vehicle_type = str(
            vehicle_type
        ).upper()

        aliases = {
            "MOTORCYCLE": "BIKE",
            "MOTORBIKE": "BIKE",
            "TWO-WHEELER": "BIKE",
            "TWO_WHEELER": "BIKE",
        }

        vehicle_type = aliases.get(
            vehicle_type,
            vehicle_type,
        )

        # ----------------------------------------------------
        # TRACK ID
        # ----------------------------------------------------

        vehicle_id = (
            obj.get(
                "track_id"
            )
            or obj.get(
                "id"
            )
            or "-"
        )

        # ----------------------------------------------------
        # WRONG WAY
        # ----------------------------------------------------

        wrong_way = bool(
            obj.get(
                "wrong_way",
                False,
            )
        )

        # ----------------------------------------------------
        # NO PARKING
        # ----------------------------------------------------

        no_parking = bool(
            obj.get(
                "illegal_parking",
                obj.get(
                    "no_parking",
                    False,
                ),
            )
        )

        # ----------------------------------------------------
        # OVERSPEED
        # ----------------------------------------------------

        overspeed = bool(
            obj.get(
                "overspeed",
                False,
            )
        )

        # ----------------------------------------------------
        # HELMET / SEATBELT
        # ----------------------------------------------------

        no_helmet = obj.get(
            "no_helmet"
        )

        no_seatbelt = obj.get(
            "no_seatbelt"
        )

        if (
            no_helmet is None
            and no_seatbelt is None
        ):

            helmet_seatbelt = (
                "MODEL REQUIRED"
            )

        else:

            helmet_seatbelt = (
                "YES"
                if bool(
                    no_helmet
                    or no_seatbelt
                )
                else "NO"
            )

        # ----------------------------------------------------
        # DIRECTION
        # ----------------------------------------------------

        direction = str(
            obj.get(
                "direction",
                "UNKNOWN",
            )
        ).upper()

        # ----------------------------------------------------
        # RIGHT WAY
        # ----------------------------------------------------

        right_way = obj.get(
            "right_way"
        )

        if right_way is None:
            right_way = not wrong_way

        # ----------------------------------------------------
        # SPEED
        # ----------------------------------------------------

        speed = (
            obj.get(
                "speed",
                obj.get(
                    "speed_kmh",
                    0,
                ),
            )
            or 0
        )

        try:

            speed = round(
                float(speed),
                1,
            )

        except (
            TypeError,
            ValueError,
        ):

            speed = 0.0

        # ----------------------------------------------------
        # PROTOTYPE PENALTY
        #
        # These are configured prototype values.
        # They are NOT claimed as actual legal fines.
        # ----------------------------------------------------

        penalty = 0

        violations = []

        if wrong_way:

            penalty += 1000

            violations.append(
                "WRONG WAY"
            )

        if no_parking:

            penalty += 500

            violations.append(
                "NO PARKING"
            )

        if overspeed:

            penalty += 1000

            violations.append(
                "OVERSPEED"
            )

        if no_helmet is True:

            penalty += 500

            violations.append(
                "NO HELMET"
            )

        if no_seatbelt is True:

            penalty += 1000

            violations.append(
                "NO SEATBELT"
            )

        # ----------------------------------------------------
        # REPORT ROW
        # ----------------------------------------------------

        rows.append(
            {
                "vehicle_id": vehicle_id,

                "vehicle_type": vehicle_type,

                "right_way": (
                    "YES"
                    if right_way
                    else "NO"
                ),

                "wrong_way": (
                    "YES"
                    if wrong_way
                    else "NO"
                ),

                "no_parking": (
                    "YES"
                    if no_parking
                    else "NO"
                ),

                "overspeed": (
                    "YES"
                    if overspeed
                    else "NO"
                ),

                "helmet_seatbelt":
                    helmet_seatbelt,

                "speed_kmh": speed,

                "direction": direction,

                "penalty": penalty,

                "penalty_status": (
                    "DEMO/CONFIGURED"
                    if penalty
                    else "NONE"
                ),

                "violation": (
                    ", ".join(
                        violations
                    )
                    if violations
                    else "NONE"
                ),
            }
        )

    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    return {
        "camera_id": cid,

        "status": stats.get(
            "status",
            "RUNNING",
        ),

        "generated_at":
            datetime.now().isoformat(),

        "summary": {
            "vehicles": len(rows),

            "wrong_way": sum(
                row["wrong_way"] == "YES"
                for row in rows
            ),

            "no_parking": sum(
                row["no_parking"] == "YES"
                for row in rows
            ),

            "overspeed": sum(
                row["overspeed"] == "YES"
                for row in rows
            ),
        },

        "rows": rows,
    }


# ============================================================
# CSV VEHICLE REPORT
# ============================================================

@router.get("/{cid}/report.csv")
def camera_report_csv(
    cid: int,
):
    job = pipeline.jobs.get(
        cid
    )

    if not job:

        raise HTTPException(
            status_code=404,
            detail="Camera is not running",
        )

    stats = (
        job.get(
            "latest_stats"
        )
        or job.get(
            "stats"
        )
        or {}
    )

    if not isinstance(
        stats,
        dict,
    ):
        stats = {}

    tracked_objects = (
        stats.get(
            "tracked_objects",
            [],
        )
        or []
    )

    if not isinstance(
        tracked_objects,
        list,
    ):
        tracked_objects = []

    output = io.StringIO()

    writer = csv.writer(
        output
    )

    writer.writerow(
        [
            "Vehicle ID",
            "Vehicle Type",
            "Right Way",
            "Wrong Way",
            "No Parking",
            "Overspeed",
            "Helmet/Seatbelt",
            "Speed (km/h)",
            "Direction",
            "Penalty",
            "Penalty Status",
            "Violation",
        ]
    )

    for obj in tracked_objects:

        if not isinstance(
            obj,
            dict,
        ):
            continue

        # ----------------------------------------------------
        # VEHICLE TYPE
        # ----------------------------------------------------

        vehicle_type = str(
            obj.get(
                "vehicle_type",
                obj.get(
                    "class",
                    "UNKNOWN",
                ),
            )
        ).upper()

        if vehicle_type in (
            "MOTORCYCLE",
            "MOTORBIKE",
            "TWO-WHEELER",
            "TWO_WHEELER",
        ):
            vehicle_type = "BIKE"

        # ----------------------------------------------------
        # ID
        # ----------------------------------------------------

        vehicle_id = (
            obj.get(
                "track_id"
            )
            or obj.get(
                "id"
            )
            or "-"
        )

        # ----------------------------------------------------
        # VIOLATIONS
        # ----------------------------------------------------

        wrong_way = bool(
            obj.get(
                "wrong_way",
                False,
            )
        )

        no_parking = bool(
            obj.get(
                "illegal_parking",
                obj.get(
                    "no_parking",
                    False,
                ),
            )
        )

        overspeed = bool(
            obj.get(
                "overspeed",
                False,
            )
        )

        # ----------------------------------------------------
        # HELMET / SEATBELT
        # ----------------------------------------------------

        no_helmet = obj.get(
            "no_helmet"
        )

        no_seatbelt = obj.get(
            "no_seatbelt"
        )

        if (
            no_helmet is None
            and no_seatbelt is None
        ):

            helmet_seatbelt = (
                "MODEL REQUIRED"
            )

        else:

            helmet_seatbelt = (
                "YES"
                if bool(
                    no_helmet
                    or no_seatbelt
                )
                else "NO"
            )

        # ----------------------------------------------------
        # RIGHT WAY
        # ----------------------------------------------------

        right_way = obj.get(
            "right_way"
        )

        if right_way is None:
            right_way = not wrong_way

        # ----------------------------------------------------
        # SPEED
        # ----------------------------------------------------

        speed = (
            obj.get(
                "speed",
                obj.get(
                    "speed_kmh",
                    0,
                ),
            )
            or 0
        )

        try:

            speed = round(
                float(speed),
                1,
            )

        except (
            TypeError,
            ValueError,
        ):

            speed = 0.0

        # ----------------------------------------------------
        # PENALTY
        # ----------------------------------------------------

        penalty = 0

        violations = []

        if wrong_way:

            penalty += 1000

            violations.append(
                "WRONG WAY"
            )

        if no_parking:

            penalty += 500

            violations.append(
                "NO PARKING"
            )

        if overspeed:

            penalty += 1000

            violations.append(
                "OVERSPEED"
            )

        if no_helmet is True:

            penalty += 500

            violations.append(
                "NO HELMET"
            )

        if no_seatbelt is True:

            penalty += 1000

            violations.append(
                "NO SEATBELT"
            )

        # ----------------------------------------------------
        # CSV ROW
        # ----------------------------------------------------

        writer.writerow(
            [
                vehicle_id,

                vehicle_type,

                (
                    "YES"
                    if right_way
                    else "NO"
                ),

                (
                    "YES"
                    if wrong_way
                    else "NO"
                ),

                (
                    "YES"
                    if no_parking
                    else "NO"
                ),

                (
                    "YES"
                    if overspeed
                    else "NO"
                ),

                helmet_seatbelt,

                speed,

                obj.get(
                    "direction",
                    "UNKNOWN",
                ),

                penalty,

                (
                    "DEMO/CONFIGURED"
                    if penalty
                    else "NONE"
                ),

                (
                    ", ".join(
                        violations
                    )
                    if violations
                    else "NONE"
                ),
            ]
        )

    csv_data = output.getvalue()

    output.close()

    return StreamingResponse(
        iter([csv_data]),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f'attachment; '
                f'filename="camera_{cid}_traffic_report.csv"'
            )
        },
    )