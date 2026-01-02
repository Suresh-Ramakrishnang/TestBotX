from fastapi import FastAPI
from typing import Dict

app = FastAPI()

# Simple in-memory store (OK for now)
LAST_SUMMARY: Dict = {}

@app.post("/ci/webhook")
async def ci_webhook(payload: dict):
    global LAST_SUMMARY
    LAST_SUMMARY = payload
    print("📩 Summary stored:", payload)
    return {"status": "stored"}

@app.get("/ci/summary")
async def get_summary():
    if not LAST_SUMMARY:
        return {"status": "empty"}
    return LAST_SUMMARY
