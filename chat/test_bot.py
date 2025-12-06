from telegram.ext import Updater, CommandHandler
import os
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

def start(update, context):
    update.message.reply_text("Bot is working! (v13.15)")

def main():
    updater = Updater(TOKEN, use_context=True)
    dp = updater.dispatcher

    dp.add_handler(CommandHandler("start", start))

    print("Bot polling started (v13.15)")
    updater.start_polling()
    updater.idle()

if __name__ == "__main__":
    main()