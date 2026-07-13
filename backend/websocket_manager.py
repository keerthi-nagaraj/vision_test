from fastapi import WebSocket
from typing import List
import json

class WebSocketManager:
    def __init__(self):
        self.connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.connections:
            self.connections.remove(websocket)

    async def broadcast(self, event: dict):
        dead = []

        for ws in self.connections:
            try:
                await ws.send_text(json.dumps(event))
            except Exception:
                dead.append(ws)

        for ws in dead:
            self.disconnect(ws)

manager = WebSocketManager()