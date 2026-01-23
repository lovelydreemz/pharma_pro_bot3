import os
from typing import Tuple
from config import PENDING_PDFS_FOLDER, BOOKS_FOLDER
from database import insert_document, update_document_status, add_document_chunk, get_document
from pdf_ingest import read_pdf_text, chunk_text


def save_pending_pdf(file_path: str, original_filename: str) -> str:
    os.makedirs(PENDING_PDFS_FOLDER, exist_ok=True)
    dest_path = os.path.join(PENDING_PDFS_FOLDER, original_filename)

    # Avoid overwriting existing pending PDF
    if os.path.exists(dest_path):
        base, ext = os.path.splitext(original_filename)
        dest_path = os.path.join(PENDING_PDFS_FOLDER, f"{base}_1{ext}")

    os.replace(file_path, dest_path)
    return dest_path


def approve_pending_pdf(doc_id: int, admin_user_id: int) -> Tuple[bool, str]:
    """
    Approves a pending PDF → moves to books/ → extracts text → chunks → stores in DB.
    """
    doc = get_document(doc_id)
    if not doc:
        return False, "Document not found."

    pending_path = os.path.join(PENDING_PDFS_FOLDER, doc["filename"])
    if not os.path.exists(pending_path):
        return False, "Pending PDF file not found on server."

    # Move to approved folder
    os.makedirs(BOOKS_FOLDER, exist_ok=True)
    approved_path = os.path.join(BOOKS_FOLDER, doc["filename"])
    os.replace(pending_path, approved_path)

    # Extract text (with auto OCR fallback)
    pages_text = read_pdf_text(approved_path)
    combined = "\n".join(pages_text)

    # Chunk into manageable segments
    chunks = chunk_text(combined)

    # Store chunks in DB
    for idx, chunk in enumerate(chunks):
        tokens = len(chunk.split())
        add_document_chunk(doc["id"], idx, chunk, tokens)

    # Update status
    update_document_status(doc["id"], "approved", admin_user_id)

    return True, f"Document {doc_id} approved with {len(chunks)} chunks."
