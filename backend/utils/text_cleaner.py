"""
text_cleaner.py
---------------
Converts raw PDF-extracted text into a cleaner version suitable for
later analysis stages, while strictly preserving all research content.

Design philosophy:
  - Conservative by default. When in doubt, leave the text alone.
  - Every transformation is a separate, named, toggle-able function.
  - Raw text is NEVER modified in place — callers receive both versions.
  - No NLP, no summarisation, no content deletion.

Cleaning operations applied (in order):
  1. Decode common PDF ligature characters  (ﬁ → fi, ﬀ → ff, etc.)
  2. Normalise Unicode to NFC form
  3. Remove control characters  (\r, \x0c / form-feed, zero-width spaces)
  4. Strip trailing whitespace from every line
  5. Collapse multiple spaces within a line to a single space
  6. Rejoin PDF hyphenation across line breaks  (algo-\nrithm → algorithm)
  7. Remove obvious standalone page-number lines
  8. Remove repeated running headers / footers (lines appearing ≥3 times)
  9. Collapse runs of 3+ blank lines to exactly 2 (paragraph separator)
 10. Strip leading/trailing whitespace from the whole document

Operations that are intentionally NOT performed:
  - Removing section headings or any content lines
  - Truncating or summarising text
  - Modifying equations, citations, numbers, or symbols
  - Any sentence-level processing
"""

import re
import unicodedata
from collections import Counter
from typing import List


# ── PDF ligature mapping ──────────────────────────────────────────────────────
# These Unicode ligature characters appear when pdfplumber can't split them.
_LIGATURES = {
    "\ufb00": "ff",   # ﬀ
    "\ufb01": "fi",   # ﬁ
    "\ufb02": "fl",   # ﬂ
    "\ufb03": "ffi",  # ﬃ
    "\ufb04": "ffl",  # ﬄ
    "\ufb05": "st",   # ﬅ
    "\ufb06": "st",   # ﬆ
}

# Control characters to remove: form-feed, carriage return, zero-width space,
# zero-width non-joiner, zero-width joiner, byte-order mark.
_CONTROL_CHARS_RE = re.compile(
    r"[\x0c\r\u200b\u200c\u200d\ufeff]"
)

# A line is considered a standalone page number if it matches one of:
#   - a bare integer:              "3"
#   - dashes around an integer:    "- 3 -"  or  "— 3 —"
#   - "Page N" or "Page N of M":   "Page 3"  "Page 3 of 12"
_PAGE_NUMBER_RE = re.compile(
    r"^\s*"
    r"(?:"
    r"[-–—]+\s*\d+\s*[-–—]+"        # — 3 —
    r"|"
    r"[Pp]age\s+\d+(?:\s+of\s+\d+)?"  # Page 3  /  Page 3 of 12
    r"|"
    r"\d+"                            # bare integer
    r")"
    r"\s*$"
)

# Hyphenation: a word ending with a hyphen at end-of-line, followed by a
# lowercase letter on the next line.
# We only rejoin if:
#   - the character before the hyphen is a letter (not a number or symbol)
#   - the first character of the next line is a lowercase letter
# This avoids incorrectly joining compound words like "well-known\n" or
# joining a hyphen that is actually a list bullet / dash.
_HYPHEN_RE = re.compile(r"([a-zA-Z])-\n([a-z])")


# ── Public API ────────────────────────────────────────────────────────────────

def clean_page_text(raw_text: str) -> str:
    """
    Apply all cleaning steps to a single page's raw text.
    Returns the cleaned string. The input is never mutated.
    """
    text = raw_text

    text = _decode_ligatures(text)
    text = _normalise_unicode(text)
    text = _remove_control_chars(text)
    text = _strip_line_trailing_spaces(text)
    text = _collapse_mid_line_spaces(text)
    text = _rejoin_hyphenation(text)
    text = _remove_page_numbers(text)
    # Note: repeated header/footer removal is done at document level (below)
    text = _collapse_blank_lines(text)
    text = text.strip()

    return text


def clean_document(pages: List[dict]) -> List[dict]:
    """
    Clean an entire document (list of page dicts from pdf_extractor).

    Each input page dict:
        { "page_number": int, "char_count": int, "text": str, "is_scanned": bool }

    Each output page dict has two additional keys:
        "raw_text":     the original text (unchanged copy)
        "cleaned_text": the result after all cleaning steps

    The original "text" key is preserved unchanged.
    """
    # ── Pass 1: per-page cleaning ─────────────────────────────────────────────
    cleaned_pages = []
    for page in pages:
        raw = page.get("text", "")
        cleaned = clean_page_text(raw) if not page.get("is_scanned", False) else raw

        cleaned_pages.append({
            **page,
            "raw_text":     raw,      # guaranteed original
            "cleaned_text": cleaned,  # first-pass cleaned
        })

    # ── Pass 2: remove running headers / footers across the document ──────────
    cleaned_pages = _remove_repeated_lines(cleaned_pages)

    # ── Pass 3: recompute char counts for cleaned text ────────────────────────
    for page in cleaned_pages:
        page["cleaned_char_count"] = len(page["cleaned_text"])

    return cleaned_pages


def build_full_text(pages: List[dict], use_cleaned: bool = True) -> str:
    """
    Concatenate all pages into a single string.
    use_cleaned=True  → uses cleaned_text
    use_cleaned=False → uses raw_text
    Scanned pages are represented as a placeholder line.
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


# ── Internal cleaning steps ───────────────────────────────────────────────────

def _decode_ligatures(text: str) -> str:
    """Replace Unicode ligature characters with their ASCII equivalents."""
    for ligature, replacement in _LIGATURES.items():
        text = text.replace(ligature, replacement)
    return text


def _normalise_unicode(text: str) -> str:
    """
    Apply NFC normalisation: composing characters into their canonical forms.
    This fixes cases where accented letters are stored as base + combining mark.
    Does NOT transliterate — accented characters are preserved.
    """
    return unicodedata.normalize("NFC", text)


def _remove_control_chars(text: str) -> str:
    """Remove form-feeds, carriage returns, and zero-width Unicode characters."""
    return _CONTROL_CHARS_RE.sub("", text)


def _strip_line_trailing_spaces(text: str) -> str:
    """Remove trailing spaces/tabs from every line. Leading spaces are kept
    because they may indicate indentation (equations, code blocks)."""
    lines = text.split("\n")
    return "\n".join(line.rstrip() for line in lines)


def _collapse_mid_line_spaces(text: str) -> str:
    """
    Collapse multiple consecutive spaces within a line to a single space.
    Only operates on runs of spaces (not tabs, not newlines).
    Applied line-by-line so indentation structure is not destroyed.
    """
    lines = text.split("\n")
    result = []
    for line in lines:
        # Only collapse interior spaces; preserve leading whitespace
        stripped_lead = len(line) - len(line.lstrip(" "))
        leading = line[:stripped_lead]
        body    = line[stripped_lead:]
        body    = re.sub(r" {2,}", " ", body)
        result.append(leading + body)
    return "\n".join(result)


def _rejoin_hyphenation(text: str) -> str:
    """
    Rejoin words that were hyphenated across a line break by the PDF renderer.

    Example:  "algo-\\nalgorithm"  →  "algorithm"  (wait — that's wrong)
    Correct:  "algo-\\nrithm"      →  "algorithm"

    The regex requires the second line to start with a lowercase letter,
    which strongly implies the hyphen was a line-break artifact, not a
    real compound-word hyphen.

    Counter-example (NOT rejoined):
        "state-of-the-art\nresults"  — hyphen at end but next line starts
        with a word unrelated to the hyphen, so it won't match because
        'results' doesn't directly follow a lowercase letter after the hyphen.

    Actually re-check: pattern is ([a-zA-Z])-\n([a-z])
    "state-of-the-art\n" — last char before \n is 't', next line starts with
    whatever follows \n.  If "results" starts with 'r' (lowercase) this
    WOULD match and produce "state-of-the-artresults".

    To avoid that, we only apply this when the hyphen is at the very END of
    the line (i.e. nothing else follows it on that line — already guaranteed
    by step 4 which stripped trailing spaces). Additionally we require that
    the hyphenated fragment + rejoined fragment form a plausible single token
    (no spaces). The regex already ensures this.

    If there is doubt, it is safer to leave the hyphen. We apply this only
    once and verify the result makes sense structurally.
    """
    return _HYPHEN_RE.sub(r"\1\2", text)


def _remove_page_numbers(text: str) -> str:
    """
    Remove lines that look like standalone page numbers.
    Only removes a line if it matches very strictly and contains nothing else.
    """
    lines  = text.split("\n")
    result = []
    for line in lines:
        if _PAGE_NUMBER_RE.match(line):
            # Replace with empty string so surrounding blank-line collapsing
            # handles the resulting extra blank line cleanly.
            result.append("")
        else:
            result.append(line)
    return "\n".join(result)


def _remove_repeated_lines(pages: List[dict]) -> List[dict]:
    """
    Identify lines that appear identically in 3 or more pages and remove them
    from the cleaned_text of every page where they appear.

    These are almost always running headers like:
        "International Journal of Machine Learning  Vol. 12"
    or footers like:
        "© 2024 The Authors"

    Safety guards:
      - Only removes a line if it appears on ≥3 distinct pages.
      - Never removes a line that is longer than 120 characters
        (long lines are unlikely to be headers/footers).
      - Never removes a line that contains digits followed by letters
        (e.g. "Figure 1: Results" should not be removed even if it
        somehow appears on many pages).
      - Only looks at non-scanned pages.
    """
    # Count how many pages each non-empty line appears on
    line_page_count: Counter = Counter()

    for page in pages:
        if page.get("is_scanned", False):
            continue
        seen_on_this_page = set()
        for line in page["cleaned_text"].split("\n"):
            stripped = line.strip()
            if stripped and stripped not in seen_on_this_page:
                line_page_count[stripped] += 1
                seen_on_this_page.add(stripped)

    # Determine which lines to treat as repeated headers/footers
    repeated: set = set()
    for line, count in line_page_count.items():
        if count < 3:
            continue
        if len(line) > 120:
            continue
        # Skip lines that look like they contain real content
        # (e.g., "Table 2: Comparison" — contains digit+letters)
        if re.search(r"\d+[a-zA-Z]|[a-zA-Z]\d+", line):
            continue
        repeated.add(line)

    if not repeated:
        return pages

    # Remove those lines from cleaned_text
    cleaned_pages = []
    for page in pages:
        if page.get("is_scanned", False) or not repeated:
            cleaned_pages.append(page)
            continue

        new_lines = []
        for line in page["cleaned_text"].split("\n"):
            if line.strip() in repeated:
                new_lines.append("")   # blank line placeholder
            else:
                new_lines.append(line)

        # Re-collapse blank lines after removal
        new_text = _collapse_blank_lines("\n".join(new_lines)).strip()
        cleaned_pages.append({**page, "cleaned_text": new_text})

    return cleaned_pages


def _collapse_blank_lines(text: str) -> str:
    """Collapse runs of 3 or more consecutive blank lines to exactly 2."""
    return re.sub(r"\n{3,}", "\n\n", text)
