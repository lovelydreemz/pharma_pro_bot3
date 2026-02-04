# handlers/artwork_review_flow.py

import os
import uuid

from PIL import Image
from config import ARTWORK_UPLOADS_FOLDER
from handlers.artwork_handler import run_artwork_review

ALLOWED_MIME_PREFIXES = ("application/pdf", "image/")


def _extract_upload(update):
    message = update.message

    if message.document:
        doc = message.document
        if not doc.mime_type or not doc.mime_type.lower().startswith(ALLOWED_MIME_PREFIXES):
            return None, "⚠ Please upload a PDF or image file."
        return doc, None

    if message.photo:
        return message.photo[-1], None

    return None, "⚠ Please upload a PDF or image file."


def _download_file(file_obj, file_unique_id, extension):
    file = file_obj.get_file()
    filename = f"{file_unique_id}{extension}"
    path = os.path.join(ARTWORK_UPLOADS_FOLDER, filename)
    file.download(path)
    return path


def _file_extension_from_doc(doc):
    if doc.file_name and "." in doc.file_name:
        return os.path.splitext(doc.file_name)[1].lower()
    if doc.mime_type and "pdf" in doc.mime_type.lower():
        return ".pdf"
    if doc.mime_type and "png" in doc.mime_type.lower():
        return ".png"
    return ".jpg"


def _ensure_pdf(path):
    if path.lower().endswith(".pdf"):
        return path

    pdf_path = f"{os.path.splitext(path)[0]}.pdf"
    with Image.open(path) as img:
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.save(pdf_path, "PDF")
    return pdf_path


def handle_artwork_review_upload(update, context):
    mode = context.user_data.get("mode")
    if mode not in ("artwork_std", "artwork_new"):
        return False

    upload, error = _extract_upload(update)
    if error:
        update.message.reply_text(error)
        return True

    if getattr(upload, "file_name", None):
        extension = _file_extension_from_doc(upload)
        unique_id = upload.file_unique_id
    else:
        extension = ".jpg"
        unique_id = upload.file_unique_id

    local_path = _download_file(upload, unique_id, extension)
    pdf_path = _ensure_pdf(local_path)

    if mode == "artwork_std":
        context.user_data["artwork_std_path"] = pdf_path
        context.user_data["mode"] = "artwork_new"
        update.message.reply_text(
            "✅ Standard artwork received.\n"
            "Now upload the *NEW* artwork (PDF or image).",
            parse_mode="Markdown",
        )
        return True

    std_path = context.user_data.get("artwork_std_path")
    if not std_path:
        context.user_data["mode"] = "artwork_std"
        update.message.reply_text(
            "⚠ Standard artwork missing. Please upload the standard artwork first."
        )
        return True

    try:
        report_html = run_artwork_review(std_path, pdf_path)
    except Exception as exc:
        update.message.reply_text(f"❌ Artwork review failed: {exc}")
        context.user_data.clear()
        return True

    report_name = f"artwork_report_{uuid.uuid4().hex}.html"
    report_path = os.path.join(ARTWORK_UPLOADS_FOLDER, report_name)
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write(report_html)

    with open(report_path, "rb") as handle:
        update.message.reply_document(
            document=handle,
            filename="artwork_comparison_report.html",
            caption="🧾 Artwork comparison report generated.",
        )

    context.user_data.clear()
    update.message.reply_text(
        "What would you like to do next?",
        reply_markup=context.bot_data.get("MAIN_MENU_KB"),
    )
    return True
