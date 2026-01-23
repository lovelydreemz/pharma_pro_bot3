# ==========================================================
# handlers/capa_handler.py
# PHARMA QA–GRADE, INSPECTION-DEFENSIBLE CAPA DRAFTING
# ==========================================================

from io import BytesIO
import re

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
CAPA_FREE_TEXT = 0
CAPA_POST_ACTION = 1

# ---------------------------------------------------------
# POST-ACTION KEYBOARD
# ---------------------------------------------------------
POST_CAPA_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["➕ New CAPA"],
        ["⬅️ Back to Main Menu"],
    ],
    resize_keyboard=True,
    one_time_keyboard=True,
)

# ---------------------------------------------------------
# START
# ---------------------------------------------------------
def start_capa(update: Update, context: CallbackContext):
    context.user_data.clear()
    update.message.reply_text(
        "🛡 *CAPA – Expert QA Draft*\n\n"
        "Describe the issue, deviation, audit finding, or trend that requires CAPA.\n\n"
        "✔ Write freely as you would explain it in a QA review.\n"
        "➡️ Send ONE message only.",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return CAPA_FREE_TEXT


# ---------------------------------------------------------
# AI GENERATION (WITH PROFESSIONAL WAIT MESSAGE)
# ---------------------------------------------------------
def generate_capa(update: Update, context: CallbackContext):
    text = update.message.text.strip()

    update.message.reply_text(
        "⏳ *Preparing Professional CAPA Document*\n\n"
        "We are generating a detailed, inspection-ready CAPA document "
        "aligned with FDA, EU GMP and ICH Q10 expectations.\n\n"
        "Thank you for your patience.",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )

    prompt = f"""
You are a **PhD-level Pharmaceutical Quality Assurance leader**
drafting a **Corrective and Preventive Action (CAPA) Plan**
to satisfy FDA, EU GMP, and ICH Q10 expectations.

SOURCE DESCRIPTION:
\"\"\"
{text}
\"\"\"

MANDATORY REQUIREMENTS:
• Output valid HTML only
• Inspection-defensible QA language
• Full depth, no summaries

MANDATORY SECTIONS:
1. CAPA Identification and Source
2. Background and Problem Statement
3. Investigation Summary and Root Cause Linkage
4. Corrective Action Plan
5. Preventive Action Strategy
6. Risk Assessment
7. Implementation Responsibilities
8. Effectiveness Verification
9. QA Review and Closure Recommendation

Return ONLY HTML.
""".strip()

    try:
        html = answer_with_context(prompt)

        if "<html" not in html.lower():
            html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>CAPA Report</title>
<style>
body {{ font-family: Arial; font-size: 13px; line-height: 1.6; }}
h1,h2 {{ margin-top: 18px; }}
</style>
</head>
<body>
{html}
</body>
</html>
"""

        bio = BytesIO(html.encode("utf-8"))
        bio.name = "CAPA_Report.html"

        update.message.reply_document(
            document=bio,
            filename=bio.name,
            caption="✅ Regulatory-grade CAPA drafted successfully.",
        )

        update.message.reply_text(
            "What would you like to do next?",
            reply_markup=POST_CAPA_KEYBOARD,
        )

        return CAPA_POST_ACTION

    except Exception as e:
        update.message.reply_text(f"❌ CAPA drafting failed: {e}")
        return ConversationHandler.END


# ---------------------------------------------------------
# POST-ACTION HANDLER (DO NOT HANDLE BACK BUTTON)
# ---------------------------------------------------------
def capa_post_action(update: Update, context: CallbackContext):
    raw = update.message.text or ""
    txt = re.sub(r"[^a-zA-Z ]", " ", raw).lower().strip()

    if "new capa" in txt:
        return start_capa(update, context)

    # 🔴 IMPORTANT:
    # DO NOT handle "Back to Main Menu" here
    # Let Conversation END and menu_router handle it
    return ConversationHandler.END


# ---------------------------------------------------------
# CANCEL
# ---------------------------------------------------------
def cancel_capa(update: Update, context: CallbackContext):
    context.user_data.clear()
    update.message.reply_text("CAPA drafting cancelled.")
    return ConversationHandler.END


# ---------------------------------------------------------
# CONVERSATION HANDLER (CENTRAL MENU SAFE)
# ---------------------------------------------------------
capa_conv = ConversationHandler(
    entry_points=[
        CommandHandler("capa", start_capa),
        MessageHandler(Filters.regex(r"(?i)^🛡\s*capa$"), start_capa),
    ],
    states={
        CAPA_FREE_TEXT: [
            MessageHandler(Filters.text & ~Filters.command, generate_capa)
        ],
        CAPA_POST_ACTION: [
            MessageHandler(Filters.text & ~Filters.command, capa_post_action)
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_capa),
    ],
    per_user=True,
    allow_reentry=True,
)

__all__ = ["capa_conv"]
