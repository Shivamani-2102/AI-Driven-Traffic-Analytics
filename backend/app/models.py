from sqlalchemy import (Column, Integer, String, Float, Boolean, DateTime,
                        ForeignKey, Text, Enum)
from sqlalchemy.sql import func
from app.database import Base
import enum

class RoleEnum(str, enum.Enum):
    ADMIN = "ADMIN"; OPERATOR = "OPERATOR"; ANALYST = "ANALYST"; VIEWER = "VIEWER"

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(RoleEnum), default=RoleEnum.VIEWER, nullable=False)
    is_active = Column(Boolean, default=True)
    must_change_password = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_login = Column(DateTime(timezone=True), nullable=True)

class Camera(Base):
    __tablename__ = "cameras"
    id = Column(Integer, primary_key=True)
    camera_name = Column(String(120), nullable=False)
    camera_code = Column(String(40), unique=True, nullable=False)
    stream_url = Column(String(500), nullable=True)
    location_name = Column(String(200))
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    status = Column(String(20), default="OFFLINE")  # ONLINE/OFFLINE
    speed_limit_kmh = Column(Float, default=60.0)
    allowed_direction = Column(String(20), default="EAST")  # for wrong-way
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class VideoSession(Base):
    __tablename__ = "video_sessions"
    id = Column(Integer, primary_key=True)
    camera_id = Column(Integer, ForeignKey("cameras.id"))
    source_type = Column(String(30))  # UPLOAD / RTSP / WEBCAM / DEMO
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    ended_at = Column(DateTime(timezone=True), nullable=True)
    total_frames = Column(Integer, default=0)
    processing_fps = Column(Float, default=0.0)

class VehicleDetection(Base):
    __tablename__ = "vehicle_detections"
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("video_sessions.id"))
    frame_number = Column(Integer)
    vehicle_class = Column(String(30))
    confidence = Column(Float)
    x1, y1, x2, y2 = Column(Float), Column(Float), Column(Float), Column(Float)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

class VehicleTrack(Base):
    __tablename__ = "vehicle_tracks"
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("video_sessions.id"))
    tracker_id = Column(Integer)
    vehicle_class = Column(String(30))
    first_seen = Column(DateTime(timezone=True))
    last_seen = Column(DateTime(timezone=True))
    direction = Column(String(20))
    estimated_speed = Column(Float)

class TrafficMeasurement(Base):
    __tablename__ = "traffic_measurements"
    id = Column(Integer, primary_key=True)
    camera_id = Column(Integer, ForeignKey("cameras.id"))
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    vehicle_count = Column(Integer, default=0)
    car_count = Column(Integer, default=0)
    bus_count = Column(Integer, default=0)
    truck_count = Column(Integer, default=0)
    motorcycle_count = Column(Integer, default=0)
    pedestrian_count = Column(Integer, default=0)
    traffic_density = Column(Float, default=0.0)
    flow_rate = Column(Float, default=0.0)
    average_speed = Column(Float, default=0.0)
    congestion_level = Column(String(20), default="LOW")

class TrafficPrediction(Base):
    __tablename__ = "traffic_predictions"
    id = Column(Integer, primary_key=True)
    camera_id = Column(Integer)
    prediction_time = Column(DateTime(timezone=True), server_default=func.now())
    predicted_congestion = Column(String(20))
    probability = Column(Float)
    model_version = Column(String(40))

class TrafficViolation(Base):
    __tablename__ = "traffic_violations"
    id = Column(Integer, primary_key=True)
    camera_id = Column(Integer)
    session_id = Column(Integer, nullable=True)
    tracker_id = Column(Integer, nullable=True)
    violation_type = Column(String(40))
    confidence = Column(Float)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    evidence_path = Column(String(500), nullable=True)
    status = Column(String(20), default="OPEN")

class AccidentEvent(Base):
    __tablename__ = "accident_events"
    id = Column(Integer, primary_key=True)
    camera_id = Column(Integer)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    confidence = Column(Float)
    severity = Column(String(30))   # POSSIBLE / HIGH_CONFIDENCE
    evidence_path = Column(String(500), nullable=True)
    involved_trackers = Column(String(200), nullable=True)
    status = Column(String(20), default="OPEN")

class EmergencyEvent(Base):
    __tablename__ = "emergency_events"
    id = Column(Integer, primary_key=True)
    camera_id = Column(Integer)
    vehicle_type = Column(String(40))
    tracker_id = Column(Integer, nullable=True)
    confidence = Column(Float)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    status = Column(String(20), default="ACTIVE")

class SignalRecommendation(Base):
    __tablename__ = "signal_recommendations"
    id = Column(Integer, primary_key=True)
    camera_id = Column(Integer)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    current_signal_state = Column(String(40))
    recommended_action = Column(String(200))
    green_time = Column(Integer)
    reason = Column(Text)
    confidence = Column(Float)

class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    alert_type = Column(String(40), index=True)
    severity = Column(String(20))   # INFO/WARNING/HIGH/CRITICAL
    camera_id = Column(Integer, nullable=True)
    message = Column(Text)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    acknowledged_by = Column(String(180), nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)

class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True)
    generated_by = Column(String(180))
    report_type = Column(String(40))
    date_from = Column(DateTime(timezone=True))
    date_to = Column(DateTime(timezone=True))
    file_path = Column(String(500))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class SystemLog(Base):
    __tablename__ = "system_logs"
    id = Column(Integer, primary_key=True)
    user_email = Column(String(180))
    action = Column(String(80))
    detail = Column(Text)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

class PrivacyEvent(Base):
    __tablename__ = "privacy_events"
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, nullable=True)
    faces_anonymized = Column(Integer, default=0)
    plates_anonymized = Column(Integer, default=0)
    processing_ms = Column(Float, default=0.0)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

class ExperimentRun(Base):
    __tablename__ = "experiment_runs"
    id = Column(Integer, primary_key=True)
    name = Column(String(120))
    condition = Column(String(40))   # NORMAL/LOW_LIGHT/BLUR/NOISE/LOW_CONTRAST
    precision = Column(Float); recall = Column(Float)
    map50 = Column(Float); map50_95 = Column(Float)
    fps = Column(Float); latency_ms = Column(Float)
    result_json = Column(Text, nullable=True)
    is_synthetic = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
