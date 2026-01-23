import os
from typing import List
from pypdf import PdfReader
import fitz  # PyMuPDF
import pytesseract
from PIL import Image

# OPTIONAL: specify Tesseract path for Windows
# pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


# -------------------------------------------------------------
# 1️⃣ Detect if PDF is scanned (based on low extractable text)
# -------------------------------------------------------------
def is_scanned_pdf(file_path: str) -> bool:
    """
    Returns True if majority pages have no extractable text.
    Used to decide whether OCR is required.
    """

    try:
        reader = PdfReader(file_path)
    except Exception:
        return True  # corrupted PDF = treat as scanned

    empty = 0
    total = len(reader.pages)

    for page in reader.pages:
        try:
            txt = page.extract_text() or ""
            if len(txt.strip()) < 30:  # very small text → likely scanned
                empty += 1
        except:
            empty += 1

    # scanned if 50%+ pages have little/no text
    return empty >= max(1, total // 2)


# -------------------------------------------------------------
# 2️⃣ Page-wise extraction → OCR only if required
# -------------------------------------------------------------
def read_pdf_text(file_path: str) -> List[str]:
    """
    Extracts text from each page.
    • Tries normal extraction first.
    • Falls back to OCR for pages with little/no text.
    Returns a list of text strings per page.
    """

    pages_text = []
    reader = PdfReader(file_path)

    try:
        doc = fitz.open(file_path)
    except:
        doc = None

    for page_number, page in enumerate(reader.pages):
        try:
            extracted = page.extract_text() or ""
        except Exception:
            extracted = ""

        # If extracted text is good → use it
        if len(extracted.strip()) > 30:
            pages_text.append(extracted)
            continue

        # Otherwise OCR (scanned PDF)
        if doc:
            try:
                fitz_page = doc.load_page(page_number)
                pix = fitz_page.get_pixmap(dpi=300)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

                ocr_text = pytesseract.image_to_string(img)
                pages_text.append(ocr_text)
                continue
            except Exception:
                pass

        # fallback (empty page)
        pages_text.append("")

    return pages_text


# -------------------------------------------------------------
# 3️⃣ Chunk text into ~1200-character blocks
# -------------------------------------------------------------
def chunk_text(text: str, max_chars: int = 1200) -> List[str]:
    """
    Splits extracted text into chunks of ~1200 characters.
    """

    chunks = []
    text = text.replace("\r", "").replace("\n\n", "\n")
    current = []
    current_len = 0

    for line in text.split("\n"):
        if current_len + len(line) + 1 > max_chars:
            if current:
                chunks.append("\n".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += len(line) + 1

    if current:
        chunks.append("\n".join(current))

    return chunks
