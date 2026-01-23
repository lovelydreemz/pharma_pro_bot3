# database.py
# FINAL MERGED DATABASE MODULE
# ✅ NO deletions
# ✅ NO renames
# ✅ Restores ALL compatibility functions
# ✅ Adds API helpers, stats, admin actions safely

import sqlite3
import os
from datetime import datetime, timedelta
from config import DB_PATH

# =========================================================
# CONSTANTS
# =========================================================
FREE_MESSAGES_LIMIT = 50
PREMIUM_MESSAGES_LIMIT = 999999
PREMIUM_DURATION_DAYS = 180  # 6 months

# =========================================================
# DB CONNECTION
# =========================================================
def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# =========================================================
# TIME HELPERS
# =========================================================
def _now():
    return datetime.utcnow().isoformat(timespec="seconds")

def _future_date(days):
    return (datetime.utcnow() + timedelta(days=days)).isoformat(timespec="seconds")

def _is_expired(expiry_ts):
    if not expiry_ts:
        return True
    try:
        return datetime.utcnow() > datetime.fromisoformat(expiry_ts)
    except Exception:
        return True

# =========================================================
# INIT DB
# =========================================================
def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER UNIQUE,
            username TEXT,
            full_name TEXT,
            free_messages INTEGER DEFAULT 50,
            is_premium INTEGER DEFAULT 0,
            is_admin INTEGER DEFAULT 0,
            premium_expiry TEXT,
            created_at TEXT,
            last_seen TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            role TEXT,
            content TEXT,
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            filename TEXT,
            pages INTEGER,
            uploaded_by_user_id INTEGER,
            approved_by_admin_id INTEGER,
            status TEXT,
            created_at TEXT,
            approved_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS regulatory_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            body TEXT,
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS pending_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            plan_name TEXT NOT NULL,
            amount INTEGER NOT NULL,
            screenshot_file_id TEXT,
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS admin_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_chat_id INTEGER,
            action TEXT,
            reference_id TEXT,
            details TEXT,
            created_at TEXT
        )
    """)

    conn.commit()
    conn.close()

# =========================================================
# USER MANAGEMENT (BOT COMPAT)
# =========================================================
def get_or_create_user(chat_id, username=None, full_name=None):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM users WHERE chat_id=?", (chat_id,))
    row = cur.fetchone()

    if row:
        if row["is_premium"] and _is_expired(row["premium_expiry"]):
            cur.execute("""
                UPDATE users
                SET is_premium=0,
                    free_messages=0,
                    premium_expiry=NULL
                WHERE chat_id=?
            """, (chat_id,))
            conn.commit()
            cur.execute("SELECT * FROM users WHERE chat_id=?", (chat_id,))
            row = cur.fetchone()

        cur.execute("UPDATE users SET last_seen=? WHERE chat_id=?", (_now(), chat_id))
        conn.commit()
        conn.close()
        return row

    cur.execute("""
        INSERT INTO users
        (chat_id, username, full_name, free_messages, is_premium, is_admin, created_at, last_seen)
        VALUES (?, ?, ?, ?, 0, 0, ?, ?)
    """, (chat_id, username, full_name, FREE_MESSAGES_LIMIT, _now(), _now()))

    conn.commit()
    cur.execute("SELECT * FROM users WHERE chat_id=?", (chat_id,))
    row = cur.fetchone()
    conn.close()
    return row

def get_user_by_chat_id(chat_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE chat_id=?", (chat_id,))
    row = cur.fetchone()
    conn.close()
    return row

def update_user_messages(user_id, delta):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE users SET free_messages = free_messages + ? WHERE id=?",
        (delta, user_id),
    )
    conn.commit()
    conn.close()

def set_user_premium(chat_id, premium=True):
    conn = get_connection()
    cur = conn.cursor()

    if premium:
        cur.execute("""
            UPDATE users
            SET is_premium=1,
                free_messages=?,
                premium_expiry=?
            WHERE chat_id=?
        """, (PREMIUM_MESSAGES_LIMIT, _future_date(PREMIUM_DURATION_DAYS), chat_id))
    else:
        cur.execute("""
            UPDATE users
            SET is_premium=0,
                free_messages=?,
                premium_expiry=NULL
            WHERE chat_id=?
        """, (FREE_MESSAGES_LIMIT, chat_id))

    conn.commit()
    conn.close()

def set_user_admin(chat_id, is_admin=True):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE users SET is_admin=? WHERE chat_id=?",
        (1 if is_admin else 0, chat_id),
    )
    conn.commit()
    conn.close()

# =========================================================
# ADMIN LISTING HELPERS (BOT COMPAT)
# =========================================================
def list_users_by_premium(is_premium):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM users WHERE is_premium=? ORDER BY created_at DESC",
        (1 if is_premium else 0,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows

def list_online_users(minutes=15):
    cutoff = datetime.utcnow() - timedelta(minutes=minutes)

    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE last_seen IS NOT NULL")
    rows = cur.fetchall()
    conn.close()

    online = []
    for r in rows:
        try:
            if datetime.fromisoformat(r["last_seen"]) >= cutoff:
                online.append(r)
        except Exception:
            pass

    return online

# =========================================================
# MESSAGES (BOT COMPAT)
# =========================================================
def save_message(user_id, role, content):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO messages (user_id, role, content, created_at) VALUES (?, ?, ?, ?)",
        (user_id, role, content, _now()),
    )
    conn.commit()
    conn.close()

# =========================================================
# API USER HELPERS
# =========================================================
def get_all_users():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users ORDER BY created_at DESC")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def update_user_premium(chat_id, premium):
    set_user_premium(chat_id, premium)

def update_user_admin(chat_id, admin):
    set_user_admin(chat_id, admin)

# =========================================================
# PAYMENTS
# =========================================================
def add_pending_payment(user_id, plan_name, amount, screenshot_file_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO pending_payments
        (user_id, plan_name, amount, screenshot_file_id, status)
        VALUES (?, ?, ?, ?, 'pending')
    """, (user_id, plan_name, amount, screenshot_file_id))
    conn.commit()
    conn.close()

def list_pending_payments():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM pending_payments WHERE status='pending'")
    rows = cur.fetchall()
    conn.close()
    return rows

def get_all_pending_payments():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM pending_payments ORDER BY created_at DESC")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def update_payment_status(payment_id, status):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE pending_payments SET status=? WHERE id=?",
        (status, payment_id),
    )
    conn.commit()
    conn.close()

# 🔥 REQUIRED BY admin_router.py 🔥
def approve_pending_payment(payment_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        "SELECT user_id FROM pending_payments WHERE id=? AND status='pending'",
        (payment_id,)
    )
    row = cur.fetchone()

    if not row:
        conn.close()
        return None

    cur.execute(
        "UPDATE pending_payments SET status='approved' WHERE id=?",
        (payment_id,)
    )

    conn.commit()
    conn.close()
    return row["user_id"]

# =========================================================
# DOCUMENTS
# =========================================================
def insert_document(title, filename, pages, uploaded_by_user_id, status="pending"):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO documents
        (title, filename, pages, uploaded_by_user_id, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (title, filename, pages, uploaded_by_user_id, status, _now()))
    conn.commit()
    doc_id = cur.lastrowid
    conn.close()
    return doc_id

def get_document(doc_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM documents WHERE id=?", (doc_id,))
    row = cur.fetchone()
    conn.close()
    return row

def update_document_status(doc_id, status, approved_by_admin_id=None):
    conn = get_connection()
    cur = conn.cursor()
    if status == "approved":
        cur.execute("""
            UPDATE documents
            SET status=?, approved_by_admin_id=?, approved_at=?
            WHERE id=?
        """, (status, approved_by_admin_id, _now(), doc_id))
    else:
        cur.execute("UPDATE documents SET status=? WHERE id=?", (status, doc_id))
    conn.commit()
    conn.close()

def list_pending_documents():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM documents WHERE status='pending'")
    rows = cur.fetchall()
    conn.close()
    return rows

def get_all_documents():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM documents ORDER BY created_at DESC")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_document_chunk(document_id, chunk_index, content, token_count=0):
    return

# =========================================================
# ALERTS
# =========================================================
def insert_alert(title, body):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO regulatory_alerts (title, body, created_at) VALUES (?, ?, ?)",
        (title, body, _now()),
    )
    conn.commit()
    conn.close()

def list_alerts(limit=10):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM regulatory_alerts ORDER BY created_at DESC LIMIT ?",
        (limit,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows

def get_all_alerts():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM regulatory_alerts ORDER BY created_at DESC")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def create_alert(title, message):
    insert_alert(title, message)
    return {"title": title, "message": message}

def delete_alert(alert_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM regulatory_alerts WHERE id=?", (alert_id,))
    conn.commit()
    conn.close()

# =========================================================
# DASHBOARD STATS
# =========================================================
def get_stats():
    conn = get_connection()
    cur = conn.cursor()

    users = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    premium = cur.execute("SELECT COUNT(*) FROM users WHERE is_premium=1").fetchone()[0]
    pending_docs = cur.execute("SELECT COUNT(*) FROM documents WHERE status='pending'").fetchone()[0]
    pending_payments = cur.execute("SELECT COUNT(*) FROM pending_payments WHERE status='pending'").fetchone()[0]

    conn.close()
    return {
        "users": users,
        "premium_users": premium,
        "pending_documents": pending_docs,
        "pending_payments": pending_payments
    }

# =========================================================
# EXPIRY REMINDERS
# =========================================================
def get_users_expiring_in(days):
    target = (datetime.utcnow() + timedelta(days=days)).date().isoformat()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM users
        WHERE is_premium=1
        AND premium_expiry IS NOT NULL
        AND DATE(premium_expiry)=?
    """, (target,))
    rows = cur.fetchall()
    conn.close()
    return rows

# =========================================================
# ADMIN AUDIT LOG
# =========================================================
def log_admin_action(admin_chat_id, action, reference_id=None, details=None):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO admin_audit_log
        (admin_chat_id, action, reference_id, details, created_at)
        VALUES (?, ?, ?, ?, ?)
    """, (admin_chat_id, action, reference_id, details, _now()))
    conn.commit()
    conn.close()

# =========================================================
# AI ENGINE COMPATIBILITY (STUBS)
# =========================================================
def search_chunks(query, limit=5):
    return []

def get_chunk_by_id(chunk_id):
    return None
