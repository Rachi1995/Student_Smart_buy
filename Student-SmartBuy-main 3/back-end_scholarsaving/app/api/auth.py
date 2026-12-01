from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Form,
    UploadFile,
    File
)

from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

import os
import shutil
import uuid

from app.core.database import get_db
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token
)
from app.models.user import User
from app.services.auth_service import (
    get_user_by_email,
    get_user_by_enrollment,
    create_user
)
from app.core.dependencies import get_current_user
from app.services.admin_realtime import admin_realtime

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)

UPLOAD_FOLDER = "uploads/student_ids"

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)


# =====================================================
# SIGNUP
# =====================================================

@router.post("/signup")
async def signup(

    full_name: str = Form(...),
    email: str = Form(...),
    college_name: str = Form(...),
    course: str = Form(...),
    current_year: str = Form(...),
    enrollment_no: str = Form(...),
    password: str = Form(...),
    student_id: UploadFile = File(...),

    db: Session = Depends(get_db)

):

    existing = get_user_by_email(db, email)

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Email already exists"
        )

    existing = get_user_by_enrollment(
        db,
        enrollment_no
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Enrollment number already exists"
        )

    if len(password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least 8 characters"
        )

    allowed_extensions = {
        ".jpg",
        ".jpeg",
        ".png",
        ".pdf"
    }

    extension = os.path.splitext(
        student_id.filename
    )[1].lower()

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail="Only JPG, JPEG, PNG and PDF files are allowed"
        )

    filename = f"{uuid.uuid4()}{extension}"

    filepath = os.path.join(
        UPLOAD_FOLDER,
        filename
    )

    with open(filepath, "wb") as buffer:
        shutil.copyfileobj(
            student_id.file,
            buffer
        )

    user = User(

        full_name=full_name,
        email=email.lower(),
        college_name=college_name,
        course=course,
        current_year=current_year,
        enrollment_no=enrollment_no,
        password_hash=hash_password(password),
        student_id_file=filepath,
        verification_status="Pending",
        account_status="pending",
        role="student",
        active=False,

    )

    user = create_user(
        db,
        user
    )
    admin_realtime.publish("student_registered", {"user_id": user.id})

    return {
        "success": True,
        "message": "Your account has been created successfully. Your account is pending admin verification.",
        "user_id": user.id,
        "verification_status": user.verification_status
    }


# =====================================================
# LOGIN
# =====================================================

@router.post("/login")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    user = get_user_by_email(
        db,
        form_data.username
    )

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    status = (user.verification_status or "Pending").lower().replace(" ", "_")
    account_status = (user.account_status or ("active" if user.active else "inactive")).lower()
    if user.role == "student":
        if status == "pending":
            raise HTTPException(status_code=403, detail="Your account is still waiting for admin verification.")
        if status == "rejected":
            raise HTTPException(status_code=403, detail="Your student verification was rejected. Please contact support.")
        if status == "manual_review":
            raise HTTPException(status_code=403, detail="Your account is under manual review.")
        if status != "verified" or account_status != "active" or not user.active:
            raise HTTPException(status_code=403, detail="Your account is not active.")
    elif not user.active or account_status == "inactive":
        raise HTTPException(status_code=403, detail="This account is deactivated")

    if not verify_password(
        form_data.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = create_access_token(user.id, user.email, user.role)

    return {
        "success": True,
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name,
                 "role": user.role, "verification_status": user.verification_status},
    }


# =====================================================
# GET CURRENT USER
# =====================================================

@router.get("/me")
def get_me(
    user: User = Depends(get_current_user)
):

    return {

        "success": True,

        "user": {

            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "college_name": user.college_name,
            "course": user.course,
            "current_year": user.current_year,
            "enrollment_no": user.enrollment_no,
            "verification_status": user.verification_status
            ,"role": user.role

        }

    }