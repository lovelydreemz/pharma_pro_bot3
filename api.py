from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from database import (
    init_db,                    # ✅ REQUIRED
    get_all_users,
    get_all_documents,
    get_all_pending_payments,
    get_all_alerts,
    get_stats,
    update_user_premium,
    update_user_admin,
    update_payment_status,
    update_document_status,
    create_alert,
    delete_alert,
)

# =========================================================
# FASTAPI APP
# =========================================================
app = FastAPI(title="Bot Admin API")

# =========================================================
# STARTUP EVENT (CRITICAL FOR SQLITE TABLES)
# =========================================================
@app.on_event("startup")
def startup_event():
    init_db()

# =========================================================
# CORS (Lovable Admin Panel)
# =========================================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://id-preview--3a783fdb-0be6-4d92-bb7a-ae2f94abb25a.lovable.app",
        "*",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# ROOT (OPTIONAL HEALTH CHECK)
# =========================================================
@app.get("/")
def root():
    return {"status": "Bot Admin API running"}

# =========================================================
# DASHBOARD
# =========================================================
@app.get("/api/stats")
def api_stats():
    return get_stats()

# =========================================================
# USERS
# =========================================================
@app.get("/api/users")
def api_users():
    return get_all_users()

@app.patch("/api/users/{chat_id}/premium")
def api_set_premium(chat_id: int, premium: bool):
    update_user_premium(chat_id, premium)
    return {"status": "ok"}

@app.patch("/api/users/{chat_id}/admin")
def api_set_admin(chat_id: int, admin: bool):
    update_user_admin(chat_id, admin)
    return {"status": "ok"}

# =========================================================
# PAYMENTS
# =========================================================
@app.get("/api/payments")
def api_payments():
    return get_all_pending_payments()

@app.patch("/api/payments/{payment_id}/approve")
def api_payment_approve(payment_id: int):
    update_payment_status(payment_id, "approved")
    return {"status": "approved"}

@app.patch("/api/payments/{payment_id}/reject")
def api_payment_reject(payment_id: int):
    update_payment_status(payment_id, "rejected")
    return {"status": "rejected"}

# =========================================================
# DOCUMENTS
# =========================================================
@app.get("/api/documents")
def api_documents():
    return get_all_documents()

@app.patch("/api/documents/{doc_id}/approve")
def api_doc_approve(doc_id: int):
    update_document_status(doc_id, "approved")
    return {"status": "approved"}

@app.patch("/api/documents/{doc_id}/reject")
def api_doc_reject(doc_id: int):
    update_document_status(doc_id, "rejected")
    return {"status": "rejected"}

# =========================================================
# ALERTS
# =========================================================
@app.get("/api/alerts")
def api_alerts():
    return get_all_alerts()

@app.post("/api/alerts")
def api_create_alert(title: str, message: str):
    return create_alert(title, message)

@app.delete("/api/alerts/{alert_id}")
def api_delete_alert(alert_id: int):
    delete_alert(alert_id)
    return {"status": "deleted"}
