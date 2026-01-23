# handlers/moa_handler.py — Strict 3-Stage Multi-Pass MOA Generator (final)
from io import BytesIO
import logging
import re
import json
import time
from datetime import datetime
from typing import Tuple, Optional, List, Dict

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

# Conversation states
(
    MOA_MONO_NAME,
    MOA_PHARM,
    MOA_TYPE,
    MOA_FORMULATION,
    MOA_CONFIRM_FETCH,
) = range(5)

MAX_CONTEXT_CHARS = 16000


# ---------------------------
# Small utilities
# ---------------------------
def _html_escape(s: str) -> str:
    if s is None:
        return ""
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _combine_chunks_text(chunks: List[str]) -> str:
    if not chunks:
        return ""
    combined, total = [], 0
    for c in chunks:
        txt = c if isinstance(c, str) else (c.get("text") or c.get("chunk_text") or "")
        if not txt:
            continue
        ln = len(txt)
        if total + ln > MAX_CONTEXT_CHARS:
            remain = MAX_CONTEXT_CHARS - total
            if remain > 200:
                combined.append(txt[:remain])
            break
        combined.append(txt)
        total += ln
    return "\n\n".join(combined)


_strip_words_re = re.compile(
    r"\b(api|apis|excipient|excipients|packing\s*material|packing|finished\s*product|"
    r"finished\s*goods|finished\s*goods\s*specification|finished\s*product\s*specification|"
    r"tablet|tablets|capsule|capsules|syrup|suspension|injection|vial|ampoule|patch|"
    r"lotion|liniment|powder|cream|ointment)\b",
    flags=re.I,
)

def _normalize_query(name: str) -> str:
    n = name or ""
    n = re.sub(r"\b(usp|ip|bp|ep)\b", "", n, flags=re.I)
    n = _strip_words_re.sub("", n)
    n = re.sub(r"[\s\-_\/]+", " ", n).strip()
    return n


# ---------------------------
# Fuzzy helpers (kept small)
# ---------------------------
def _levenshtein_distance(a: str, b: str) -> int:
    a = a or ""
    b = b or ""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    la, lb = len(a), len(b)
    if la > lb:
        a, b = b, a
        la, lb = lb, la
    prev = list(range(la + 1))
    for i in range(1, lb + 1):
        cur = [i] + [0] * la
        bi = b[i - 1]
        for j in range(1, la + 1):
            cost = 0 if a[j - 1] == bi else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[la]

def _similarity_ratio(a: str, b: str) -> float:
    a = (a or "").lower().strip()
    b = (b or "").lower().strip()
    if not a and not b:
        return 100.0
    if not a or not b:
        return 0.0
    dist = _levenshtein_distance(a, b)
    maxlen = max(len(a), len(b))
    if maxlen == 0:
        return 100.0
    return max(0.0, (1.0 - dist / maxlen) * 100.0)

def _token_sort_ratio(a: str, b: str) -> float:
    ta = " ".join(sorted((a or "").lower().split()))
    tb = " ".join(sorted((b or "").lower().split()))
    return _similarity_ratio(ta, tb)

def _partial_ratio(a: str, b: str) -> float:
    a = (a or "").lower().strip()
    b = (b or "").lower().strip()
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    la = len(a)
    best = 0.0
    if len(b) > 150:
        b = b[:150]
    for i in range(0, len(b) - la + 1):
        sub = b[i:i + la]
        score = _similarity_ratio(a, sub)
        if score > best:
            best = score
            if best >= 100.0:
                break
    return best

def _fuzzy_score(a: str, b: str) -> float:
    sim = _similarity_ratio(a, b)
    tkn = _token_sort_ratio(a, b)
    part = _partial_ratio(a, b)
    return (0.45 * tkn) + (0.35 * sim) + (0.20 * part)


# ---------------------------
# Monograph search (vector + SQL + fuzzy aggressive)
# ---------------------------
def _get_monograph_context(name: str, pharm: Optional[str] = None) -> Tuple[str, Optional[str]]:
    combined = ""
    detected_type = None

    if not name:
        return "", None

    normalized = _normalize_query(name)
    first_word = (name.split()[0] if name.split() else name).lower()

    scored = []
    try:
        if first_word:
            scored = database.search_monograph_vector(first_word, top_k=8) or []
    except Exception:
        scored = []

    if not scored and normalized:
        try:
            scored = database.search_monograph_vector(normalized, top_k=8) or []
        except Exception:
            scored = []

    if not scored:
        try:
            scored = database.search_monograph_vector(name, top_k=8) or []
        except Exception:
            scored = []

    if scored:
        texts = [(r.get("text") or r.get("chunk_text") or "") for r in scored]
        combined = _combine_chunks_text(texts)
        try:
            types = [r.get("monograph_type") for r in scored if r.get("monograph_type")]
            if types:
                detected_type = max(set(types), key=types.count)
        except Exception:
            pass

    if not combined:
        try:
            conn = database.get_connection()
            cur = conn.cursor()
            keywords = []
            if first_word:
                keywords.append(first_word.lower())
            if normalized:
                keywords.append(normalized.lower())
            keywords.append(name.lower())

            rows = []
            for key in keywords:
                cur.execute(
                    "SELECT id, raw_text, monograph_type FROM monograph_texts WHERE lower(raw_text) LIKE ? LIMIT 12",
                    (f"%{key}%",),
                )
                rows = cur.fetchall() or []
                if rows:
                    break

            if rows:
                combined = _combine_chunks_text([r[1] for r in rows if r and r[1]])
                for r in rows:
                    if len(r) >= 3 and r[2]:
                        detected_type = r[2]
                        break
            else:
                cur.execute("SELECT id, raw_text, monograph_type FROM monograph_texts LIMIT 150")
                sample_rows = cur.fetchall() or []
                candidates = []
                for r in sample_rows:
                    raw = r[1] or ""
                    snippet = raw.splitlines()[0][:200].strip()
                    if not snippet:
                        continue
                    score1 = _fuzzy_score(normalized, snippet) if normalized else 0.0
                    score2 = _fuzzy_score(name, snippet)
                    score = max(score1, score2)
                    if score >= 50.0:
                        candidates.append((score, r))

                if candidates:
                    candidates.sort(key=lambda x: x[0], reverse=True)
                    top_rows = [r for _, r in candidates[:12]]
                    combined = _combine_chunks_text([r[1] for r in top_rows if r and r[1]])
                    types = [r[2] for r in top_rows if r[2]]
                    if types:
                        detected_type = max(set(types), key=types.count)

            conn.close()
        except Exception:
            combined = ""
            detected_type = None

    if combined:
        combined = re.sub(
            r"\b(finished\s*product\s*specification|finished\s*goods\s*specification|finished\s*product)\b",
            "",
            combined,
            flags=re.I
        )

    return combined, detected_type


# ---------------------------
# Formulation detection
# ---------------------------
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

def _detect_formulation(name: str, context: Optional[str]) -> str:
    txt = (name + " " + (context or "")).lower()
    for frm, patterns in _form_keywords.items():
        for p in patterns:
            if re.search(p, txt):
                return frm
    return "unspecified"


# ---------------------------
# Conversation start handlers
# ---------------------------
def start_moa(update: Update, context: CallbackContext):
    context.user_data["moa"] = {}
    update.message.reply_text(
        "🧪 *MOA / Specification — Professional Draft*\n\n"
        "Please enter the monograph, product name or packing material (e.g., Paracetamol 500 mg Tablets).",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return MOA_MONO_NAME


def moa_monograph_name(update: Update, context: CallbackContext):
    text = (update.message.text or "").strip()
    if not text:
        update.message.reply_text("Please type the monograph/product name.")
        return MOA_MONO_NAME
    context.user_data["moa"]["name"] = text

    keyboard = [["IP", "BP", "USP"], ["EP", "Other", "Any"]]
    update.message.reply_text(
        "Which pharmacopeia should I consider? (IP / BP / USP / EP / Other / Any).",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
    )
    return MOA_PHARM


def moa_pharm_choice(update: Update, context: CallbackContext):
    pharm = (update.message.text or "").strip() or "Any"
    context.user_data["moa"]["pharm"] = pharm

    keyboard = [["API", "Excipient"], ["Packing material", "Finished product"]]
    update.message.reply_text(
        "Select item type: API / Excipient / Packing material / Finished product",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
    )
    return MOA_TYPE


def moa_type_choice(update: Update, context: CallbackContext):
    typ = (update.message.text or "").strip().lower()
    context.user_data["moa"]["type"] = typ

    if typ == "finished product":
        opts = [
            "tablet", "capsule", "syrup", "suspension", "injection",
            "patch", "lotion", "liniment", "powder", "other",
        ]
        keyboard = [opts[:5], opts[5:]]
        update.message.reply_text(
            "Select formulation:",
            reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True),
        )
        return MOA_FORMULATION

    update.message.reply_text("Searching local database for references...", reply_markup=ReplyKeyboardRemove())
    return _search_and_generate(update, context)


def moa_formulation_choice(update: Update, context: CallbackContext):
    form = (update.message.text or "").strip().lower()
    context.user_data["moa"]["formulation"] = form
    update.message.reply_text("Searching local database for references...", reply_markup=ReplyKeyboardRemove())
    return _search_and_generate(update, context)


# Entrypoint for "Generate Another MOA" - restarts the flow
def generate_another_moa_button(update: Update, context: CallbackContext):
    return start_moa(update, context)


# ---------------------------
# Section map extraction helper
# ---------------------------
def _extract_json_array(s: str):
    try:
        return json.loads(s)
    except Exception:
        m = re.search(r"(\[.*\])", s, flags=re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                return None
    return None


# ---------------------------
# Validation helpers
# ---------------------------
def _find_missing_sections(html_text: str, required_headings: List[str]) -> List[str]:
    txt = html_text.lower()
    missing = []
    for h in required_headings:
        pattern = re.sub(r"[^\w\s]", " ", h.lower()).strip()
        if pattern and pattern not in txt:
            missing.append(h)
    return missing


# ---------------------------
# S2: search and generate (auto-fallback)
# ---------------------------
def _search_and_generate(update: Update, context: CallbackContext):
    info = context.user_data.get("moa", {}) or {}
    name = info.get("name", "")
    pharm = info.get("pharm", None)

    combined, detected = _get_monograph_context(name, pharm)
    # save for traceability
    info["combined"] = combined
    info["detected_type"] = detected
    context.user_data["moa"] = info

    if not combined:
        # S2: auto-continue with template-only MOA
        update.message.reply_text(
            "⚠️ No suitable monograph found in local DB — continuing with template-only MOA generation.",
            reply_markup=ReplyKeyboardRemove()
        )
        # call generator with empty combined, detected_type set to "template_only"
        return _generate_moa(update, context, combined="", detected_type="template_only")

    # monograph found -> generate using combined context
    return _generate_moa(update, context, combined=combined, detected_type=detected)


# ---------------------------
# Multi-pass generator (A1 strict)
# ---------------------------
def _generate_moa(update: Update, context: CallbackContext, combined: str, detected_type: Optional[str]):
    info = context.user_data.get("moa", {}) or {}
    raw_name = info.get("name", "Unknown")
    pharm = info.get("pharm", "Any")
    typ = (info.get("type") or "unspecified").lower()
    formulation = info.get("formulation", "unspecified")

    clean_name = re.sub(
        r"\b(finished\s*product\s*specification|finished\s*goods\s*specification|finished\s*product)\b",
        "",
        raw_name,
        flags=re.I
    ).strip() or raw_name.strip()

    if combined:
        combined = re.sub(
            r"\b(finished\s*product\s*specification|finished\s*goods\s*specification|finished\s*product)\b",
            "",
            combined,
            flags=re.I
        )

    # Build base prompt header using template_engine (common instructions)
    base_prompt = template_engine.get_prompt_for(
        name=clean_name,
        pharm=pharm,
        monograph_text=combined,
        detected_type=detected_type,
        item_type=typ
    )

    # Append metadata comment for traceability
    metadata = {
        "name": clean_name,
        "pharmacopeia": pharm,
        "item_type": typ,
        "formulation": formulation,
        "detected_monograph_type": detected_type,
    }
    base_prompt += "\n<!-- MOA_METADATA: " + json.dumps(metadata, ensure_ascii=False) + " -->\n"

    # Stage 1: request section index (JSON)
    idx_instruction = (
        "\n\n***STAGE 1: SECTION INDEX (JSON ONLY)***\n"
        "Return ONLY a JSON array of ordered section titles for this MOA. "
        "Do NOT return any HTML. Include typical sections like Identification, Related Substances, Assay, Loss on Drying, Karl Fischer, Residue on Ignition/Sulphated Ash, Heavy Metals, Elemental Impurities, pH, System Suitability, Packaging, Sign-off.\n"
        "Example output:\n"
        "[\"1. TITLE & DOCUMENT CONTROL\", \"2. DESCRIPTION\", \"3. REAGENTS\", \"4. SAMPLE PREPARATION\", \"5. IDENTIFICATION\", ...]"
    )

    update.message.reply_text("Preparing MOA section index (stage 1)...", reply_markup=ReplyKeyboardRemove())

    try:
        section_index_out = answer_moa(
            base_prompt + idx_instruction,
            search_query=_normalize_query(clean_name) or clean_name,
            limit=5,
            system_prompt=template_engine.SYSTEM_PROMPT_MOA
        )
    except Exception as e:
        logger.exception("Stage 1 (section index) failed: %s", e)
        update.message.reply_text("❌ Failed to prepare MOA section map. Try again later.")
        return ConversationHandler.END

    sections = _extract_json_array(section_index_out)
    if not sections or not isinstance(sections, list):
        logger.warning("Failed to parse section index JSON. Falling back to conservative default section list.")
        sections = [
            "TITLE & DOCUMENT CONTROL",
            "DESCRIPTION",
            "REAGENTS, STANDARDS & INSTRUMENTS",
            "SAMPLE & STANDARD PREPARATION",
            "IDENTIFICATION",
            "RELATED SUBSTANCES / IMPURITIES (HPLC)",
            "THIN LAYER CHROMATOGRAPHY (TLC) FOR IMPURITIES",
            "ASSAY",
            "LOSS ON DRYING (LOD)",
            "KARL FISCHER (MOISTURE)",
            "RESIDUE ON IGNITION / SULPHATED ASH",
            "HEAVY METALS / ELEMENTAL IMPURITIES",
            "CHLORIDE / SULFATE",
            "PH / PHYSICAL PARAMETERS",
            "MICROBIAL LIMITS (IF APPLICABLE)",
            "SPECIFICATION TABLE",
            "CALCULATIONS & WORKED EXAMPLES",
            "SYSTEM SUITABILITY & VALIDATION NOTES",
            "PACKAGING, STORAGE & RETEST",
            "DOCUMENT CONTROL & SIGN-OFF"
        ]

    update.message.reply_text(f"Stage 2: generating {len(sections)} sections (one call per section). This avoids truncation.", reply_markup=ReplyKeyboardRemove())

    # Stage 2: generate each section separately
    html_sections: List[str] = []
    per_section_failures: Dict[str, int] = {}

    for sec in sections:
        sec_title = str(sec).strip()
        sec_prompt = (
            base_prompt
            + f"\n\n***STAGE 2: GENERATE SECTION***\nGenerate ONLY the HTML fragment for the section titled exactly:\n\"{sec_title}\"\n"
            "Return valid HTML fragment (use <h2>/<h3> for the section title; include stepwise procedures, reagents, acceptance criteria, system suitability and worked calculations where relevant). "
            "Do not output the full document wrapper."
        )

        part_html = None
        attempt = 0
        max_attempts = 4
        while attempt < max_attempts:
            attempt += 1
            try:
                part_html = answer_moa(
                    sec_prompt,
                    search_query=_normalize_query(clean_name) or clean_name,
                    limit=4,
                    system_prompt=template_engine.SYSTEM_PROMPT_MOA
                )
                if part_html and isinstance(part_html, str) and len(part_html.strip()) > 40:
                    break
            except Exception as e:
                logger.warning("Section '%s' generation attempt %d failed: %s", sec_title, attempt, e)
                time.sleep(1.5 * attempt)
        if not part_html or not isinstance(part_html, str) or len(part_html.strip()) <= 40:
            logger.error("Failed to generate section '%s' after %d attempts.", sec_title, max_attempts)
            per_section_failures[sec_title] = per_section_failures.get(sec_title, 0) + 1
            part_html = f"<h2>{_html_escape(sec_title)} (REQUIRES REVIEW)</h2><p><em>Automatic generation failed for this section.</em></p>"

        # Ensure a header exists
        if not re.search(r"(?i)<h[12][^>]*>.*?</h[12]>", part_html, flags=re.S):
            part_html = f"<h2>{_html_escape(sec_title)}</h2>\n" + part_html
        html_sections.append(part_html)

    # Stage 3: assemble final HTML document with H2 styled header (company style)
    doc_title = f"METHOD OF ANALYSIS of {clean_name}"
    # H2 style: company header + border
    header_block = (
        "<div style='border:1px solid #333;padding:10px;margin-bottom:16px;'>"
        "<div style='font-weight:bold;font-size:18px;'>Company Name</div>"
        "<div style='font-size:14px;'>QUALITY CONTROL / ANALYTICAL DEVELOPMENT</div>"
        "<hr style='border:none;border-top:1px solid #666;margin:8px 0;' />"
        f"<div style='font-weight:bold;font-size:16px;'>METHOD OF ANALYSIS</div>"
        f"<div style='font-size:14px;margin-top:6px;'>For: <strong>{_html_escape(clean_name)}</strong></div>"
        "</div>"
    )

    final_html = (
        "<!DOCTYPE html>\n<html>\n<head>\n<meta charset='utf-8'>\n"
        f"<title>{_html_escape(doc_title)}</title>\n</head>\n<body style='font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#111;'>\n"
        f"{header_block}\n"
        + "\n".join(html_sections) +
        "\n</body>\n</html>"
    )

    # Validate required API sections and attempt targeted regeneration
    required_api_sections = [
        "Loss on Drying", "Karl Fischer", "Residue on Ignition", "Sulphated Ash",
        "Heavy Metals", "Elemental Impurities", "Related Substances", "Assay",
        "Identification", "TLC", "pH", "System Suitability"
    ]

    missing = _find_missing_sections(final_html, required_api_sections)
    if missing:
        logger.info("Missing required sections after assembly: %s", missing)
        update.message.reply_text("Regenerating missing sections individually...", reply_markup=ReplyKeyboardRemove())

        for miss in missing:
            regen_prompt = (
                base_prompt
                + f"\n\n***STAGE 3: REGENERATE MISSING SECTION***\nThe assembled MOA is missing the required section: \"{miss}\". "
                "Generate ONLY this section in full HTML (use <h2> for the title). Include procedure, reagents, system suitability, acceptance criteria and a worked numeric example where appropriate."
            )
            try:
                regen_html = answer_moa(
                    regen_prompt,
                    search_query=_normalize_query(clean_name) or clean_name,
                    limit=4,
                    system_prompt=template_engine.SYSTEM_PROMPT_MOA
                )
                if regen_html and isinstance(regen_html, str) and len(regen_html.strip()) > 40:
                    final_html = re.sub(r"(?i)</body>", "\n" + regen_html + "\n</body>", final_html, count=1, flags=re.S)
                    logger.info("Inserted regenerated section: %s", miss)
                else:
                    logger.warning("Regeneration returned empty for %s", miss)
            except Exception as e:
                logger.warning("Regeneration failed for %s: %s", miss, e)
                continue

    # Final check for still-missing required sections -> append placeholders
    still_missing = _find_missing_sections(final_html, required_api_sections)
    if still_missing:
        inject_notes = []
        for sec in still_missing:
            inj = (
                f"<h2>{_html_escape(sec)} (REQUIRES REVIEW)</h2>"
                "<p><em>Section was requested but could not be generated automatically. Please complete manually.</em></p>"
            )
            inject_notes.append(inj)
        final_html = re.sub(r"(?i)</body>", "\n" + "\n".join(inject_notes) + "\n</body>", final_html, count=1, flags=re.S)

    # Optionally: append a small checklist of sections generated vs missing
    try:
        checklist = "<h2>Section Checklist</h2><ul>"
        for s in sections:
            status = "✔️" if s not in still_missing else "⚠️ MISSING"
            checklist += f"<li>{_html_escape(str(s))} — {status}</li>"
        checklist += "</ul>"
        final_html = re.sub(r"(?i)</body>", "\n" + checklist + "\n</body>", final_html, count=1, flags=re.S)
    except Exception:
        pass

    # Send final document to user
    safe = re.sub(r"[^\w\-\.]", "_", clean_name)[:120]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{safe}_MOA_{ts}.html"
    bio = BytesIO(final_html.encode("utf-8"))
    bio.name = filename

    caption = f"✅ METHOD OF ANALYSIS of *{clean_name}*."
    try:
        update.message.reply_document(document=bio, filename=filename, caption=caption, parse_mode="Markdown")
    except Exception:
        try:
            update.message.reply_text("MOA generated. Preview (first 4000 chars):")
            update.message.reply_text(final_html[:4000])
        except Exception:
            update.message.reply_text("MOA generated but sending failed. Check logs.")

    update.message.reply_text(
        "What would you like to do next?",
        reply_markup=ReplyKeyboardMarkup([["Generate Another MOA"], ["⬅️ Back to User Menu"]], resize_keyboard=True)
    )

    context.user_data.pop("moa", None)
    return ConversationHandler.END


# ---------------------------
# Confirm fetch handler (template-only)
# ---------------------------
def moa_confirm_fetch(update: Update, context: CallbackContext):
    ans = (update.message.text or "").strip().lower()
    if ans not in ("yes", "y", "no", "n"):
        update.message.reply_text("Please answer Yes or No.")
        return MOA_CONFIRM_FETCH

    if ans in ("no", "n"):
        update.message.reply_text("MOA creation cancelled.")
        context.user_data.pop("moa", None)
        return ConversationHandler.END

    # Template-only: call generator with empty combined context
    return _generate_moa(update, context, combined="", detected_type="template_only")


def cancel_moa(update: Update, context: CallbackContext):
    context.user_data.pop("moa", None)
    update.message.reply_text("MOA creation cancelled.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


# ---------------------------
# Back to user menu handler
# ---------------------------
def go_back_to_user_menu(update: Update, context: CallbackContext):
    keyboard = [
        ["📚 Ask Question", "🧾 SOP Generator"],
        ["📄 Deviation", "🧪 Method of Analysis"],
        ["🛡 CAPA", "⚙ Change Control"],
        ["🖼 Artwork Review"],
        ["🚨 Regulatory Alerts", "📤 Upload PDF"],
        ["🎙 Voice Q&A", "💳 Subscription Status"],
    ]
    update.message.reply_text("🔹 Main Menu:", reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True))
    return ConversationHandler.END


# MessageHandlers exported for bot registration
main_menu_handler = MessageHandler(Filters.regex(r"^(⬅️ Back to User Menu)$"), go_back_to_user_menu)
generate_another_handler = MessageHandler(Filters.regex(r"^(Generate Another MOA)$"), generate_another_moa_button)


# ---------------------------
# Conversation handler export
# ---------------------------
moa_conv = ConversationHandler(
    entry_points=[
        CommandHandler("moa", start_moa),
        MessageHandler(Filters.regex(r"(?i).*method\s*of\s*analysis.*"), start_moa),
        MessageHandler(Filters.regex(r"^(Generate Another MOA)$"), generate_another_moa_button),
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

__all__ = ["moa_conv", "main_menu_handler", "generate_another_handler"]
