from app.models import User, RoleEnum
from app.auth import hash_password

SEED_USERS = [
    ("Admin", "admin@example.com", "Admin@123", RoleEnum.ADMIN),
    ("Operator", "operator@example.com", "Operator@123", RoleEnum.OPERATOR),
    ("Analyst", "analyst@example.com", "Analyst@123", RoleEnum.ANALYST),
    ("Viewer", "viewer@example.com", "Viewer@123", RoleEnum.VIEWER),
]

def run_seed(db):
    for name, email, pw, role in SEED_USERS:
        if not db.query(User).filter(User.email == email).first():
            db.add(User(name=name, email=email, password_hash=hash_password(pw),
                        role=role, must_change_password=True))
    db.commit()
