from sqlalchemy import Boolean, Column, Integer, String, DateTime, Float
from datetime import datetime

from app.core.database import Base


class User(Base):

    __tablename__ = "users"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    full_name = Column(
        String,
        nullable=False
    )

    email = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    college_name = Column(
        String,
        nullable=False
    )

    course = Column(
        String,
        nullable=False
    )

    current_year = Column(
        String,
        nullable=False
    )

    enrollment_no = Column(
        String,
        unique=True,
        nullable=False
    )

    password_hash = Column(
        String,
        nullable=False
    )

    role = Column(String, nullable=False, default="student", server_default="student", index=True)

    active = Column(Boolean, nullable=False, default=True, server_default="1")

    account_status = Column(String, nullable=False, default="pending", server_default="pending", index=True)

    student_id_file = Column(
        String,
        nullable=True
    )

    verification_status = Column(
        String,
        default="Pending"
    )

    # -----------------------------
    # AI Verification Fields
    # -----------------------------

    verified_student_name = Column(
        String,
        nullable=True
    )

    verified_college = Column(
        String,
        nullable=True
    )

    verified_enrollment = Column(
        String,
        nullable=True
    )

    verification_score = Column(
        Float,
        nullable=True
    )

    verification_reason = Column(
        String,
        nullable=True
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)