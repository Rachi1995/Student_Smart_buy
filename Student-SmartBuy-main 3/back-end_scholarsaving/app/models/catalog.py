from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Text
from app.core.database import Base

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, index=True)
    brand = Column(String, default="")
    description = Column(Text, default="")
    category = Column(String, default="")
    image_url = Column(String, default="")
    source = Column(String, default="")
    price = Column(Float, nullable=False, default=0)
    original_price = Column(Float, nullable=True)
    discount = Column(Float, default=0)
    rating = Column(Float, nullable=True)
    reviews = Column(Integer, default=0)
    availability = Column(String, default="In Stock")
    stock_count = Column(Integer, default=0)
    url = Column(String, default="")
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Deal(Base):
    __tablename__ = "deals"
    id = Column(Integer, primary_key=True)
    title = Column(String, nullable=False)
    brand = Column(String, default="")
    description = Column(Text, default="")
    category = Column(String, default="")
    discount = Column(Float, default=0)
    original_price = Column(Float, nullable=True)
    student_price = Column(Float, nullable=True)
    coupon_code = Column(String, default="")
    eligibility = Column(String, default="Verified students")
    url = Column(String, default="")
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class SavedProduct(Base):
    __tablename__ = "saved_products"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class PriceTracker(Base):
    __tablename__ = "price_trackers"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    product_url = Column(String, default="")
    target_price = Column(Float, nullable=True)
    current_price = Column(Float, nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    kind = Column(String, default="info")
    read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    action = Column(String, nullable=False)
    details = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
