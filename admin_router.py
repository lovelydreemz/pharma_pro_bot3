# ==========================================================
# admin_router.py — ADMIN MENU HANDLER (PAYMENT ENABLED)
# ==========================================================

from telegram import ReplyKeyboardMarkup
from database import (
    list_pending_documents,
    list_users_by_premium,
    list_online_users,
    set_user_admin,
    list_pending_payments,
    approve_pending_payment,
    get_connection,
)
from pdf_approval import approve_pending_pdf
from subscription import activate_premium_for_user

# ----------------------------------------------------------
# ADMIN MENU
# ----------------------------------------------------------
ADMIN_MENU = [
    ["📂 Pending PDFs"],
    ["👁 View PDF", "✔ Approve PDF"],
    ["💳 Pending Payments"],
    ["✔ Approve Payment"],
    ["👥 Online Users"],
    ["✅ Subscribed Users", "🚫 Free Users"],
    ["➕ Add Admin"],
    ["⬅️ Back to User Menu"],
]

# ----------------------------------------------------------
# SAFE ROW ACCESS (CORE FIX)
# ----------------------------------------------------------
def _safe_get(row, key, index=0, default=None):
    try:
        return row[key]
    except Exception:
        try:
            return row[index]
        except Exception:
            return default

def _safe_user_line(u):
    chat_id = _safe_get(u, "chat_id", 0, "N/A")
    username = _safe_get(u, "username", 1, "N/A")
    return f"👤 {chat_id} | {username}"

# ----------------------------------------------------------
# PAYMENT SCREENSHOT PREVIEW
# ----------------------------------------------------------
def _send_payment_screenshot(bot, chat_id, file_id):
    if not file_id:
        return
    try:
        bot.send_photo(chat_id, file_id)
    except Exception:
        try:
            bot.send_document(chat_id, file_id)
        except Exception:
            bot.send_message(chat_id, "⚠️ Unable to preview screenshot.")

# ----------------------------------------------------------
# ADMIN ROUTER
# ----------------------------------------------------------
def route_admin(update, context, admin_ids, start_cmd):
    txt = (update.message.text or "").strip()
    uid = update.effective_user.id

    # ---------------- ACCESS CONTROL ----------------
    if uid not in admin_ids and txt == "🛠 Admin Panel":
        update.message.reply_text("Access denied.")
        return True

    # ---------------- ADMIN PANEL ----------------
    if txt == "🛠 Admin Panel":
        update.message.reply_text(
            "Admin panel loaded.\nPlease select an option from the menu.",
            reply_markup=ReplyKeyboardMarkup(ADMIN_MENU, resize_keyboard=True),
        )
        return True

    # ---------------- PAYMENTS ----------------
    if txt == "💳 Pending Payments":
        payments = list_pending_payments()

        if not payments:
            update.message.reply_text("No pending payments.")
            return True

        update.message.reply_text("💳 *Pending Payments*", parse_mode="Markdown")

        for p in payments:
            update.message.reply_text(
                f"🆔 PAYMENT ID: {_safe_get(p,'id',0)}\n"
                f"👤 USER ID: {_safe_get(p,'user_id',1)}\n"
                f"💰 Amount: ₹{_safe_get(p,'amount',2)}\n"
                f"📄 Plan: {_safe_get(p,'plan_name',3)}"
            )

            screenshot_id = _safe_get(p, "screenshot_file_id", 4)
            _send_payment_screenshot(
                context.bot,
                update.effective_chat.id,
                screenshot_id,
            )

        update.message.reply_text(
            "Click *✔ Approve Payment* and send ONLY the PAYMENT ID.",
            parse_mode="Markdown",
        )
        return True

    if txt == "✔ Approve Payment":
        context.user_data["admin_action"] = "approve_payment"
        update.message.reply_text("Send PAYMENT ID to approve.")
        return True

    # ---------------- USERS ----------------
    if txt == "✅ Subscribed Users":
        users = list_users_by_premium(True)
        if not users:
            update.message.reply_text("No subscribed users found.")
            return True

        lines = [_safe_user_line(u) for u in users]
        update.message.reply_text(
            "✅ *Subscribed Users*\n\n" + "\n".join(lines),
            parse_mode="Markdown",
        )
        return True

    if txt == "🚫 Free Users":
        users = list_users_by_premium(False)
        if not users:
            update.message.reply_text("No free users found.")
            return True

        lines = [_safe_user_line(u) for u in users]
        update.message.reply_text(
            "🚫 *Free Users*\n\n" + "\n".join(lines),
            parse_mode="Markdown",
        )
        return True

    if txt == "👥 Online Users":
        users = list_online_users()
        if not users:
            update.message.reply_text("No users online.")
            return True

        lines = [_safe_user_line(u) for u in users]
        update.message.reply_text(
            "👥 *Online Users*\n\n" + "\n".join(lines),
            parse_mode="Markdown",
        )
        return True

    # ---------------- PDF APPROVAL ----------------
    if txt == "📂 Pending PDFs":
        pdfs = list_pending_documents()
        if not pdfs:
            update.message.reply_text("No pending PDFs.")
            return True

        for p in pdfs:
            update.message.reply_text(
                f"📄 PDF ID: {_safe_get(p,'id',0)} | User ID: {_safe_get(p,'user_id',1)}"
            )

        update.message.reply_text(
            "Use 👁 View PDF or ✔ Approve PDF and send the PDF ID."
        )
        return True

    if txt == "👁 View PDF":
        context.user_data["admin_action"] = "view_pdf"
        update.message.reply_text("Send PDF ID to view.")
        return True

    if txt == "✔ Approve PDF":
        context.user_data["admin_action"] = "approve_pdf"
        update.message.reply_text("Send PDF ID to approve.")
        return True

    if txt == "➕ Add Admin":
        context.user_data["admin_action"] = "add_admin"
        update.message.reply_text("Send user chat ID.")
        return True

    if txt == "⬅️ Back to User Menu":
        context.user_data.clear()
        start_cmd(update, context)
        return True

    return False

# ----------------------------------------------------------
# ADMIN FOLLOW-UP HANDLER
# ----------------------------------------------------------
def handle_admin_followup(update, context):
    action = context.user_data.pop("admin_action", None)
    txt = (update.message.text or "").strip()

    if not action:
        return False

    # ---------------- PAYMENT APPROVAL ----------------
    if action == "approve_payment":
        if not txt.isdigit():
            update.message.reply_text("❌ Send ONLY numeric PAYMENT ID.")
            context.user_data["admin_action"] = "approve_payment"
            return True

        payment_id = int(txt)
        user_db_id = approve_pending_payment(payment_id)

        if not user_db_id:
            update.message.reply_text("❌ Invalid or already approved PAYMENT ID.")
            return True

        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE id=?", (user_db_id,))
        user = cur.fetchone()
        conn.close()

        if not user:
            update.message.reply_text("❌ User record not found.")
            return True

        activate_premium_for_user(user["chat_id"])

        update.message.reply_text(
            "✅ Payment approved.\nSubscription activated for 6 months."
        )

        context.bot.send_message(
            user["chat_id"],
            "🎉 *Pharma Pro Premium Activated!*\n\n"
            "• Plan: ₹200 / 6 Months\n"
            "• Unlimited regulatory documents\n"
            "• CAPA / Deviation / Change Control\n\n"
            "Thank you for subscribing.",
            parse_mode="Markdown",
        )
        return True

    # ---------------- PDF VIEW ----------------
    if action == "view_pdf":
        if not txt.isdigit():
            update.message.reply_text("Send valid PDF ID.")
            context.user_data["admin_action"] = "view_pdf"
            return True

        approve_pending_pdf(int(txt), preview_only=True, update=update, context=context)
        return True

    # ---------------- PDF APPROVAL ----------------
    if action == "approve_pdf":
        if not txt.isdigit():
            update.message.reply_text("Send valid PDF ID.")
            context.user_data["admin_action"] = "approve_pdf"
            return True

        approve_pending_pdf(int(txt), preview_only=False, update=update, context=context)
        update.message.reply_text("✅ PDF approved.")
        return True

    # ---------------- ADD ADMIN ----------------
    if action == "add_admin":
        if not txt.isdigit():
            update.message.reply_text("Send valid chat ID.")
            return True

        set_user_admin(int(txt), True)
        update.message.reply_text("Admin added.")
        return True

    return False
