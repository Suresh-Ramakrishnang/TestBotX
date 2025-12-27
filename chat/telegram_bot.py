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
# PIPELINE RUN → BUILD ID
# =========================
def get_build_id_from_run(run_id):
    url = (
        f"https://dev.azure.com/{AZURE_ORG}/{AZURE_PROJECT}"
        f"/_apis/pipelines/{AZURE_PIPELINE_ID}/runs/{run_id}"
        f"?api-version=7.1"
    )

    resp = requests.get(url, auth=HTTPBasicAuth("", AZURE_PAT))
    if resp.status_code != 200:
        print("❌ Pipeline run fetch failed:", resp.text)
        return None

    data = resp.json()
    return data.get("resources", {}).get("build", {}).get("id")

# =========================
# DOWNLOAD REPORTS
# =========================
def download_reports(run_id):
    cmd = [
        "az", "pipelines", "runs", "artifact", "download",
        "--run-id", str(run_id),
        "--artifact-name", "test-reports",
        "--path", "reports"
    ]

    env = os.environ.copy()
    env["AZURE_DEVOPS_EXT_PAT"] = AZURE_PAT
    env["AZURE_DEVOPS_EXT_ARTIFACTTOOL_PATVAR"] = AZURE_PAT

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        shell=True,
        env=env
    )

    if result.returncode != 0:
        print("❌ Artifact download failed:", result.stderr)
        return False

    return True

# =========================
# PARSE PYTEST SUMMARY
# =========================
def parse_pytest_summary():
    path = "reports/report.json"
    if not os.path.exists(path):
        return None

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    s = data.get("summary", {})
    return {
        "total": s.get("total", 0),
        "passed": s.get("passed", 0),
        "failed": s.get("failed", 0),
        "skipped": s.get("skipped", 0),
        "duration": round(s.get("duration", 0), 2),
    }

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
                        "✅ *Pipeline Completed Successfully!* 🎉",
                        parse_mode="Markdown"
                    )
                    update.message.reply_text("📥 Downloading test reports...")
                    ok = download_reports(run_id)

                    if not ok:
                        update.message.reply_text("❌ Failed to download test reports.")
                    else:
                        summary = parse_pytest_summary()

                        if summary:
                            update.message.reply_text(
                                "📊 *Test Summary*\n\n"
                                f"🧪 Total: {summary['total']}\n"
                                f"✅ Passed: {summary['passed']}\n"
                                f"❌ Failed: {summary['failed']}\n"
                                f"⚠️ Skipped: {summary['skipped']}\n"
                                f"⏱ Duration: {summary['duration']}s",
                                parse_mode="Markdown"
                            )
                        else:
                            update.message.reply_text("⚠️ Unable to parse pytest report.")
                elif result_status == "failed":
                    update.message.reply_text(
                        "❌ *Pipeline Completed with Failures* 🚨",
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
