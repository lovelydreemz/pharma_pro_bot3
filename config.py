"""
Configuration for Pharma Pro Telegram Bot.
All admin, subscription, path, and AI settings are defined here.
"""

import os

# =========================================================
# BASE DIRECTORY (CRITICAL FOR RAILWAY)
# =========================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# =========================================================
# TELEGRAM SETTINGS
# =========================================================
TELEGRAM_BOT_TOKEN = "8414730729:AAHh_82uw3y0bCC4FkMBJLP5V7xPSSY_BPU"

# Bootstrap admin IDs — these users automatically become admins on first launch.
ADMIN_IDS = [
    8008744998,     # Replace with your Telegram ID
]

# =========================================================
# FOLDER & DATABASE PATHS (UPGRADED, NO BREAKING CHANGE)
# =========================================================
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

# 🔥 IMPORTANT: absolute, shared SQLite path
DB_PATH = os.path.join(DATA_DIR, "pharma_bot.db")

BOOKS_FOLDER = os.path.join(BASE_DIR, "books")
PENDING_PDFS_FOLDER = os.path.join(BASE_DIR, "pending_pdfs")
ARTWORK_UPLOADS_FOLDER = os.path.join(DATA_DIR, "artwork_uploads")

# Auto-create folders
os.makedirs(BOOKS_FOLDER, exist_ok=True)
os.makedirs(PENDING_PDFS_FOLDER, exist_ok=True)
os.makedirs(ARTWORK_UPLOADS_FOLDER, exist_ok=True)

# =========================================================
# SUBSCRIPTION SETTINGS
# =========================================================
FREE_MESSAGES = 150
PREMIUM_PRICE_INR = 100    # Lifetime plan

PAYMENT_INSTRUCTIONS = """
💳 *Payment Instructions (Manual Verification)*

Amount: ₹100  
UPI ID: *yourupi@bank*  
Name: Your Name

After payment:
➡️ Upload the *payment screenshot* here  
➡️ Admin will verify manually  
➡️ Lifetime Pro will be activated

Thank you 🙏
"""

# =========================================================
# MAIN AI MODEL SETTINGS (DeepSeek)
# =========================================================
# IMPORTANT: Must include /v1 otherwise DeepSeek returns 404.
LLM_API_BASE = "https://api.deepseek.com/v1"
LLM_API_KEY = "sk-89395d8aaacb47b99456f771daa5212c"
LLM_MODEL_NAME = "deepseek-chat"
LLM_TEMPERATURE = 0.2

# =========================================================
# EMBEDDING MODEL SETTINGS
# =========================================================
EMBEDDING_API_BASE = "https://api.deepseek.com/v1"
EMBEDDING_API_KEY = LLM_API_KEY
EMBEDDING_MODEL = "deepseek-text-embedding"
EMBEDDING_TIMEOUT = 30

# =========================================================
# BOT INFO
# =========================================================
BOT_NAME = "Pharma Pro Assistant"

# =========================================================
# ADMIN GROUP (OPTIONAL)
# =========================================================
# Currently NOT used because admins are notified via ADMIN_IDS
ADMIN_GROUP_ID = None
