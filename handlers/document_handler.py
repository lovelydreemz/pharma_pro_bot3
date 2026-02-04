# handlers/document_handler.py

import os
from telegram import Update
from telegram.ext import CallbackContext

from config import PENDING_PDFS_FOLDER, ADMIN_IDS
from database import insert_document, get_or_create_user
from pdf_approval import save_pending_pdf
from pdf_ingest import is_scanned_pdf
from utils.gdrive_upload import download_pdf_from_link

MAX_UPLOAD_MB = 18  # Telegram upload comfort limit (before asking for Drive link)


def document_handler(update: Update, context: CallbackContext):
    """
    Handles direct PDF uploads from Telegram (when user presses 📤 Upload PDF).
    For large PDFs, it asks user to upload via Google Drive instead.
    """
    user = update.effective_user
    db_user = get_or_create_user(user.id, user.username, user.full_name)

    doc = update.message.document

    # Ignore if user is in artwork review flow
    if context.user_data.get("mode") in ("artwork_std", "artwork_new"):
        return

    # Validate PDF
    if not doc.mime_type or "pdf" not in doc.mime_type.lower():
        update.message.reply_text("⚠ Please upload a PDF file only.")
        return

    # Ensure user clicked "Upload PDF" first (bot-side mode)
    mode = context.user_data.get("mode")
    if mode != "uploadpdf":
        update.message.reply_text("Please click *📤 Upload PDF* first.", parse_mode="Markdown")
        return

    # Check file size
    file_size_mb = doc.file_size / (1024 * 1024)

    # If too large → ask for Drive link
    if file_size_mb > MAX_UPLOAD_MB:
        update.message.reply_text(
            "⚠ *File too large to upload directly.*\n\n"
            "Please upload it to Google Drive and send the *shareable link*.\n\n"
            "Steps:\n"
            "1️⃣ Upload PDF to Google Drive\n"
            "2️⃣ Right-click → Share\n"
            "3️⃣ Set *'Anyone with the link can view'* \n"
            "4️⃣ Send the link here",
            parse_mode="Markdown",
        )
        context.user_data["awaiting_drive_link"] = True
        return

    # Normal Telegram download
    update.message.reply_text("⏳ Upload detected. Processing your PDF…")

    file = doc.get_file()
    os.makedirs(PENDING_PDFS_FOLDER, exist_ok=True)

    tmp_path = os.path.join(PENDING_PDFS_FOLDER, f"tmp_{doc.file_unique_id}.pdf")
    file.download(tmp_path)

    # Save with final name (handles duplicates)
    final_path = save_pending_pdf(tmp_path, doc.file_name)

    # Insert into DB as pending
    doc_id = insert_document(
        title=doc.file_name,
        filename=os.path.basename(final_path),
        pages=0,
        uploaded_by_user_id=db_user["id"],
        status="pending",
    )

    # Detect scanned PDF
    scanned = is_scanned_pdf(final_path)

    update.message.reply_text(
        f"📄 PDF uploaded successfully!\n"
        f"🆔 *Document ID:* {doc_id}\n"
        f"🔍 Scanned: {'Yes (OCR will be used)' if scanned else 'No'}",
        parse_mode="Markdown",
    )

    # Notify all admins
    for admin_id in ADMIN_IDS:
        try:
            context.bot.send_message(
                admin_id,
                f"📥 *New Pending PDF*\n"
                f"ID: {doc_id}\n"
                f"Title: {doc.file_name}\n"
                f"Uploaded by: {db_user['id']} (chat {user.id})",
                parse_mode="Markdown",
            )
        except Exception:
            pass


def handle_drive_link(update: Update, context: CallbackContext):
    """
    Handles Google Drive / external link PDF uploads.
    Called from bot.text_message() when context.user_data['awaiting_drive_link'] is True.
    """
    from config import PENDING_PDFS_FOLDER  # already imported above, but safe
    user = update.effective_user
    text = (update.message.text or "").strip()

    if not text.lower().startswith("http"):
        update.message.reply_text("Please send a valid Google Drive or public link.")
        return

    db_user = get_or_create_user(user.id, user.username, user.full_name)

    tmp_path = os.path.join(PENDING_PDFS_FOLDER, f"drive_{user.id}.pdf")

    update.message.reply_text("⏳ Fetching file from the link...")

    ok, msg = download_pdf_from_link(text, tmp_path)
    if not ok:
        update.message.reply_text(f"❌ Failed to download: {msg}")
        return

    # Save properly (handles unique name)
    final_path = save_pending_pdf(tmp_path, f"drive_{user.id}.pdf")

    # Insert into DB as pending
    doc_id = insert_document(
        title=f"DriveUpload_{user.id}.pdf",
        filename=os.path.basename(final_path),
        pages=0,
        uploaded_by_user_id=db_user["id"],
        status="pending",
    )

    update.message.reply_text(
        f"✅ PDF downloaded & saved!\n"
        f"🆔 Document ID: *{doc_id}*",
        parse_mode="Markdown",
    )

    # notify admins
    for admin_id in ADMIN_IDS:
        try:
            context.bot.send_message(
                admin_id,
                f"📥 New PDF via Drive Link\n"
                f"ID: {doc_id}\n"
                f"User: {db_user['id']} (chat {user.id})",
                parse_mode="Markdown",
            )
        except Exception:
            pass

    # Clear waiting flag
    context.user_data["awaiting_drive_link"] = False
