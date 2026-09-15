"""scikit-learn congestion prediction with synthetic demo dataset generator.
Synthetic results are ALWAYS labeled is_demo=True."""
import numpy as np, pandas as pd, joblib, os
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix
from app.config import settings

FEATURES = ["vehicle_count", "density", "flow_rate", "avg_speed", "hour", "vehicle_composition"]

def congestion_level(speed, count):
    if count > 60 or (speed < 15 and count > 35): return "CRITICAL"
    if count > 40 or speed < 25: return "HIGH"
    if count > 20 or speed < 40: return "MODERATE"
    return "LOW"

def generate_synthetic(n=4000, seed=42):
    rng = np.random.default_rng(seed)
    hour = rng.integers(0, 24, n)
    base = np.where((hour >= 8) & (hour <= 10) | (hour >= 17) & (hour <= 19), 55, 18)
    count = np.clip(base + rng.normal(0, 12, n), 0, 120).astype(int)
    speed = np.clip(70 - count * 0.55 + rng.normal(0, 6, n), 3, 90)
    density = count / 100.0
    flow = count * np.clip(speed / 60, 0.1, 1.2)
    comp = rng.random(n)
    y = np.where((count > 45) | (speed < 22), "HIGH", "LOW")
    y = np.where((count > 70) | (speed < 14), "CRITICAL", y)
    return pd.DataFrame(dict(vehicle_count=count, density=density, flow_rate=flow,
                             avg_speed=speed, hour=hour, vehicle_composition=comp)), y

class CongestionModel:
    def __init__(self):
        self.model, self.version, self.is_demo = None, "v0-demo", True
        self.metrics = None
        self.load()

    def load(self):
        if os.path.exists(settings.CONGESTION_MODEL_PATH):
            self.model, self.version, self.is_demo = joblib.load(settings.CONGESTION_MODEL_PATH)
            self.version, self.is_demo = self.version, False
        else:
            self.train_demo()

    def train_demo(self):
        X, y = generate_synthetic()
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42)
        m = RandomForestClassifier(n_estimators=120, random_state=42).fit(Xtr, ytr)
        p = m.predict(Xte)
        self.metrics = dict(
            accuracy=accuracy_score(yte, p), precision=precision_score(yte, p, average="weighted", zero_division=0),
            recall=recall_score(yte, p, average="weighted", zero_division=0),
            f1=f1_score(yte, p, average="weighted", zero_division=0),
            confusion_matrix=confusion_matrix(yte, p).tolist())
        self.model, self.version, self.is_demo = m, "v0-demo(synthetic)", True

    def predict(self, vehicle_count, density, flow_rate, avg_speed, hour, comp=0.5):
        X = pd.DataFrame([[vehicle_count, density, flow_rate, avg_speed, hour, comp]], columns=FEATURES)
        proba = self.model.predict_proba(X)[0]
        cls = self.model.predict(X)[0]
        return {"predicted_congestion": str(cls), "probability": float(proba.max()),
                "model_version": self.version, "is_demo": self.is_demo}

congestion_model = CongestionModel()
