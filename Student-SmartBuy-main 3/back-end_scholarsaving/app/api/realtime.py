from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.core.security import decode_token
from app.core.database import SessionLocal
from app.models.user import User
from app.services.admin_realtime import admin_realtime

router = APIRouter(tags=["Realtime"])


@router.websocket("/ws/admin")
async def admin_websocket(websocket: WebSocket, token: str = ""):
    payload = decode_token(token)
    db = SessionLocal()
    try:
        user_id = int(payload["sub"]) if payload else None
        user = db.get(User, user_id) if user_id else None
        if not user or user.role != "admin":
            await websocket.close(code=1008, reason="Administrator access required")
            return
        await admin_realtime.connect(websocket)
        await websocket.send_json({"event": "connected", "data": {"role": "admin"}})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        admin_realtime.disconnect(websocket)
    finally:
        db.close()
