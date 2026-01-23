# ==========================================================
# handlers/changecontrol_handler.py
# PHARMA QA–GRADE CHANGE CONTROL DRAFTING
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
CC_FREE_TEXT = 0
CC_POST_ACTION = 1

# ---------------------------------------------------------
# REQUIRED SECTIONS (HARD CONTROL)
# ---------------------------------------------------------
REQUIRED_CC_SECTIONS = [
    "Change Identification and Classification",
    "Background and Rationale for Change",
    "Detailed Description of the Proposed Change",
    "Scope and Affected Systems",
    "Impact Assessment",
    "Quality Risk Assessment",
    "Validation / Qualification Impact",
    "Regulatory Filing and Compliance Impact",
    "Implementation Strategy and Controls",
    "Training and Documentation Updates",
    "Effectiveness Monitoring Plan",
    "QA Conclusion and Closure Recommendation",
]

# ---------------------------------------------------------
# POST-ACTION KEYBOARD
# ---------------------------------------------------------
POST_CC_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["➕ New Change Control"],
        ["⬅️ Back to Main Menu"],
    ],
    resize_keyboard=True,
    one_time_keyboard=True,
)

# ---------------------------------------------------------
# START
# ---------------------------------------------------------
def start_cc(update: Update, context: CallbackContext):
    context.user_data.clear()
    update.message.reply_text(
        "⚙ *Change Control – Expert QA Draft*\n\n"
        "Describe the proposed change freely, in your own words.\n\n"
        "✔ Include what is changing, why it is needed, and what systems may be impacted.\n"
        "➡️ Send **ONE single message only**.",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return CC_FREE_TEXT


# ---------------------------------------------------------
# UTIL — FIND MISSING SECTIONS
# ---------------------------------------------------------
def _find_missing_cc_sections(html: str):
    text = html.lower()
    return [s for s in REQUIRED_CC_SECTIONS if s.lower() not in text]


# ---------------------------------------------------------
# UTIL — REGENERATE SINGLE SECTION
# ---------------------------------------------------------
def _regen_cc_section(change_text: str, section: str):
    prompt = f"""
You are a **Senior Pharmaceutical QA Expert**.

Generate ONLY the following Change Control section in VALID HTML:

SECTION TITLE:
{section}

CONTEXT (for reference only):
\"\"\"
{change_text}
\"\"\"

RULES:
• Do NOT repeat other sections
• Do NOT truncate
• Provide inspection-ready depth
• Output ONLY HTML for this section
"""
    return answer_with_context(prompt)


# ---------------------------------------------------------
# AI GENERATION (AUTO-COMPLETE MODE)
# ---------------------------------------------------------
def generate_cc(update: Update, context: CallbackContext):
    change_text = update.message.text.strip()

    base_prompt = f"""
You are a **PhD-level Pharmaceutical Quality Assurance leader**
drafting a **formal Change Control Evaluation and Impact Assessment**
intended for regulatory inspection.

RAW CHANGE DESCRIPTION:
\"\"\"
{change_text}
\"\"\"

MANDATORY:
• Output VALID HTML only
• Expand ALL sections fully
• Do NOT truncate

MANDATORY SECTIONS:
{chr(10).join(f"- {s}" for s in REQUIRED_CC_SECTIONS)}

Return ONLY HTML.
"""

    try:
        html = answer_with_context(base_prompt)

        # -----------------------------
        # AUTO-REGENERATION LOOP
        # -----------------------------
        missing = _find_missing_cc_sections(html)
        for section in missing:
            html += "\n" + _regen_cc_section(change_text, section)

        # Final safety retry (rare)
        if _find_missing_cc_sections(html):
            html = answer_with_context(base_prompt)

        # -----------------------------
        # HTML WRAP
        # -----------------------------
        if "<html" not in html.lower():
            html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Change Control Evaluation</title>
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
        bio.name = "Change_Control_Report.html"

        update.message.reply_document(
            document=bio,
            filename=bio.name,
            caption="✅ Regulatory-grade Change Control drafted successfully.",
        )

        update.message.reply_text(
            "What would you like to do next?",
            reply_markup=POST_CC_KEYBOARD,
        )

        return CC_POST_ACTION

    except Exception as e:
        update.message.reply_text(f"❌ Failed to draft Change Control: {e}")
        return ConversationHandler.END


# ---------------------------------------------------------
# POST-ACTION HANDLER (MATCHES MOA PATTERN)
# ---------------------------------------------------------
def cc_post_action(update: Update, context: CallbackContext):
    txt = (update.message.text or "").strip()

    if txt == "➕ New Change Control":
        return start_cc(update, context)

    if txt == "⬅️ Back to Main Menu":
        context.user_data.clear()
        update.message.text = "/start"
        context.dispatcher.process_update(update)
        return ConversationHandler.END

    update.message.reply_text(
        "Please select an option using the buttons below.",
        reply_markup=POST_CC_KEYBOARD,
    )
    return CC_POST_ACTION


# ---------------------------------------------------------
# CANCEL
# ---------------------------------------------------------
def cancel_cc(update: Update, context: CallbackContext):
    context.user_data.clear()
    update.message.reply_text("Change Control drafting cancelled.")
    return ConversationHandler.END


# ---------------------------------------------------------
# CONVERSATION HANDLER (MATCHES MOA)
# ---------------------------------------------------------
cc_conv = ConversationHandler(
    entry_points=[
        CommandHandler("cc", start_cc),
        MessageHandler(Filters.regex(r"(?i)^⚙\s*change\s*control$"), start_cc),
    ],
    states={
        CC_FREE_TEXT: [
            MessageHandler(Filters.text & ~Filters.command, generate_cc)
        ],
        CC_POST_ACTION: [
            MessageHandler(Filters.text & ~Filters.command, cc_post_action)
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_cc),
        MessageHandler(Filters.regex(r"^⬅️ Back to Main Menu$"), cc_post_action),
        MessageHandler(Filters.regex(r"^➕ New Change Control$"), start_cc),
    ],
    per_user=True,
    allow_reentry=True,
)

__all__ = ["cc_conv"]
