from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from app.database import get_db
from app.models import Alert, RoleEnum
from app.auth import get_current_user, require_roles

router = APIRouter(prefix="/api/alerts", tags=["alerts"])

@router.get("")
def list_alerts(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.query(Alert).order_by(Alert.timestamp.desc()).limit(100).all()
    return [{"id": a.id, "alert_type": a.alert_type, "severity": a.severity,
             "camera_id": a.camera_id, "message": a.message,
             "timestamp": a.timestamp.isoformat(),
             "acknowledged_by": a.acknowledged_by} for a in rows]

@router.post("/{aid}/acknowledge")
def acknowledge(aid: int, db: Session = Depends(get_db),
                user=Depends(require_roles(RoleEnum.ADMIN, RoleEnum.OPERATOR))):
    a = db.query(Alert).get(aid)
    if not a: raise HTTPException(404)
    a.acknowledged_by = user.email
    a.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}
