from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from datetime import datetime
import csv, os
from app.database import get_db
from app.models import Report, TrafficMeasurement, TrafficViolation, RoleEnum
from app.auth import require_roles, log_action

router = APIRouter(prefix="/api/reports", tags=["reports"])

@router.get("")
def list_reports(db: Session = Depends(get_db), user=Depends(require_roles(RoleEnum.ADMIN, RoleEnum.ANALYST))):
    return [{"id": r.id, "type": r.report_type, "from": r.date_from, "to": r.date_to,
             "file": r.file_path, "by": r.generated_by} for r in db.query(Report).all()]

@router.post("/generate")
def generate(body: dict, db: Session = Depends(get_db),
             user=Depends(require_roles(RoleEnum.ADMIN, RoleEnum.ANALYST))):
    rtype = body.get("report_type", "Traffic Report")
    date_from = datetime.fromisoformat(body["date_from"])
    date_to = datetime.fromisoformat(body["date_to"])
    os.makedirs("reports", exist_ok=True)
    fname = f"reports/{rtype.replace(' ', '_')}_{datetime.utcnow():%Y%m%d%H%M%S}.csv"
    with open(fname, "w", newline="") as f:
        w = csv.writer(f)
        if rtype == "Violation Report":
            rows = db.query(TrafficViolation).filter(TrafficViolation.timestamp.between(date_from, date_to)).all()
            w.writerow(["id", "type", "confidence", "camera_id", "timestamp"])
            for r in rows: w.writerow([r.id, r.violation_type, r.confidence, r.camera_id, r.timestamp])
        else:
            rows = db.query(TrafficMeasurement).filter(TrafficMeasurement.timestamp.between(date_from, date_to)).all()
            w.writerow(["timestamp", "vehicle_count", "avg_speed", "flow_rate", "congestion"])
            for r in rows: w.writerow([r.timestamp, r.vehicle_count, r.average_speed, r.flow_rate, r.congestion_level])
    rep = Report(generated_by=user.email, report_type=rtype, date_from=date_from,
                 date_to=date_to, file_path=fname)
    db.add(rep); log_action(db, user.email, "REPORT_GENERATE", rtype); db.commit()
    return {"ok": True, "file": fname, "report_id": rep.id}

@router.get("/download/{rid}")
def download(rid: int, db: Session = Depends(get_db), user=Depends(require_roles(RoleEnum.ADMIN, RoleEnum.ANALYST))):
    r = db.query(Report).get(rid)
    if not r or not os.path.exists(r.file_path): raise FileNotFoundError
    return FileResponse(r.file_path, filename=os.path.basename(r.file_path))
