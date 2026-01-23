# ==========================================================
# handlers/sop_handler.py
# PHARMA QA–GRADE SOP DRAFTING (ONE-SHOT)
# ==========================================================

from io import BytesIO
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import ConversationHandler, CommandHandler, MessageHandler, Filters, CallbackContext
from ai_engine import answer_with_context

SOP_FREE_TEXT = 0
SOP_POST_ACTION = 1

POST_SOP_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["➕ New SOP"],
        ["⬅️ Back to Main Menu"],
    ],
    resize_keyboard=True,
    one_time_keyboard=True,
)

def start_sop(update: Update, context: CallbackContext):
    context.user_data.clear()
    update.message.reply_text(
        "🧾 *SOP Drafting – Expert QA Mode*\n\n"
        "Describe the SOP topic and process in your own words.\n\n"
        "➡️ Send ONE message only.",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return SOP_FREE_TEXT

def generate_sop_doc(update: Update, context: CallbackContext):
    text = update.message.text.strip()

    prompt = f"""
You are a **PhD-level Pharmaceutical QA professional**
drafting a **GMP-compliant Standard Operating Procedure (SOP)**.

PROCESS DESCRIPTION:
\"\"\"
{text}
\"\"\"

MANDATORY SOP STRUCTURE (fully elaborated):

1. Purpose
2. Scope
3. Responsibility
4. Definitions
5. Materials and Equipment
6. Detailed Procedure (step-by-step)
7. Documentation and Records
8. Deviations and Change Control
9. Training Requirements
10. Compliance and References
11. Revision History (template)

Requirements:
• Valid HTML only
• Formal regulatory language
• Suitable for FDA/EU GMP inspection
• No questions, no summaries

Return ONLY HTML.
    """.strip()

    try:
        html = answer_with_context(prompt)

        if "<html" not in html.lower():
            html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<title>SOP Document</title>
<style>
body {{ font-family: Arial; font-size: 13px; line-height: 1.6; }}
</style></head><body>
{html}
</body></html>
"""

        bio = BytesIO(html.encode("utf-8"))
        bio.name = "SOP_Document.html"

        update.message.reply_document(
            document=bio,
            filename=bio.name,
            caption="✅ GMP-compliant SOP drafted successfully.",
        )

        update.message.reply_text(
            "What would you like to do next?",
            reply_markup=POST_SOP_KEYBOARD,
        )
        return SOP_POST_ACTION

    except Exception as e:
        update.message.reply_text(f"❌ SOP drafting failed: {e}")
        return ConversationHandler.END

def sop_post_action(update: Update, context: CallbackContext):
    if update.message.text == "➕ New SOP":
        return start_sop(update, context)
    if update.message.text == "⬅️ Back to Main Menu":
        update.message.text = "/start"
        context.dispatcher.process_update(update)
        return ConversationHandler.END

    update.message.reply_text(
        "Please choose using buttons.",
        reply_markup=POST_SOP_KEYBOARD,
    )
    return SOP_POST_ACTION

def cancel_sop(update: Update, context: CallbackContext):
    update.message.reply_text("SOP drafting cancelled.")
    return ConversationHandler.END

sop_conv = ConversationHandler(
    entry_points=[
        CommandHandler("sop", start_sop),
        MessageHandler(Filters.regex(r"(?i)^🧾\s*sop"), start_sop),
    ],
    states={
        SOP_FREE_TEXT: [MessageHandler(Filters.text & ~Filters.command, generate_sop_doc)],
        SOP_POST_ACTION: [MessageHandler(Filters.text & ~Filters.command, sop_post_action)],
    },
    fallbacks=[CommandHandler("cancel", cancel_sop)],
    per_user=True,
)
