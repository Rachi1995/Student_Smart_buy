from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from typing import Optional

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.history import SearchHistory
from app.models.user import User

router = APIRouter(prefix="/api/history", tags=["Search History"])


def clean_client_id(value: Optional[str]) -> str:
    if not value:
        raise HTTPException(status_code=400, detail="X-Client-ID header is required")
    value = value.strip()
    if len(value) < 8 or len(value) > 120:
        raise HTTPException(status_code=400, detail="Invalid client id")
    return value


@router.get("")
def get_history(
    client_id: Optional[str] = Header(default=None, alias="X-Client-ID"),
    db: Session = Depends(get_db),
):
    client_id = clean_client_id(client_id)
    rows = (
        db.query(SearchHistory)
        .filter(SearchHistory.client_id == client_id)
        .order_by(SearchHistory.created_at.desc())
        .limit(100)
        .all()
    )

    return {
        "success": True,
        "history": [
            {
                "id": row.id,
                "query": row.query,
                "result_count": row.result_count or 0,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
    }


@router.delete("/{history_id}")
def delete_history(
    history_id: int,
    client_id: Optional[str] = Header(default=None, alias="X-Client-ID"),
    db: Session = Depends(get_db),
):
    client_id = clean_client_id(client_id)
    row = (
        db.query(SearchHistory)
        .filter(
            SearchHistory.id == history_id,
            SearchHistory.client_id == client_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="History item not found")

    db.delete(row)
    db.commit()
    return {"success": True, "message": "History item deleted"}


@router.delete("")
def clear_history(
    client_id: Optional[str] = Header(default=None, alias="X-Client-ID"),
    db: Session = Depends(get_db),
):
    client_id = clean_client_id(client_id)
    db.query(SearchHistory).filter(SearchHistory.client_id == client_id).delete(
        synchronize_session=False
    )
    db.commit()
    return {"success": True, "message": "Search history cleared"}
