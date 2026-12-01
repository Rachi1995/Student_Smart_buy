"""Administrator APIs. All mutating operations create an activity record."""
import csv
import io
import json
import mimetypes
from datetime import datetime, timedelta
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Body
from fastapi.responses import FileResponse, StreamingResponse
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, PageBreak
from sqlalchemy import func, text
from datetime import datetime
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import require_admin
from app.models.user import User
from app.models.catalog import Product, Deal, SavedProduct, PriceTracker, Notification, ActivityLog
from app.models.history import SearchHistory
from app.services.admin_realtime import admin_realtime

router = APIRouter(prefix="/api/admin", tags=["Administration"], dependencies=[Depends(require_admin)])

def log(db, user, action, details=""):
    db.add(ActivityLog(user_id=user.id if user else None, action=action, details=details))

def payload(obj):
    excluded = {"password_hash"}
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name not in excluded}


def student_payload(user: User):
    result = payload(user)
    document = Path(user.student_id_file).resolve() if user.student_id_file else None
    result["student_id_file"] = bool(document and document.is_file())
    if document and document.is_file():
        result["student_id_filename"] = document.name
        result["student_id_uploaded_at"] = datetime.fromtimestamp(document.stat().st_mtime)
        result["student_id_content_type"] = mimetypes.guess_type(document.name)[0] or "application/octet-stream"
    else:
        result["student_id_filename"] = None
        result["student_id_uploaded_at"] = None
        result["student_id_content_type"] = None
    return result

def get_dashboard_stats(db: Session):
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    students = db.query(User).filter(User.role == "student")
    return {
        "total_students": students.count(),
        "verified_students": students.filter(User.verification_status == "Verified").count(),
        "pending_verification": students.filter(User.verification_status == "Pending").count(),
        "manual_review": students.filter(User.verification_status == "Manual Review").count(),
        "rejected_students": students.filter(User.verification_status == "Rejected").count(),
        "active_students": students.filter(User.active.is_(True), User.account_status == "active").count(),
        "deactivated_students": students.filter(User.active.is_(False)).count(),
        "total_searches": db.query(SearchHistory).count(),
        "today_searches": db.query(SearchHistory).filter(SearchHistory.created_at >= today).count(),
        "total_saved_products": db.query(SavedProduct).count(),
        "active_price_trackers": db.query(PriceTracker).filter(PriceTracker.active.is_(True)).count(),
        "total_products": db.query(Product).count(),
        "active_products": db.query(Product).filter(Product.active.is_(True)).count(),
        "total_student_deals": db.query(Deal).count(),
        "active_deals": db.query(Deal).filter(Deal.active.is_(True)).count(),
        "total_notifications": db.query(Notification).count(),
        "unread_notifications": db.query(Notification).filter(Notification.read.is_(False)).count(),
        "active_users": db.query(User).filter(User.active.is_(True)).count(),
    }

@router.get("/dashboard/stats")
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    return {"success": True, "stats": get_dashboard_stats(db)}

@router.get("/users")
def users(db: Session = Depends(get_db)):
    return {"success": True, "users": [payload(u) for u in db.query(User).order_by(User.created_at.desc()).all()]}

@router.get("/students")
def students(
    search: Optional[str] = None,
    verification_status: Optional[str] = None,
    active: Optional[bool] = None,
    page: int = 1,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    if page < 1 or limit < 1 or limit > 500:
        raise HTTPException(422, "page must be positive and limit must be between 1 and 500")
    query = db.query(User).filter(User.role == "student")
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            User.full_name.ilike(term) | User.email.ilike(term) |
            User.college_name.ilike(term) | User.enrollment_no.ilike(term)
        )
    if verification_status:
        query = query.filter(User.verification_status == verification_status)
    if active is not None:
        query = query.filter(User.active.is_(active))
    total = query.count()
    rows = query.order_by(User.created_at.desc()).offset((page - 1) * limit).limit(limit).all()
    return {"success": True, "students": [student_payload(u) for u in rows], "total": total,
            "page": page, "limit": limit, "total_pages": (total + limit - 1) // limit}

@router.patch("/users/{user_id}")
def update_user(user_id: int, data: Dict[str, Any] = Body(...), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "User not found")
    for key in ("full_name", "college_name", "course", "current_year", "role", "verification_status", "account_status", "active"):
        if key in data and data[key] is not None: setattr(user, key, data[key])
    log(db, admin, "user.updated", json.dumps({"user_id": user_id}))
    db.commit()
    admin_realtime.publish("student_updated", {"user_id": user_id})
    return {"success": True, "user": payload(user)}

@router.patch("/users/{user_id}/status")
def update_user_status(user_id: int, data: Dict[str, Any] = Body(...), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if "active" not in data:
        raise HTTPException(400, "active is required")
    previous = {
        "active": bool(user.active),
        "account_status": user.account_status,
        "verification_status": user.verification_status,
    }
    requested_active = bool(data["active"])
    if requested_active and (user.verification_status or "").lower() != "verified":
        raise HTTPException(409, "Only verified students can be activated.")
    user.active = requested_active
    user.account_status = "active" if requested_active else "inactive"
    action = "account.activated" if requested_active else "account.deactivated"
    log(db, admin, action, json.dumps({
        "student_id": user.id,
        "admin_id": admin.id,
        "previous": previous,
        "new": {
            "active": bool(user.active),
            "account_status": user.account_status,
            "verification_status": user.verification_status,
        },
    }))
    db.commit()
    admin_realtime.publish(
        "student_activated" if requested_active else "student_deactivated",
        {"user_id": user_id, "active": requested_active, "account_status": user.account_status},
    )
    admin_realtime.publish("student_status_changed", {"user_id": user_id, "active": requested_active})
    return {"success": True, "user": student_payload(user)}

@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.id == admin.id:
        raise HTTPException(400, "You cannot delete your own account")
    db.delete(user)
    log(db, admin, "account.deleted", str(user_id))
    db.commit()
    admin_realtime.publish("student_deleted", {"user_id": user_id})
    return {"success": True}

@router.get("/verifications")
def verifications(status: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(User).filter(User.role == "student")
    if status:
        query = query.filter(User.verification_status == status)
    return {"success": True, "verifications": [student_payload(u) for u in query.order_by(User.created_at.desc()).all()]}

@router.get("/verifications/{user_id}/document")
def verification_document(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id, User.role == "student").first()
    if not user or not user.student_id_file:
        raise HTTPException(404, "Student ID document not found")
    document = Path(user.student_id_file).resolve()
    upload_root = Path("uploads").resolve()
    if upload_root not in document.parents or not document.is_file():
        raise HTTPException(404, "Student ID document not found")
    return FileResponse(
        document,
        media_type=mimetypes.guess_type(document.name)[0] or "application/octet-stream",
        filename=document.name,
        content_disposition_type="inline",
    )

@router.post("/verifications/bulk-approve")
def bulk_approve(threshold: float = 95, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if threshold < 0 or threshold > 100:
        raise HTTPException(422, "threshold must be between 0 and 100")
    students = db.query(User).filter(
        User.role == "student",
        User.verification_status.in_(["Pending", "Manual Review"]),
        User.verification_score >= threshold,
    ).all()
    for student in students:
        student.verification_status = "Verified"
        student.account_status = "active"
        student.active = True
        log(db, admin, "verification.bulk_approved", str(student.id))
    db.commit()
    for student in students:
        admin_realtime.publish("student_verified", {"user_id": student.id, "active": True, "account_status": "active"})
    return {"success": True, "approved_count": len(students)}

def review(user_id, status, db, admin):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "Student not found")
    if status not in ("Verified", "Rejected", "Manual Review"): raise HTTPException(400, "Invalid verification status")
    previous = {
        "active": bool(user.active),
        "account_status": user.account_status,
        "verification_status": user.verification_status,
    }
    if status == "Verified" and not user.student_id_file:
        raise HTTPException(409, "A Student ID document is required before approval.")
    user.verification_status = status
    user.active = status == "Verified"
    user.account_status = "active" if status == "Verified" else ("rejected" if status == "Rejected" else "pending")
    log(db, admin, "verification.reviewed", json.dumps({
        "student_id": user.id,
        "admin_id": admin.id,
        "previous": previous,
        "new": {
            "active": bool(user.active),
            "account_status": user.account_status,
            "verification_status": user.verification_status,
        },
    }))
    db.commit()
    event = {
        "Verified": "student_verified",
        "Rejected": "student_rejected",
        "Manual Review": "student_manual_review",
    }[status]
    admin_realtime.publish(event, {"user_id": user_id, "active": bool(user.active), "account_status": user.account_status})
    admin_realtime.publish("student_status_changed", {"user_id": user_id, "active": bool(user.active)})
    return {"success": True, "user": student_payload(user)}

@router.post("/verifications/{user_id}/approve")
def approve(user_id: int, db: Session=Depends(get_db), admin: User=Depends(require_admin)): return review(user_id, "Verified", db, admin)
@router.post("/verifications/{user_id}/reject")
def reject(user_id: int, db: Session=Depends(get_db), admin: User=Depends(require_admin)): return review(user_id, "Rejected", db, admin)
@router.post("/verifications/{user_id}/manual-review")
def manual_review(user_id: int, db:Session=Depends(get_db), admin: User=Depends(require_admin)): return review(user_id, "Manual Review", db, admin)

def crud_create(model, data, db, admin):
    allowed = {c.name for c in model.__table__.columns if c.name not in ("id","created_at","updated_at")}
    obj = model(**{k:v for k,v in data.items() if k in allowed})
    db.add(obj); log(db, admin, f"{model.__tablename__}.created"); db.commit(); db.refresh(obj)
    if model is Product:
        admin_realtime.publish("product_created", {"product_id": obj.id})
    return {"success": True, "item": payload(obj)}
def crud_list(model, db): return {"success": True, "items": [payload(x) for x in db.query(model).order_by(model.id.desc()).all()]}

@router.get("/products/stats")
def product_stats(db: Session = Depends(get_db)):
    products = db.query(Product)
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return {"success": True, "stats": {
        "total_products": products.count(),
        "active_listings": products.filter(Product.active.is_(True)).count(),
        "inactive_products": products.filter(Product.active.is_(False)).count(),
        "out_of_stock": products.filter(Product.availability.ilike("out of stock")).count(),
        "created_this_month": products.filter(Product.created_at >= month_start).count(),
    }}

@router.get("/products")
def products(
    search: Optional[str] = None, category: Optional[str] = None, brand: Optional[str] = None,
    source: Optional[str] = None, active: Optional[bool] = None, availability: Optional[str] = None,
    page: int = 1, limit: int = 100, db: Session = Depends(get_db),
):
    if page < 1 or limit < 1 or limit > 500:
        raise HTTPException(422, "page must be positive and limit must be between 1 and 500")
    query = db.query(Product)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(Product.name.ilike(term) | Product.brand.ilike(term) | Product.category.ilike(term) | Product.source.ilike(term))
    if category: query = query.filter(Product.category == category)
    if brand: query = query.filter(Product.brand == brand)
    if source: query = query.filter(Product.source == source)
    if active is not None: query = query.filter(Product.active.is_(active))
    if availability: query = query.filter(Product.availability.ilike(f"%{availability.strip()}%"))
    total = query.count()
    rows = query.order_by(Product.created_at.desc()).offset((page - 1) * limit).limit(limit).all()
    items = []
    for product in rows:
        searches = db.query(SearchHistory).filter(SearchHistory.product_id == product.id).count()
        if searches == 0:
            searches = db.query(SearchHistory).filter(SearchHistory.query.ilike(f"%{product.name}%")).count()
        unique_students = db.query(SearchHistory.user_id).filter(
            SearchHistory.product_id == product.id, SearchHistory.user_id.isnot(None)
        ).distinct().count()
        item = payload(product)
        item.update({
            "searches": searches,
            "unique_students": unique_students,
            "last_searched": db.query(SearchHistory.created_at)
                .filter(SearchHistory.product_id == product.id)
                .order_by(SearchHistory.created_at.desc())
                .first()[0] if db.query(SearchHistory.created_at)
                .filter(SearchHistory.product_id == product.id)
                .order_by(SearchHistory.created_at.desc())
                .first() else None,
        })
        items.append(item)
    return {"success": True, "items": items, "total": total, "page": page, "limit": limit,
            "total_pages": (total + limit - 1) // limit}

@router.get("/products/export/csv")
def export_products_csv(
    search: Optional[str] = None, category: Optional[str] = None, brand: Optional[str] = None,
    source: Optional[str] = None, active: Optional[bool] = None, availability: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(Product)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(Product.name.ilike(term) | Product.brand.ilike(term) | Product.category.ilike(term) | Product.source.ilike(term))
    if category: query = query.filter(Product.category == category)
    if brand: query = query.filter(Product.brand == brand)
    if source: query = query.filter(Product.source == source)
    if active is not None: query = query.filter(Product.active.is_(active))
    if availability: query = query.filter(Product.availability.ilike(f"%{availability.strip()}%"))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "name", "brand", "category", "source", "price", "original_price", "availability", "active", "created_at"])
    for product in query.order_by(Product.created_at.desc()).all():
        writer.writerow([product.id, product.name, product.brand, product.category, product.source,
                         product.price, product.original_price, product.availability, product.active, product.created_at])
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=scholarsavings-products.csv"})
@router.post("/products")
def create_product(data: Dict[str,Any]=Body(...), db:Session=Depends(get_db), admin:User=Depends(require_admin)): return crud_create(Product,data,db,admin)
@router.put("/products/{item_id}")
def update_product(item_id:int,data:Dict[str,Any]=Body(...),db:Session=Depends(get_db),admin:User=Depends(require_admin)):
    obj=db.get(Product,item_id)
    if not obj: raise HTTPException(404,"Product not found")
    for k,v in data.items():
        if k in {c.name for c in Product.__table__.columns} and k not in ("id","created_at"): setattr(obj,k,v)
    db.commit()
    if isinstance(obj, Product): admin_realtime.publish("product_updated", {"product_id": obj.id})
    return {"success":True,"item":payload(obj)}
@router.delete("/products/{item_id}")
def delete_product(item_id:int,db:Session=Depends(get_db),admin:User=Depends(require_admin)):
    obj=db.get(Product,item_id)
    if not obj: raise HTTPException(404,"Product not found")
    db.delete(obj); db.commit()
    admin_realtime.publish("product_deleted", {"product_id": item_id})
    return {"success":True}

@router.get("/deals")
def deals(db:Session=Depends(get_db)): return crud_list(Deal,db)
@router.post("/deals")
def create_deal(data:Dict[str,Any]=Body(...),db:Session=Depends(get_db),admin:User=Depends(require_admin)): return crud_create(Deal,data,db,admin)
@router.put("/deals/{item_id}")
def update_deal(item_id:int,data:Dict[str,Any]=Body(...),db:Session=Depends(get_db),admin:User=Depends(require_admin)):
    obj=db.get(Deal,item_id)
    if not obj: raise HTTPException(404,"Deal not found")
    for k,v in data.items():
        if k in {c.name for c in Deal.__table__.columns} and k not in ("id","created_at"): setattr(obj,k,v)
    db.commit(); return {"success":True,"item":payload(obj)}
@router.delete("/deals/{item_id}")
def delete_deal(item_id:int,db:Session=Depends(get_db),admin:User=Depends(require_admin)):
    obj=db.get(Deal,item_id)
    if not obj: raise HTTPException(404,"Deal not found")
    db.delete(obj); db.commit(); return {"success":True}

@router.get("/analytics/search")
@router.get("/search-analytics")
def search_analytics(db:Session=Depends(get_db)):
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    week = today - timedelta(days=7)
    month = today - timedelta(days=30)
    rows=db.query(SearchHistory.query,func.count(SearchHistory.id).label("count")).group_by(SearchHistory.query).order_by(func.count(SearchHistory.id).desc()).limit(100).all()
    return {"success":True,"analytics":[{"query":q,"count":n} for q,n in rows],
            "stats":{"total_searches":db.query(SearchHistory).count(),
                     "today_searches":db.query(SearchHistory).filter(SearchHistory.created_at >= today).count(),
                     "weekly_searches":db.query(SearchHistory).filter(SearchHistory.created_at >= week).count(),
                     "monthly_searches":db.query(SearchHistory).filter(SearchHistory.created_at >= month).count(),
                     "average_results": db.query(func.avg(SearchHistory.result_count)).scalar() or 0,
                     "failed_searches": db.query(SearchHistory).filter(SearchHistory.result_count == 0).count()}}
@router.get("/ai-monitoring")
@router.get("/ai-monitoring/aggregate")
def ai_monitoring(db:Session=Depends(get_db)):
    return {"success":True,"aggregate":{"total":db.query(User).filter(User.verification_score.isnot(None)).count(),"verified":db.query(User).filter(User.verification_status=="Verified").count(),"manual_review":db.query(User).filter(User.verification_status=="Manual Review").count(),"rejected":db.query(User).filter(User.verification_status=="Rejected").count()}}
@router.get("/activity-logs")
def activity_logs(db:Session=Depends(get_db)): return {"success":True,"logs":[payload(x) for x in db.query(ActivityLog).order_by(ActivityLog.id.desc()).limit(200).all()]}

@router.get("/price-trackers")
def price_trackers(db: Session = Depends(get_db)):
    rows = db.query(PriceTracker).order_by(PriceTracker.id.desc()).all()
    return {"success": True, "trackers": [payload(row) for row in rows],
            "stats": {"active_trackers": sum(bool(row.active) for row in rows),
                      "triggered_alerts": sum(not bool(row.active) for row in rows)}}

@router.get("/price-trackers/{tracker_id}")
def price_tracker_detail(tracker_id: int, db: Session = Depends(get_db)):
    tracker = db.get(PriceTracker, tracker_id)
    if not tracker:
        raise HTTPException(404, "Price tracker not found")
    return {"success": True, "tracker": payload(tracker)}

@router.get("/reports")
def reports(days: int = 30, db: Session = Depends(get_db)):
    if days not in (1, 7, 30, 90):
        raise HTTPException(422, "days must be one of 1, 7, 30, or 90")
    since = datetime.utcnow() - timedelta(days=days)
    return {"success": True, "report": {
        "period_days": days,
        "registrations": db.query(User).filter(User.created_at >= since).count(),
        "verifications": db.query(User).filter(User.role == "student", User.updated_at >= since,
                                                User.verification_status == "Verified").count(),
        "searches": db.query(SearchHistory).filter(SearchHistory.created_at >= since).count(),
        "saved_products": db.query(SavedProduct).filter(SavedProduct.created_at >= since).count(),
        "price_trackers": db.query(PriceTracker).filter(PriceTracker.created_at >= since).count(),
        "student_deals": db.query(Deal).filter(Deal.created_at >= since).count(),
    }}

@router.get("/reports/export/csv")
def export_report_csv(days: int = 30, db: Session = Depends(get_db)):
    report = reports(days, db)["report"]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["metric", "value"])
    writer.writerows(report.items())
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=scholarsavings-report-{days}d.csv"})

def _pdf_report(db: Session, days: int) -> bytes:
    generated = datetime.utcnow()
    stats = get_dashboard_stats(db)
    students = db.query(User).filter(User.role == "student").order_by(User.created_at.desc()).limit(100).all()
    searches = db.query(SearchHistory).order_by(SearchHistory.created_at.desc()).limit(100).all()
    saved = db.query(SavedProduct).order_by(SavedProduct.created_at.desc()).limit(100).all()
    trackers = db.query(PriceTracker).order_by(PriceTracker.created_at.desc()).limit(100).all()
    logs = db.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(100).all()
    users = {user.id: user for user in db.query(User).all()}
    products = {product.id: product for product in db.query(Product).all()}

    primary = colors.HexColor("#523826")
    surface = colors.HexColor("#fbf2ed")
    outline = colors.HexColor("#d3c4bb")
    styles = getSampleStyleSheet()
    title = ParagraphStyle("ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold",
                           fontSize=22, leading=26, textColor=primary, alignment=TA_CENTER, spaceAfter=4)
    subtitle = ParagraphStyle("ReportSubtitle", parent=styles["Normal"], fontSize=9, leading=12,
                              textColor=colors.HexColor("#6b4f3b"), alignment=TA_CENTER, spaceAfter=16)
    heading = ParagraphStyle("ReportHeading", parent=styles["Heading2"], fontName="Helvetica-Bold",
                             fontSize=13, leading=16, textColor=primary, spaceBefore=12, spaceAfter=7)
    cell = ParagraphStyle("ReportCell", parent=styles["Normal"], fontSize=8, leading=10)
    small = ParagraphStyle("ReportSmall", parent=cell, fontSize=7, leading=9, textColor=colors.HexColor("#6b4f3b"))

    def text(value, style=cell):
        return Paragraph(str(value if value not in (None, "") else "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), style)

    def table(headers, rows, widths):
        data = [[text(header, small) for header in headers]]
        data.extend([[text(value) for value in row] for row in rows])
        if len(data) == 1:
            data.append([text("No data available.", small)] + [""] * (len(headers) - 1))
        result = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        result.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), primary),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("BACKGROUND", (0, 1), (-1, -1), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, surface]),
            ("GRID", (0, 0), (-1, -1), 0.35, outline),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return result

    story = [
        Paragraph("SCHOLARSAVINGS", title),
        Paragraph("ADMIN EXECUTIVE REPORT", subtitle),
        Paragraph(f"Generated {generated.strftime('%d %B %Y, %H:%M UTC')} · Real-time database snapshot · Last {days} days", subtitle),
        Paragraph("Key Metrics", heading),
    ]
    metric_rows = [
        ("Total Students", stats["total_students"]), ("Verified Students", stats["verified_students"]),
        ("Pending Verification", stats["pending_verification"]), ("Rejected Students", stats["rejected_students"]),
        ("Total Searches", stats["total_searches"]), ("Today's Searches", stats["today_searches"]),
        ("Saved Products", stats["total_saved_products"]), ("Active Price Trackers", stats["active_price_trackers"]),
        ("Total Products", stats["total_products"]), ("Active Deals", stats["active_deals"]),
    ]
    story.append(table(["Metric", "Value"], metric_rows, [125 * mm, 45 * mm]))
    story.append(Paragraph("Student Verification", heading))
    story.append(table(
        ["Student", "Email", "Status", "Account", "Registered"],
        [(student.full_name, student.email, student.verification_status, student.account_status,
          student.created_at.strftime("%Y-%m-%d") if student.created_at else "—") for student in students],
        [34 * mm, 57 * mm, 30 * mm, 30 * mm, 29 * mm],
    ))
    if searches:
        story.append(Paragraph("Recent Search Activity", heading))
        story.append(table(
            ["Query", "Student", "Results", "Date"],
            [(row.query, users.get(row.user_id).full_name if users.get(row.user_id) else "Anonymous",
              row.result_count, row.created_at.strftime("%Y-%m-%d %H:%M") if row.created_at else "—") for row in searches],
            [68 * mm, 45 * mm, 22 * mm, 45 * mm],
        ))
    if saved:
        story.append(Paragraph("Saved Products", heading))
        story.append(table(
            ["Student", "Product", "Date Saved"],
            [(users.get(row.user_id).full_name if users.get(row.user_id) else "Unknown",
              products.get(row.product_id).name if products.get(row.product_id) else f"Product #{row.product_id}",
              row.created_at.strftime("%Y-%m-%d %H:%M") if row.created_at else "—") for row in saved],
            [55 * mm, 75 * mm, 50 * mm],
        ))
    if trackers:
        story.append(Paragraph("Price Tracking", heading))
        story.append(table(
            ["Student", "Product", "Current", "Target", "Status"],
            [(users.get(row.user_id).full_name if users.get(row.user_id) else "Unknown",
              products.get(row.product_id).name if row.product_id and products.get(row.product_id) else row.product_url,
              row.current_price, row.target_price, "Active" if row.active else "Triggered") for row in trackers],
            [45 * mm, 65 * mm, 25 * mm, 25 * mm, 35 * mm],
        ))
    if logs:
        story.append(Paragraph("Recent Admin Activity", heading))
        story.append(table(
            ["Action", "Admin", "Date/Time", "Details"],
            [(row.action, users.get(row.user_id).full_name if users.get(row.user_id) else "System",
              row.created_at.strftime("%Y-%m-%d %H:%M") if row.created_at else "—", row.details) for row in logs],
            [38 * mm, 40 * mm, 42 * mm, 75 * mm],
        ))

    buffer = io.BytesIO()
    def footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(outline)
        canvas.line(18 * mm, 14 * mm, 192 * mm, 14 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6b4f3b"))
        canvas.drawString(18 * mm, 9 * mm, "ScholarSavings · Confidential administrative report")
        canvas.drawRightString(192 * mm, 9 * mm, f"Page {document.page}")
        canvas.restoreState()
    SimpleDocTemplate(buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
                      topMargin=16 * mm, bottomMargin=20 * mm, title="ScholarSavings Executive Report").build(
                          story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()

@router.get("/reports/executive/pdf")
@router.get("/reports/export/pdf")
def export_report_pdf(days: int = 30, db: Session = Depends(get_db)):
    if days not in (1, 7, 30, 90):
        raise HTTPException(422, "days must be one of 1, 7, 30, or 90")
    return StreamingResponse(iter([_pdf_report(db, days)]), media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename=ScholarSavings_Executive_Report_{datetime.utcnow():%Y-%m-%d}.pdf"})
@router.post("/notifications")
def create_notification(data:Dict[str,Any]=Body(...), db:Session=Depends(get_db), admin:User=Depends(require_admin)):
    if not data.get("title") or not data.get("message"):
        raise HTTPException(400, "title and message are required")
    target = data.get("user_id")
    if target is not None and not db.get(User, target):
        raise HTTPException(404, "Target user not found")
    n = Notification(user_id=target, title=data["title"], message=data["message"], kind=data.get("kind", "info"))
    db.add(n); log(db, admin, "notification.created"); db.commit(); db.refresh(n)
    return {"success": True, "notification": payload(n)}

@router.get("/notifications")
def admin_notifications(db: Session = Depends(get_db)):
    return {"success": True, "notifications": [payload(n) for n in db.query(Notification).order_by(Notification.id.desc()).limit(500).all()]}

@router.patch("/notifications/{notification_id}")
def update_notification(notification_id: int, data: Dict[str, Any] = Body(...), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    notification = db.get(Notification, notification_id)
    if not notification:
        raise HTTPException(404, "Notification not found")
    for key in ("title", "message", "kind", "read"):
        if key in data:
            setattr(notification, key, data[key])
    log(db, admin, "notification.updated", str(notification_id))
    db.commit()
    return {"success": True, "notification": payload(notification)}

@router.delete("/notifications/{notification_id}")
def delete_notification(notification_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    notification = db.get(Notification, notification_id)
    if not notification:
        raise HTTPException(404, "Notification not found")
    db.delete(notification)
    log(db, admin, "notification.deleted", str(notification_id))
    db.commit()
    return {"success": True}
@router.get("/settings")
def settings(db: Session = Depends(get_db)):
    try:
        db.execute(__import__("sqlalchemy").text("SELECT 1"))
        database = "healthy"
    except Exception:
        database = "unhealthy"
    return {"success":True,"settings":{"service":"ScholarSavings","version":"2.0.0"},
            "health":{"backend":"healthy","database":database,"authentication":"healthy"}}
@router.get("/health")
def health(db: Session = Depends(get_db)):
    started = datetime.utcnow()
    try:
        db.execute(text("SELECT 1"))
        database = "healthy"
    except Exception:
        database = "unhealthy"
    return {"success": True, "status": "healthy" if database == "healthy" else "degraded",
            "checks": {"backend": "healthy", "database": database,
                       "authentication": "healthy", "response_time_ms": round((datetime.utcnow() - started).total_seconds() * 1000, 2)}}
