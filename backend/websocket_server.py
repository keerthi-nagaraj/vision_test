#!/usr/bin/env python3
"""Standalone WebSocket server for visual acuity test."""

import asyncio
import json
import webbrowser
from threading import Thread
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

app = FastAPI()

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],  # Allow WebSocket connections from any origin
)

# Store active connections
active_connections = []

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    print(f"Client connected. Total connections: {len(active_connections)}")

    try:
        while True:
            data = await websocket.receive_text()
            # Echo back or process the data if needed
            await websocket.send_text(f"Received: {data}")
    except Exception as e:
        print(f"WebSocket error: {e}")
    finally:
        if websocket in active_connections:
            active_connections.remove(websocket)
        print(f"Client disconnected. Total connections: {len(active_connections)}")

@app.post("/broadcast")
async def broadcast_message(message: dict):
    """Broadcast a message to all connected WebSocket clients."""
    disconnected = []
    for connection in active_connections:
        try:
            await connection.send_text(json.dumps(message))
        except:
            disconnected.append(connection)
    
    for connection in disconnected:
        if connection in active_connections:
            active_connections.remove(connection)
    
    return {"status": "ok", "connections": len(active_connections)}

@app.post("/start-test")
async def start_test(open_browser: bool = True):
    """Start the visual acuity test and notify all connected clients."""
    message = {
        "type": "start_test",
        "action": "start",
        "timestamp": asyncio.get_event_loop().time()
    }
    
    # Broadcast to all connected clients
    await broadcast_message(message)
    
    # Open browser if requested
    if open_browser:
        def open_browser_thread():
            webbrowser.open('http://localhost:5173/visualacuity')
        
        thread = Thread(target=open_browser_thread)
        thread.daemon = True
        thread.start()
    
    return {
        "success": True,
        "message": "Visual acuity test started",
        "frontendUrl": "http://localhost:5173/visualacuity",
        "browserOpened": open_browser,
        "connections": len(active_connections)
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
