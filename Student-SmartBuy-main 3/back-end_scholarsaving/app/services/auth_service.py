from sqlalchemy.orm import Session
from app.models.user import User


def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(
        User.email == email.lower()
    ).first()


def get_user_by_enrollment(db: Session, enrollment_no: str):
    return db.query(User).filter(
        User.enrollment_no == enrollment_no
    ).first()


def create_user(db: Session, user: User):
    db.add(user)
    db.commit()
    db.refresh(user)
    return user