import asyncio
from typing import Set

from fastapi import WebSocket, WebSocketDisconnect


class AdminRealtime:
    def __init__(self):
        self.connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        self.connections.discard(websocket)

    async def broadcast(self, event: str, data: dict | None = None):
        message = {"event": event, "data": data or {}}
        stale = []
        for websocket in tuple(self.connections):
            try:
                await websocket.send_json(message)
            except (WebSocketDisconnect, RuntimeError):
                stale.append(websocket)
        for websocket in stale:
            self.disconnect(websocket)

    def publish(self, event: str, data: dict | None = None):
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self.broadcast(event, data))


admin_realtime = AdminRealtime()
