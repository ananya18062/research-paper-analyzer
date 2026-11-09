"""
pdf_extractor.py
----------------
Primary document ingestion component.

Extraction engine: PyMuPDF (fitz) — primary
                   pdfplumber           — fallback when fitz produces sparse text

Design goals:
  - Match the Colab reference scraper exactly:
      for i, page in enumerate(doc):
          txt = page.get_text("text")
          pages.append(txt)
          full_text += f"\\n\\n===== PAGE {i+1} =====\\n\\n" + txt
  - Preserve ALL text — no truncation, no summarisation, no character limits.
  - Retain page boundaries throughout the pipeline so every piece of
    information is traceable to its source page (required for RAG citations).
  - Return consistent page dicts compatible with text_cleaner, section_detector,
    and rag_chunker downstream.
  - Never crash the caller — all errors are caught and returned as structured
    error dicts.

Per-page output schema:
    {
        "page_number":  int,   # 1-based
        "text":         str,   # full extracted text (may be raw from fitz)
        "char_count":   int,
        "is_scanned":   bool,  # True when < SCANNED_PAGE_CHAR_THRESHOLD chars
        "extractor":    str,   # "fitz" | "pdfplumber" | "none"
    }

Top-level output schema (success):
    {
        "status":             "success" | "partial" | "scanned",
        "filename":           str,
        "page_count":         int,
        "pages":              [page_dict, ...],
        "full_text":          str,   # complete text, plain concatenation
        "full_text_paged":    str,   # text with ===== PAGE N ===== boundaries
        "total_char_count":   int,
        "scanned_page_count": int,
        "warnings":           [str],
        "extractor_used":     "fitz" | "pdfplumber" | "mixed",
    }
"""

import os
import re
from typing import List

# ── Engine availability ───────────────────────────────────────────────────────
try:
    import fitz as _fitz          # PyMuPDF
    _FITZ_AVAILABLE = True
except ImportError:
    _FITZ_AVAILABLE = False

try:
    import pdfplumber as _pdfplumber
    _PDFPLUMBER_AVAILABLE = True
except ImportError:
    _PDFPLUMBER_AVAILABLE = False


# ── Thresholds ────────────────────────────────────────────────────────────────

# Pages with fewer extractable characters than this are treated as scanned/image.
SCANNED_PAGE_CHAR_THRESHOLD = 30

# When fitz extracts fewer than this many characters for the whole document,
# fall back to pdfplumber (handles some PDF encodings better).
FITZ_FALLBACK_TOTAL_THRESHOLD = 100


# ════════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ════════════════════════════════════════════════════════════════════════════

def extract_text_from_pdf(file_path: str) -> dict:
    """
    Extract all text from the PDF at *file_path*.

    Uses PyMuPDF (fitz) as the primary engine — identical logic to the
    Colab reference scraper.  Falls back to pdfplumber when fitz is
    unavailable or produces very sparse output (e.g. some older PDFs).

    Returns the output schema described in the module docstring.
    """
    filename = os.path.basename(file_path)

    if not os.path.isfile(file_path):
        return _error(filename, f"File not found on server: {filename}")

    if os.path.getsize(file_path) == 0:
        return _error(filename, "The PDF file is empty (0 bytes).")

    # ── Try PyMuPDF first ─────────────────────────────────────────────────────
    if _FITZ_AVAILABLE:
        result = _extract_with_fitz(file_path, filename)
        if result["status"] != "error":
            # If total text is suspiciously sparse, try pdfplumber as well
            if (result["total_char_count"] < FITZ_FALLBACK_TOTAL_THRESHOLD
                    and _PDFPLUMBER_AVAILABLE):
                plumber_result = _extract_with_pdfplumber(file_path, filename)
                if (plumber_result["status"] != "error"
                        and plumber_result["total_char_count"]
                        > result["total_char_count"]):
                    plumber_result["warnings"].insert(
                        0, "PyMuPDF produced sparse output; pdfplumber used instead."
                    )
                    plumber_result["extractor_used"] = "pdfplumber"
                    return plumber_result
            return result

    # ── Fall back to pdfplumber ───────────────────────────────────────────────
    if _PDFPLUMBER_AVAILABLE:
        result = _extract_with_pdfplumber(file_path, filename)
        if result["status"] != "error":
            result["warnings"].insert(
                0, "PyMuPDF not available; pdfplumber used as fallback."
            )
        return result

    return _error(filename,
        "Neither PyMuPDF nor pdfplumber is installed. "
        "Run: pip install pymupdf pdfplumber"
    )


def build_full_text(pages: List[dict], use_cleaned: bool = True) -> str:
    """
    Concatenate all pages into a single plain string (no page markers).

    use_cleaned=True  → uses cleaned_text (added by text_cleaner)
    use_cleaned=False → uses raw_text / text
    Scanned pages become a placeholder line.
    """
    key = "cleaned_text" if use_cleaned else "raw_text"
    parts = []
    for page in pages:
        text = page.get(key) or page.get("raw_text") or page.get("text", "")
        if page.get("is_scanned", False) and (use_cleaned or not text.strip()):
            parts.append(f"[Page {page['page_number']}: scanned — no text]")
        else:
            parts.append(text)
    return "\n\n".join(parts)


def build_full_text_with_boundaries(pages: List[dict],
                                    use_cleaned: bool = True) -> str:
    """
    Concatenate all pages with ===== PAGE N ===== boundary markers.

    This mirrors the Colab reference scraper output exactly:
        full_text += f"\\n\\n===== PAGE {i+1} =====\\n\\n" + txt

    Every downstream consumer can locate any piece of text to its exact
    source page by searching for the nearest preceding PAGE marker.

    use_cleaned=True  → uses cleaned_text (preferred for analysis)
    use_cleaned=False → uses raw_text / text (for archival / debugging)
    """
    key = "cleaned_text" if use_cleaned else "raw_text"
    full_text = ""
    for page in pages:
        page_num = page["page_number"]
        txt = page.get(key) or page.get("raw_text") or page.get("text", "")
        if page.get("is_scanned", False) and (use_cleaned or not txt.strip()):
            txt = f"[Page {page_num}: scanned — no extractable text]"
        full_text += f"\n\n===== PAGE {page_num} =====\n\n{txt}"
    return full_text.lstrip("\n")


# ════════════════════════════════════════════════════════════════════════════
# FITZ (PyMuPDF) ENGINE  — matches Colab reference exactly
# ════════════════════════════════════════════════════════════════════════════

def _extract_with_fitz(file_path: str, filename: str) -> dict:
    """
    Primary extraction using PyMuPDF.

    Core loop mirrors the Colab reference:
        doc = fitz.open(pdf)
        for i, page in enumerate(doc):
            txt = page.get_text("text")
            pages.append(txt)
            full_text += f"\\n\\n===== PAGE {i+1} =====\\n\\n" + txt
    """
    try:
        doc = _fitz.open(file_path)
    except Exception as exc:
        return _error(filename, f"PyMuPDF could not open file: {exc}")

    page_count    = doc.page_count
    if page_count == 0:
        doc.close()
        return _error(filename, "The PDF contains no pages.")

    pages_data    = []
    full_text_raw = ""          # plain concatenation
    full_text_paged = ""        # with ===== PAGE N ===== markers
    total_chars   = 0
    scanned_count = 0
    warnings      = []

    for i, fitz_page in enumerate(doc):
        page_num = i + 1

        # Primary extraction — identical to Colab reference
        try:
            txt = fitz_page.get_text("text")
        except Exception as exc:
            txt = ""
            warnings.append(f"Page {page_num}: fitz extraction error — {exc}")

        if txt is None:
            txt = ""

        # Normalise whitespace (same conservative rule as before)
        txt = _normalise_whitespace(txt)

        char_count = len(txt)
        is_scanned = char_count < SCANNED_PAGE_CHAR_THRESHOLD

        if is_scanned:
            scanned_count += 1
            warnings.append(
                f"Page {page_num}: appears image-only — "
                f"text extraction unavailable for this page."
            )

        total_chars += char_count

        # Build paged full_text — exactly as in Colab reference
        full_text_paged += f"\n\n===== PAGE {page_num} =====\n\n{txt}"
        full_text_raw   += ("\n\n" if full_text_raw else "") + txt

        pages_data.append({
            "page_number": page_num,
            "text":        txt,        # kept for backward compatibility
            "raw_text":    txt,        # explicit raw alias
            "char_count":  char_count,
            "is_scanned":  is_scanned,
            "extractor":   "fitz",
        })

    doc.close()

    status = _determine_status(scanned_count, page_count, warnings)

    return {
        "status":             status,
        "filename":           filename,
        "page_count":         page_count,
        "pages":              pages_data,
        "full_text":          full_text_raw.strip(),
        "full_text_paged":    full_text_paged.lstrip("\n"),
        "total_char_count":   total_chars,
        "scanned_page_count": scanned_count,
        "warnings":           warnings,
        "extractor_used":     "fitz",
    }


# ════════════════════════════════════════════════════════════════════════════
# PDFPLUMBER ENGINE  — fallback
# ════════════════════════════════════════════════════════════════════════════

def _extract_with_pdfplumber(file_path: str, filename: str) -> dict:
    """Fallback extraction using pdfplumber (unchanged logic from original)."""
    try:
        pages_data      = []
        full_text_raw   = ""
        full_text_paged = ""
        total_chars     = 0
        scanned_count   = 0
        warnings        = []

        with _pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)

            if page_count == 0:
                return _error(filename, "The PDF contains no pages.")

            for i, page in enumerate(pdf.pages):
                page_num = i + 1
                raw_text = page.extract_text()

                if raw_text is None:
                    txt        = ""
                    char_count = 0
                    is_scanned = True
                else:
                    txt        = _normalise_whitespace(raw_text)
                    char_count = len(txt)
                    is_scanned = char_count < SCANNED_PAGE_CHAR_THRESHOLD

                if is_scanned:
                    scanned_count += 1
                    warnings.append(
                        f"Page {page_num}: appears image-only — "
                        f"text extraction unavailable for this page."
                    )

                total_chars += char_count

                full_text_paged += f"\n\n===== PAGE {page_num} =====\n\n{txt}"
                full_text_raw   += ("\n\n" if full_text_raw else "") + txt

                pages_data.append({
                    "page_number": page_num,
                    "text":        txt,
                    "raw_text":    txt,
                    "char_count":  char_count,
                    "is_scanned":  is_scanned,
                    "extractor":   "pdfplumber",
                })

        status = _determine_status(scanned_count, page_count, warnings)

        return {
            "status":             status,
            "filename":           filename,
            "page_count":         page_count,
            "pages":              pages_data,
            "full_text":          full_text_raw.strip(),
            "full_text_paged":    full_text_paged.lstrip("\n"),
            "total_char_count":   total_chars,
            "scanned_page_count": scanned_count,
            "warnings":           warnings,
            "extractor_used":     "pdfplumber",
        }

    except Exception as exc:
        return _error(filename,
            f"pdfplumber extraction error: {type(exc).__name__}: {exc}")


# ════════════════════════════════════════════════════════════════════════════
# SHARED HELPERS
# ════════════════════════════════════════════════════════════════════════════

def _normalise_whitespace(text: str) -> str:
    """
    Collapse runs of 3+ consecutive newlines to exactly 2 (paragraph break).
    Strip only leading/trailing whitespace from the whole block.
    Word content is NEVER modified.
    """
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _determine_status(scanned_count: int,
                      page_count: int,
                      warnings: list) -> str:
    if scanned_count == page_count:
        warnings.insert(0,
            "This PDF appears to be entirely scanned/image-based. "
            "No text could be extracted. OCR is required."
        )
        return "scanned"
    if scanned_count > 0:
        return "partial"
    return "success"


def _error(filename: str, message: str) -> dict:
    return {"status": "error", "filename": filename, "error": message}
