from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.database import Base, engine
from app.models.user import User
from app.models.history import SearchHistory
from app.models.catalog import Product, Deal, SavedProduct, PriceTracker, Notification, ActivityLog
from sqlalchemy import inspect, text
import os
from pathlib import Path
from dotenv import load_dotenv
from app.core.security import hash_password
from app.api.auth import router as auth_router
from app.api.verification import router as verification_router
from app.api.search import router as search_router
from app.api.history import router as history_router
from app.api.compare import router as compare_router
from app.api.admin import router as admin_router
from app.api.student import router as student_router
from app.api.realtime import router as realtime_router


load_dotenv(Path(__file__).resolve().parent / ".env")

Base.metadata.create_all(bind=engine)

# Lightweight, idempotent migration for installations created before role existed.
with engine.begin() as connection:
    columns = {column["name"] for column in inspect(engine).get_columns("users")}
    if "role" not in columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR NOT NULL DEFAULT 'student'"))
    if "active" not in columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN active BOOLEAN NOT NULL DEFAULT 1"))
    if "account_status" not in columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN account_status VARCHAR NOT NULL DEFAULT 'pending'"))
    if "updated_at" not in columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN updated_at DATETIME"))
    product_columns = {column["name"] for column in inspect(engine).get_columns("products")}
    for name, definition in {
        "brand": "VARCHAR DEFAULT ''", "discount": "FLOAT DEFAULT 0",
        "rating": "FLOAT", "reviews": "INTEGER DEFAULT 0",
        "availability": "VARCHAR DEFAULT 'In Stock'", "stock_count": "INTEGER DEFAULT 0",
    }.items():
        if name not in product_columns:
            connection.execute(text(f"ALTER TABLE products ADD COLUMN {name} {definition}"))
    deal_columns = {column["name"] for column in inspect(engine).get_columns("deals")}
    for name, definition in {
        "brand": "VARCHAR DEFAULT ''", "category": "VARCHAR DEFAULT ''",
        "original_price": "FLOAT", "student_price": "FLOAT",
        "eligibility": "VARCHAR DEFAULT 'Verified students'", "url": "VARCHAR DEFAULT ''",
    }.items():
        if name not in deal_columns:
            connection.execute(text(f"ALTER TABLE deals ADD COLUMN {name} {definition}"))
    connection.execute(text(
        "UPDATE users SET account_status = 'active' "
        "WHERE role = 'student' AND verification_status = 'Verified' AND active = 1"
    ))
    connection.execute(text(
        "UPDATE users SET account_status = 'rejected', active = 0 "
        "WHERE role = 'student' AND verification_status = 'Rejected'"
    ))
    connection.execute(text(
        "UPDATE users SET account_status = 'pending', active = 0 "
        "WHERE role = 'student' AND verification_status IN ('Pending', 'Manual Review')"
    ))
    history_columns = {column["name"] for column in inspect(engine).get_columns("search_history")}
    if "product_id" not in history_columns:
        connection.execute(text("ALTER TABLE search_history ADD COLUMN product_id INTEGER"))

def seed_admin():
    from app.core.database import SessionLocal
    db = SessionLocal()
    try:
        email = os.getenv("DEFAULT_ADMIN_EMAIL", os.getenv("ADMIN_EMAIL", "admin@scholarsavings.com")).lower()
        password = os.getenv("DEFAULT_ADMIN_PASSWORD", os.getenv("ADMIN_PASSWORD", "Admin@12345"))
        existing = db.query(User).filter(User.email == email).first()
        if not existing:
            existing = db.query(User).filter(User.enrollment_no == "ADMIN", User.role == "admin").first()
        if existing:
            existing.email = email
            existing.password_hash = hash_password(password)
            existing.role = "admin"
            existing.active = True
            existing.account_status = "active"
        else:
            db.add(User(full_name=os.getenv("ADMIN_NAME", "Administrator"), email=email,
                        college_name="Administration", course="Administration", current_year="N/A",
                        enrollment_no="ADMIN", password_hash=hash_password(password),
                        verification_status="Verified", role="admin", active=True, account_status="active"))
        db.commit()
    finally:
        db.close()
seed_admin()

app = FastAPI(
    title="ScholarSavings API",
    description="AI Powered Student Shopping Platform",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CORS_ORIGINS",
        "http://127.0.0.1:5500,http://localhost:5500,http://127.0.0.1:5501,http://localhost:5501",
    ).split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {
        "success": True,
        "message": "ScholarSavings Backend v2 Running"
    }

@app.get("/health")
@app.get("/api/health")
def health():
    return {"success": True, "status": "healthy"}

app.include_router(auth_router)
app.include_router(verification_router)
app.include_router(search_router)
app.include_router(history_router)
app.include_router(compare_router)
app.include_router(admin_router)
app.include_router(student_router)
app.include_router(realtime_router)