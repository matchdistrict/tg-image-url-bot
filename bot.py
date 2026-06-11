import os
import uuid
import threading

from flask import Flask, send_from_directory, abort
from telegram import Update
from telegram.ext import (
    Application,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")

BASE_URL = "https://tg-image-url-bot-production.up.railway.app"

IMAGE_DIR = "images"
os.makedirs(IMAGE_DIR, exist_ok=True)

# -------------------------
# Flask App
# -------------------------

app = Flask(__name__)


@app.route("/")
def home():
    return "Telegram Image URL Bot Running"


@app.route("/images/<filename>")
def serve_image(filename):
    path = os.path.join(IMAGE_DIR, filename)

    if not os.path.exists(path):
        abort(404)

    return send_from_directory(
        IMAGE_DIR,
        filename,
        as_attachment=False
    )


# -------------------------
# Telegram Handlers
# -------------------------

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        photo = update.message.photo[-1]

        file = await context.bot.get_file(photo.file_id)

        filename = f"{uuid.uuid4()}.jpg"
        filepath = os.path.join(IMAGE_DIR, filename)

        await file.download_to_drive(filepath)

        image_url = f"{BASE_URL}/images/{filename}"

        await update.message.reply_text(
            f"✅ Image Uploaded Successfully\n\n{image_url}"
        )

    except Exception as e:
        await update.message.reply_text(
            f"❌ Error:\n{str(e)}"
        )


async def image_document_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    try:
        document = update.message.document

        if not document.mime_type.startswith("image/"):
            await update.message.reply_text(
                "❌ Please send an image file."
            )
            return

        file = await context.bot.get_file(document.file_id)

        ext = document.file_name.split(".")[-1]
        filename = f"{uuid.uuid4()}.{ext}"

        filepath = os.path.join(IMAGE_DIR, filename)

        await file.download_to_drive(filepath)

        image_url = f"{BASE_URL}/images/{filename}"

        await update.message.reply_text(
            f"✅ Image Uploaded Successfully\n\n{image_url}"
        )

    except Exception as e:
        await update.message.reply_text(
            f"❌ Error:\n{str(e)}"
        )


# -------------------------
# Run Flask
# -------------------------

def run_flask():
    port = int(os.environ.get("PORT", 8080))

    app.run(
        host="0.0.0.0",
        port=port
    )


# -------------------------
# Run Telegram Bot
# -------------------------

def run_bot():
    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    application.add_handler(
        MessageHandler(
            filters.PHOTO,
            photo_handler
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Document.IMAGE,
            image_document_handler
        )
    )

    application.run_polling()


if __name__ == "__main__":
    threading.Thread(
        target=run_bot,
        daemon=True
    ).start()

    run_flask()
