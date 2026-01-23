# ai_engine.py — FINAL MERGED VERSION WITH ROBUST 429 BACKOFF + ALL FUNCTIONS

import requests
import time
from typing import List, Optional

from config import LLM_API_BASE, LLM_API_KEY, LLM_MODEL_NAME, LLM_TEMPERATURE
from database import search_chunks, get_chunk_by_id


# ================================================================
# SYSTEM PROMPTS
# ================================================================

SYSTEM_PROMPT_ANSWER_ENGINE = (
    "You are a senior pharmaceutical expert. Answer questions using ONLY the "
    "context provided from reference documents plus your core domain expertise. "
    "If you are not sure, clearly say you are not sure."
)

SYSTEM_PROMPT_SOP = (
    "You are a pharma documentation specialist. Draft detailed, step-wise SOPs "
    "in clean professional English suitable for regulated environments."
)


CHAT_COMPLETION_URL = f"{LLM_API_BASE}/chat/completions"



# ================================================================
# INTERNAL UNIVERSAL LLM CALL — WITH RETRY & BACKOFF (429-safe)
# ================================================================

def _call_llm(
    messages: List[dict],
    max_retries: int = 6,
    base_delay: float = 2.0
) -> str:
    """
    Core DeepSeek/OpenAI-compatible LLM caller with:
    ✔ 429 backoff retries (2s → 4s → 8s → 16s → 32s → 64s)
    ✔ Retry on network errors
    ✔ Timeouts handling
    """

    for attempt in range(1, max_retries + 1):

        try:
            headers = {
                "Authorization": f"Bearer {LLM_API_KEY}",
                "Content-Type": "application/json",
            }

            payload = {
                "model": LLM_MODEL_NAME,
                "messages": messages,
                "temperature": LLM_TEMPERATURE,
            }

            response = requests.post(
                CHAT_COMPLETION_URL,
                json=payload,
                headers=headers,
                timeout=120
            )

            response.raise_for_status()  # raise on 4xx / 5xx

            data = response.json()
            return data["choices"][0]["message"]["content"]


        except requests.exceptions.HTTPError as e:
            status = e.response.status_code

            # 429 → Too Many Requests → retry with exponential backoff
            if status == 429:
                delay = base_delay * (2 ** (attempt - 1))
                print(f"[LLM] 429 Too Many Requests — retrying in {delay:.1f} seconds...")
                time.sleep(delay)
                continue

            # Other HTTP errors: do NOT retry
            raise


        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            # Network, DNS, or timeout → retry
            delay = base_delay * (2 ** (attempt - 1))
            print(f"[LLM] Network error — retrying in {delay:.1f}s…")
            time.sleep(delay)
            continue


        except Exception:
            # Unknown error → retry anyway
            delay = base_delay * (2 ** (attempt - 1))
            print(f"[LLM] Unknown error — retrying in {delay:.1f}s…")
            time.sleep(delay)
            continue


    raise Exception("❌ LLM request failed after maximum retries.")



# ================================================================
# answer_with_context() — FOR "ASK A QUESTION" FEATURE
# ================================================================

def answer_with_context(question: str, system_override: Optional[str] = None) -> str:

    # fetch vector search chunks
    rows = search_chunks(question, limit=5)
    context_parts = []

    for row in rows:
        ch = get_chunk_by_id(row["rowid"])
        if ch:
            context_parts.append(ch["content"])

    context_text = (
        "\n\n---\n\n".join(context_parts)
        if context_parts else "(No specific document context found)"
    )

    sys_prompt = system_override if system_override else SYSTEM_PROMPT_ANSWER_ENGINE

    messages = [
        {"role": "system", "content": sys_prompt},
        {
            "role": "user",
            "content": (
                f"{question}\n\n"
                f"CONTEXT FROM DOCUMENTS:\n{context_text}"
            ),
        },
    ]

    return _call_llm(messages)



# ================================================================
# answer_moa() — MAIN ENGINE USED FOR MOA GENERATION
# ================================================================

def answer_moa(
    prompt: str,
    search_query: Optional[str] = None,
    limit: int = 5,
    system_prompt: Optional[str] = None,
) -> str:
    """
    Used by Method of Analysis generator.
    Performs controlled vector search for monograph chunks.
    """

    # Controlled vector search
    context_parts = []
    if search_query:
        rows = search_chunks(search_query, limit=limit)
        for row in rows:
            ch = get_chunk_by_id(row["rowid"])
            if ch:
                context_parts.append(ch["content"])

    context_text = (
        "\n\n---\n\n".join(context_parts)
        if context_parts else "(No enriched monograph context matched)"
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                f"{prompt}\n\n"
                f"REFERENCE CONTEXT:\n{context_text}"
            ),
        },
    ]

    return _call_llm(messages)



# ================================================================
# generate_sop() — SOP GENERATOR (RESTORED)
# ================================================================

def generate_sop(topic: str, extra_details: str = "") -> str:

    user_prompt = (
        f"Draft a detailed SOP for: {topic}.\n\n"
        f"Additional details: {extra_details}"
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT_SOP},
        {"role": "user", "content": user_prompt},
    ]

    return _call_llm(messages)

