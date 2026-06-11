import os
import uuid
import threading
import logging
import base64
import mimetypes
from datetime import datetime

from flask import Flask, send_from_directory, abort, request, jsonify, render_template_string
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
    logger.warning("⚠️ BOT_TOKEN environment variable is missing! Telegram bot functionality will be disabled.")

# Base URL setup (fallback to railway or localhost)
BASE_URL = os.getenv("BASE_URL", "https://tg-image-url-bot-production.up.railway.app").rstrip("/")

# Ensure absolute paths for storage
IMAGE_DIR = os.path.join(os.getcwd(), "images")
os.makedirs(IMAGE_DIR, exist_ok=True)

# Allowed file extensions for API upload
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# -------------------------
# HTML Templates
# -------------------------

HOME_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ImgFly - Free Image Hosting & API</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        body { font-family: 'Inter', sans-serif; }
    </style>
</head>
<body class="bg-slate-900 text-slate-100 min-h-screen flex flex-col justify-between">

    <!-- Header -->
    <header class="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-50">
        <div class="max-w-6xl mx-auto px-4 py-4 flex items-center justify-between">
            <div class="flex items-center space-x-3">
                <div class="bg-gradient-to-tr from-cyan-500 to-blue-600 p-2 rounded-xl shadow-lg shadow-cyan-500/20">
                    <i class="fa-solid fa-cloud-arrow-up text-xl text-white"></i>
                </div>
                <span class="text-xl font-bold tracking-tight bg-gradient-to-r from-white to-slate-400 bg-clip-text text-transparent">ImgFly</span>
            </div>
            <div class="flex space-x-4 items-center">
                <button onclick="switchTab('upload')" id="tab-btn-upload" class="px-4 py-2 rounded-lg text-sm font-medium bg-slate-800 text-white border border-slate-700 transition">Uploader</button>
                <button onclick="switchTab('api')" id="tab-btn-api" class="px-4 py-2 rounded-lg text-sm font-medium text-slate-400 hover:text-white hover:bg-slate-800/50 transition">API Docs</button>
                {% if bot_active %}
                <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                  <span class="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                  Bot Online
                </span>
                {% endif %}
            </div>
        </div>
    </header>

    <!-- Main Content -->
    <main class="max-w-4xl mx-auto px-4 py-12 w-full flex-grow">
        
        <!-- Tab: Uploader -->
        <div id="tab-upload" class="space-y-8">
            <div class="text-center space-y-3">
                <h1 class="text-4xl font-extrabold tracking-tight sm:text-5xl bg-gradient-to-r from-cyan-400 via-blue-500 to-indigo-500 bg-clip-text text-transparent">
                    Upload and share your images.
                </h1>
                <p class="text-slate-400 max-w-xl mx-auto">
                    Drag and drop anywhere, copy direct links instantly. Supported formats: PNG, JPG, JPEG, GIF, WEBP, SVG, BMP.
                </p>
            </div>

            <!-- Upload Area -->
            <div id="drop-zone" class="border-2 border-dashed border-slate-700 hover:border-cyan-500/50 rounded-2xl p-10 bg-slate-800/40 backdrop-blur-md transition-all cursor-pointer text-center relative group">
                <input type="file" id="file-input" class="hidden" accept="image/*">
                <div class="space-y-4 pointer-events-none" id="prompt-container">
                    <div class="mx-auto w-16 h-16 bg-slate-800 rounded-full flex items-center justify-center border border-slate-700 group-hover:scale-110 group-hover:border-cyan-500/30 transition-all">
                        <i class="fa-solid fa-images text-2xl text-slate-400 group-hover:text-cyan-400 transition-colors"></i>
                    </div>
                    <div class="space-y-1">
                        <p class="text-lg font-semibold text-slate-200">Drag & drop your image here</p>
                        <p class="text-sm text-slate-400">or <span class="text-cyan-400 font-medium group-hover:underline">browse files</span> from your device</p>
                    </div>
                    <p class="text-xs text-slate-500">Maximum file size: 32 MB</p>
                </div>

                <!-- Preview State -->
                <div id="preview-container" class="hidden space-y-6">
                    <img id="image-preview" src="" alt="Preview" class="max-h-64 mx-auto rounded-lg shadow-2xl border border-slate-700">
                    <div class="flex justify-center space-x-3">
                        <button id="upload-btn" class="px-6 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-semibold rounded-xl shadow-lg shadow-cyan-500/20 hover:shadow-cyan-400/30 transition duration-200 flex items-center space-x-2">
                            <i class="fa-solid fa-cloud-arrow-up"></i>
                            <span>Upload Image</span>
                        </button>
                        <button id="cancel-btn" class="px-6 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 font-medium rounded-xl border border-slate-700 transition">
                            Cancel
                        </button>
                    </div>
                </div>

                <!-- Loading State -->
                <div id="loading-container" class="hidden py-8 space-y-4">
                    <div class="w-12 h-12 border-4 border-cyan-500 border-t-transparent rounded-full animate-spin mx-auto"></div>
                    <p class="text-slate-300 font-medium">Uploading your image, please wait...</p>
                </div>
            </div>

            <!-- Upload Results -->
            <div id="result-card" class="hidden bg-slate-800/60 border border-slate-700/60 rounded-2xl p-6 shadow-2xl space-y-6">
                <div class="flex items-center space-x-3 text-emerald-400 font-semibold border-b border-slate-700 pb-4">
                    <i class="fa-solid fa-circle-check text-xl"></i>
                    <span>Upload Completed Successfully!</span>
                </div>

                <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div class="flex items-center justify-center bg-slate-900/50 p-4 rounded-xl border border-slate-800">
                        <img id="result-img" src="" alt="Uploaded" class="max-h-48 rounded shadow-lg">
                    </div>
                    <div class="space-y-4">
                        <!-- Direct Link -->
                        <div class="space-y-1">
                            <label class="text-xs font-bold uppercase tracking-wider text-slate-400">Direct Link</label>
                            <div class="flex">
                                <input type="text" id="link-direct" readonly class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                                <button onclick="copyToClipboard('link-direct')" class="bg-slate-700 hover:bg-slate-600 text-white px-4 rounded-r-xl border border-l-0 border-slate-700 transition">
                                    <i class="fa-solid fa-copy"></i>
                                </button>
                            </div>
                        </div>

                        <!-- Viewer Link -->
                        <div class="space-y-1">
                            <label class="text-xs font-bold uppercase tracking-wider text-slate-400">Viewer Link</label>
                            <div class="flex">
                                <input type="text" id="link-viewer" readonly class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                                <button onclick="copyToClipboard('link-viewer')" class="bg-slate-700 hover:bg-slate-600 text-white px-4 rounded-r-xl border border-l-0 border-slate-700 transition">
                                    <i class="fa-solid fa-copy"></i>
                                </button>
                            </div>
                        </div>

                        <!-- HTML Embed -->
                        <div class="space-y-1">
                            <label class="text-xs font-bold uppercase tracking-wider text-slate-400">HTML Embed</label>
                            <div class="flex">
                                <input type="text" id="link-html" readonly class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                                <button onclick="copyToClipboard('link-html')" class="bg-slate-700 hover:bg-slate-600 text-white px-4 rounded-r-xl border border-l-0 border-slate-700 transition">
                                    <i class="fa-solid fa-copy"></i>
                                </button>
                            </div>
                        </div>

                        <!-- Markdown -->
                        <div class="space-y-1">
                            <label class="text-xs font-bold uppercase tracking-wider text-slate-400">Markdown Link</label>
                            <div class="flex">
                                <input type="text" id="link-markdown" readonly class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                                <button onclick="copyToClipboard('link-markdown')" class="bg-slate-700 hover:bg-slate-600 text-white px-4 rounded-r-xl border border-l-0 border-slate-700 transition">
                                    <i class="fa-solid fa-copy"></i>
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Tab: API Docs -->
        <div id="tab-api" class="hidden space-y-8">
            <div class="space-y-3">
                <h1 class="text-3xl font-extrabold tracking-tight">Developer API Documentation</h1>
                <p class="text-slate-400">
                    Integrate ImgFly directly into your applications. The API has CORS enabled natively, allowing cross-origin uploads from frontend web apps.
                </p>
            </div>

            <div class="bg-slate-800/40 border border-slate-800 rounded-2xl p-6 space-y-6">
                <!-- Endpoint -->
                <div class="space-y-2">
                    <span class="inline-flex items-center px-2.5 py-0.5 rounded-md text-sm font-semibold bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">POST</span>
                    <code class="text-slate-200 text-lg font-mono block p-3 bg-slate-900 rounded-xl border border-slate-800">{{ base_url }}/api/1/upload</code>
                </div>

                <!-- Parameters -->
                <div class="space-y-3">
                    <h3 class="text-lg font-semibold text-slate-200">Request Parameters</h3>
                    <div class="overflow-x-auto">
                        <table class="w-full text-left border-collapse text-sm">
                            <thead>
                                <tr class="border-b border-slate-700 text-slate-400">
                                    <th class="py-2 font-semibold">Parameter</th>
                                    <th class="py-2 font-semibold">Type</th>
                                    <th class="py-2 font-semibold">Description</th>
                                    <th class="py-2 font-semibold">Required</th>
                                </tr>
                            </thead>
                            <tbody class="divide-y divide-slate-800/50 text-slate-300">
                                <tr>
                                    <td class="py-3 font-mono text-cyan-400">image</td>
                                    <td class="py-3">File / String</td>
                                    <td class="py-3">A binary file, base64-encoded string, or raw image URL.</td>
                                    <td class="py-3 text-rose-400 font-semibold">Yes</td>
                                </tr>
                                <tr>
                                    <td class="py-3 font-mono text-cyan-400">key</td>
                                    <td class="py-3">String</td>
                                    <td class="py-3">API key. (Optional, bypasses key requirements to match SDKs).</td>
                                    <td class="py-3 text-slate-500">No</td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>

                <!-- Examples -->
                <div class="space-y-4">
                    <h3 class="text-lg font-semibold text-slate-200">JavaScript Fetch Example (Anywhere)</h3>
                    <pre class="bg-slate-950 p-4 rounded-xl border border-slate-800 text-xs font-mono text-slate-300 overflow-x-auto"><code>const formData = new FormData();
formData.append('image', fileInputElement.files[0]);

fetch('{{ base_url }}/api/1/upload', {
  method: 'POST',
  body: formData
})
.then(response => response.json())
.then(data => console.log(data.data.url)) // Output direct URL
.catch(error => console.error('Error:', error));</code></pre>

                    <h3 class="text-lg font-semibold text-slate-200">cURL Example</h3>
                    <pre class="bg-slate-950 p-4 rounded-xl border border-slate-800 text-xs font-mono text-slate-300 overflow-x-auto"><code>curl --location --request POST '{{ base_url }}/api/1/upload' \
--form 'image=@"/path/to/image.png"'</code></pre>

                    <h3 class="text-lg font-semibold text-slate-200">Python Example</h3>
                    <pre class="bg-slate-950 p-4 rounded-xl border border-slate-800 text-xs font-mono text-slate-300 overflow-x-auto"><code>import requests

url = "{{ base_url }}/api/1/upload"
payload = {'key': 'optional_key'}
files = [
  ('image', ('photo.jpg', open('/path/to/image.jpg', 'rb'), 'image/jpeg'))
]

response = requests.post(url, data=payload, files=files)
print(response.json())</code></pre>
                </div>
            </div>
        </div>

    </main>

    <!-- Footer -->
    <footer class="border-t border-slate-800 bg-slate-900 py-6">
        <div class="max-w-6xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between text-slate-500 text-sm gap-4">
            <p>&copy; 2026 ImgFly. All rights reserved.</p>
            <div class="flex space-x-6">
                <a href="#" class="hover:text-slate-300">Terms</a>
                <a href="#" class="hover:text-slate-300">API</a>
                <a href="#" class="hover:text-slate-300">GitHub</a>
            </div>
        </div>
    </footer>

    <!-- Toast Notification -->
    <div id="toast" class="fixed bottom-5 right-5 bg-slate-800 border border-slate-700 text-slate-200 px-4 py-3 rounded-xl shadow-2xl flex items-center space-x-2 translate-y-20 opacity-0 transition-all duration-300 z-50">
        <i class="fa-solid fa-check-circle text-emerald-400"></i>
        <span id="toast-message">Copied to clipboard!</span>
    </div>

    <!-- UI Logic Script -->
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

        // Tab Switcher
        function switchTab(tabId) {
            const tabs = ['upload', 'api'];
            tabs.forEach(t => {
                document.getElementById(`tab-${t}`).classList.add('hidden');
                document.getElementById(`tab-btn-${t}`).className = "px-4 py-2 rounded-lg text-sm font-medium text-slate-400 hover:text-white hover:bg-slate-800/50 transition";
            });
            document.getElementById(`tab-${tabId}`).classList.remove('hidden');
            document.getElementById(`tab-btn-${tabId}`).className = "px-4 py-2 rounded-lg text-sm font-medium bg-slate-800 text-white border border-slate-700 transition";
        }

        // Drag and drop event handlers
        dropZone.addEventListener('click', () => fileInput.click());
        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('border-cyan-500', 'bg-slate-800/80');
        });
        dropZone.addEventListener('dragleave', () => {
            dropZone.classList.remove('border-cyan-500', 'bg-slate-800/80');
        });
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('border-cyan-500', 'bg-slate-800/80');
            if (e.dataTransfer.files.length > 0) {
                handleFile(e.dataTransfer.files[0]);
            }
        });

        fileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                handleFile(e.target.files[0]);
            }
        });

        function handleFile(file) {
            if (!file.type.startsWith('image/')) {
                showToast('Please select a valid image file!', true);
                return;
            }
            selectedFile = file;
            const reader = new FileReader();
            reader.onload = (e) => {
                imagePreview.src = e.target.result;
                promptContainer.classList.add('hidden');
                previewContainer.classList.remove('hidden');
                resultCard.classList.add('hidden');
            };
            reader.readAsDataURL(file);
        }

        cancelBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            resetUploader();
        });

        function resetUploader() {
            selectedFile = null;
            fileInput.value = '';
            imagePreview.src = '';
            previewContainer.classList.add('hidden');
            loadingContainer.classList.add('hidden');
            promptContainer.classList.remove('hidden');
        }

        uploadBtn.addEventListener('click', async (e) => {
            e.stopPropagation();
            if (!selectedFile) return;

            previewContainer.classList.add('hidden');
            loadingContainer.classList.remove('hidden');

            const formData = new FormData();
            formData.append('image', selectedFile);

            try {
                const response = await fetch('/api/1/upload', {
                    method: 'POST',
                    body: formData
                });
                const result = await response.json();

                if (result.success) {
                    showToast('Image uploaded successfully!');
                    displayResults(result.data);
                } else {
                    showToast(result.error?.message || 'Upload failed', true);
                    resetUploader();
                }
            } catch (err) {
                showToast('Network error occurred.', true);
                resetUploader();
            } finally {
                loadingContainer.classList.add('hidden');
            }
        });

        function displayResults(data) {
            document.getElementById('result-img').src = data.url;
            document.getElementById('link-direct').value = data.url;
            document.getElementById('link-viewer').value = data.url_viewer;
            document.getElementById('link-html').value = `<img src="${data.url}" alt="${data.title}">`;
            document.getElementById('link-markdown').value = `![${data.title}](${data.url})`;
            
            resultCard.classList.remove('hidden');
            resetUploader();
            
            // Scroll results into view smoothly
            resultCard.scrollIntoView({ behavior: 'smooth' });
        }

        // Helper Clipboard function compatible with iframes
        function copyToClipboard(inputId) {
            const copyText = document.getElementById(inputId);
            copyText.select();
            copyText.setSelectionRange(0, 99999);
            document.execCommand('copy');
            showToast('Copied to clipboard!');
        }

        function showToast(message, isError = false) {
            const toast = document.getElementById('toast');
            const toastMsg = document.getElementById('toast-message');
            toastMsg.innerText = message;
            
            if (isError) {
                toast.classList.add('border-rose-500/50');
                toast.querySelector('i').className = "fa-solid fa-circle-xmark text-rose-400";
            } else {
                toast.classList.remove('border-rose-500/50');
                toast.querySelector('i').className = "fa-solid fa-check-circle text-emerald-400";
            }

            toast.classList.remove('translate-y-20', 'opacity-0');
            setTimeout(() => {
                toast.classList.add('translate-y-20', 'opacity-0');
            }, 3000);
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
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ filename }} - ImgFly Viewer</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        body { font-family: 'Inter', sans-serif; }
    </style>
</head>
<body class="bg-slate-900 text-slate-100 min-h-screen flex flex-col justify-between">

    <!-- Header -->
    <header class="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-50">
        <div class="max-w-6xl mx-auto px-4 py-4 flex items-center justify-between">
            <a href="/" class="flex items-center space-x-3">
                <div class="bg-gradient-to-tr from-cyan-500 to-blue-600 p-2 rounded-xl shadow-lg shadow-cyan-500/20">
                    <i class="fa-solid fa-cloud-arrow-up text-xl text-white"></i>
                </div>
                <span class="text-xl font-bold tracking-tight bg-gradient-to-r from-white to-slate-400 bg-clip-text text-transparent">ImgFly</span>
            </a>
            <a href="/" class="px-4 py-2 rounded-lg text-sm font-medium bg-slate-800 hover:bg-slate-700 text-white border border-slate-700 transition">
                <i class="fa-solid fa-upload mr-1.5"></i>Upload More
            </a>
        </div>
    </header>

    <!-- Main Container -->
    <main class="max-w-5xl mx-auto px-4 py-8 w-full flex-grow space-y-6">
        
        <div class="bg-slate-800/40 border border-slate-800 rounded-3xl p-4 md:p-6 shadow-2xl flex flex-col items-center justify-center">
            <!-- Full size viewer frame -->
            <div class="w-full bg-slate-950/80 rounded-2xl overflow-hidden flex justify-center items-center p-2 md:p-8 min-h-[300px] border border-slate-900">
                <img src="/images/{{ filename }}" alt="{{ filename }}" class="max-h-[70vh] object-contain rounded shadow-2xl">
            </div>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <!-- Info & Metadata -->
            <div class="bg-slate-800/40 border border-slate-800 rounded-2xl p-6 h-fit space-y-4">
                <h2 class="text-xl font-bold tracking-tight text-white border-b border-slate-700 pb-3">File Info</h2>
                <div class="space-y-3 text-sm">
                    <div class="flex justify-between py-1">
                        <span class="text-slate-400">Filename</span>
                        <span class="text-slate-200 font-mono text-xs max-w-[150px] truncate">{{ filename }}</span>
                    </div>
                    <div class="flex justify-between py-1 border-t border-slate-800/50">
                        <span class="text-slate-400">File size</span>
                        <span class="text-slate-200">{{ file_size }}</span>
                    </div>
                    <div class="flex justify-between py-1 border-t border-slate-800/50">
                        <span class="text-slate-400">Uploaded at</span>
                        <span class="text-slate-200">{{ upload_time }}</span>
                    </div>
                    <div class="flex justify-between py-1 border-t border-slate-800/50">
                        <span class="text-slate-400">Mime type</span>
                        <span class="text-slate-200 font-mono text-xs">{{ mime_type }}</span>
                    </div>
                </div>
                <a href="/images/{{ filename }}" download class="w-full mt-4 flex items-center justify-center gap-2 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-semibold py-2.5 rounded-xl shadow-lg transition duration-200">
                    <i class="fa-solid fa-download"></i> Download Full Image
                </a>
            </div>

            <!-- Share & Embed Cards -->
            <div class="bg-slate-800/40 border border-slate-800 rounded-2xl p-6 lg:col-span-2 space-y-4">
                <h2 class="text-xl font-bold tracking-tight text-white border-b border-slate-700 pb-3">Embed Codes</h2>
                <div class="space-y-4">
                    <!-- Direct -->
                    <div class="space-y-1">
                        <label class="text-xs font-bold uppercase tracking-wider text-slate-400">Direct Link</label>
                        <div class="flex">
                            <input type="text" id="direct" readonly value="{{ direct_url }}" class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                            <button onclick="copyToClipboard('direct')" class="bg-slate-700 hover:bg-slate-600 text-white px-4 rounded-r-xl border border-l-0 border-slate-700 transition">
                                <i class="fa-solid fa-copy"></i>
                            </button>
                        </div>
                    </div>

                    <!-- Viewer Link -->
                    <div class="space-y-1">
                        <label class="text-xs font-bold uppercase tracking-wider text-slate-400">Viewer Link</label>
                        <div class="flex">
                            <input type="text" id="viewer" readonly value="{{ viewer_url }}" class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                            <button onclick="copyToClipboard('viewer')" class="bg-slate-700 hover:bg-slate-600 text-white px-4 rounded-r-xl border border-l-0 border-slate-700 transition">
                                <i class="fa-solid fa-copy"></i>
                            </button>
                        </div>
                    </div>

                    <!-- HTML -->
                    <div class="space-y-1">
                        <label class="text-xs font-bold uppercase tracking-wider text-slate-400">HTML Embed</label>
                        <div class="flex">
                            <input type="text" id="html-code" readonly value='<img src="{{ direct_url }}" alt="{{ filename }}">' class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                            <button onclick="copyToClipboard('html-code')" class="bg-slate-700 hover:bg-slate-600 text-white px-4 rounded-r-xl border border-l-0 border-slate-700 transition">
                                <i class="fa-solid fa-copy"></i>
                            </button>
                        </div>
                    </div>

                    <!-- Markdown -->
                    <div class="space-y-1">
                        <label class="text-xs font-bold uppercase tracking-wider text-slate-400">Markdown Link</label>
                        <div class="flex">
                            <input type="text" id="markdown-code" readonly value='![{{ filename }}]({{ direct_url }})' class="w-full bg-slate-900 border border-slate-700 rounded-l-xl px-3 py-2 text-sm text-slate-300 focus:outline-none">
                            <button onclick="copyToClipboard('markdown-code')" class="bg-slate-700 hover:bg-slate-600 text-white px-4 rounded-r-xl border border-l-0 border-slate-700 transition">
                                <i class="fa-solid fa-copy"></i>
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        </div>

    </main>

    <!-- Footer -->
    <footer class="border-t border-slate-800 bg-slate-900 py-6">
        <div class="max-w-6xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between text-slate-500 text-sm gap-4">
            <p>&copy; 2026 ImgFly. All rights reserved.</p>
            <div class="flex space-x-6">
                <a href="/" class="hover:text-slate-300">Upload More Images</a>
            </div>
        </div>
    </footer>

    <!-- Toast -->
    <div id="toast" class="fixed bottom-5 right-5 bg-slate-800 border border-slate-700 text-slate-200 px-4 py-3 rounded-xl shadow-2xl flex items-center space-x-2 translate-y-20 opacity-0 transition-all duration-300 z-50">
        <i class="fa-solid fa-check-circle text-emerald-400"></i>
        <span>Copied to clipboard!</span>
    </div>

    <script>
        function copyToClipboard(inputId) {
            const copyText = document.getElementById(inputId);
            copyText.select();
            copyText.setSelectionRange(0, 99999);
            document.execCommand('copy');
            
            const toast = document.getElementById('toast');
            toast.classList.remove('translate-y-20', 'opacity-0');
            setTimeout(() => {
                toast.classList.add('translate-y-20', 'opacity-0');
            }, 3000);
        }
    </script>
</body>
</html>
"""

# -------------------------
# Flask API & Server Implementation
# -------------------------

app = Flask(__name__)

# Global decorator to intercept all responses and safely insert CORS headers
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    return response


@app.route("/")
def home():
    return render_template_string(HOME_TEMPLATE, base_url=BASE_URL, bot_active=bool(BOT_TOKEN))


@app.route("/view/<filename>")
def view_image(filename):
    filepath = os.path.join(IMAGE_DIR, filename)
    if not os.path.exists(filepath):
        abort(404)

    # Get metadata
    size_bytes = os.path.getsize(filepath)
    if size_bytes < 1024 * 1024:
        size_str = f"{size_bytes / 1024:.2f} KB"
    else:
        size_str = f"{size_bytes / (1024 * 1024):.2f} MB"

    m_time = os.path.getmtime(filepath)
    upload_time = datetime.fromtimestamp(m_time).strftime('%Y-%m-%d %H:%M:%S')
    
    mime_type, _ = mimetypes.guess_type(filepath)
    if not mime_type:
        mime_type = "image/jpeg"

    direct_url = f"{BASE_URL}/images/{filename}"
    viewer_url = f"{BASE_URL}/view/{filename}"

    return render_template_string(
        VIEWER_TEMPLATE, 
        filename=filename, 
        file_size=size_str, 
        upload_time=upload_time,
        mime_type=mime_type,
        direct_url=direct_url,
        viewer_url=viewer_url
    )


@app.route("/images/<filename>")
def serve_image(filename):
    path = os.path.join(IMAGE_DIR, filename)
    if not os.path.exists(path):
        abort(404)
    return send_from_directory(IMAGE_DIR, filename, as_attachment=False)


@app.route("/api/1/upload", methods=["POST", "OPTIONS"])
def api_upload():
    """
    Standard API Upload route mimicking ImgBB with full CORS options support.
    Supports form-data with 'image' file OR base64 payload.
    """
    # Handle CORS preflight request gracefully
    if request.method == "OPTIONS":
        return "", 200

    try:
        filename = None
        file_data = None
        orig_name = "upload.jpg"

        # Check for direct file in form-data
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename != '':
                orig_name = file.filename
                if allowed_file(orig_name):
                    ext = orig_name.rsplit('.', 1)[1].lower()
                    filename = f"{uuid.uuid4()}.{ext}"
                    filepath = os.path.join(IMAGE_DIR, filename)
                    file.save(filepath)
                    file_data = True
                else:
                    return jsonify({
                        "status": 400,
                        "success": False,
                        "error": {"message": "Invalid file extension."}
                    }), 400

        # Check for base64 encoded payload in form (JSON or standard form-data parameter)
        elif 'image' in request.form:
            b64_string = request.form['image']
            if "," in b64_string:
                b64_string = b64_string.split(",")[1]

            try:
                img_data = base64.b64decode(b64_string)
                ext = "jpg"  # default base64 fallback extension
                filename = f"{uuid.uuid4()}.{ext}"
                filepath = os.path.join(IMAGE_DIR, filename)
                with open(filepath, "wb") as f:
                    f.write(img_data)
                file_data = True
            except Exception as e:
                return jsonify({
                    "status": 400,
                    "success": False,
                    "error": {"message": f"Base64 decoding failed: {str(e)}"}
                }), 400

        # Optional: Support JSON body inputs containing base64 images
        elif request.is_json and 'image' in request.json:
            b64_string = request.json['image']
            if "," in b64_string:
                b64_string = b64_string.split(",")[1]

            try:
                img_data = base64.b64decode(b64_string)
                ext = "jpg"
                filename = f"{uuid.uuid4()}.{ext}"
                filepath = os.path.join(IMAGE_DIR, filename)
                with open(filepath, "wb") as f:
                    f.write(img_data)
                file_data = True
            except Exception as e:
                return jsonify({
                    "status": 400,
                    "success": False,
                    "error": {"message": f"Base64 decoding failed: {str(e)}"}
                }), 400

        if not file_data or not filename:
            return jsonify({
                "status": 400,
                "success": False,
                "error": {"message": "Missing image file or base64 payload."}
            }), 400

        filepath = os.path.join(IMAGE_DIR, filename)
        file_size = os.path.getsize(filepath)
        mime_type, _ = mimetypes.guess_type(filepath)
        if not mime_type:
            mime_type = "image/jpeg"

        # Formulate ImgBB structure
        direct_url = f"{BASE_URL}/images/{filename}"
        viewer_url = f"{BASE_URL}/view/{filename}"

        response_payload = {
            "data": {
                "id": filename.split('.')[0],
                "title": orig_name.rsplit('.', 1)[0],
                "url_viewer": viewer_url,
                "url": direct_url,
                "display_url": direct_url,
                "size": file_size,
                "time": int(datetime.now().timestamp()),
                "expiration": "0",
                "image": {
                    "filename": filename,
                    "name": orig_name.rsplit('.', 1)[0],
                    "mime": mime_type,
                    "extension": filename.rsplit('.', 1)[1],
                    "url": direct_url
                },
                "thumb": {
                    "url": direct_url
                }
            },
            "success": True,
            "status": 200
        }

        logger.info(f"💾 Successful API upload: {filename}")
        return jsonify(response_payload), 200

    except Exception as e:
        logger.exception("❌ Error during API upload:")
        return jsonify({
            "status": 500,
            "success": False,
            "error": {"message": f"Server encountered error: {str(e)}"}
        }), 500


# -------------------------
# Telegram Bot Handlers
# -------------------------

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    if not message or not message.photo:
        return

    try:
        photo = message.photo[-1]
        logger.info(f"📸 Telegram bot received photo: {photo.file_id}")

        file = await context.bot.get_file(photo.file_id)

        filename = f"{uuid.uuid4()}.jpg"
        filepath = os.path.join(IMAGE_DIR, filename)

        await file.download_to_drive(filepath)
        logger.info(f"💾 Telegram file downloaded to: {filepath}")

        # Provide both direct image and beautiful user viewer details
        image_url = f"{BASE_URL}/images/{filename}"
        viewer_url = f"{BASE_URL}/view/{filename}"

        await message.reply_text(
            f"✅ Upload Completed!\n\n"
            f"🖼️ Direct Link:\n{image_url}\n\n"
            f"🌐 Web View Dashboard:\n{viewer_url}"
        )

    except Exception as e:
        logger.exception("❌ Error in Telegram photo_handler:")
        await message.reply_text(f"❌ Error during bot processing:\n{str(e)}")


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
            await message.reply_text("❌ Please send a valid document with an image MIME type.")
            return

        logger.info(f"📄 Telegram bot received document: {document.file_id}")
        file = await context.bot.get_file(document.file_id)

        ext = document.file_name.split(".")[-1] if document.file_name and "." in document.file_name else "jpg"
        filename = f"{uuid.uuid4()}.{ext}"

        filepath = os.path.join(IMAGE_DIR, filename)

        await file.download_to_drive(filepath)
        logger.info(f"💾 Telegram document downloaded to: {filepath}")

        image_url = f"{BASE_URL}/images/{filename}"
        viewer_url = f"{BASE_URL}/view/{filename}"

        await message.reply_text(
            f"✅ Upload Completed!\n\n"
            f"🖼️ Direct Link:\n{image_url}\n\n"
            f"🌐 Web View Dashboard:\n{viewer_url}"
        )

    except Exception as e:
        logger.exception("❌ Error in Telegram image_document_handler:")
        await message.reply_text(f"❌ Error during bot processing:\n{str(e)}")


# -------------------------
# Execution Initialization
# -------------------------

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    logger.info(f"🌐 Starting ImgFly API server on port {port}...")
    app.run(
        host="0.0.0.0",
        port=port,
        use_reloader=False  # Must be False to allow threading
    )


def run_bot():
    if not BOT_TOKEN:
        logger.error("🛑 Telegram bot is disabled. Set BOT_TOKEN to activate it.")
        # Hold main thread alive if bot is disabled
        threading.Event().wait()
        return

    logger.info("🤖 Starting Telegram Bot polling handlers...")
    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .build()
    )

    application.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    application.add_handler(MessageHandler(filters.Document.IMAGE, image_document_handler))

    application.run_polling()


if __name__ == "__main__":
    # Start Flask Engine in background thread
    flask_thread = threading.Thread(
        target=run_flask,
        daemon=True
    )
    flask_thread.start()

    # Keep Telegram loop running cleanly on the main thread
    run_bot()
