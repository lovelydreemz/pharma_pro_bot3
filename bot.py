# ==========================================================
# bot.py — FINAL WITH ADMIN MENU & SUBSCRIPTION FLOW (STABLE)
# Compatible with PTB v13.15
# ==========================================================

import logging
from telegram import ReplyKeyboardMarkup
from telegram.ext import (
    Updater,
    CommandHandler,
    MessageHandler,
    Filters,
)

from config import TELEGRAM_BOT_TOKEN, BOT_NAME, ADMIN_IDS
from database import (
    init_db,
    get_or_create_user,
    save_message,
    list_pending_payments,
)
from subscription import (
    can_user_ask,
    consume_message,
    subscription_status_text,
    create_subscription_request,
)
from ai_engine import answer_with_context, generate_sop
from regulatory_alerts import get_latest_alerts
from handlers.document_handler import document_handler
from handlers.artwork_review_flow import handle_artwork_review_upload

from menu_router import route_menu
from admin_router import route_admin, handle_admin_followup

# ConversationHandlers
from handlers.moa_handler import moa_conv
from handlers.deviation_handler import deviation_conv
from handlers.capa_handler import capa_conv
from handlers.changecontrol_handler import cc_conv
from handlers.sop_handler import sop_conv

# ----------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# ----------------------------------------------------------
MAIN_MENU = [
    ["📚 Ask Question", "🧾 SOP Generator"],
    ["📄 Deviation", "🧪 Method of Analysis"],
    ["🛡 CAPA", "⚙ Change Control"],
    ["🖼 Artwork Review"],
    ["🚨 Regulatory Alerts", "📤 Upload PDF"],
    ["🎙 Voice Q&A", "💳 Subscription Status"],
    ["⭐ Upgrade to Premium"],
]

# ==========================================================
# START
# ==========================================================
def start(update, context):
    user = update.effective_user
    get_or_create_user(user.id, user.username, user.full_name)

    context.user_data.clear()

    rows = MAIN_MENU[:]
    if user.id in ADMIN_IDS:
        rows.append(["🛠 Admin Panel"])

    update.message.reply_text(
        f"Namaste {user.first_name}! I am {BOT_NAME}",
        reply_markup=ReplyKeyboardMarkup(rows, resize_keyboard=True),
    )

# ==========================================================
# TEXT MESSAGE ROUTER (AUTHORITATIVE)
# ==========================================================
def text_message(update, context):
    uid = update.effective_user.id
    txt = (update.message.text or "").strip()
    mode = context.user_data.get("mode")

    # --------------------------------------------------
    # 1️⃣ ADMIN MENU (MUST BE FIRST)
    # --------------------------------------------------
    if route_admin(update, context, ADMIN_IDS, start):
        return

    # --------------------------------------------------
    # 2️⃣ ADMIN FOLLOW-UP (approvals, IDs)
    # --------------------------------------------------
    if handle_admin_followup(update, context):
        return

    # --------------------------------------------------
    # 🔐 SUBSCRIPTION — SCREENSHOT UPLOAD
    # --------------------------------------------------
    if mode == "await_payment_screenshot":

        file_id = None
        if update.message.photo:
            file_id = update.message.photo[-1].file_id
        elif update.message.document:
            file_id = update.message.document.file_id

        if not file_id:
            update.message.reply_text(
                "📎 Please upload the payment screenshot (photo or PDF)."
            )
            return

        db_user = get_or_create_user(
            uid,
            update.effective_user.username,
            update.effective_user.full_name,
        )

        create_subscription_request(
            user_row=db_user,
            screenshot_file_id=file_id,
        )

        # 🔔 NOTIFY ADMINS (PAYMENT SUBMITTED)
        pending = list_pending_payments()
        payment = pending[-1] if pending else None

        if payment:
            for admin_id in ADMIN_IDS:
                try:
                    context.bot.send_message(
                        admin_id,
                        "💳 *New Payment Submitted*\n\n"
                        f"🆔 Payment ID: {payment['id']}\n"
                        f"👤 User ID: {payment['user_id']}\n"
                        f"💰 Amount: ₹{payment['amount']}\n"
                        f"📄 Plan: {payment['plan_name']}\n\n"
                        "⏳ Status: Waiting for admin approval\n"
                        "➡ Admin Panel → Pending Payments",
                        parse_mode="Markdown",
                    )
                    try:
                        context.bot.send_photo(admin_id, file_id)
                    except Exception:
                        context.bot.send_document(admin_id, file_id)
                except Exception as e:
                    logger.error(f"Admin notification failed for {admin_id}: {e}")

        context.user_data.clear()

        update.message.reply_text(
            "✅ *Payment Screenshot Received Successfully*\n\n"
            "Your request has been sent for admin approval.\n"
            "You will be notified once your subscription is activated.",
            parse_mode="Markdown",
            reply_markup=context.bot_data["MAIN_MENU_KB"],
        )
        return

    # --------------------------------------------------
    # 🖼 ARTWORK REVIEW — UPLOAD FLOW
    # --------------------------------------------------
    if handle_artwork_review_upload(update, context):
        return

    # --------------------------------------------------
    # 3️⃣ USER MENU
    # --------------------------------------------------
    if route_menu(update, context):
        return

    # --------------------------------------------------
    # 4️⃣ START CONVERSATIONS
    # --------------------------------------------------
    conv = context.user_data.pop("start_conv", None)

    if conv == "sop":
        return sop_conv.entry_points[0].callback(update, context)
    if conv == "deviation":
        return deviation_conv.entry_points[0].callback(update, context)
    if conv == "capa":
        return capa_conv.entry_points[0].callback(update, context)
    if conv == "cc":
        return cc_conv.entry_points[0].callback(update, context)

    # --------------------------------------------------
    # 5️⃣ MODE ACTIONS
    # --------------------------------------------------
    if mode == "alerts":
        alerts = get_latest_alerts()
        update.message.reply_text(
            "No alerts." if not alerts else "\n".join(a["title"] for a in alerts)
        )
        return

    if mode == "subscription":
        db_user = get_or_create_user(uid)
        update.message.reply_markdown(subscription_status_text(db_user))
        return

    # --------------------------------------------------
    # 6️⃣ ASK QUESTION
    # --------------------------------------------------
    if mode != "ask":
        update.message.reply_text(
            "Please select an option from the menu.",
            reply_markup=context.bot_data["MAIN_MENU_KB"],
        )
        return

    db_user = get_or_create_user(uid)
    allowed, msg = can_user_ask(db_user)
    if not allowed:
        update.message.reply_markdown(msg)
        return

    reply = answer_with_context(txt)
    consume_message(db_user)
    save_message(db_user["id"], "assistant", reply)

    update.message.reply_text(reply[:3500])

# ==========================================================
# ERROR HANDLER
# ==========================================================
def error_handler(update, context):
    logger.exception("Unhandled error: %s", context.error)
    if update and update.effective_chat:
        context.bot.send_message(
            update.effective_chat.id,
            "⚠️ Internal error occurred. Please try again."
        )

# ==========================================================
# MAIN
# ==========================================================
def main():
    init_db()

    updater = Updater(
        TELEGRAM_BOT_TOKEN,
        use_context=True,
        request_kwargs={"connect_timeout": 15, "read_timeout": 15},
    )

    dp = updater.dispatcher

    dp.bot_data["MAIN_MENU_KB"] = ReplyKeyboardMarkup(
        MAIN_MENU, resize_keyboard=True
    )

    dp.bot_data["SUBSCRIBE_STEP_1_KB"] = ReplyKeyboardMarkup(
        [["✅ Subscribe"], ["⬅️ Back to Main Menu"]],
        resize_keyboard=True,
    )

    # ConversationHandlers FIRST
    dp.add_handler(moa_conv)
    dp.add_handler(deviation_conv)
    dp.add_handler(capa_conv)
    dp.add_handler(cc_conv)
    dp.add_handler(sop_conv)

    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(
        MessageHandler(Filters.text | Filters.document | Filters.photo, text_message)
    )
    dp.add_handler(MessageHandler(Filters.document, document_handler))

    dp.add_error_handler(error_handler)

    updater.start_polling()
    logger.info("✅ Bot started successfully")
    updater.idle()

# ==========================================================
if __name__ == "__main__":
    main()
