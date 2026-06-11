import os
import uuid
import threading
import logging

from flask import Flask, send_from_directory, abort
from telegram import Update
from telegram.ext import (
    Application,
    MessageHandler,
    ContextTypes,
    filters,
)

# -------------------------
# Logging Configuration
# -------------------------
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# -------------------------
# Configuration
# -------------------------
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    logger.error("❌ BOT_TOKEN environment variable is missing!")

# Allow fallback to railway URL or local URL for testing
BASE_URL = os.getenv("BASE_URL", "https://tg-image-url-bot-production.up.railway.app").rstrip("/")

# Ensure absolute path for standard environments
IMAGE_DIR = os.path.join(os.getcwd(), "images")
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
        logger.warning(f"🔍 Requested image not found: {filename}")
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
    # Safe check in case update doesn't have a message
    message = update.effective_message
    if not message or not message.photo:
        return

    try:
        photo = message.photo[-1]
        logger.info(f"📸 Receiving photo. File ID: {photo.file_id}")

        file = await context.bot.get_file(photo.file_id)

        filename = f"{uuid.uuid4()}.jpg"
        filepath = os.path.join(IMAGE_DIR, filename)

        await file.download_to_drive(filepath)
        logger.info(f"💾 Downloaded photo to: {filepath}")

        image_url = f"{BASE_URL}/images/{filename}"

        await message.reply_text(
            f"✅ Image Uploaded Successfully\n\n{image_url}"
        )

    except Exception as e:
        logger.exception("❌ Error in photo_handler:")
        await message.reply_text(
            f"❌ Error:\n{str(e)}"
        )


async def image_document_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    message = update.effective_message
    if not message or not message.document:
        return

    try:
        document = message.document

        if not document.mime_type or not document.mime_type.startswith("image/"):
            await message.reply_text(
                "❌ Please send an image file."
            )
            return

        logger.info(f"📄 Receiving document image. File ID: {document.file_id}")
        file = await context.bot.get_file(document.file_id)

        # Fallback to jpg if the document doesn't have an extension
        ext = document.file_name.split(".")[-1] if document.file_name and "." in document.file_name else "jpg"
        filename = f"{uuid.uuid4()}.{ext}"

        filepath = os.path.join(IMAGE_DIR, filename)

        await file.download_to_drive(filepath)
        logger.info(f"💾 Downloaded document image to: {filepath}")

        image_url = f"{BASE_URL}/images/{filename}"

        await message.reply_text(
            f"✅ Image Uploaded Successfully\n\n{image_url}"
        )

    except Exception as e:
        logger.exception("❌ Error in image_document_handler:")
        await message.reply_text(
            f"❌ Error:\n{str(e)}"
        )

# -------------------------
# Run Flask (Background)
# -------------------------

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    logger.info(f"🌐 Starting Flask server on port {port}...")
    app.run(
        host="0.0.0.0",
        port=port,
        use_reloader=False  # Must be False to prevent threading loops
    )

# -------------------------
# Run Telegram Bot (Main Thread)
# -------------------------

def run_bot():
    if not BOT_TOKEN:
        logger.error("🛑 Cannot start bot: BOT_TOKEN is not set.")
        return

    logger.info("🤖 Starting Telegram Bot polling...")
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

    # run_polling runs safely on the main thread and intercepts OS termination signals
    application.run_polling()


if __name__ == "__main__":
    # 1. Start Flask in a background thread
    flask_thread = threading.Thread(
        target=run_flask,
        daemon=True
    )
    flask_thread.start()

    # 2. Run the Telegram Bot in the main thread (blocking)
    run_bot()
