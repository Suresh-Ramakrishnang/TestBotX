from fastapi import FastAPI, Request
import requests
import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

app = FastAPI()

@app.get("/")
def home():
    return {"status": "ok from backend_api"}

@app.post("/ci/webhook")
async def ci_webhook(request: Request):
    payload = await request.json()

    summary = payload.get("summary", {})
    pipeline = payload.get("pipeline", {})

    message = (
        f"📊 *TestAutoBotX – Run #{pipeline.get('run_id')}*\n\n"
        f"🧪 Total: {summary.get('total')}\n"
        f"✅ Passed: {summary.get('passed')}\n"
        f"❌ Failed: {summary.get('failed')}\n"
        f"⚠️ Skipped: {summary.get('skipped')}\n"
        f"⏱ Duration: {summary.get('duration_seconds')}s"
    )

    send_telegram(message)
    return {"status": "ok"}

def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "Markdown"
    }
    requests.post(url, json=payload)