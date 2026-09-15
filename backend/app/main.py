from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from starlette.websockets import WebSocketDisconnect

from app.config import settings
from app.database import Base, engine, SessionLocal
from app.seed import run_seed

from app.routers import (
    auth_routes,
    admin_routes,
    camera_routes,
    traffic_routes,
    alert_routes,
    report_routes,
    experiment_routes,
)

from app.ws import manager


# ============================================================
# FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="AI-Driven Traffic Analytics API",
    description=(
        "AI-Driven Traffic Analytics using YOLOv8, "
        "Object Tracking, Traffic Prediction and Violation Detection"
    ),
    version="1.0.0",
)


# ============================================================
# CORS CONFIGURATION
# ============================================================

configured_origins = [
    origin.strip()
    for origin in (settings.CORS_ORIGINS or "").split(",")
    if origin.strip()
]

# Frontend development origins
frontend_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

allowed_origins = list(
    dict.fromkeys(
        configured_origins + frontend_origins
    )
)

print("[CORS] Allowed origins:")
for origin in allowed_origins:
    print(f"   - {origin}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# API ROUTERS
# ============================================================

app.include_router(auth_routes.router)
app.include_router(admin_routes.router)
app.include_router(camera_routes.router)
app.include_router(traffic_routes.router)
app.include_router(alert_routes.router)
app.include_router(report_routes.router)
app.include_router(experiment_routes.router)


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def seed_database():
    """
    Initialize default database records.
    """

    db = SessionLocal()

    try:
        run_seed(db)
        print("[OK] Database seed completed")

    except Exception as exc:
        print(f"[WARNING] Database seed failed: {exc}")

    finally:
        db.close()


@app.on_event("startup")
def startup():
    """
    Initialize database tables and default records.
    """

    print("=" * 60)
    print("AI-DRIVEN TRAFFIC ANALYTICS API")
    print("=" * 60)

    try:
        # Create database tables
        Base.metadata.create_all(bind=engine)

        print("[OK] Database tables initialized")

        # Seed default users/cameras/etc.
        seed_database()

    except Exception as exc:
        print(
            f"[ERROR] Database initialization failed: {exc}"
        )

    print("=" * 60)
    print("[OK] Backend startup completed")
    print("=" * 60)


# ============================================================
# WEBSOCKET
# ============================================================

@app.websocket("/ws/traffic/{camera_id}")
async def ws_traffic(
    websocket: WebSocket,
    camera_id: int,
):
    """
    WebSocket endpoint used by the frontend dashboard.

    The AI pipeline sends:
        - annotated video frames
        - vehicle counts
        - speed information
        - congestion
        - violations
        - alerts
        - emergency vehicle information
        - accident information
        - signal recommendations
    """

    print(
        f"[WS] Connection request received "
        f"for camera {camera_id}"
    )

    await manager.connect(
        camera_id,
        websocket,
    )

    print(
        f"[WS] Client connected "
        f"to camera {camera_id}"
    )

    try:

        while True:

            # Keep connection alive and allow
            # frontend messages/pings.
            await websocket.receive_text()

    except WebSocketDisconnect:

        print(
            f"[WS] Client disconnected "
            f"from camera {camera_id}"
        )

    except Exception as exc:

        print(
            f"[WS] Connection error "
            f"for camera {camera_id}: {exc}"
        )

    finally:

        try:

            result = manager.disconnect(
                camera_id,
                websocket,
            )

            # Supports both synchronous and
            # asynchronous manager.disconnect()
            if hasattr(result, "__await__"):
                await result

        except Exception as exc:

            print(
                f"[WS] Disconnect cleanup error: {exc}"
            )


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get("/api/health")
def health():
    """
    Check API and database availability.
    """

    try:

        from sqlalchemy import text

        with engine.connect() as connection:

            connection.execute(
                text("SELECT 1")
            )

        return {
            "status": "ok",
            "database": "connected",
            "service": "AI Traffic Analytics API",
            "version": "1.0.0",
        }

    except Exception as exc:

        return {
            "status": "degraded",
            "database": f"unavailable: {exc}",
            "service": "AI Traffic Analytics API",
            "version": "1.0.0",
        }


# ============================================================
# ROOT ENDPOINT
# ============================================================

@app.get("/")
def root():

    return {
        "name": "AI-Driven Traffic Analytics API",
        "version": "1.0.0",
        "status": "running",
        "ai_model": "YOLOv8",
        "tracking": "ByteTrack",
        "websocket": "/ws/traffic/{camera_id}",
        "health": "/api/health",
    }


# ============================================================
# API STATUS
# ============================================================

@app.get("/api/status")
def api_status():

    return {
        "api": "online",
        "database": "configured",
        "yolov8": "enabled",
        "tracking": "ByteTrack",
        "websocket": "enabled",
        "traffic_analytics": "enabled",
        "violation_detection": "enabled",
        "privacy_preservation": "enabled",
    }


# ============================================================
# LOCAL DEVELOPMENT
# ============================================================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )