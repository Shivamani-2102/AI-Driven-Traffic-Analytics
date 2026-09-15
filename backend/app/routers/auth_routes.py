from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from app.database import get_db
from app.models import User, RoleEnum
from app.schemas import LoginIn, TokenOut, UserOut
from app.auth import verify_password, create_tokens, get_current_user, require_roles, log_action, hash_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

@router.post("/login", response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), remember: bool = False, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(403, "Account disabled. Contact administrator.")
    user.last_login = datetime.now(timezone.utc)
    log_action(db, user.email, "LOGIN")
    access, refresh = create_tokens(user)
    return TokenOut(access_token=access, refresh_token=refresh, role=user.role.value,
                    name=user.name, must_change_password=user.must_change_password)

@router.post("/register", response_model=UserOut)
def register(data: LoginIn, db: Session = Depends(get_db)):
    # Public self-registration creates VIEWER accounts only.
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(409, "Email already registered")
    u = User(name=data.email.split("@")[0], email=data.email,
             password_hash=hash_password(data.password), role=RoleEnum.VIEWER)
    db.add(u); db.commit(); db.refresh(u)
    return u

@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"email": user.email, "name": user.name, "role": user.role.value}
