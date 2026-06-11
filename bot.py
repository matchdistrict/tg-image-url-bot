import os
import uuid
import threading
import logging
import base64
import mimetypes
import io
import asyncio
from datetime import datetime

# Flask 3.1.1 and Werkzeug 3.1.3
from flask import Flask, abort, request, jsonify, render_template_string, send_file

# python-telegram-bot 22.1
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
    logger.warning("⚠️ BOT_TOKEN environment variable is missing! Server cannot run properly.")

BASE_URL = os.getenv("BASE_URL", "https://tg-image-url-bot-production.up.railway.app").rstrip("/")

# Global Application & Event Loop reference to share thread-safe async calls
tg_application = None
main_loop = None

def get_channel_id():
    """
    Safely parses the TELEGRAM_CHANNEL_ID environment variable.
    Converts string IDs (like '-100xxxx') into integers so Telegram API accepts them.
    """
    raw_id = os.getenv("TELEGRAM_CHANNEL_ID")
    if not raw_id:
        return None
    raw_id = raw_id.strip()
    
    # Check if the channel ID is an integer
    if (raw_id.startswith("-") and raw_id[1:].isdigit()) or raw_id.isdigit():
        return int(raw_id)
    return raw_id # Return as string if it is a username (e.g. '@mychannel')

# Allowed file extensions for API upload
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def run_async_on_main_loop(coro):
    """
    Executes an asynchronous coroutine thread-safely on the main Telegram event loop
    and blocks until the result is returned to the Flask thread.
    """
    global main_loop
    if main_loop is None:
        raise RuntimeError("Telegram event loop is not initialized yet.")
    
    future = asyncio.run_coroutine_threadsafe(coro, main_loop)
    return future.result(timeout=30)  # Wait for a response up to 30s

# -------------------------
# HTML Templates
# -------------------------

HOME_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ImgFly - Free Cloud Image Hosting</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>body { font-family: 'Inter', sans-serif; }</style>
</head>
<body class="bg-slate-900 text-slate-100 min-h-screen flex flex-col justify-between">
    <header class="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-50">
        <div class="max-w-6xl mx-auto px-4 py-4 flex items-center justify-between">
            <div class="flex items-center space-x-3">
                <div class="bg-gradient-to-tr from-cyan-500 to-blue-600 p-2 rounded-xl shadow-lg shadow-cyan-500/20">
                    <i class="fa-solid fa-cloud-arrow-up text-xl text-white"></i>
                </div>
                <span class="text-xl font-bold tracking-tight bg-gradient-to-r from-white to-slate-400 bg-clip-text text-transparent">ImgFly Cloud</span>
            </div>
            <div class="flex space-x-4 items-center">
                <button onclick="switchTab('upload')" id="tab-btn-upload" class="px-4 py-2 rounded-lg text-sm font-medium bg-slate-800 text-white border border-slate-700 transition">Uploader</button>
                <button onclick="switchTab('api')" id="tab-btn-api" class="px-4 py-2 rounded-lg text-sm font-medium text-slate-400 hover:text-white hover:bg-slate-800/50 transition">API Docs</button>
            </div>
        </div>
    </header>

    <main class="max-w-4xl mx-auto px-4 py-12 w-full flex-grow">
        <div id="tab-upload" class="space-y-8">
            <div class="text-center space-y-3">
                <h1 class="text-4xl font-extrabold tracking-tight sm:text-5xl bg-gradient-to-r from-cyan-400 via-blue-500 to-indigo-500 bg-clip-text text-transparent">Telegram Backed Cloud Storage</h1>
                <p class="text-slate-400 max-w-xl mx-auto">Images are safely stored permanently inside your Telegram Channel.</p>
            </div>

            <div id="drop-zone" class="border-2 border-dashed border-slate-700 hover:border-cyan-500/50 rounded-2xl p-10 bg-slate-800/40 backdrop-blur-md transition-all cursor-pointer text-center relative group">
                <input type="file" id="file-input" class="hidden" accept="image/*">
                <div class="space-y-4 pointer-events-none" id="prompt-container">
                    <div class="mx-auto w-16 h-16 bg-slate-800 rounded-full flex items-center justify-center border border-slate-700 group-hover:scale-110 group-hover:border-cyan-500/30 transition-all">
                        <i class="fa-solid fa-cloud text-2xl text-slate-400 group-hover:text-cyan-400 transition-colors"></i>
                    </div>
                    <div class="space-y-1">
                        <p class="text-lg font-semibold text-slate-200">Drag & drop your image here</p>
                        <p class="text-sm text-slate-400">or <span class="text-cyan-400 font-medium group-hover:underline">browse files</span></p>
                    </div>
                </div>

                <div id="preview-container" class="hidden space-y-6">
                    <img id="image-preview" src="" alt="Preview" class="max-h-64 mx-auto rounded-lg border border-slate-700">
                    <div class="flex justify-center space-x-3">
                        <button id="upload-btn" class="px-6 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-semibold rounded-xl transition flex items-center space-x-2">
                            <i class="fa-solid fa-cloud-arrow-up"></i><span>Upload to Cloud</span>
                        </button>
                        <button id="cancel-btn" class="px-6 py-2.5 bg-slate-800 text-slate-300 font-medium rounded-xl border border-slate-700 transition">Cancel</button>
                    </div>
                </div>

                <div id="loading-container" class="hidden py-8 space-y-4">
                    <div class="w-12 h-12 border-4 border-cyan-500 border-t-transparent rounded-full animate-spin mx-auto"></div>
                    <p class="text-slate-300 font-medium">Uploading to Telegram Cloud...</p>
                </div>
            </div>

            <div id="result-card" class="hidden bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 space-y-6">
                <div class="flex items-center space-x-3 text-emerald-400 font-semibold border-b border-slate-700 pb-4">
                    <i class="fa-solid fa-circle-check text-xl"></i><span>Upload Complete!</span>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div class="flex items-center justify-center bg-slate-900/50 p-4 rounded-xl border border-slate-800">
                        <img id="result-img" src="" alt="Uploaded" class="max-h-48 rounded shadow-lg">
                    </div>
                    <div class="space-y-4">
                        <div class="space-y-1">
                            <label class="text-xs font-bold uppercase text-slate-400">Direct Link</label>
                            <div class="flex">
                                <input type="text" id="link-direct" readonly class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                                <button onclick="copyToClipboard('link-direct')" class="bg-slate-700 text-white px-4 rounded-r-xl border-l-0 transition"><i class="fa-solid fa-copy"></i></button>
                            </div>
                        </div>
                        <div class="space-y-1">
                            <label class="text-xs font-bold uppercase text-slate-400">Viewer Link</label>
                            <div class="flex">
                                <input type="text" id="link-viewer" readonly class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                                <button onclick="copyToClipboard('link-viewer')" class="bg-slate-700 text-white px-4 rounded-r-xl border-l-0 transition"><i class="fa-solid fa-copy"></i></button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <div id="tab-api" class="hidden space-y-8">
            <h1 class="text-2xl font-bold">API Documentation</h1>
            <p class="text-slate-400">Upload to endpoint: <code class="bg-slate-950 p-2 rounded text-cyan-400">{{ base_url }}/api/1/upload</code></p>
        </div>
    </main>

    <script>
        const dropZone = document.getElementById('drop-zone');
        const fileInput = document.getElementById('file-input');
        const promptContainer = document.getElementById('prompt-container');
        const previewContainer = document.getElementById('preview-container');
        const loadingContainer = document.getElementById('loading-container');
        const imagePreview = document.getElementById('image-preview');
        const uploadBtn = document.getElementById('upload-btn');
        const cancelBtn = document.getElementById('cancel-btn');
        const resultCard = document.getElementById('result-card');
        let selectedFile = null;

        function switchTab(tabId) {
            ['upload', 'api'].forEach(t => {
                document.getElementById(`tab-${t}`).classList.add('hidden');
                document.getElementById(`tab-btn-${t}`).className = "px-4 py-2 rounded-lg text-sm font-medium text-slate-400 hover:text-white transition";
            });
            document.getElementById(`tab-${tabId}`).classList.remove('hidden');
            document.getElementById(`tab-btn-${tabId}`).className = "px-4 py-2 rounded-lg text-sm font-medium bg-slate-800 text-white border border-slate-700 transition";
        }

        dropZone.addEventListener('click', () => fileInput.click());
        dropZone.addEventListener('dragover', (e) => { e.preventDefault(); dropZone.classList.add('border-cyan-500'); });
        dropZone.addEventListener('dragleave', () => dropZone.classList.remove('border-cyan-500'));
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('border-cyan-500');
            if (e.dataTransfer.files.length > 0) handleFile(e.dataTransfer.files[0]);
        });
        fileInput.addEventListener('change', (e) => { if (e.target.files.length > 0) handleFile(e.target.files[0]); });

        function handleFile(file) {
            if (!file.type.startsWith('image/')) return;
            selectedFile = file;
            const reader = new FileReader();
            reader.onload = (e) => {
                imagePreview.src = e.target.result;
                promptContainer.classList.add('hidden');
                previewContainer.classList.remove('hidden');
            };
            reader.readAsDataURL(file);
        }

        cancelBtn.addEventListener('click', (e) => { e.stopPropagation(); resetUploader(); });
        function resetUploader() {
            selectedFile = null; fileInput.value = ''; imagePreview.src = '';
            previewContainer.classList.add('hidden'); promptContainer.classList.remove('hidden');
        }

        uploadBtn.addEventListener('click', async (e) => {
            e.stopPropagation();
            if (!selectedFile) return;
            previewContainer.classList.add('hidden');
            loadingContainer.classList.remove('hidden');
            const formData = new FormData();
            formData.append('image', selectedFile);

            try {
                const response = await fetch('/api/1/upload', { method: 'POST', body: formData });
                const result = await response.json();
                if (result.success) {
                    document.getElementById('result-img').src = result.data.url;
                    document.getElementById('link-direct').value = result.data.url;
                    document.getElementById('link-viewer').value = result.data.url_viewer;
                    resultCard.classList.remove('hidden');
                }
            } catch (err) { console.error(err); } finally { loadingContainer.classList.add('hidden'); resetUploader(); }
        });

        function copyToClipboard(id) {
            const input = document.getElementById(id);
            input.select();
            document.execCommand('copy');
        }
    </script>
</body>
</html>
"""

VIEWER_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Viewer - ImgFly</title>
    <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-900 text-slate-100 min-h-screen flex flex-col justify-between p-8">
    <main class="max-w-3xl mx-auto w-full text-center space-y-6">
        <div class="bg-slate-800 p-6 rounded-2xl border border-slate-700">
            <img src="{{ direct_url }}" class="max-h-[70vh] mx-auto rounded shadow-xl">
        </div>
        <div class="bg-slate-800 p-4 rounded-xl text-left space-y-2">
            <p class="text-sm text-slate-400">Direct Image URL Link:</p>
            <input type="text" readonly value="{{ direct_url }}" class="w-full bg-slate-950 p-2 rounded text-cyan-400 text-sm">
        </div>
        <a href="/" class="inline-block text-cyan-400 hover:underline">← Back to Uploader</a>
    </main>
</body>
</html>
"""

# -------------------------
# Flask API & Server Implementation
# -------------------------

app = Flask(__name__)

@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    return response


@app.route("/")
def home():
    return render_template_string(HOME_TEMPLATE, base_url=BASE_URL)


@app.route("/view/<file_id>_<ext>")
def view_image(file_id, ext):
    direct_url = f"{BASE_URL}/images/{file_id}.{ext}"
    return render_template_string(VIEWER_TEMPLATE, direct_url=direct_url)


@app.route("/images/<file_id>.<ext>")
def serve_image(file_id, ext):
    """
    Downloads the file data directly from Telegram's cloud storage completely in-memory 
    and streams it instantly to the user without writing to the disk. Runs thread-safely.
    """
    global tg_application
    if not tg_application:
        abort(500, "Bot service context missing")

    try:
        # Request file location properties from telegram API using file_id context thread-safely
        bot = tg_application.bot
        tg_file = run_async_on_main_loop(bot.get_file(file_id))
        
        # Download bytes directly to memory array
        downloaded_bytes = run_async_on_main_loop(tg_file.download_to_memory())
        out_bytes = io.BytesIO(downloaded_bytes)
        
        mime_type, _ = mimetypes.guess_type(f"file.{ext}")
        if not mime_type:
            mime_type = "image/jpeg"

        return send_file(out_bytes, mimetype=mime_type)

    except Exception as e:
        logger.error(f"❌ Failed streaming file from Telegram Cloud: {e}")
        abort(404)


@app.route("/api/1/upload", methods=["POST", "OPTIONS"])
def api_upload():
    if request.method == "OPTIONS":
        return "", 200

    global tg_application
    channel_id = get_channel_id()

    if not tg_application or not channel_id:
        return jsonify({
            "success": False, 
            "error": {"message": "Server backing configuration missing. Set TELEGRAM_CHANNEL_ID."}
        }), 500

    try:
        file_bytes = None
        orig_ext = "jpg"
        orig_name = "upload"

        # 1. Standard Multipart Form Upload
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename != '':
                orig_name = file.filename
                if allowed_file(orig_name):
                    orig_ext = orig_name.rsplit('.', 1)[1].lower()
                    file_bytes = file.read()

        # 2. Base64 Upload handler
        elif 'image' in request.form or (request.is_json and 'image' in request.json):
            b64_string = request.form.get('image') or request.json.get('image')
            if "," in b64_string:
                b64_string = b64_string.split(",")[1]
            file_bytes = base64.b64decode(b64_string)

        if not file_bytes:
            return jsonify({"success": False, "error": {"message": "No valid image payload provided"}}), 400

        # Direct channel media posting running safely on main loop
        sent_msg = run_async_on_main_loop(
            tg_application.bot.send_photo(
                chat_id=channel_id,
                photo=file_bytes,
                caption=f"API Upload - {orig_name}"
            )
        )
        
        tg_file_id = sent_msg.photo[-1].file_id
        direct_url = f"{BASE_URL}/images/{tg_file_id}.{orig_ext}"
        viewer_url = f"{BASE_URL}/view/{tg_file_id}_{orig_ext}"

        return jsonify({
            "success": True,
            "status": 200,
            "data": {
                "id": tg_file_id,
                "url": direct_url,
                "url_viewer": viewer_url,
                "title": orig_name
            }
        }), 200

    except Exception as e:
        logger.exception("❌ Error forwarding API image to Channel:")
        return jsonify({"success": False, "error": {"message": str(e)}}), 500


# -------------------------
# Telegram Bot Handlers
# -------------------------

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    channel_id = get_channel_id()
    
    if not message or not message.photo or not channel_id:
        logger.warning("⚠️ Missing update fields or TELEGRAM_CHANNEL_ID is empty.")
        return

    try:
        # When a user texts the bot an image, forward it straight to the backup channel database
        sent_msg = await context.bot.send_photo(
            chat_id=channel_id,
            photo=message.photo[-1].file_id,
            caption=f"Bot Upload from user: @{message.from_user.username or 'Unknown'}"
        )
        
        tg_file_id = sent_msg.photo[-1].file_id
        direct_url = f"{BASE_URL}/images/{tg_file_id}.jpg"
        viewer_url = f"{BASE_URL}/view/{tg_file_id}_jpg"

        await message.reply_text(
            f"✅ Uploaded to Telegram Database Successfully!\n\n"
            f"🖼️ Direct URL Link:\n{direct_url}\n\n"
            f"🌐 Browser Dashboard:\n{viewer_url}"
        )
    except Exception as e:
        logger.error(f"Error handling bot photo: {e}")
        await message.reply_text(f"❌ Cloud upload failed. Reason:\n{str(e)}")


async def image_document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    channel_id = get_channel_id()

    if not message or not message.document or not channel_id:
        return

    try:
        document = message.document
        if not document.mime_type or not document.mime_type.startswith("image/"):
            await message.reply_text("❌ Not a valid image.")
            return

        sent_msg = await context.bot.send_document(
            chat_id=channel_id,
            document=document.file_id,
            caption=f"Bot Document Upload: {document.file_name}"
        )
        
        ext = document.file_name.split(".")[-1] if "." in document.file_name else "jpg"
        tg_file_id = sent_msg.document.file_id
        
        direct_url = f"{BASE_URL}/images/{tg_file_id}.{ext}"
        viewer_url = f"{BASE_URL}/view/{tg_file_id}_{ext}"

        await message.reply_text(
            f"✅ Document Uploaded Successfully!\n\n"
            f"🖼️ Direct URL Link:\n{direct_url}\n\n"
            f"🌐 Browser Dashboard:\n{viewer_url}"
        )
    except Exception as e:
        logger.error(f"Error handling bot document: {e}")
        await message.reply_text(f"❌ Cloud upload failed. Reason:\n{str(e)}")


# -------------------------
# Runtime Execution Initialization
# -------------------------

async def post_init(application: Application):
    """
    Hook to capture the active event loop generated inside application.run_polling()
    and share it with the background Flask thread safely.
    """
    global main_loop
    main_loop = asyncio.get_running_loop()
    logger.info("✅ Core Event Loop initialized and captured successfully.")


def run_flask():
    port = int(os.environ.get("PORT", 8080))
    logger.info(f"🌐 Starting Cloud Storage engine on port {port}...")
    app.run(host="0.0.0.0", port=port, use_reloader=False)


def run_bot():
    global tg_application
    if not BOT_TOKEN:
        logger.error("🛑 Cannot start engine: BOT_TOKEN is missing.")
        return

    tg_application = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    tg_application.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    tg_application.add_handler(MessageHandler(filters.Document.IMAGE, image_document_handler))

    logger.info("🤖 Starting Telegram background service instance...")
    tg_application.run_polling()


if __name__ == "__main__":
    # 1. Run Flask Engine Background Thread
    threading.Thread(target=run_flask, daemon=True).start()

    # 2. Block and keep event loop active on Main Thread
    run_bot()
