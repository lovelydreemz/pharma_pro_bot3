# handlers/moa_handler.py
# FAST Parallel MOA Generator — SECTION-SCOPED (GMP SAFE)
# ✅ No deletions | ✅ No renames | ✅ No UX change

from io import BytesIO
import logging
import re
import json
import time
from datetime import datetime
from typing import Optional, List, Dict
from concurrent.futures import ThreadPoolExecutor, as_completed

from telegram import Update, ReplyKeyboardRemove, ReplyKeyboardMarkup
from telegram.ext import (
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    Filters,
    CallbackContext,
)

import database
import template_engine
from ai_engine import answer_moa

logger = logging.getLogger(__name__)

# =========================
# Conversation States (UNCHANGED)
# =========================
(
    MOA_MONO_NAME,
    MOA_PHARM,
    MOA_TYPE,
    MOA_FORMULATION,
    MOA_CONFIRM_FETCH,
) = range(5)

PROGRESS_TEXT = "Please wait. Preparing a structured Method of Analysis."

# =========================
# STRICT SECTION ORDER + OWNERSHIP (NEW – CORE FIX)
# =========================
MOA_SECTIONS = [
    ("01", "Description"),
    ("02", "Identification"),
    ("03", "Physical Parameters"),
    ("04", "Chemical Tests"),
    ("05", "Related Substances / Extractables"),
    ("06", "Microbiological Examination"),
    ("07", "Packaging, Storage & Retest"),
    ("08", "Document Control & Sign-off"),
]

SECTION_SCOPE_RULES = {
    "Description":
        "Include ONLY physical description, appearance, material, and general characteristics. "
        "Do NOT include identification, tests, specifications, or sign-off.",

    "Identification":
        "Include ONLY identification tests (e.g., FTIR, DSC, density). "
        "Do NOT include chemical extractables, physical dimensions, or sign-off.",

    "Physical Parameters":
        "Include ONLY physical tests such as dimensions, thickness, weight, leakage, drop test. "
        "Do NOT include identification, chemical tests, microbiology, or sign-off.",

    "Chemical Tests":
        "Include ONLY chemical tests such as extractable heavy metals, residue, MFI if applicable. "
        "Do NOT include identification tests or sign-off.",

    "Related Substances / Extractables":
        "Include ONLY extractables / leachables evaluation and limits. "
        "Do NOT include identification, physical tests, or sign-off.",

    "Microbiological Examination":
        "Include ONLY microbiological tests (TAMC, TYMC, bioburden if applicable). "
        "Do NOT include chemical, identification, or sign-off.",

    "Packaging, Storage & Retest":
        "Include ONLY packaging description, storage conditions, handling and retest guidance. "
        "Do NOT include tests or sign-off.",

    "Document Control & Sign-off":
        "Include ONLY Prepared By / Checked By / Approved By tables and document control metadata. "
        "Do NOT include any tests or specifications.",
}

# =========================
# Utilities (PRESERVED)
# =========================
def _normalize_query(name: str) -> str:
    n = name or ""
    n = re.sub(r"\b(usp|ip|bp|ep)\b", "", n, flags=re.I)
    n = re.sub(r"[^\w\s]", " ", n)
    return re.sub(r"\s+", " ", n).strip()

def _strip_code_fences(text: str) -> str:
    text = re.sub(r"```html", "", text, flags=re.I)
    text = re.sub(r"```", "", text)
    return text.strip()

def _body_only_prompt(base_prompt: str, section: str) -> str:
    scope = SECTION_SCOPE_RULES.get(section, "")
    return (
        base_prompt
        + f"""

Generate ONLY THE BODY CONTENT for the section: "{section}"

SECTION RULES:
{scope}

STRICT RULES (MANDATORY):
- Do NOT include <h1>, <h2>, <h3>, numbering, titles
- Do NOT include <!DOCTYPE>, <html>, <head>, <body>
- Do NOT repeat content from other sections
- Do NOT include Prepared/Checked/Approved unless section is "Document Control & Sign-off"
- Use ONLY <p>, <ul>, <ol>, <table>, <pre>
- Write SOP-style, pharma-compliant content
"""
    )

# =========================
# Conversation Flow (UNCHANGED)
# =========================
def start_moa(update: Update, context: CallbackContext):
    context.user_data["moa"] = {}
    update.message.reply_text(
        "MOA Generator\n\nEnter monograph or product name:",
        reply_markup=ReplyKeyboardRemove(),
    )
    return MOA_MONO_NAME

def moa_monograph_name(update: Update, context: CallbackContext):
    # SAFETY: ensure moa dict exists (router re-entry protection)
    context.user_data.setdefault("moa", {})
    context.user_data["moa"]["name"] = update.message.text.strip()
    update.message.reply_text(
        "Select Pharmacopeia:",
        reply_markup=ReplyKeyboardMarkup(
            [["IP", "BP", "USP"], ["EP", "Any"]],
            resize_keyboard=True,
            one_time_keyboard=True,
        ),
    )
    return MOA_PHARM

def moa_pharm_choice(update: Update, context: CallbackContext):
    context.user_data["moa"]["pharm"] = update.message.text.strip()
    update.message.reply_text(
        "Select Item Type:",
        reply_markup=ReplyKeyboardMarkup(
            [["API", "Excipient"], ["Packing material", "Finished product"]],
            resize_keyboard=True,
            one_time_keyboard=True,
        ),
    )
    return MOA_TYPE

def moa_type_choice(update: Update, context: CallbackContext):
    context.user_data["moa"]["type"] = update.message.text.lower()
    update.message.reply_text(PROGRESS_TEXT, reply_markup=ReplyKeyboardRemove())
    return _generate_moa(update, context)

# =========================
# SECTION-SCOPED MOA GENERATOR (CORE FIX)
# =========================
def _generate_moa(update: Update, context: CallbackContext):
    info = context.user_data["moa"]
    name = info["name"]
    pharm = info.get("pharm", "Any")
    item_type = info.get("type", "api")

    base_prompt = template_engine.get_prompt_for(
        name=name,
        pharm=pharm,
        monograph_text="",
        detected_type=None,
        item_type=item_type,
    )

    section_bodies: Dict[str, str] = {}

    def generate_section(section_title: str):
        prompt = _body_only_prompt(base_prompt, section_title)
        html = answer_moa(
            prompt,
            search_query=_normalize_query(name),
            limit=6,
            system_prompt=template_engine.SYSTEM_PROMPT_MOA,
        )
        return section_title, _strip_code_fences(html)

    # -------- PARALLEL EXECUTION (PRESERVED) --------
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(generate_section, title)
            for _, title in MOA_SECTIONS
        ]
        for f in as_completed(futures):
            title, body = f.result()
            section_bodies[title] = body or "<p>Not applicable.</p>"

    # -------- FINAL ASSEMBLY (ORDER + NUMBERING GUARANTEED) --------
    assembled = []
    for num, title in MOA_SECTIONS:
        body = section_bodies.get(title, "<p>Not applicable.</p>")
        assembled.append(f"<h2>{num}. {title}</h2>\n{body}")

    final_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>METHOD OF ANALYSIS - {name}</title>
</head>
<body>

<h1>METHOD OF ANALYSIS: {name}</h1>

{chr(10).join(assembled)}

</body>
</html>
"""

    filename = f"{name.replace(' ', '_')}_MOA_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
    bio = BytesIO(final_html.encode("utf-8"))
    bio.name = filename

    update.message.reply_document(
        document=bio,
        filename=filename,
        caption=f"METHOD OF ANALYSIS generated for {name}",
    )

    update.message.reply_text(
        "MOA completed.\n\nChoose next action:",
        reply_markup=ReplyKeyboardMarkup(
            [["Generate Another MOA"], ["⬅️ Back to User Menu"]],
            resize_keyboard=True,
        ),
    )

    context.user_data.pop("moa", None)
    return ConversationHandler.END

# =========================
# Cancel / Menu (UNCHANGED)
# =========================
def cancel_moa(update: Update, context: CallbackContext):
    context.user_data.pop("moa", None)
    update.message.reply_text("MOA cancelled.")
    return ConversationHandler.END

def generate_another_moa_button(update: Update, context: CallbackContext):
    return start_moa(update, context)

def back_to_user_menu_button(update: Update, context: CallbackContext):
    context.user_data.clear()
    update.message.text = "/start"
    context.dispatcher.process_update(update)
    return ConversationHandler.END

# =========================
# Conversation Handler (UNCHANGED)
# =========================
moa_conv = ConversationHandler(
    entry_points=[
        CommandHandler("moa", start_moa),
        MessageHandler(Filters.regex(r"(?i)method of analysis"), start_moa),
        MessageHandler(Filters.regex(r"^Generate Another MOA$"), generate_another_moa_button),
    ],
    states={
        MOA_MONO_NAME: [MessageHandler(Filters.text & ~Filters.command, moa_monograph_name)],
        MOA_PHARM: [MessageHandler(Filters.text & ~Filters.command, moa_pharm_choice)],
        MOA_TYPE: [MessageHandler(Filters.text & ~Filters.command, moa_type_choice)],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_moa),
        MessageHandler(Filters.regex(r"^⬅️ Back to User Menu$"), back_to_user_menu_button),
        MessageHandler(Filters.regex(r"^Generate Another MOA$"), generate_another_moa_button),
    ],
    per_user=True,
    allow_reentry=True,
)

__all__ = ["moa_conv"]
