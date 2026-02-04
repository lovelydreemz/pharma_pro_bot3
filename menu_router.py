# ==========================================================
# menu_router.py — USER BUTTON → ACTION ROUTER (FINAL STABLE)
# Compatible with PTB v13.15
# ==========================================================

from subscription import create_subscription_request, subscription_status_text
from database import get_user_by_chat_id
from telegram import ReplyKeyboardMarkup

# ----------------------------------------------------------
# ADMIN BUTTONS — NEVER HANDLE HERE
# ----------------------------------------------------------
ADMIN_BUTTONS = {
    "🛠 Admin Panel",
    "📂 Pending PDFs",
    "👁 View PDF",
    "✔ Approve PDF",
    "💳 Pending Payments",
    "✔ Approve Payment",
    "👥 Online Users",
    "✅ Subscribed Users",
    "🚫 Free Users",
    "➕ Add Admin",
}

# ----------------------------------------------------------
def route_menu(update, context):
    txt = (update.message.text or "").strip()
    uid = update.effective_user.id

    # --------------------------------------------------
    # 🚫 DO NOT TOUCH ADMIN BUTTONS
    # --------------------------------------------------
    if txt in ADMIN_BUTTONS:
        return False

    # --------------------------------------------------
    # 🔙 BACK TO MAIN MENU
    # --------------------------------------------------
    if txt == "⬅️ Back to Main Menu":
        context.user_data.clear()
        update.message.text = "/start"
        context.dispatcher.process_update(update)
        return True

    # --------------------------------------------------
    # 💳 SUBSCRIPTION STATUS (FIXED)
    # --------------------------------------------------
    if txt == "💳 Subscription Status":
        user = get_user_by_chat_id(uid)
        update.message.reply_markdown(subscription_status_text(user))
        return True

    # --------------------------------------------------
    # ⭐ UPGRADE FLOW — STEP 1
    # --------------------------------------------------
    if txt == "⭐ Upgrade to Premium":
        context.user_data.clear()
        context.user_data["mode"] = "upgrade_step_1"

        update.message.reply_text(
            "⭐ *Pharma Pro Premium*\n\n"
            "• ₹200 / 6 Months\n"
            "• Unlimited CAPA / Deviation / Change Control\n"
            "• Regulatory-grade outputs\n\n"
            "Tap *Subscribe* to continue.",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup(
                [["✅ Subscribe"], ["⬅️ Back to Main Menu"]],
                resize_keyboard=True,
            ),
        )
        return True

    # --------------------------------------------------
    # ⭐ UPGRADE FLOW — STEP 2
    # --------------------------------------------------
    if txt == "✅ Subscribe":
        context.user_data["mode"] = "upgrade_step_2"
        update.message.reply_text(
            "🧾 *Payment Details*\n\n"
            "Amount: ₹200\n"
            "UPI ID: `lovebird1@ybl`\n"
            "Payee: *Braininnovation*\n\n"
            "Tap *I Have Paid* after payment.",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardMarkup(
                [["📤 I Have Paid"], ["⬅️ Back to Main Menu"]],
                resize_keyboard=True,
            ),
        )
        return True

    # --------------------------------------------------
    # ⭐ UPGRADE FLOW — STEP 3
    # --------------------------------------------------
    if txt == "📤 I Have Paid":
        context.user_data["mode"] = "upgrade_step_3"
        update.message.reply_text(
            "📸 Upload payment screenshot (photo or PDF).\n"
            "Admin approval required.",
            parse_mode="Markdown",
        )
        return True

    # --------------------------------------------------
    # 📸 SCREENSHOT HANDLER
    # --------------------------------------------------
    if context.user_data.get("mode") == "upgrade_step_3":
        file_id = None

        if update.message.photo:
            file_id = update.message.photo[-1].file_id
        elif update.message.document:
            file_id = update.message.document.file_id

        if not file_id:
            update.message.reply_text("Please upload payment screenshot.")
            return True

        user = get_user_by_chat_id(uid)
        create_subscription_request(user, screenshot_file_id=file_id)

        context.user_data.clear()
        update.message.reply_text(
            "✅ Payment received.\nAdmin will approve shortly."
        )
        return True

    # --------------------------------------------------
    # USER MODES
    # --------------------------------------------------
    if txt == "📚 Ask Question":
        context.user_data.clear()
        context.user_data["mode"] = "ask"
        update.message.reply_text("Please type your question.")
        return True

    if txt == "🧾 SOP Generator":
        context.user_data.clear()
        context.user_data["start_conv"] = "sop"
        update.message.reply_text("Starting SOP drafting…")
        return True

    if txt == "🚨 Regulatory Alerts":
        context.user_data.clear()
        context.user_data["mode"] = "alerts"
        return True

    if txt == "📤 Upload PDF":
        context.user_data.clear()
        context.user_data["mode"] = "uploadpdf"
        update.message.reply_text("Please upload the PDF.")
        return True

    if txt == "🎙 Voice Q&A":
        context.user_data.clear()
        context.user_data["mode"] = "voice"
        update.message.reply_text("Send a voice note.")
        return True

    if txt == "🖼 Artwork Review":
        context.user_data.clear()
        context.user_data["mode"] = "artwork_std"
        update.message.reply_text(
            "🖼 *Artwork Review*\n\n"
            "Upload the *standard (STD)* artwork as PDF or image.",
            parse_mode="Markdown",
        )
        return True

    # --------------------------------------------------
    # CONVERSATION SHORTCUTS
    # --------------------------------------------------
    if txt == "🧪 Method of Analysis":
        context.user_data.clear()
        update.message.text = "/moa"
        context.dispatcher.process_update(update)
        return True

    if txt == "📄 Deviation":
        context.user_data.clear()
        update.message.text = "/deviation"
        context.dispatcher.process_update(update)
        return True

    if txt == "🛡 CAPA":
        context.user_data.clear()
        update.message.text = "/capa"
        context.dispatcher.process_update(update)
        return True

    if txt == "⚙ Change Control":
        context.user_data.clear()
        update.message.text = "/cc"
        context.dispatcher.process_update(update)
        return True

    return False
