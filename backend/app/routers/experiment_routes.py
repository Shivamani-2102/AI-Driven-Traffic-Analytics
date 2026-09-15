from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import ExperimentRun
from app.ai.congestion import congestion_model
from app.auth import require_roles, RoleEnum

router = APIRouter(prefix="/api/experiments", tags=["experiments"])

@router.get("")
def list_runs(db: Session = Depends(get_db)):
    return [{"id": r.id, "name": r.name, "condition": r.condition, "map50": r.map50,
             "precision": r.precision, "recall": r.recall, "fps": r.fps,
             "is_synthetic": r.is_synthetic} for r in db.query(ExperimentRun).all()]

@router.post("/run")
def run(body: dict, db: Session = Depends(get_db),
        user=Depends(require_roles(RoleEnum.ADMIN, RoleEnum.ANALYST))):
    condition = body.get("condition", "NORMAL")
    # Congestion model evaluation (synthetic data → clearly labeled)
    m = congestion_model.metrics or {}
    run = ExperimentRun(name=f"Congestion eval — {condition}", condition=condition,
                        precision=m.get("precision"), recall=m.get("recall"),
                        map50=None, fps=None, is_synthetic=congestion_model.is_demo,
                        result_json=str(m))
    db.add(run); db.commit()
    return {"ok": True, "metrics": m,
            "note": "Congestion metrics are from synthetic demo data. Detection mAP requires annotated ground-truth dataset — see README §15."}
