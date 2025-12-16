import zipfile
import os
import json
import time
import threading
import requests
import subprocess
from requests.auth import HTTPBasicAuth
from telegram.ext import Updater, CommandHandler
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
AZURE_ORG = os.getenv("AZURE_ORG")
AZURE_ORG2 = os.getenv("AZURE_ORG2")
AZURE_PROJECT = os.getenv("AZURE_PROJECT")
AZURE_PIPELINE_ID = os.getenv("AZURE_PIPELINE_ID")
AZURE_PAT = os.getenv("AZURE_PAT")


# Your FastAPI backend endpoint
BACKEND_URL = "http://127.0.0.1:8000/run-tests"


# ============================
# /start COMMAND
# ============================
def start(update, context):
    update.message.reply_text(
        "🤖 TestBotX Online!\n"
        "Send /run to execute the test suite."
    )


# ============================
# /run COMMAND
# ============================
def run_tests(update, context):
    update.message.reply_text("⏳ Running tests... please wait...")

    try:
        # Call FastAPI backend
        response = requests.post(BACKEND_URL)
        result = response.json()

        summary = result.get("summary", {})

        # ========= 1️⃣ SUMMARY MESSAGE =========
        message = (
            "✅ *Test Execution Completed*\n\n"
            f"🧪 *Total Tests:* {summary.get('total', 0)}\n"
            f"✔️ *Passed:* {summary.get('passed', 0)}\n"
            f"❌ *Failed:* {summary.get('failed', 0)}\n"
            f"⚠️ *Skipped:* {summary.get('skipped', 0)}\n"
            f"⏱ *Duration:* {summary.get('duration', 0)}s\n\n"
            f"📄 *HTML Report:* `{result.get('report_html', '')}`\n"
            f"📊 *JSON Report:* `{result.get('report_json', '')}`"
        )

        update.message.reply_text(message, parse_mode="Markdown")

        # ========= 2️⃣ FAILURE HANDLING =========
        if summary.get('failed', 0) > 0:
            update.message.reply_text("⚠️ Failures detected! Sending AI suggestions...")

            failures = result.get("failures", [])

            # Build readable failure text for AI
            failure_text = "\n\n".join([
                f"Test: {f['name']}\nError:\n{f['message']}"
                for f in failures
            ])

            # ========= 3️⃣ AI PLACEHOLDER =========
            # (Later we will replace this with real ChatGPT API)
            ai_msg = (
                "🤖 *AI Analysis*\n\n"
                "Possible Cause: Locator mismatch, timeout issue, or assertion failure.\n"
                "Suggested Fix: Check XPATH/CSS selectors, increase wait time, "
                "or validate expected values."
            )

            update.message.reply_text(ai_msg, parse_mode="Markdown")

    except Exception as e:
        update.message.reply_text(f"❌ Error: {str(e)}")


# ============================
# /run_ci COMMAND (Trigger Azure DevOps Pipeline)
# ============================
# /r Check Agent is Online
PIPELINE_RUNNING = False
CURRENT_RUN_ID = None
def is_agent_online():
    cmd = [
        "az", "pipelines", "agent", "list",
        "--pool-id", "1"
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        shell=True
    )

    if result.returncode != 0:
        return False, None

    agents = json.loads(result.stdout)

    for agent in agents:
        if agent.get("status") == "online":
            return True, agent.get("name")

    return False, None
# Wait for Pipline completion
def download_reports(run_id):
    cmd = [
        "az", "pipelines", "runs", "artifact", "download",
        "--run-id", str(run_id),
        "--artifact-name", "test-reports",
        "--path", "reports"
    ]

    # 🔑 ArtifactTool needs PAT explicitly
    env = os.environ.copy()
    env["AZURE_DEVOPS_EXT_ARTIFACTTOOL_PATVAR"] = AZURE_PAT
    env["AZURE_DEVOPS_EXT_PAT"] = AZURE_PAT

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        shell=True,
        env=env
    )

    if result.returncode != 0:
        print("Artifact download failed:", result.stderr)
        return result

    return result

def get_pipeline_summary(run_id):
    url = (
    f"https://dev.azure.com/{AZURE_ORG2}/{AZURE_PROJECT}/_apis/pipelines/{AZURE_PIPELINE_ID}/runs/{run_id}?api-version=7.1-preview.1"
)
    # print("URL:", url)
    response = requests.get(
        url,
        auth=HTTPBasicAuth("", AZURE_PAT)
    )

    if response.status_code != 200:
        print("REST error:", response.text)
        return None

    data = response.json()
    print("Pipeline Run Data:", data)
    variables = data.get("variables", {})

    # 🔍 DEBUG (keep temporarily)
    print("PIPELINE VARIABLES FROM REST:")
    for k, v in variables.items():
        print(k, "=", v)

    def get_var(name):
        return variables.get(f"pytestSummary.{name}", {}).get("value")

    summary = {
        "total": get_var("TOTAL"),
        "passed": get_var("PASSED"),
        "failed": get_var("FAILED"),
        "skipped": get_var("SKIPPED"),
        "duration": get_var("DURATION"),
    }

    # If all values are None → summary not available
    if all(v is None for v in summary.values()):
        return None

    return summary

def pipeline_watcher(run_id, update):
    global PIPELINE_RUNNING, CURRENT_RUN_ID

    waited = 0
    max_wait = 90  # seconds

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
        data = json.loads(result.stdout)
        status = data.get("status")
        result_status = data.get("result")
        update.message.reply_text(f"The current status is: {waited} ({result_status})({status})")

        if result.returncode != 0:
            update.message.reply_text("❌ Unable to fetch pipeline status.")
            break

        

        # 🚨 Agent not picking job
        if result_status is None:
            
            if waited >= max_wait:
                update.message.reply_text(
                    "⚠️ *Agent Not Running*\n\n"
                    "Pipeline is queued but no agent picked it up.\n\n"
                    "👉 Please start your agent:\n"
                    "`cd C:\\Users\\sures\\Azure Agents`\n"
                    "`run.cmd`",
                    parse_mode="Markdown"
                )
                break

        # ✅ Pipeline finished
       # ✅ Pipeline finished
        if result_status is not None:

            
            summary = get_pipeline_summary(run_id)
            print("Pipeline Summary:", summary)
            if summary:
                update.message.reply_text(
                    "📊 *Test Summary*\n\n"
                    f"🧪 *Total:* {summary['total']}\n"
                    f"✅ *Passed:* {summary['passed']}\n"
                    f"❌ *Failed:* {summary['failed']}\n"
                    f"⚠️ *Skipped:* {summary['skipped']}\n"
                    f"⏱ *Duration:* {summary['duration']}s",
                    parse_mode="Markdown"
            )
            else:
                update.message.reply_text("⚠️ Unable to fetch test summary.")
           

            # Final status message
            if result_status == "succeeded":
                update.message.reply_text("✅ *Pipeline Completed Successfully!* 🎉", parse_mode="Markdown")
            elif result_status == "failed":
                update.message.reply_text("❌ *Pipeline Completed with Failures* 🚨", parse_mode="Markdown")
            else:
                update.message.reply_text(f"⚠️ Pipeline completed with status: {result_status}")

            break


        # Total timeout to prevent infinite loop
        if waited >= 600:  # 10 minutes
            update.message.reply_text("⏰ Pipeline timed out after 10 minutes.")
            break

        time.sleep(15)
        waited += 15

    # 🔓 Unlock after watcher finishes
    PIPELINE_RUNNING = False
    CURRENT_RUN_ID = None


def run_ci(update, context):
    global PIPELINE_RUNNING, CURRENT_RUN_ID

    # 🔒 Block if already running
    if PIPELINE_RUNNING:
        update.message.reply_text(
            "⏳ A pipeline is already running.\n"
            "Please wait until it completes."
        )
        return

    # 🔍 Check agent status
    online, agent_name = is_agent_online()
    if not online:
        update.message.reply_text(
            "⚠️ *Agent Not Running*\n\n"
            "Please start the agent on your laptop:\n"
            "`cd C:\\Users\\sures\\Azure Agents`\n"
            "`run.cmd`",
            parse_mode="Markdown"
        )
        return

    # 🔒 Lock execution
    PIPELINE_RUNNING = True

    update.message.reply_text(
        f"🟢 Agent *{agent_name}* is online.\n"
        "🚀 Triggering Azure DevOps pipeline...",
        parse_mode="Markdown"
    )

    try:
        # Trigger pipeline
        cmd = [
            "az", "pipelines", "run",
            "--id", AZURE_PIPELINE_ID,
            "--branch", "main",
            "--output", "json"
        ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            shell=True
        )

        if result.returncode != 0:
            PIPELINE_RUNNING = False
            update.message.reply_text("❌ Failed to trigger pipeline.")
            return

        data = json.loads(result.stdout)
        run_id = data.get("id")
        CURRENT_RUN_ID = run_id

        update.message.reply_text(
            f"🆔 Pipeline Run ID: `{run_id}`\n"
            "⏳ Execution started. Waiting for completion...",
            parse_mode="Markdown"
        )

        # ⏱ Wait for completion
        threading.Thread(
        target=pipeline_watcher,
        args=(run_id, update),
        daemon=True
        ).start()

    except Exception as e:
        update.message.reply_text(f"❌ Error: {str(e)}")


# ============================
# MAIN BOT LAUNCHER
# ============================
def main():
    updater = Updater(TOKEN, use_context=True)
    dispatcher = updater.dispatcher

    # Command Handlers
    dispatcher.add_handler(CommandHandler("start", start))
    dispatcher.add_handler(CommandHandler("run", run_tests))
    dispatcher.add_handler(CommandHandler("run_ci", run_ci))



    print("Bot polling started (with detailed test summary + AI suggestions)")
    updater.start_polling()
    updater.idle()


if __name__ == "__main__":
    main()