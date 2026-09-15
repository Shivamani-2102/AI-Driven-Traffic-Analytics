from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, RoleEnum, SystemLog
from app.schemas import UserIn, UserOut
from app.auth import require_roles, hash_password, log_action

router = APIRouter(prefix="/api", tags=["admin"])
ADMIN = Depends(require_roles(RoleEnum.ADMIN))

@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: None = ADMIN):
    return db.query(User).all()

@router.post("/users", response_model=UserOut)
def create_user(data: UserIn, db: Session = Depends(get_db), user: User = ADMIN):
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(409, "Email exists")
    if data.role not in RoleEnum.__members__:
        raise HTTPException(400, "Invalid role")
    u = User(name=data.name, email=data.email, password_hash=hash_password(data.password),
             role=RoleEnum(data.role))
    db.add(u); log_action(db, user.email, "USER_CREATE", data.email); db.commit(); db.refresh(u)
    return u

@router.put("/users/{uid}/role")
def change_role(uid: int, role: str, db: Session = Depends(get_db), user: User = ADMIN):
    u = db.query(User).get(uid) or _404()
    u.role = RoleEnum(role); log_action(db, user.email, "USER_ROLE", f"{u.email}->{role}")
    db.commit(); return {"ok": True}

@router.delete("/users/{uid}")
def delete_user(uid: int, db: Session = Depends(get_db), user: User = ADMIN):
    u = db.query(User).get(uid) or _404()
    if u.email == user.email: raise HTTPException(400, "Cannot delete yourself")
    db.delete(u); log_action(db, user.email, "USER_DELETE", u.email); db.commit()
    return {"ok": True}

@router.get("/logs")
def logs(db: Session = Depends(get_db), _: None = ADMIN):
    return db.query(SystemLog).order_by(SystemLog.timestamp.desc()).limit(200).all()

def _404(): raise HTTPException(404, "User not found")
