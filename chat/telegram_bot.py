import os
import requests
from telegram.ext import Updater, CommandHandler
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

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
# MAIN BOT LAUNCHER
# ============================
def main():
    updater = Updater(TOKEN, use_context=True)
    dispatcher = updater.dispatcher

    # Command Handlers
    dispatcher.add_handler(CommandHandler("start", start))
    dispatcher.add_handler(CommandHandler("run", run_tests))

    print("Bot polling started (with detailed test summary + AI suggestions)")
    updater.start_polling()
    updater.idle()


if __name__ == "__main__":
    main()