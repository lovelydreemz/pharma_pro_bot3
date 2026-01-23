"""
Rewritten MOA handler – Final FIXED Version
"""

from io import BytesIO
import logging
import re
import json
from datetime import datetime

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
from ai_engine import answer_with_context

logger = logging.getLogger(__name__)

# Conversation states
(
    MOA_MONO_NAME,
    MOA_PHARM,
    MOA_TYPE,
    MOA_FORMULATION,
    MOA_CONFIRM_FETCH,
) = range(5)

MAX_CONTEXT_CHARS = 16000

# ==================================
# HELPERS
# ==================================

def _combine_chunks_text(chunks):
    if not chunks:
        return ""
    combined, total = [], 0
    for c in chunks:
        txt = c if isinstance(c, str) else (c.get("text") or c.get("chunk_text") or "")
        ln = len(txt)
        if total + ln > MAX_CONTEXT_CHARS:
            remaining = MAX_CONTEXT_CHARS - total
            if remaining > 200:
                combined.append(txt[:remaining])
            break
        combined.append(txt)
        total += ln
    return "\n\n".join(combined)


_strip_words_re = re.compile(
    r"\b(api|apis|excipient|excipients|packing\s*material|packing|finished\s*product|tablet|tablets|capsule|capsules|syrup|suspension|injection|vial|ampoule|patch|lotion|liniment|powder|cream|ointment)\b",
    flags=re.I,
)

def _normalize_query(name: str):
    n = name or ""
    n = re.sub(r"\b(usp|ip|bp|ep)\b", "", n, flags=re.I)
    n = _strip_words_re.sub("", n)
    n = re.sub(r"[\s\-_\/]+", " ", n).strip()
    return n


def _get_monograph_context(name: str, pharm: str = None):
    combined = ""
    detected_type = None

    normalized = _normalize_query(name)

    # vector search
    try:
        scored = []
        if normalized:
            scored = database.search_monograph_vector(normalized, top_k=8)
        if not scored:
            scored = database.search_monograph_vector(name, top_k=8)
    except Exception:
        scored = []

    if scored:
        texts = [(r.get("text") or r.get("chunk_text") or "") for r in scored]
        combined = _combine_chunks_text(texts)

        try:
            top = scored[0]
            mid = top.get("monograph_id")
            if mid:
                mono = database.get_monograph(mid)
                if mono and mono.get("monograph_type"):
                    detected_type = mono.get("monograph_type")
        except Exception:
            pass

    # SQL fallback
    if not combined:
        try:
            conn = database.get_connection()
            cur = conn.cursor()

            q1 = f"%{normalized.lower()}%" if normalized else None
            q2 = f"%{name.lower()}%"

            rows = []
            if q1:
                cur.execute(
                    "SELECT raw_text, monograph_type FROM monograph_texts WHERE lower(raw_text) LIKE ? LIMIT 8",
                    (q1,),
                )
                rows = cur.fetchall()

            if not rows:
                cur.execute(
                    "SELECT raw_text, monograph_type FROM monograph_texts WHERE lower(raw_text) LIKE ? LIMIT 8",
                    (q2,),
                )
                rows = cur.fetchall()

            conn.close()

            if rows:
                texts = [r["raw_text"] for r in rows]
                combined = _combine_chunks_text(texts)
                for r in rows:
                    if r["monograph_type"]:
                        detected_type = r["monograph_type"]
                        break

        except Exception:
            combined = ""
            detected_type = None

    return combined, detected_type


# formulation detection
_form_keywords = {
    "tablet": [r"\btablet(s)?\b", r"\btab\b"],
    "capsule": [r"\bcapsule(s)?\b", r"\bcap\b"],
    "syrup": [r"\bsyrup\b"],
    "suspension": [r"\bsuspension\b", r"\bdry syrup\b"],
    "injection": [r"\binjection\b", r"\bvial\b", r"\bampoule\b"],
    "ointment": [r"\bointment\b", r"\bcream\b", r"\bgel\b"],
    "patch": [r"\bpatch\b"],
    "lotion": [r"\blotion\b"],
    "liniment": [r"\bliniment\b"],
    "powder": [r"\bpowder\b"],
}

def _detect_formulation(name, context):
    txt = (name + " " + (context or "")).lower()
    for frm, patterns in _form_keywords.items():
        for p in patterns:
            if re.search(p, txt):
                return frm
    return "unspecified"


# ==================================
# CONVERSATION START
# ==================================

def start_moa(update: Update, context: CallbackContext):
    context.user_data["moa"] = {}
    update.message.reply_text(
        "🧪 *MOA / Specification — Professional Draft*\n\n"
        "Please enter the monograph, product name, or packing material.",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return MOA_MONO_NAME


def moa_monograph_name(update, context):
    name = update.message.text.strip()
    context.user_data["moa"]["name"] = name

    keyboard = [["IP", "BP", "USP"], ["EP", "Other", "Any"]]
    update.message.reply_text(
        "Which pharmacopeia?",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
    )
    return MOA_PHARM


def moa_pharm_choice(update, context):
    pharm = update.message.text.strip()
    context.user_data["moa"]["pharm"] = pharm

    keyboard = [["API", "Excipient"], ["Packing material", "Finished product"]]
    update.message.reply_text(
        "Select type:",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
    )
    return MOA_TYPE


def moa_type_choice(update, context):
    typ = update.message.text.strip().lower()
    context.user_data["moa"]["type"] = typ

    if typ == "finished product":
        options = [
            "tablet", "capsule", "syrup", "suspension", "injection",
            "patch", "lotion", "liniment", "powder", "other",
        ]
        keyboard = [options[:5], options[5:]]
        update.message.reply_text(
            "Select formulation:",
            reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
        )
        return MOA_FORMULATION

    update.message.reply_text("Searching references...", reply_markup=ReplyKeyboardRemove())
    return _search_and_generate(update, context)


def moa_formulation_choice(update, context):
    form = update.message.text.strip().lower()
    context.user_data["moa"]["formulation"] = form

    update.message.reply_text("Searching references...", reply_markup=ReplyKeyboardRemove())
    return _search_and_generate(update, context)


# ==================================
# SEARCH + AI GENERATION
# ==================================

def _search_and_generate(update, context):
    info = context.user_data["moa"]
    name = info["name"]
    pharm = info.get("pharm", "Any")
    item_type = info.get("type")
    formulation = info.get("formulation")

    combined, detected_type = _get_monograph_context(name, pharm)
    info["combined"] = combined
    info["detected_type"] = detected_type

    if not combined:
        update.message.reply_text(
            "⚠️ No reference found. Proceed with template-only? (Yes / No)",
            reply_markup=ReplyKeyboardMarkup([["Yes", "No"]], resize_keyboard=True, one_time_keyboard=True),
        )
        return MOA_CONFIRM_FETCH

    if not formulation and item_type == "finished product":
        formulation = _detect_formulation(name, combined)

    return _generate_moa(update, context, combined, detected_type)


def _generate_moa(update, context, combined, detected_type):
    info = context.user_data["moa"]
    name = info["name"]
    pharm = info.get("pharm", "Any")
    typ = info.get("type")
    formulation = info.get("formulation", "unspecified")

    prompt = template_engine.get_prompt_for(
        name=name,
        pharm=pharm,
        monograph_text=combined,
        detected_type=detected_type,
    )

    metadata = {
        "name": name,
        "pharmacopeia": pharm,
        "item_type": typ,
        "formulation": formulation,
        "detected_monograph_type": detected_type,
    }

    prompt += "\n\n<!-- METADATA: " + json.dumps(metadata) + " -->\n"

    update.message.reply_text("Generating MOA...")

    try:
        html = answer_with_context(prompt, system_override=template_engine.SYSTEM_PROMPT_MOA)
    except Exception as e:
        update.message.reply_text(f"❌ AI error: {e}")
        return ConversationHandler.END

    if "<html" not in html.lower():
        html = f"<!DOCTYPE html><html><body>{html}</body></html>"

    safe = name.replace(" ", "_").replace("/", "_")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{safe}_MOA_{ts}.html"

    bio = BytesIO(html.encode("utf-8"))
    bio.name = filename

    update.message.reply_document(
        document=bio,
        filename=filename,
        caption=f"✅ MOA generated for *{name}*.",
        parse_mode="Markdown",
    )

    update.message.reply_text(
        "Returning to Main Menu.",
        reply_markup=ReplyKeyboardMarkup(
            [["Method of analysis"], ["Main Menu"]], resize_keyboard=True
        ),
    )

    context.user_data.pop("moa", None)
    return ConversationHandler.END


def moa_confirm_fetch(update, context):
    ans = update.message.text.strip().lower()

    if ans not in ("yes", "no", "y", "n"):
        update.message.reply_text("Please answer Yes or No.")
        return MOA_CONFIRM_FETCH

    if ans in ("no", "n"):
        update.message.reply_text("Cancelled.")
        context.user_data.pop("moa", None)
        return ConversationHandler.END

    # ---- FIX: Force template-only mode ----
    info = context.user_data["moa"]
    name = info["name"]
    pharm = info.get("pharm", "Any")
    typ = info.get("type")
    formulation = info.get("formulation", "unspecified")

    return _generate_moa(update, context, combined="", detected_type="template_only")


def cancel_moa(update, context):
    context.user_data.pop("moa", None)
    update.message.reply_text("Cancelled.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


# ==================================
# CONVERSATION HANDLER
# ==================================

moa_conv = ConversationHandler(
    entry_points=[
        CommandHandler("moa", start_moa),
        MessageHandler(Filters.regex(r"(?i).*method\s*of\s*analysis.*"), start_moa),
    ],
    states={
        MOA_MONO_NAME: [MessageHandler(Filters.text & ~Filters.command, moa_monograph_name)],
        MOA_PHARM: [MessageHandler(Filters.text & ~Filters.command, moa_pharm_choice)],
        MOA_TYPE: [MessageHandler(Filters.text & ~Filters.command, moa_type_choice)],
        MOA_FORMULATION: [MessageHandler(Filters.text & ~Filters.command, moa_formulation_choice)],
        MOA_CONFIRM_FETCH: [MessageHandler(Filters.text & ~Filters.command, moa_confirm_fetch)],
    },
    fallbacks=[CommandHandler("cancel", cancel_moa)],
    per_user=True,
)

__all__ = ["moa_conv"]
