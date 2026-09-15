from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from app.database import get_db
from app.models import (TrafficMeasurement, TrafficViolation, AccidentEvent,
                        EmergencyEvent, Alert, Camera)
from app.schemas import PredictionOut, SignalOut
from app.ai.congestion import congestion_model
from app.ai import signal as sigmod
from app.ai.pipeline import pipeline
from app.auth import get_current_user

router = APIRouter(prefix="/api", tags=["traffic"])

@router.get("/traffic/live")
def live(db: Session = Depends(get_db)):
    cams = db.query(Camera).all()
    out = []
    for c in cams:
        job = pipeline.jobs.get(c.id)
        m = (db.query(TrafficMeasurement).filter(TrafficMeasurement.camera_id == c.id)
             .order_by(TrafficMeasurement.timestamp.desc()).first())
        out.append({"camera": c.camera_code, "id": c.id, "name": c.camera_name,
                    "lat": c.latitude, "lon": c.longitude,
                    "status": "ONLINE" if job else "OFFLINE",
                    "congestion": m.congestion_level if m else "LOW",
                    "vehicle_count": m.vehicle_count if m else 0,
                    "avg_speed": m.average_speed if m else 0.0})
    return out

@router.get("/traffic/history")
def history(camera_id: int = Query(None), days: int = 7, db: Session = Depends(get_db)):
    since = datetime.utcnow() - timedelta(days=days)
    q = db.query(TrafficMeasurement).filter(TrafficMeasurement.timestamp >= since)
    if camera_id: q = q.filter(TrafficMeasurement.camera_id == camera_id)
    rows = q.order_by(TrafficMeasurement.timestamp).all()
    return [{"timestamp": r.timestamp.isoformat(), "vehicle_count": r.vehicle_count,
             "avg_speed": r.average_speed, "congestion": r.congestion_level,
             "flow_rate": r.flow_rate} for r in rows]

@router.get("/vehicles")
def vehicles(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = (db.query(TrafficMeasurement).order_by(TrafficMeasurement.timestamp.desc()).limit(50).all())
    agg = {"car": 0, "bus": 0, "truck": 0, "motorcycle": 0, "pedestrian": 0}
    for r in rows:
        agg["car"] += r.car_count; agg["bus"] += r.bus_count
        agg["truck"] += r.truck_count; agg["motorcycle"] += r.motorcycle_count
        agg["pedestrian"] += r.pedestrian_count
    return {"recent": [{"t": r.timestamp.isoformat(), "count": r.vehicle_count} for r in reversed(rows)], "distribution": agg}

@router.get("/violations")
def violations(db: Session = Depends(get_db)):
    rows = db.query(TrafficViolation).order_by(TrafficViolation.timestamp.desc()).limit(100).all()
    by_type = dict(db.query(TrafficViolation.violation_type, func.count()).group_by(TrafficViolation.violation_type).all())
    return {"recent": [{"id": r.id, "type": r.violation_type, "confidence": r.confidence,
                        "timestamp": r.timestamp.isoformat(), "camera_id": r.camera_id} for r in rows],
            "by_type": by_type}

@router.get("/accidents")
def accidents(db: Session = Depends(get_db)):
    rows = db.query(AccidentEvent).order_by(AccidentEvent.timestamp.desc()).limit(50).all()
    return [{"id": r.id, "severity": r.severity, "confidence": r.confidence,
             "timestamp": r.timestamp.isoformat()} for r in rows]

@router.get("/emergency-events")
def emergency(db: Session = Depends(get_db)):
    return db.query(EmergencyEvent).order_by(EmergencyEvent.timestamp.desc()).limit(50).all()

@router.get("/congestion/prediction", response_model=PredictionOut)
def predict(camera_id: int = None, db: Session = Depends(get_db)):
    m = (db.query(TrafficMeasurement).order_by(TrafficMeasurement.timestamp.desc())
         .filter(TrafficMeasurement.camera_id == camera_id).first() if camera_id
         else db.query(TrafficMeasurement).order_by(TrafficMeasurement.timestamp.desc()).first())
    count, speed = (m.vehicle_count, m.average_speed) if m else (15, 45.0)
    res = congestion_model.predict(count, count/100.0, count*0.8, speed, datetime.now().hour)
    if congestion_model.is_demo:
        res["note"] = "DEMO: trained on synthetic data — not real-world experimental results"
    return res

@router.get("/signal/recommendation", response_model=SignalOut)
def signal_rec(camera_id: int = None, db: Session = Depends(get_db)):
    m = (db.query(TrafficMeasurement).order_by(TrafficMeasurement.timestamp.desc()).first())
    ns, ew = (m.vehicle_count / 60.0, 0.2) if m else (0.3, 0.3)
    emergency_present = db.query(EmergencyEvent).filter(EmergencyEvent.status == "ACTIVE").count() > 0
    rec = sigmod.recommend(ns, ew, emergency_present, "NORTH-SOUTH" if emergency_present else None)
    return SignalOut(**rec)
