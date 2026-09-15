from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File,
)

from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Camera, RoleEnum
from app.schemas import CameraIn, CameraOut
from app.auth import require_roles
from app.ai.pipeline import pipeline

import os
import shutil
import uuid


# ============================================================
# ROUTER
# ============================================================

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


# ============================================================
# LIST CAMERAS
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

    camera_data = data.model_dump() if hasattr(data, "model_dump") else data.dict()

    camera = Camera(**camera_data)

    db.add(camera)
    db.commit()
    db.refresh(camera)

    return camera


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

    camera = db.query(Camera).filter(
        Camera.id == cid
    ).first()

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Camera not found",
        )

    camera_data = (
        data.model_dump()
        if hasattr(data, "model_dump")
        else data.dict()
    )

    for key, value in camera_data.items():
        setattr(camera, key, value)

    db.commit()
    db.refresh(camera)

    return camera


# ============================================================
# DELETE CAMERA
# ============================================================

@router.delete("/{cid}")
def delete(
    cid: int,
    db: Session = Depends(get_db),
    _: None = Depends(
        require_roles(RoleEnum.ADMIN)
    ),
):

    camera = db.query(Camera).filter(
        Camera.id == cid
    ).first()

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Camera not found",
        )

    # Stop pipeline first if running
    try:
        pipeline.stop(cid)
    except Exception:
        pass

    db.delete(camera)
    db.commit()

    return {
        "ok": True,
        "message": "Camera deleted successfully",
    }


# ============================================================
# UPLOAD VIDEO
# ============================================================

@router.post("/upload")
def upload_video(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: None = RW,
):

    if not file:
        raise HTTPException(
            status_code=400,
            detail="No video file received",
        )

    # --------------------------------------------------------
    # Validate filename
    # --------------------------------------------------------

    original_filename = file.filename or "video.mp4"

    extension = os.path.splitext(
        original_filename
    )[1].lower()

    allowed_extensions = {
        ".mp4",
        ".avi",
        ".mov",
        ".mkv",
        ".webm",
        ".mpeg",
        ".mpg",
    }

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported video format: {extension}. "
                f"Allowed formats: {', '.join(sorted(allowed_extensions))}"
            ),
        )

    # --------------------------------------------------------
    # Create upload directory
    # --------------------------------------------------------

    upload_dir = os.path.join(
        os.getcwd(),
        "uploads",
    )

    os.makedirs(
        upload_dir,
        exist_ok=True,
    )

    # --------------------------------------------------------
    # Generate safe unique filename
    # --------------------------------------------------------

    safe_filename = (
        f"{uuid.uuid4().hex}"
        f"{extension}"
    )

    full_path = os.path.join(
        upload_dir,
        safe_filename,
    )

    # --------------------------------------------------------
    # Save uploaded file
    # --------------------------------------------------------

    try:

        with open(
            full_path,
            "wb",
        ) as buffer:

            shutil.copyfileobj(
                file.file,
                buffer,
            )

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Failed to save video: {exc}",
        )

    finally:

        try:
            file.file.close()
        except Exception:
            pass

    # --------------------------------------------------------
    # Path used by pipeline
    # --------------------------------------------------------

    pipeline_path = os.path.join(
        "uploads",
        safe_filename,
    ).replace("\\", "/")

    file_size = os.path.getsize(
        full_path
    )

    return {
        "ok": True,
        "path": pipeline_path,
        "source": pipeline_path,
        "filename": original_filename,
        "stored_filename": safe_filename,
        "size": file_size,
        "message": "Video uploaded successfully",
    }


# ============================================================
# START CAMERA ANALYSIS
# ============================================================

@router.post("/{cid}/start")
def start(
    cid: int,
    body: dict,
    db: Session = Depends(get_db),
    _: None = RW,
):

    # --------------------------------------------------------
    # Find camera
    # --------------------------------------------------------

    camera = db.query(Camera).filter(
        Camera.id == cid
    ).first()

    if not camera:
        raise HTTPException(
            status_code=404,
            detail="Camera not found",
        )

    body = body or {}

    # --------------------------------------------------------
    # Source configuration
    # --------------------------------------------------------

    source_type = str(
        body.get(
            "source_type",
            "UPLOAD",
        )
    ).upper()

    source = body.get("source")

    # --------------------------------------------------------
    # Upload video
    # --------------------------------------------------------

    if source_type == "UPLOAD":

        if not source:
            raise HTTPException(
                status_code=400,
                detail="No uploaded video source provided",
            )

        # Make sure uploaded file actually exists
        if not os.path.exists(source):

            # Try relative path from backend directory
            backend_path = os.path.join(
                os.getcwd(),
                source,
            )

            if os.path.exists(backend_path):
                source = backend_path

            else:
                raise HTTPException(
                    status_code=404,
                    detail=f"Video file not found: {source}",
                )

    # --------------------------------------------------------
    # RTSP camera
    # --------------------------------------------------------

    elif source_type == "RTSP":

        source = (
            source
            or camera.stream_url
        )

        if not source:
            raise HTTPException(
                status_code=400,
                detail="RTSP stream URL is required",
            )

    # --------------------------------------------------------
    # Webcam
    # --------------------------------------------------------

    elif source_type == "WEBCAM":

        if source is None:
            source = 0

        try:
            source = int(source)
        except (ValueError, TypeError):
            pass

    # --------------------------------------------------------
    # Demo video
    # --------------------------------------------------------

    elif source_type == "DEMO":

        source = (
            source
            or "uploads/demo.mp4"
        )

        if not os.path.exists(source):

            raise HTTPException(
                status_code=404,
                detail=f"Demo video not found: {source}",
            )

    # --------------------------------------------------------
    # Unknown source
    # --------------------------------------------------------

    else:

        raise HTTPException(
            status_code=400,
            detail=f"Unsupported source type: {source_type}",
        )

    # --------------------------------------------------------
    # Analysis settings
    # --------------------------------------------------------

    privacy = body.get(
        "privacy",
        True,
    )

    confidence = body.get(
        "conf",
        0.35,
    )

    iou = body.get(
        "iou",
        0.45,
    )

    preprocess = body.get(
        "preprocess",
        {},
    )

    # Make sure numeric values are valid
    try:
        confidence = float(confidence)
    except (ValueError, TypeError):
        confidence = 0.35

    try:
        iou = float(iou)
    except (ValueError, TypeError):
        iou = 0.45

    confidence = max(
        0.05,
        min(confidence, 0.95),
    )

    iou = max(
        0.05,
        min(iou, 0.95),
    )

    # --------------------------------------------------------
    # Start YOLO pipeline
    # --------------------------------------------------------

    try:
        result = pipeline.start(source)

    except Exception as exc:
            raise HTTPException(
        status_code=500,
        detail=f"Pipeline start failed: {exc}",
    )

    return {
    "success": True,
    "camera_id": cid,
    "source": source,
    "message": "Traffic analysis started successfully",
    "pipeline_started": bool(result),
}

    if not result:
        raise HTTPException(
            status_code=500,
            detail="Pipeline returned no response",
        )

    try:
        ok, message = result

    except (TypeError, ValueError):

        raise HTTPException(
            status_code=500,
            detail=f"Invalid pipeline response: {result}",
        )

    if not ok:

        raise HTTPException(
            status_code=409,
            detail=str(message),
        )

    return {
        "ok": True,
        "camera_id": cid,
        "source_type": source_type,
        "source": source,
        "session": message,
        "message": "Traffic analysis started successfully",
    }


# ============================================================
# STOP CAMERA ANALYSIS
# ============================================================

@router.post("/{cid}/stop")
def stop(
    cid: int,
    _: None = RW,
):

    try:

        result = pipeline.stop(cid)

        return {
            "ok": bool(result),
            "camera_id": cid,
            "message": (
                "Analysis stopped successfully"
                if result
                else "Camera was not running"
            ),
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Failed to stop pipeline: {exc}",
        )


# ============================================================
# PAUSE / RESUME ANALYSIS
# ============================================================

@router.post("/{cid}/pause")
def pause(
    cid: int,
    body: dict,
    _: None = RW,
):

    body = body or {}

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
            "camera_id": cid,
            "paused": paused,
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Failed to pause/resume pipeline: {exc}",
        )


# ============================================================
# LIVE TRAFFIC DATA
# ============================================================

@router.get("/{cid}/live")
def live(cid: int):

    try:

        jobs = getattr(
            pipeline,
            "jobs",
            {},
        )

        job = jobs.get(cid)

        # Camera is not currently running
        if not job:

            return {
                "status": "OFFLINE",
                "camera_id": cid,
                "vehicle_count": 0,
                "car_count": 0,
                "bus_count": 0,
                "truck_count": 0,
                "motorcycle_count": 0,
                "pedestrian_count": 0,
                "average_speed": 0,
                "traffic_density": 0,
                "flow_rate": 0,
                "congestion_level": "LOW",
                "wrong_way_count": 0,
                "overspeed_count": 0,
            }

        stats = job.get(
            "latest_stats"
        )

        if not stats:

            return {
                "status": "STARTING",
                "camera_id": cid,
                "vehicle_count": 0,
                "car_count": 0,
                "bus_count": 0,
                "truck_count": 0,
                "motorcycle_count": 0,
                "pedestrian_count": 0,
                "average_speed": 0,
                "traffic_density": 0,
                "flow_rate": 0,
                "congestion_level": "LOW",
                "wrong_way_count": 0,
                "overspeed_count": 0,
            }

        # Add camera ID without modifying pipeline data
        if isinstance(stats, dict):

            response = dict(stats)

            response.setdefault(
                "camera_id",
                cid,
            )

            response.setdefault(
                "status",
                "LIVE",
            )

            return response

        return {
            "status": "LIVE",
            "camera_id": cid,
            "data": stats,
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Failed to get live traffic data: {exc}",
        )