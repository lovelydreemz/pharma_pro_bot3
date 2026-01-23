# ==========================================================
# handlers/deviation_handler.py
# PHARMA QA–GRADE, INSPECTION-DEFENSIBLE DEVIATION DRAFTING
# ==========================================================

from io import BytesIO
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    Filters,
    CallbackContext,
)

from ai_engine import answer_with_context

# ---------------------------------------------------------
# STATES
# ---------------------------------------------------------
DEV_FREE_TEXT = 0
DEV_POST_ACTION = 1

# ---------------------------------------------------------
# POST-ACTION KEYBOARD
# ---------------------------------------------------------
POST_DEVIATION_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["➕ New Deviation"],
        ["⬅️ Back to Main Menu"],
    ],
    resize_keyboard=True,
    one_time_keyboard=True,
)

# ---------------------------------------------------------
# START
# ---------------------------------------------------------
def start_deviation(update: Update, context: CallbackContext):
    context.user_data.clear()

    update.message.reply_text(
        "📄 *Deviation / Incident – Expert QA Draft*\n\n"
        "Describe the deviation or incident *freely* in your own words.\n\n"
        "✔ Include what happened, where, when, how it was detected, and any actions taken.\n"
        "✔ Do NOT worry about structure — QA logic will be applied automatically.\n\n"
        "➡️ Send **ONE single message only**.",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return DEV_FREE_TEXT


# ---------------------------------------------------------
# AI GENERATION
# ---------------------------------------------------------
def generate_deviation(update: Update, context: CallbackContext):
    incident_text = update.message.text.strip()

    prompt = f"""
You are a **PhD-level Pharmaceutical Quality Assurance leader**
with extensive experience defending deviations during
FDA, MHRA, EMA, WHO, and ANVISA inspections.

You are drafting a **Deviation / Incident Investigation Report**
that must withstand **hostile regulatory scrutiny**.

RAW INCIDENT DESCRIPTION:
\"\"\"
{incident_text}
\"\"\"

[ prompt unchanged for brevity ]

Return ONLY HTML.
""".strip()

    try:
        html = answer_with_context(prompt)

        if "<html" not in html.lower():
            html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Deviation Investigation Report</title>
<style>
body {{ font-family: Arial, sans-serif; font-size: 13px; line-height: 1.6; }}
h1 {{ font-size: 18px; }}
h2 {{ font-size: 15px; margin-top: 18px; }}
p {{ text-align: justify; }}
</style>
</head>
<body>
{html}
</body>
</html>
"""

        bio = BytesIO(html.encode("utf-8"))
        bio.name = "Deviation_Investigation_Report.html"

        update.message.reply_document(
            document=bio,
            filename=bio.name,
            caption="✅ Regulatory-grade deviation report generated.",
        )

        update.message.reply_text(
            "What would you like to do next?",
            reply_markup=POST_DEVIATION_KEYBOARD,
        )

        return DEV_POST_ACTION

    except Exception as e:
        update.message.reply_text(f"❌ Failed to generate deviation report: {e}")
        return ConversationHandler.END


# ---------------------------------------------------------
# POST-ACTION HANDLER (ALIGNED WITH MOA)
# ---------------------------------------------------------
def deviation_post_action(update: Update, context: CallbackContext):
    txt = (update.message.text or "").strip()

    if txt == "➕ New Deviation":
        return start_deviation(update, context)

    if txt == "⬅️ Back to Main Menu":
        context.user_data.clear()
        update.message.text = "/start"
        context.dispatcher.process_update(update)
        return ConversationHandler.END

    update.message.reply_text(
        "Please select an option using the buttons below.",
        reply_markup=POST_DEVIATION_KEYBOARD,
    )
    return DEV_POST_ACTION


# ---------------------------------------------------------
# CANCEL
# ---------------------------------------------------------
def cancel_deviation(update: Update, context: CallbackContext):
    context.user_data.clear()
    update.message.reply_text("Deviation drafting cancelled.")
    return ConversationHandler.END


# ---------------------------------------------------------
# CONVERSATION HANDLER (MATCHES MOA PATTERN)
# ---------------------------------------------------------
deviation_conv = ConversationHandler(
    entry_points=[
        CommandHandler("deviation", start_deviation),
        MessageHandler(Filters.regex(r"(?i)^📄\s*deviation$"), start_deviation),
    ],
    states={
        DEV_FREE_TEXT: [
            MessageHandler(Filters.text & ~Filters.command, generate_deviation)
        ],
        DEV_POST_ACTION: [
            MessageHandler(Filters.text & ~Filters.command, deviation_post_action)
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_deviation),
        MessageHandler(Filters.regex(r"^⬅️ Back to Main Menu$"), deviation_post_action),
        MessageHandler(Filters.regex(r"^➕ New Deviation$"), start_deviation),
    ],
    per_user=True,
    allow_reentry=True,
)

__all__ = ["deviation_conv"]
