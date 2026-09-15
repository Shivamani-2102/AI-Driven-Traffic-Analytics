from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import User, RoleEnum, SystemLog

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

def hash_password(p): return pwd.hash(p)
def verify_password(p, h): return pwd.verify(p, h)

def _token(email, role, secret, mins):
    return jwt.encode(
        {"sub": email, "role": role, "exp": datetime.now(timezone.utc) + timedelta(minutes=mins)},
        secret, algorithm="HS256")

def create_tokens(user):
    mins = 60 * 24 * 7 if False else 60  # remember handled client-side
    return (_token(user.email, user.role.value, settings.JWT_SECRET, mins),
            _token(user.email, user.role.value, settings.JWT_REFRESH_SECRET, 60 * 24 * 7))

def get_current_user(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except JWTError:
        raise HTTPException(401, "Invalid or expired token")
    user = db.query(User).filter(User.email == payload["sub"]).first()
    if not user or not user.is_active:
        raise HTTPException(401, "User inactive or not found")
    return user

def require_roles(*roles: RoleEnum):
    def dep(user: User = Depends(get_current_user)):
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                f"Role {user.role.value} not authorized for this operation")
        return user
    return dep

ROLE_MATRIX = {
    "ADMIN":      {"users": "rw", "cameras": "rw", "settings": "rw", "reports": "r", "experiments": "r", "live": "r", "analytics": "r"},
    "OPERATOR":   {"users": None, "cameras": "r",  "settings": None, "reports": None, "experiments": None, "live": "r", "analytics": "r"},
    "ANALYST":    {"users": None, "cameras": "r",  "settings": None, "reports": "r", "experiments": "r", "live": "r", "analytics": "r"},
    "VIEWER":     {"users": None, "cameras": None, "settings": None, "reports": None, "experiments": None, "live": "r", "analytics": "r"},
}

def log_action(db, email, action, detail=""):
    db.add(SystemLog(user_email=email, action=action, detail=detail)); db.commit()
