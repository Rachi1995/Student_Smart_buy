from typing import Any, Dict
from fastapi import APIRouter, Depends, Body, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.catalog import Product, SavedProduct, PriceTracker, Notification, Deal

router = APIRouter(prefix="/api/student", tags=["Student"])
def item(x): return {c.name:getattr(x,c.name) for c in x.__table__.columns}

@router.get("/dashboard")
def dashboard(db:Session=Depends(get_db), user:User=Depends(get_current_user)):
    active_deals = db.query(Deal).filter(Deal.active.is_(True)).count()
    return {
        "success": True,
        "user": {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "verification_status": user.verification_status,
            "role": user.role,
        },
        "stats": {
            "saved_products": db.query(SavedProduct).filter_by(user_id=user.id).count(),
            "trackers": db.query(PriceTracker).filter_by(user_id=user.id, active=True).count(),
            "unread_notifications": db.query(Notification).filter_by(user_id=user.id, read=False).count(),
            "active_deals": active_deals,
        },
    }

@router.get("/deals")
def student_deals(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Deal).filter(Deal.active.is_(True)).order_by(Deal.id.desc()).all()
    return {"success": True, "deals": [item(x) for x in rows]}

@router.get("/saved-products")
def saved(db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    rows=db.query(SavedProduct).filter_by(user_id=user.id).all()
    return {"success":True,"saved_products":[item(x) for x in rows]}
@router.post("/saved-products")
def save(data:Dict[str,Any]=Body(...),db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    pid=data.get("product_id")
    if not pid or not db.get(Product,pid): raise HTTPException(404,"Product not found")
    if db.query(SavedProduct).filter_by(user_id=user.id,product_id=pid).first(): raise HTTPException(409,"Product already saved")
    x=SavedProduct(user_id=user.id,product_id=pid);db.add(x);db.commit();db.refresh(x);return {"success":True,"saved_product":item(x)}
@router.delete("/saved-products/{saved_id}")
def unsave(saved_id:int,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    x=db.query(SavedProduct).filter_by(id=saved_id,user_id=user.id).first()
    if not x: raise HTTPException(404,"Saved product not found")
    db.delete(x);db.commit();return {"success":True}

@router.get("/trackers")
def trackers(db:Session=Depends(get_db),user:User=Depends(get_current_user)): return {"success":True,"trackers":[item(x) for x in db.query(PriceTracker).filter_by(user_id=user.id).all()]}
@router.post("/trackers")
def add_tracker(data:Dict[str,Any]=Body(...),db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    values = {k:v for k,v in data.items() if k in ("product_id","product_url","target_price","current_price","active")}
    x = PriceTracker(user_id=user.id, **values)
    db.add(x)
    if x.target_price is not None and x.current_price is not None and x.current_price <= x.target_price:
        x.active = False
        db.add(Notification(
            user_id=user.id,
            title="Price target reached",
            message=f"The tracked product is now at or below your target price ({x.target_price}).",
            kind="price_alert",
        ))
    db.commit()
    db.refresh(x)
    return {"success":True,"tracker":item(x)}
@router.delete("/trackers/{tracker_id}")
def remove_tracker(tracker_id:int,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    x=db.query(PriceTracker).filter_by(id=tracker_id,user_id=user.id).first()
    if not x: raise HTTPException(404,"Tracker not found")
    db.delete(x);db.commit();return {"success":True}

@router.get("/notifications")
def notifications(db:Session=Depends(get_db),user:User=Depends(get_current_user)): return {"success":True,"notifications":[item(x) for x in db.query(Notification).filter_by(user_id=user.id).order_by(Notification.id.desc()).all()]}
@router.patch("/notifications/{notification_id}/read")
def read_notification(notification_id:int,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    x=db.query(Notification).filter_by(id=notification_id,user_id=user.id).first()
    if not x: raise HTTPException(404,"Notification not found")
    x.read=True;db.commit();return {"success":True,"notification":item(x)}
