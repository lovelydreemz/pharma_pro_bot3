# offline_ingest.py
"""
Offline ingestion tool for monographs:
- Extracts text from PDF/HTML
- Heuristically classifies as API/Finished
- Chunks text and stores into DB (monograph_texts + monograph_chunks)
- Optionally computes embeddings (if configured in config.py)
"""
import os
import sys
import time
import logging
from pathlib import Path

from database import init_db, add_monograph_text, add_monograph_chunk, add_monograph_embedding, auto_categorize_monograph
import database
from config import LLM_API_BASE, LLM_API_KEY, EMBEDDING_MODEL, EMBEDDING_TIMEOUT

# Text extraction libs
try:
    import pdfplumber
except Exception:
    pdfplumber = None

try:
    from bs4 import BeautifulSoup
except Exception:
    BeautifulSoup = None

# OCR libs optional
try:
    import pytesseract
    from pdf2image import convert_from_path
    OCR_AVAILABLE = True
except Exception:
    OCR_AVAILABLE = False

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("offline_ingest")


def extract_text_from_pdf(path):
    text = ""
    if pdfplumber:
        try:
            with pdfplumber.open(path) as pdf:
                for p in pdf.pages:
                    t = p.extract_text()
                    if t:
                        text += t + "\n"
        except Exception as e:
            logger.warning("pdfplumber failed for %s: %s", path, e)
    # If text small and OCR available, try OCR
    if (not text or len(text.strip()) < 200) and OCR_AVAILABLE:
        try:
            pages = convert_from_path(path, 300)
            for pg in pages:
                text += pytesseract.image_to_string(pg) + "\n"
        except Exception as e:
            logger.warning("OCR failed for %s: %s", path, e)
    return text.strip()


def extract_text_from_html(path):
    if not BeautifulSoup:
        return ""
    try:
        html = open(path, "r", encoding="utf-8", errors="ignore").read()
        soup = BeautifulSoup(html, "html.parser")
        return soup.get_text("\n")
    except Exception as e:
        logger.warning("HTML parse failed for %s: %s", path, e)
        return ""


def chunk_text_local(text, chunk_size=1200, overlap=200):
    if not text:
        return []
    text = text.replace("\r", "")
    n = len(text)
    start = 0
    idx = 0
    chunks = []
    while start < n:
        end = min(start + chunk_size, n)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append((idx, chunk))
            idx += 1
        if end == n:
            break
        start = end - overlap
        if start < 0:
            start = 0
    return chunks


def ingest_file(filepath, source="Other", do_embeddings=True):
    p = Path(filepath)
    if not p.exists():
        logger.warning("File not found: %s", filepath)
        return None

    ext = p.suffix.lower().lstrip(".")
    name = p.stem
    logger.info("Processing: %s", filepath)

    # Extract text
    content = ""
    if ext == "pdf":
        content = extract_text_from_pdf(str(p))
    elif ext in ("html", "htm"):
        content = extract_text_from_html(str(p))
    elif ext in ("txt",):
        try:
            content = open(p, "r", encoding="utf-8", errors="ignore").read()
        except Exception:
            content = ""
    else:
        # unknown file type — skip
        logger.info("Skipping unsupported file type: %s", filepath)
        return None

    monotype = auto_categorize_monograph(content, name)

    # Try to find a monograph record by title (best-effort). If none, create a placeholder monograph
    # We will not touch existing monographs table here (safe). Instead we store text into monograph_texts with monograph_id NULL.
    # If you want to link to an existing monograph row, extend this logic.
    monograph_id = None

    # Save raw text entry (monograph_texts)
    tid = add_monograph_text(monograph_id, content, monotype, source, str(p))
    logger.info("Stored monograph_text id=%s (type=%s)", tid, monotype)

    # Chunk and store
    chunks = chunk_text_local(content or name or "", chunk_size=1200, overlap=200)
    logger.info("Creating %d chunks", len(chunks))
    for idx, chunk in chunks:
        cid = add_monograph_chunk(tid, idx, chunk)
        # compute embedding
        if do_embeddings and EMBEDDING_MODEL and LLM_API_BASE and LLM_API_KEY:
            try:
                # use database.get_embedding to call configured embedding endpoint
                emb = database.get_embedding(chunk)
                if emb:
                    add_monograph_embedding(cid, emb)
            except Exception:
                logger.exception("Embedding failed for chunk %s", cid)
        time.sleep(0.01)

    return tid


def ingest_folder(folder_path, source="Other", do_embeddings=True):
    p = Path(folder_path)
    if not p.exists():
        logger.error("Folder not found: %s", folder_path)
        return
    files = list(p.rglob("*.*"))
    logger.info("Found %d files", len(files))
    for f in files:
        if f.suffix.lower() not in [".pdf", ".html", ".htm", ".txt"]:
            continue
        try:
            ingest_file(str(f), source=source, do_embeddings=do_embeddings)
        except Exception:
            logger.exception("Failed ingesting %s", f)


if __name__ == "__main__":
    init_db()
    print("Offline ingest tool")
    folder = input("Folder path (e.g. C:\\Monographs\\IP): ").strip('"')
    src = input("Source (IP/BP/USP/EP/Other): ").strip() or "Other"
    emb_choice = input("Generate embeddings? (Y/n): ").strip().lower() or "y"
    do_emb = emb_choice in ("y", "yes", "")
    ingest_folder(folder, source=src, do_embeddings=do_emb)
    print("Done.")
