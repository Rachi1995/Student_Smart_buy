import os
from pathlib import Path
try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(): return False

# 1. Load environment variables first
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

def verify_student_id(image_path):
    try:
        from google import genai
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("AI verification dependencies are not installed") from exc
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    image = Image.open(image_path)

    prompt = """
You are an AI Student Identity Verification System.

Analyze the uploaded ID card carefully.

Perform these checks:
1. Is this a student ID card?
2. Is the image clear and readable?
3. Is the card fake, edited or AI generated?
4. Is the card expired?
5. Extract:
   - Student Name
   - College Name
   - Enrollment Number
   - ID Number
   - Valid Until (if available)

Return ONLY valid JSON.

{
    "is_student_id": true,
    "is_readable": true,
    "is_fake": false,
    "is_expired": false,
    "student_name": "",
    "college_name": "",
    "enrollment_number": "",
    "id_number": "",
    "valid_until": "",
    "confidence": 96,
    "reason": "Authentic student ID detected."
}

Return ONLY JSON.
"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            prompt,
            image
        ]
    )

    return response.text