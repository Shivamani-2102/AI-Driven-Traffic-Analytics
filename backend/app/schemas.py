from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime

class LoginIn(BaseModel):
    email: EmailStr
    password: str
    remember: bool = False

class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: str
    name: str
    must_change_password: bool = False

class UserIn(BaseModel):
    name: str; email: EmailStr; password: str; role: str = "VIEWER"

class UserOut(BaseModel):
    id: int; name: str; email: str; role: str; is_active: bool
    class Config: from_attributes = True

class CameraIn(BaseModel):
    camera_name: str; camera_code: str
    stream_url: Optional[str] = None
    location_name: Optional[str] = None
    latitude: Optional[float] = None; longitude: Optional[float] = None
    speed_limit_kmh: float = 60.0
    allowed_direction: str = "EAST"

class CameraOut(CameraIn):
    id: int; status: str
    class Config: from_attributes = True

class AlertOut(BaseModel):
    id: int; alert_type: str; severity: str; camera_id: Optional[int]
    message: str; timestamp: datetime
    acknowledged_by: Optional[str] = None
    class Config: from_attributes = True

class PredictionOut(BaseModel):
    predicted_congestion: str
    probability: float
    model_version: str
    is_demo: bool
    features_used: list[str] = []



class SignalOut(BaseModel):
    recommended_action: str; green_time: int; reason: str
    priority_direction: str; confidence: float
    human_approval_required: bool = True
