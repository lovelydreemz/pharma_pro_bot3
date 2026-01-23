# utils/gdrive_upload.py

import os
import re
import requests

from config import PENDING_PDFS_FOLDER


def _normalize_drive_link(url: str) -> str:
    """
    Convert common Google Drive share links to a direct-download URL.
    Handles:
      - https://drive.google.com/file/d/<ID>/view?usp=sharing
      - https://drive.google.com/open?id=<ID>
      - https://drive.google.com/uc?export=download&id=<ID>
    """
    if "drive.google.com" not in url:
        return url  # not a Drive URL

    # /file/d/<ID>/...
    m = re.search(r"/file/d/([^/]+)/", url)
    if m:
        file_id = m.group(1)
        return f"https://drive.google.com/uc?export=download&id={file_id}"

    # open?id=<ID>
    m = re.search(r"[?&]id=([^&]+)", url)
    if m:
        file_id = m.group(1)
        return f"https://drive.google.com/uc?export=download&id={file_id}"

    # already some uc? link, just return
    return url


def download_pdf_from_link(url: str, dest_path: str):
    """
    Download a PDF from a public HTTP / Google Drive link to dest_path.
    Returns (ok: bool, message: str)
    """
    try:
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)

        url = _normalize_drive_link(url)

        resp = requests.get(url, stream=True, timeout=60)
        resp.raise_for_status()

        # Basic content-type check (not strict)
        ctype = resp.headers.get("content-type", "").lower()
        if "pdf" not in ctype and not url.lower().endswith(".pdf"):
            # Still download but warn in message
            warn = " (warning: content-type is not PDF)"
        else:
            warn = ""

        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)

        return True, "Downloaded successfully" + warn
    except Exception as e:
        return False, str(e)
