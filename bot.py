import os
import uuid
from telegram import Update
from telegram.ext import (
    Application,
    MessageHandler,
    ContextTypes,
    filters
)

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN environment variable not found")


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        photo = update.message.photo[-1]

        file = await context.bot.get_file(photo.file_id)

        os.makedirs("images", exist_ok=True)

        filename = f"{uuid.uuid4()}.jpg"
        filepath = os.path.join("images", filename)

        await file.download_to_drive(filepath)

        # Telegram direct file URL
        file_path = file.file_path

        await update.message.reply_text(
            f"✅ Image Uploaded\n\n{file_path}"
        )

    except Exception as e:
        await update.message.reply_text(
            f"❌ Error:\n{e}"
        )


async def document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        document = update.message.document

        if not document.mime_type.startswith("image/"):
            await update.message.reply_text(
                "Please send an image."
            )
            return

        file = await context.bot.get_file(document.file_id)

        extension = document.file_name.split(".")[-1]

        os.makedirs("images", exist_ok=True)

        filename = f"{uuid.uuid4()}.{extension}"
        filepath = os.path.join("images", filename)

        await file.download_to_drive(filepath)

        await update.message.reply_text(
            f"✅ Image Uploaded\n\n{file.file_path}"
        )

    except Exception as e:
        await update.message.reply_text(
            f"❌ Error:\n{e}"
        )


def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(
        MessageHandler(
            filters.PHOTO,
            photo_handler
        )
    )

    app.add_handler(
        MessageHandler(
            filters.Document.IMAGE,
            document_handler
        )
    )

    print("Bot Started")

    app.run_polling()


if __name__ == "__main__":
    main()
