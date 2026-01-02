import os
import json
import time
import threading
import zipfile
import subprocess
import requests
from requests.auth import HTTPBasicAuth
from telegram.ext import Updater, CommandHandler
from dotenv import load_dotenv

# =========================
# ENV
# =========================
load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
AZURE_ORG = os.getenv("AZURE_ORG")               # sureshn666sr
AZURE_PROJECT = os.getenv("AZURE_PROJECT")       # TestBotX
AZURE_PIPELINE_ID = os.getenv("AZURE_PIPELINE_ID")
AZURE_PAT = os.getenv("AZURE_PAT")

# =========================
# GLOBAL STATE
# =========================
PIPELINE_RUNNING = False
CURRENT_RUN_ID = None

# =========================
# BASIC COMMANDS
# =========================
def start(update, context):
    update.message.reply_text(
        "🤖 TestBotX Online\n"
        "Use /run_ci to trigger pipeline"
    )

# =========================
# AGENT CHECK
# =========================
def is_agent_online():
    cmd = [
        "az", "pipelines", "agent", "list",
        "--pool-id", "1",
        "--output", "json"
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
    if result.returncode != 0:
        return False, None

    agents = json.loads(result.stdout)
    for agent in agents:
        if agent.get("status") == "online":
            return True, agent.get("name")

    return False, None

# =========================
# PIPELINE WATCHER
# =========================
def pipeline_watcher(run_id, update):
    global PIPELINE_RUNNING, CURRENT_RUN_ID

    try:
        while True:
            cmd = [
                "az", "pipelines", "runs", "show",
                "--id", str(run_id),
                "--output", "json"
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                shell=True
            )

            if result.returncode != 0:
                update.message.reply_text("❌ Unable to fetch pipeline status.")
                break

            data = json.loads(result.stdout)

            # ✅ CORRECT FIELDS
            state = data.get("state")        # queued | inProgress | completed
            result_status = data.get("result")  # succeeded | failed | canceled

            print(f"[WATCHER] state={state}, result={result_status}")

            # ✅ COMPLETION CHECK
            if result_status == "succeeded":

                if result_status == "succeeded":
                    update.message.reply_text(
                        "✅ *Pipeline completed successfully!* 🎉",
                        parse_mode="Markdown"
                    )
                    summary_payload = fetch_summary_from_webapp()

                    if summary_payload and "summary" in summary_payload:
                        
                        s = summary_payload["summary"]
                        p = summary_payload.get("pipeline", {})
                        print("❇️ Summary:", s)
                        print("❇️ Pipeline Info:", p)
                        message = (
                            "📊 *Test Summary – TestBotX*\n\n"
                            f"🧪 Total: {s.get('total')}\n"
                            f"✅ Passed: {s.get('passed')}\n"
                            f"❌ Failed: {s.get('failed')}\n"
                            f"⚠️ Skipped: {s.get('skipped')}\n"
                            f"⏱ Duration: {s.get('duration_seconds')}s\n\n"
                            f"🆔 Run ID: {p.get('run_id')}"
                        )

                        update.message.reply_text( message, parse_mode="Markdown" )
                    else:
                        update.message.reply_text("⚠️ Pipeline completed but summary not available.")
                                            
                elif result_status == "failed":
                    update.message.reply_text(
                        "❌ *Pipeline completed with failures* 🚨\n"
                        "📊 Test summary will be posted shortly.",
                        parse_mode="Markdown"
                    )
                else:
                    update.message.reply_text(
                        f"⚠️ Pipeline completed with status: {result_status}"
                    )
                break

            time.sleep(15)

    finally:
        # 🔓 ALWAYS reset flags
        PIPELINE_RUNNING = False
        CURRENT_RUN_ID = None

def fetch_summary_from_webapp():
    url = "https://testbotx-webhook-dsccc7h0ckhrcqgk.centralindia-01.azurewebsites.net/ci/summary"
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code != 200:
            return None
        print("✅ WebApp summary fetched")
        print("❇️ Payload:", resp.json())
        return resp.json()
    except Exception as e:
        print("❌ WebApp fetch error:", e)
        return None

def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {
        # "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "Markdown"
    }
    requests.post(url, json=payload, timeout=10)


# =========================
# /run_ci
# =========================
def run_ci(update, context):
    global PIPELINE_RUNNING, CURRENT_RUN_ID

    if PIPELINE_RUNNING:
        update.message.reply_text(
            "⏳ A pipeline is already running.\nPlease wait."
        )
        return

    online, agent_name = is_agent_online()
    if not online:
        update.message.reply_text(
            "⚠️ Agent not running\n\n"
            "`cd C:\\Users\\sures\\Azure Agents`\n"
            "`run.cmd`",
            parse_mode="Markdown"
        )
        return

    PIPELINE_RUNNING = True

    update.message.reply_text(
        f"🟢 Agent *{agent_name}* online\n🚀 Triggering pipeline...",
        parse_mode="Markdown"
    )

    cmd = [
        "az", "pipelines", "run",
        "--id", AZURE_PIPELINE_ID,
        "--branch", "main",
        "--output", "json"
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
    if result.returncode != 0:
        PIPELINE_RUNNING = False
        update.message.reply_text("❌ Failed to trigger pipeline")
        return

    run_id = json.loads(result.stdout)["id"]
    CURRENT_RUN_ID = run_id

    update.message.reply_text(
        f"🆔 Run ID: `{run_id}`\n⏳ Waiting for completion...",
        parse_mode="Markdown"
    )

    threading.Thread(
        target=pipeline_watcher,
        args=(run_id, update),
        daemon=True
    ).start()

# =========================
# MAIN
# =========================
def main():
    updater = Updater(TOKEN, use_context=True)
    dispatcher = updater.dispatcher

    dispatcher.add_handler(CommandHandler("start", start))
    # dispatcher.add_handler(CommandHandler("run", run_tests))
    dispatcher.add_handler(CommandHandler("run_ci", run_ci))

    print("🤖 Telegram bot started. Waiting for commands...")
    updater.start_polling()
    updater.idle()

if __name__ == "__main__":
    main()
