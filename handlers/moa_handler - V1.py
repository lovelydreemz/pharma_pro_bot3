"""
Rewritten MOA handler
- Conversation flow:
  1. User clicks Method of analysis / /moa -> asked for monograph/product/packing material
  2. Asked pharmacopeia (IP/BP/USP/EP/Other)
  3. Asked item type (API, Excipient, Packing material, Finished product)
  4. If Finished product -> ask formulation (tablet, capsule, syrup, suspension, injection, patch, lotion, liniment, powder, etc.)
  5. Search DB for matching monograph(s). (handles names like "Ciprofloxacin API" vs "Ciprofloxacin")
  6. If found -> combine context and call AI engine (answer_with_context) with structured JSON metadata
  7. Send generated HTML as document and return to main menu

Notes:
- Uses database module for vector search and SQL fallback
- Uses template_engine for prompt + system override
- Uses answer_with_context from ai_engine
- Robust error handling and logging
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
(MOA_MONO_NAME, MOA_PHARM, MOA_TYPE, MOA_FORMULATION, MOA_CONFIRM_FETCH) = range(5)
MAX_CONTEXT_CHARS = 16000

# --- helpers ---
def _combine_chunks_text(chunks):
    if not chunks:
        return ""
    combined = []
    total = 0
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

# normalize search name (strip words like 'api', 'tablet', etc.)
_strip_words_re = re.compile(r"\b(api|apis|excipient|excipients|packing\s*material|packed|finished\s*product|tablet|tablets|capsule|capsules|syrup|suspension|injection|vial|ampoule|patch|lotion|liniment|powder|cream|ointment)\b", flags=re.I)

def _normalize_query(name: str):
    # remove punctuation, common suffixes like 'USP', 'IP' in the name
    n = name or ""
    # remove pharmacopeia mentions in name
    n = re.sub(r"\b(usp|ip|bp|ep)\b", "", n, flags=re.I)
    # strip common words
    n = _strip_words_re.sub("", n)
    # collapse whitespace
    n = re.sub(r"[\s\-_/]+", " ", n).strip()
    return n

# get monograph combined text with best-effort matching
def _get_monograph_context(name: str, pharm: str = None):
    combined = ""
    detected_type = None
    normalized = _normalize_query(name)
    logger.debug("Searching monograph for name='%s' normalized='%s' pharm='%s'", name, normalized, pharm)

    # 1) try vector search on normalized query
    try:
        scored = []
        if normalized:
            scored = database.search_monograph_vector(normalized, top_k=8)
        # fallback: try original name
        if not scored:
            scored = database.search_monograph_vector(name, top_k=8)
    except Exception:
        scored = []

    if scored:
        texts = [r.get("text") or r.get("chunk_text") or "" for r in scored]
        combined = _combine_chunks_text(texts)
        try:
            top = scored[0]
            mono = database.get_monograph(top.get("monograph_id")) if top.get("monograph_id") else None
            if mono and mono.get("monograph_type"):
                detected_type = mono.get("monograph_type")
        except Exception:
            detected_type = None

    # 2) SQL fallback using LIKE on normalized and original
    if not combined:
        try:
            conn = database.get_connection()
            cur = conn.cursor()
            q_norm = f"%{normalized.lower()}%" if normalized else None
            q_orig = f"%{name.lower()}%"
            rows = []
            if q_norm:
                cur.execute("SELECT raw_text, monograph_type FROM monograph_texts WHERE lower(raw_text) LIKE ? LIMIT 8", (q_norm,))
                rows = cur.fetchall()
            if not rows:
                cur.execute("SELECT raw_text, monograph_type FROM monograph_texts WHERE lower(raw_text) LIKE ? LIMIT 8", (q_orig,))
                rows = cur.fetchall()
            conn.close()
            if rows:
                texts = [r["raw_text"] for r in rows if r["raw_text"]]
                combined = _combine_chunks_text(texts)
                for r in rows:
                    if r.get("monograph_type"):
                        detected_type = r.get("monograph_type")
                        break
        except Exception:
            combined = ""
            detected_type = None

    return combined, detected_type

# helpers: detect dosage/formulation
_def_formulation_keywords = {
    "tablet": [r"\btablet(s)?\b", r"\btab\b"],
    "capsule": [r"\bcapsule(s)?\b", r"\bcap\b"],
    "syrup": [r"\bsyrup\b", r"\boral solution\b"],
    "suspension": [r"\bsuspension\b", r"\bdry syrup\b", r"\breconstitut(e|ion)\b"],
    "injection": [r"\binjection(s)?\b", r"\bvial\b", r"\bampoule\b"],
    "ointment": [r"\bointment\b", r"\bcream\b", r"\bgel\b"],
    "ophthalmic": [r"\bophthalmic\b", r"eye drop(s)?\b"],
    "patch": [r"\bpatch\b"],
    "lotion": [r"\blotion\b"],
    "liniment": [r"\bliniment\b"],
    "powder": [r"\bpowder\b"],
}

def _detect_formulation(name: str, context: str):
    s = (name + " " + (context or "")[:1500]).lower()
    for form, patterns in _def_formulation_keywords.items():
        for p in patterns:
            if re.search(p, s):
                return form
    return "unspecified"

# --- conversation handlers ---

def start_moa(update: Update, context: CallbackContext):
    context.user_data["moa_monograph"] = {}
    update.message.reply_text(
        "🧪 *MOA / Specification — Professional Draft*\n\nPlease enter the monograph, product name or packing material (e.g., Paracetamol 500 mg Tablets).",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return MOA_MONO_NAME


def moa_monograph_name(update: Update, context: CallbackContext):
    text = (update.message.text or "").strip()
    if not text:
        update.message.reply_text("Please type the monograph, product name or packing material.")
        return MOA_MONO_NAME
    context.user_data["moa_monograph"]["name"] = text

    keyboard = [["IP", "BP", "USP"], ["EP", "Other", "Any"]]
    update.message.reply_text(
        "Which pharmacopeia should I consider? (IP / BP / USP / EP / Other / Any).",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
    )
    return MOA_PHARM


def moa_pharm_choice(update: Update, context: CallbackContext):
    pharm = (update.message.text or "").strip() or "Any"
    context.user_data["moa_monograph"]["pharm"] = pharm

    # ask for type
    keyboard = [["API", "Excipient"], ["Packing material", "Finished product"], ["Cancel"]]
    update.message.reply_text(
        "Is the item an API, Excipient, Packing material, or Finished product?",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
    )
    return MOA_TYPE


def moa_type_choice(update: Update, context: CallbackContext):
    typ = (update.message.text or "").strip().lower()
    if typ in ("cancel", "c"):
        return cancel_moa(update, context)
    if typ not in ("api", "excipient", "packing material", "finished product"):
        update.message.reply_text("Please pick one of: API, Excipient, Packing material, Finished product.")
        return MOA_TYPE
    context.user_data["moa_monograph"]["item_type"] = typ

    if typ == "finished product":
        # ask formulation
        options = ["tablet", "capsule", "syrup", "suspension", "injection", "patch", "lotion", "liniment", "powder", "other"]
        # present in two rows
        keyboard = [options[:5], options[5:]]
        update.message.reply_text(
            "Which formulation? (tablet / capsule / syrup / suspension / injection / patch / lotion / liniment / powder / other)",
            reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
        )
        return MOA_FORMULATION

    # otherwise proceed to search
    update.message.reply_text("Searching local database for references...", reply_markup=ReplyKeyboardRemove())
    return _search_and_generate(update, context)


def moa_formulation_choice(update: Update, context: CallbackContext):
    form = (update.message.text or "").strip().lower() or "unspecified"
    context.user_data["moa_monograph"]["formulation"] = form
    update.message.reply_text("Searching local database for references...", reply_markup=ReplyKeyboardRemove())
    return _search_and_generate(update, context)


def _search_and_generate(update: Update, context: CallbackContext):
    info = context.user_data.get("moa_monograph", {})
    name = info.get("name", "Unknown")
    pharm = info.get("pharm", "Any")
    item_type = info.get("item_type", "unspecified")
    formulation = info.get("formulation")

    # find monograph context
    try:
        combined, detected_type = _get_monograph_context(name, pharm)
    except Exception as e:
        logger.exception("Error during monograph lookup: %s", e)
        combined, detected_type = "", None

    context.user_data["moa_monograph"]["combined"] = combined
    context.user_data["moa_monograph"]["detected_type"] = detected_type

    if not combined:
        # ask user whether to continue with template-only
        update.message.reply_text(
            "⚠️ No local monograph content found. Proceed with template-only generation? (Yes / No)",
            reply_markup=ReplyKeyboardMarkup([["Yes", "No"]], one_time_keyboard=True, resize_keyboard=True),
        )
        return MOA_CONFIRM_FETCH

    # we have combined monograph text. build prompt & metadata
    # detect formulation if not provided
    if not formulation:
        formulation = _detect_formulation(name, combined)

    # Prepare prompt using template_engine
    prompt = template_engine.get_prompt_for(
        name=name,
        pharm=pharm,
        monograph_text=combined,
        detected_type=detected_type,
    )

    metadata = {
        "name": name,
        "pharmacopeia": pharm,
        "item_type": item_type,
        "formulation": formulation,
        "detected_monograph_type": detected_type,
    }

    # If the item is a finished product and appears to contain APIs, try to extract simple APIs/strengths
    # lightweight extraction: split on common separators but avoid splitting strength fractions
    apis = []
    try:
        # crude split by comma/semicolon/plus
        parts = re.split(r"\s*(?:;|,|\band\b|\+|\&)\s*", name, flags=re.I)
        for p in parts:
            p = p.strip()
            if not p:
                continue
            # strip dosage words
            p_clean = _strip_words_re.sub("", p).strip()
            if p_clean:
                apis.append(p_clean)
    except Exception:
        apis = []

    metadata["apis"] = apis

    # append JSON metadata in an HTML comment to increase parseability
    prompt = prompt + "\n\n<!-- MOA_METADATA: " + json.dumps(metadata, ensure_ascii=False) + " -->\n\n"

    update.message.reply_text("Generating MOA using AI engine... This may take a few seconds.")

    try:
        html_content = answer_with_context(
            prompt,
            system_override=template_engine.SYSTEM_PROMPT_MOA
        )
    except Exception as e:
        logger.exception("LLM error: %s", e)
        update.message.reply_text(f"❌ Failed to generate MOA: {e}")
        return ConversationHandler.END

    if not isinstance(html_content, str):
        html_content = str(html_content)

    # ensure wrapped HTML
    if "<html" not in html_content.lower():
        html_content = f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{name} - MOA</title></head><body>{html_content}</body></html>"

    safe = name.replace(" ", "_").replace("/", "_")[:150]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{safe}_MOA_{ts}.html"
    bio = BytesIO(html_content.encode("utf-8"))
    bio.name = filename

    try:
        update.message.reply_document(document=bio, filename=filename,
                                      caption=f"✅ MOA generated for *{name}* (formulation: {formulation}).",
                                      parse_mode="Markdown")
    except Exception:
        # fallback preview
        try:
            update.message.reply_text("MOA generated. Preview:")
            preview = html_content[:4000]
            update.message.reply_text(preview)
        except Exception:
            update.message.reply_text("MOA generated but sending failed. Check logs.")

    # return to main menu prompt
    menu = ReplyKeyboardMarkup([["Method of analysis"], ["Main Menu"]], resize_keyboard=True)
    update.message.reply_text("📌 MOA ready. Returning to Main Menu.", reply_markup=menu)

    # cleanup
    context.user_data.pop("moa_monograph", None)
    return ConversationHandler.END


def moa_confirm_fetch(update: Update, context: CallbackContext):
    text = (update.message.text or "").strip().lower()
    if text not in ("yes", "y", "no", "n"):
        update.message.reply_text("Please answer Yes or No.")
        return MOA_CONFIRM_FETCH
    if text in ("no", "n"):
        update.message.reply_text("MOA creation cancelled.")
        context.user_data.pop("moa_monograph", None)
        return ConversationHandler.END
    # user agreed to continue with template-only generation
    update.message.reply_text("Proceeding to generate MOA using templates.")
    return _search_and_generate(update, context)


def cancel_moa(update: Update, context: CallbackContext):
    context.user_data.pop("moa_monograph", None)
    update.message.reply_text("MOA creation cancelled.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


# Conversation handler wiring
moa_conv = ConversationHandler(
    entry_points=[
        CommandHandler("moa", start_moa),
        MessageHandler(Filters.regex(r"(?i).*method\s*of\s*analysis.*"), start_moa),
        MessageHandler(Filters.regex(r"(?i)^(moa|analysis|🧪)$"), start_moa),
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

# Export for other modules to import
__all__ = ["moa_conv"]
