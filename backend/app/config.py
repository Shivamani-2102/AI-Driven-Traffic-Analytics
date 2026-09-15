from pydantic_settings import BaseSettings
from pathlib import Path

class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./local_dev.db"
    JWT_SECRET: str = "dev-secret-change-me"
    JWT_REFRESH_SECRET: str = "dev-refresh-secret-change-me"
    CORS_ORIGINS: str = "http://localhost:3000"
    MODEL_PATH: str = "models/yolov8n.pt"
    EMERGENCY_MODEL_PATH: str = "models/emergency_vehicle.pt"
    LICENSE_PLATE_MODEL_PATH: str = "models/license_plate.pt"
    ACCIDENT_MODEL_PATH: str = "models/accident_model.pt"
    CONGESTION_MODEL_PATH: str = "models/congestion_model.pkl"
    DEFAULT_CONFIDENCE: float = 0.35
    DEFAULT_IOU: float = 0.45
    SPEED_LIMIT_KMH: float = 60.0
    PARKING_THRESHOLD_S: float = 30.0
    PRIVACY_MODE: bool = True

    class Config:
        env_file = ".env"

settings = Settings()
BASE_DIR = Path(".")
