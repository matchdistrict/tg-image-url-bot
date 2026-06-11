import os
import threading
from flask import Flask, send_from_directory, request
from telegram import Update
from telegram.ext import (
    Application,
    MessageHandler,
    ContextTypes,
    filters,
)

# =========================
# CONFIG
# =========================

BOT_TOKEN = "8577869541:AAEyjWBVsOei8EQAyIaSakRHqOwrhvGMieI"

# Public domain of your VPS/server
BASE_URL = "https://yourdomain.com"

UPLOAD_FOLDER = "uploads"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# =========================
# FLASK APP
# =========================

app = Flask(__name__)


@app.route("/")
def home():
    return "Telegram Image Host Bot Running"


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


# =========================
# TELEGRAM BOT
# =========================

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        photo = update.message.photo[-1]

        file = await context.bot.get_file(photo.file_id)

        filename = f"{photo.file_unique_id}.jpg"
        filepath = os.path.join(UPLOAD_FOLDER, filename)

        await file.download_to_drive(filepath)

        image_url = f"{BASE_URL}/uploads/{filename}"

        await update.message.reply_text(
            f"✅ Image Uploaded Successfully\n\n{image_url}"
        )

    except Exception as e:
        await update.message.reply_text(
            f"❌ Error:\n{str(e)}"
        )


async def document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        document = update.message.document

        if not document.mime_type.startswith("image/"):
            await update.message.reply_text(
                "❌ Please send an image."
            )
            return

        file = await context.bot.get_file(document.file_id)

        extension = document.file_name.split(".")[-1]
        filename = f"{document.file_unique_id}.{extension}"

        filepath = os.path.join(UPLOAD_FOLDER, filename)

        await file.download_to_drive(filepath)

        image_url = f"{BASE_URL}/uploads/{filename}"

        await update.message.reply_text(
            f"✅ Image Uploaded Successfully\n\n{image_url}"
        )

    except Exception as e:
        await update.message.reply_text(
            f"❌ Error:\n{str(e)}"
        )


def run_flask():
    app.run(
        host="0.0.0.0",
        port=8080
    )


def main():
    threading.Thread(
        target=run_flask,
        daemon=True
    ).start()

    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(
        MessageHandler(
            filters.PHOTO,
            photo_handler
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Document.IMAGE,
            document_handler
        )
    )

    print("Bot Started")

    application.run_polling()


if __name__ == "__main__":
    main()
