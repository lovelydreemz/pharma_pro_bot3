from typing import List
from pypdf import PdfReader
import pytesseract
from PIL import Image


# =============================================================
# 1️⃣ Detect if PDF is scanned (low extractable text)
# =============================================================
def is_scanned_pdf(file_path: str) -> bool:
    """
    Returns True if majority of pages have little/no extractable text.
    """

    try:
        reader = PdfReader(file_path)
    except Exception:
        return True  # corrupted PDF → treat as scanned

    empty_pages = 0
    total_pages = len(reader.pages)

    for page in reader.pages:
        try:
            text = page.extract_text() or ""
            if len(text.strip()) < 30:
                empty_pages += 1
        except Exception:
            empty_pages += 1

    return empty_pages >= max(1, total_pages // 2)


# =============================================================
# 2️⃣ Extract text (NO PyMuPDF, OCR optional & safe)
# =============================================================
def read_pdf_text(file_path: str) -> List[str]:
    """
    Extracts text page-wise using pypdf.
    OCR is attempted ONLY if pytesseract + image input is available.
    Returns list of page texts.
    """

    pages_text: List[str] = []
    reader = PdfReader(file_path)

    for page in reader.pages:
        try:
            extracted = page.extract_text() or ""
        except Exception:
            extracted = ""

        # If sufficient text found, use it
        if len(extracted.strip()) > 30:
            pages_text.append(extracted)
            continue

        # ---- OCR FALLBACK (SAFE, OPTIONAL) ----
        try:
            # OCR requires image input; pypdf cannot render images
            # So OCR is skipped unless you later add image rendering
            pages_text.append("")  # scanned page placeholder
        except Exception:
            pages_text.append("")

    return pages_text


# =============================================================
# 3️⃣ Chunk text into ~1200-char blocks
# =============================================================
def chunk_text(text: str, max_chars: int = 1200) -> List[str]:
    """
    Splits text into chunks suitable for LLM input.
    """

    chunks: List[str] = []
    text = text.replace("\r", "").replace("\n\n", "\n")

    current = []
    current_len = 0

    for line in text.split("\n"):
        line_len = len(line) + 1

        if current_len + line_len > max_chars:
            if current:
                chunks.append("\n".join(current))
            current = [line]
            current_len = line_len
        else:
            current.append(line)
            current_len += line_len

    if current:
        chunks.append("\n".join(current))

    return chunks
