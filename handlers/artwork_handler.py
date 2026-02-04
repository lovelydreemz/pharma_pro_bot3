# ---------------------------------------------------------
# PHARMA ARTWORK REVIEW ENGINE – STD ANCHORED (B3 FINAL+)
# Font + Font Size + CMYK | Strict Diff | Audit Safe
# ---------------------------------------------------------

try:
    import fitz  # PyMuPDF
except Exception as e:
    fitz = None
    print("⚠ PyMuPDF not installed. Artwork review disabled.", e)

import difflib
import html
import numpy as np
import cv2
from PIL import Image


# ---------------------------------------------------------
# THUMBNAIL FOR VISUAL DIFFERENCE
# ---------------------------------------------------------
def _thumbnail(page, size=(300, 300)):
    pix = page.get_pixmap(alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return np.array(img.resize(size))


# ---------------------------------------------------------
# EXTRACT TEXT SPANS WITH FONT + CMYK METADATA
# ---------------------------------------------------------
def extract_text_blocks(page):
    data = page.get_text("dict")
    blocks = []

    for block in data.get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span.get("text", "")
                if not text.strip():
                    continue

                color = span.get("color")
                cmyk = None

                # PyMuPDF stores color as int or tuple
                if isinstance(color, (list, tuple)) and len(color) == 4:
                    cmyk = tuple(round(float(c), 2) for c in color)

                blocks.append({
                    "text": text,
                    "font": span.get("font", ""),
                    "size": round(span.get("size", 0), 1),
                    "cmyk": cmyk
                })

    return blocks


# ---------------------------------------------------------
# STRICT CHARACTER LEVEL DIFFERENCE
# ---------------------------------------------------------
def strict_char_diff(a, b):
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    diffs = []

    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op != "equal":
            diffs.append({
                "type": op.upper(),
                "std": a[i1:i2],
                "new": b[j1:j2]
            })
    return diffs


# ---------------------------------------------------------
# BUILD PROTECTED REFERENCE FROM STD ARTWORK
# ---------------------------------------------------------
def build_protected_reference(std_blocks):
    return [
        {
            "text": b["text"],
            "font": b["font"],
            "size": b["size"],
            "cmyk": b["cmyk"]
        }
        for b in std_blocks
    ]


# ---------------------------------------------------------
# RISK CLASSIFICATION (STD DRIVEN)
# ---------------------------------------------------------
def classify_risk(text, protected_reference):
    for ref in protected_reference:
        if ref["text"] in text or text in ref["text"]:
            return "HIGH"
    return "NORMAL"


# ---------------------------------------------------------
# COMPARE TEXT + FONT + COLOUR (STRICT)
# ---------------------------------------------------------
def compare_blocks(std_blocks, ref_blocks):
    findings = []
    max_len = max(len(std_blocks), len(ref_blocks))

    for i in range(max_len):
        std = std_blocks[i] if i < len(std_blocks) else None
        ref = ref_blocks[i] if i < len(ref_blocks) else None

        if std and not ref:
            findings.append(("TEXT_REMOVED", std["text"], std, None))
            continue

        if ref and not std:
            findings.append(("TEXT_ADDED", ref["text"], None, ref))
            continue

        diffs = strict_char_diff(std["text"], ref["text"])
        if diffs:
            findings.append(("TEXT_MODIFIED", diffs, std, ref))

        if std["font"] != ref["font"] or std["size"] != ref["size"]:
            findings.append(("FONT_CHANGE", ref["text"], std, ref))

        if std["cmyk"] != ref["cmyk"]:
            findings.append(("COLOUR_CHANGE", ref["text"], std, ref))

    return findings


# ---------------------------------------------------------
# VISUAL DIFFERENCE (NON-CALIBRATED)
# ---------------------------------------------------------
def compare_visual(std_page, ref_page):
    delta = np.mean(
        np.abs(
            _thumbnail(std_page).astype("float32") -
            _thumbnail(ref_page).astype("float32")
        )
    )

    if delta < 5:
        return "NO_VISIBLE_CHANGE", delta
    elif delta < 20:
        return "MINOR_VISUAL_CHANGE", delta
    else:
        return "SIGNIFICANT_VISUAL_CHANGE", delta


# ---------------------------------------------------------
# QR / BARCODE CHECK
# ---------------------------------------------------------
def detect_qr(page):
    pix = page.get_pixmap(alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    detector = cv2.QRCodeDetector()
    data, _, _ = detector.detectAndDecode(np.array(img))
    return data or None


# ---------------------------------------------------------
# MAIN REVIEW ENGINE
# ---------------------------------------------------------
def run_artwork_review(standard_pdf, reference_pdf):

    if not fitz:
        raise RuntimeError("Install pymupdf to use artwork review.")

    std = fitz.open(standard_pdf)
    ref = fitz.open(reference_pdf)
    std_pages = len(std)
    ref_pages = len(ref)
    pages = min(std_pages, ref_pages)

    report = []
    totals = {
        "TEXT_REMOVED": 0,
        "TEXT_ADDED": 0,
        "TEXT_MODIFIED": 0,
        "FONT_CHANGE": 0,
        "COLOUR_CHANGE": 0,
        "HIGH": 0,
        "NORMAL": 0,
    }

    for p in range(pages):
        std_blocks = extract_text_blocks(std[p])
        ref_blocks = extract_text_blocks(ref[p])

        protected_reference = build_protected_reference(std_blocks)
        findings = compare_blocks(std_blocks, ref_blocks)

        visual_flag, visual_delta = compare_visual(std[p], ref[p])
        qr_status = (
            "MATCH"
            if detect_qr(std[p]) == detect_qr(ref[p])
            else "MISMATCH"
        )

        rows = []
        for kind, detail, s, r in findings:
            if isinstance(detail, list):
                detail_text = " | ".join(
                    f"{d['type']}: '{d['std']}' → '{d['new']}'"
                    for d in detail
                )
            else:
                detail_text = detail

            risk = classify_risk(detail_text, protected_reference)

            totals[kind] += 1
            totals[risk] += 1

            rows.append(f"""
                <tr class="{risk.lower()}">
                    <td>{kind}</td>
                    <td>{html.escape(detail_text)}</td>
                    <td>{s["font"] if s else "-"} / {s["size"] if s else "-"}<br>CMYK: {s["cmyk"]}</td>
                    <td>{r["font"] if r else "-"} / {r["size"] if r else "-"}<br>CMYK: {r["cmyk"]}</td>
                    <td>{risk}</td>
                </tr>
            """)

        report.append(f"""
        <div class="page">
            <h2>PAGE {p+1}</h2>
            <p><b>Findings:</b> {len(findings)}</p>

            <table>
                <tr>
                    <th>Change Type</th>
                    <th>Detail</th>
                    <th>STD Font / Size / Colour</th>
                    <th>NEW Font / Size / Colour</th>
                    <th>Risk</th>
                </tr>
                {''.join(rows) if rows else '<tr><td colspan="5">No differences detected</td></tr>'}
            </table>

            <p><b>Visual:</b> {visual_flag} (Δ ≈ {visual_delta:.1f})</p>
            <p><b>QR / Barcode:</b> {qr_status}</p>
        </div>
        """)

    std.close()
    ref.close()

    summary_rows = "".join(
        f"<tr><td>{label}</td><td>{count}</td></tr>"
        for label, count in (
            ("Text Added", totals["TEXT_ADDED"]),
            ("Text Removed", totals["TEXT_REMOVED"]),
            ("Text Modified", totals["TEXT_MODIFIED"]),
            ("Font Changes", totals["FONT_CHANGE"]),
            ("Colour Changes", totals["COLOUR_CHANGE"]),
            ("High Risk", totals["HIGH"]),
            ("Normal Risk", totals["NORMAL"]),
        )
    )

    page_note = ""
    if std_pages != ref_pages:
        page_note = (
            f"<p class=\"warning\"><b>Note:</b> Page count mismatch. "
            f"STD has {std_pages} page(s); NEW has {ref_pages} page(s). "
            f"Compared first {pages} page(s) only.</p>"
        )

    return f"""
    <html>
    <head>
        <style>
            body {{ font-family: Arial; background:#fafafa; }}
            h1 {{ color:#003366; }}
            .page {{ background:#fff; padding:20px; margin:30px; border:1px solid #ccc; }}
            .summary {{ background:#fff; padding:20px; margin:30px; border:1px solid #a3b1c6; }}
            table {{ width:100%; border-collapse:collapse; }}
            th, td {{ border:1px solid #ccc; padding:6px; vertical-align:top; }}
            th {{ background:#eef2f7; }}
            .high {{ background:#f8d7da; }}
            .normal {{ background:#fff3cd; }}
            .warning {{ background:#fff3cd; padding:10px; border:1px solid #e0c97f; }}
        </style>
    </head>
    <body>
        <h1>PHARMA ARTWORK COMPARISON REPORT</h1>

        <p><b>Standard:</b> {html.escape(standard_pdf)}<br>
           <b>Reference:</b> {html.escape(reference_pdf)}</p>

        <p><b>Disclaimer:</b>
        System performs strict character-level text comparison, font analysis and CMYK colour comparison
        against approved STD artwork. Final review and approval must be performed by authorized QA/RA personnel.</p>

        <div class="summary">
            <h2>SUMMARY</h2>
            <p><b>Pages Compared:</b> {pages}</p>
            {page_note}
            <table>
                <tr><th>Change Category</th><th>Count</th></tr>
                {summary_rows}
            </table>
        </div>

        {''.join(report)}
    </body>
    </html>
    """
