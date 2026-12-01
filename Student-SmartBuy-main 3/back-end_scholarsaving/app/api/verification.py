from fastapi import (
    APIRouter,
    UploadFile,
    File,
    HTTPException,
    Depends
)

from sqlalchemy.orm import Session

import os
import shutil
import uuid
import json

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.services.gemini_service import verify_student_id


router = APIRouter(
    prefix="/api/verification",
    tags=["Student Verification"]
)

UPLOAD_FOLDER = "uploads"

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)


@router.post("/student-id")
async def verify_student(

    student_id: UploadFile = File(...),

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_user)

    

):
    

    # -----------------------------
    # File Validation
    # -----------------------------

    allowed_extensions = [
        ".jpg",
        ".jpeg",
        ".png"
    ]

    extension = os.path.splitext(
        student_id.filename
    )[1].lower()

    if extension not in allowed_extensions:

        raise HTTPException(
            status_code=400,
            detail="Only JPG, JPEG and PNG files are allowed."
        )

    # -----------------------------
    # Save Image
    # -----------------------------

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

    try:

        # -----------------------------
        # Gemini AI Verification
        # -----------------------------

        response = verify_student_id(filepath)

        response = (
            response
            .replace("```json", "")
            .replace("```", "")
            .strip()
        )

        result = json.loads(response)

        # -----------------------------
        # Save AI Extracted Data
        # -----------------------------

        current_user.student_id_file = filepath

        current_user.verified_student_name = result.get(
            "student_name"
        )

        current_user.verified_college = result.get(
            "college_name"
        )

        current_user.verified_enrollment = result.get(
            "enrollment_number"
        )

        current_user.verification_score = result.get(
            "confidence",
            0
        )

        current_user.verification_reason = result.get(
            "reason"
        )

        # -----------------------------
        # AI Values
        # -----------------------------

        student_name = result.get("student_name")

        college_name = result.get("college_name")

        enrollment = result.get("enrollment_number")

        confidence = result.get(
            "confidence",
            0
        )

        is_student = result.get(
            "is_student_id",
            False
        )

        is_fake = result.get(
            "is_fake",
            False
        )

        is_expired = result.get(
            "is_expired",
            False
        )

        is_readable = result.get(
            "is_readable",
            False
        )

        # -----------------------------
        # Compare Signup Details
        # -----------------------------

        name_match = False
        college_match = False
        enrollment_match = False

        if student_name:

            name_match = (

                student_name.strip().lower()

                ==

                current_user.full_name.strip().lower()

            )

        if college_name:

            college_match = (

                college_name.strip().lower()

                ==

                current_user.college_name.strip().lower()

            )

        if enrollment:

            enrollment_match = (

                enrollment.strip().lower()

                ==

                current_user.enrollment_no.strip().lower()

            )

        # -----------------------------
        # Final Verification Decision
        # -----------------------------

        if not is_student:

            current_user.verification_status = "Rejected"

        elif is_fake:

            current_user.verification_status = "Rejected"

        elif is_expired:

            current_user.verification_status = "Rejected"

        elif not is_readable:

            current_user.verification_status = "Manual Review"

        elif confidence < 80:

            current_user.verification_status = "Manual Review"

        elif not enrollment_match:

            current_user.verification_status = "Rejected"

        elif not college_match:

            current_user.verification_status = "Manual Review"

        elif not name_match:

            current_user.verification_status = "Manual Review"

        else:

            current_user.verification_status = "Verified"

        # -----------------------------
        # Save Database
        # -----------------------------

        db.commit()

        db.refresh(current_user)

        # -----------------------------
        # Response
        # -----------------------------

        return {

            "success": True,

            "verification_status":
            current_user.verification_status,

            "confidence":
            current_user.verification_score,

            "student_name":
            current_user.verified_student_name,

            "college":
            current_user.verified_college,

            "enrollment":
            current_user.verified_enrollment,

            "name_match":
            name_match,

            "college_match":
            college_match,

            "enrollment_match":
            enrollment_match,

            "reason":
            current_user.verification_reason



   
        }


    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

