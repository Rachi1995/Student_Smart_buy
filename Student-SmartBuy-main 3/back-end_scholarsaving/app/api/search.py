import os
from pathlib import Path

from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.history import SearchHistory
from app.models.catalog import Product
from app.models.user import User
from app.core.security import decode_token
from app.services.admin_realtime import admin_realtime

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

router = APIRouter(prefix="/api", tags=["Search"])

def record_search(db: Session, client_id: str, query: str, result_count: int, user_id=None, product_id=None) -> None:
    if client_id == "anonymous":
        return
    db.add(SearchHistory(client_id=client_id, user_id=user_id, product_id=product_id, query=query, result_count=result_count))
    db.commit()
    admin_realtime.publish("student_search_created", {"user_id": user_id, "product_id": product_id, "query": query})


@router.get("/search")
async def search_products(
    q: str = Query(..., min_length=1, max_length=200, description="Search query"),
    client_id: Optional[str] = Header(default=None, alias="X-Client-ID"),
    db: Session = Depends(get_db),
    request: Request = None,
):
    q = q.strip()
    client_id = (client_id or "anonymous").strip()[:120]
    user_id = None
    authorization = request.headers.get("Authorization", "") if request else ""
    if authorization.lower().startswith("bearer "):
        payload = decode_token(authorization.split(" ", 1)[1])
        try:
            candidate = db.get(User, int(payload["sub"])) if payload else None
            if candidate and candidate.role == "student" and candidate.active and candidate.verification_status == "Verified":
                user_id = candidate.id
        except (KeyError, TypeError, ValueError):
            user_id = None
    local_products = db.query(Product).filter(
        Product.active.is_(True),
        Product.name.ilike(f"%{q}%")
    ).limit(8).all()
    product_id = local_products[0].id if len(local_products) == 1 else None
    local_results = [{
        "title": product.name,
        "price": product.price,
        "extracted_price": product.price,
        "source": product.source or "ScholarSavings catalog",
        "rating": None,
        "reviews": None,
        "thumbnail": product.image_url,
        "product_link": product.url,
        "link": product.url,
    } for product in local_products]

    api_key = os.getenv("SERPAPI_KEY", "").strip()
    if not api_key:
        record_search(db, client_id, q, len(local_results), user_id, product_id)
        return {
            "query": q,
            "results": local_results,
            "error": None if local_results else "SERPAPI_KEY is not configured in the backend .env file.",
        }

    params = {
        "engine": "google_shopping",
        "q": q,
        "gl": "in",
        "hl": "en",
        "google_domain": "google.co.in",
        "api_key": api_key,
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                "https://serpapi.com/search.json",
                params=params,
            )

        if response.status_code != 200:
            record_search(db, client_id, q, len(local_results), user_id, product_id)
            return {
                "query": q,
                "results": local_results,
                "error": f"SerpAPI returned HTTP {response.status_code}",
            }

        data = response.json()

    except httpx.RequestError as exc:
        record_search(db, client_id, q, len(local_results), user_id, product_id)
        return {
            "query": q,
            "results": local_results,
            "error": f"Could not reach SerpAPI: {exc}",
        }

    products = list(local_results)
    seen = set()

    for item in data.get("shopping_results", []):
        title = item.get("title") or "Unknown Product"
        source = item.get("source") or "Unknown"
        price = item.get("price")
        link = item.get("link") or item.get("product_link") or ""

        # Google Shopping can occasionally return duplicate offers.
        # Keep only the first occurrence of the same product/source/price.
        dedupe_key = (title.strip().lower(), source.strip().lower(), str(price).strip())
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)

        products.append({
            "title": title,
            "price": price,
            "extracted_price": item.get("extracted_price"),
            "source": source,
            "rating": item.get("rating"),
            "reviews": item.get("reviews"),
            "thumbnail": item.get("thumbnail"),
            "product_link": item.get("product_link"),
            "link": link,
        })

        if len(products) >= 8:
            break

    # Save one history entry for a real search.
    # Avoid duplicate entries when a browser retries the same request quickly.
    if client_id and client_id != "anonymous":
        recent = (
            db.query(SearchHistory)
            .filter(
                SearchHistory.client_id == client_id,
                SearchHistory.query == q,
            )
            .order_by(SearchHistory.created_at.desc())
            .first()
        )

        should_save = True
        if recent and recent.created_at:
            from datetime import datetime, timezone
            created = recent.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            age_seconds = (datetime.now(timezone.utc) - created).total_seconds()
            if age_seconds < 30:
                should_save = False

        if should_save:
            record_search(db, client_id, q, len(products), user_id, product_id)

    return {
        "query": q,
        "results": products,
    }