"""
section_extractor.py
--------------------
Uses the section boundaries from Step 6 (section_detector) to slice
the full document text and extract the complete content of every section.

Design principles:
  - No summarisation, no truncation, no character limit.
  - Both raw and cleaned text paths are preserved.
  - Sections not found in the paper are explicitly recorded as missing.
  - The original document text is never modified.

Pipeline:
  1. Rebuild the flat line list from cleaned pages (same as section_detector).
  2. Use Step 6 boundary line_numbers to determine slices.
  3. For each section, collect all lines between its boundary and the next.
  4. Join lines with newlines — preserving all paragraph breaks.
  5. Compute stats (char_count, word_count, line_count).
  6. Compare detected sections against the canonical "expected" set to
     produce a missing_standard_sections list.

Output schema per paper:
{
    "filename":     str,
    "status":       str,
    "page_count":   int,
    "sections_found": int,
    "section_content": [
        {
            "standard_category":  str,
            "original_heading":   str,
            "numbering":          str,
            "page_number":        int,
            "confidence":         str,
            "content": {
                "text":       str,
                "char_count": int,
                "word_count": int,
                "line_count": int,
                "is_empty":   bool
            }
        }
    ],
    "missing_standard_sections": [str],
    "unmatched_headings":        [str],
    "warnings":                  [str]
}
"""

import re
from typing import List, Tuple, Dict

from utils.section_detector import (
    detect_sections,
    find_fallback_conclusion,
    find_fallback_references,
)


# ── Canonical section set ────────────────────────────────────────────────────
# Sections that a well-structured research paper is expected to contain.
# Used only to produce the "missing" list — not to reject any paper.
# Ordered roughly as they appear in a typical paper.

CANONICAL_SECTIONS = [
    "Abstract",
    "Introduction",
    "Literature Review",
    "Related Work",
    "Methodology",
    "Dataset",
    "Experimental Setup",
    "Results",
    "Discussion",
    "Conclusion",
    "References",
]

# Sections we never report as "missing" (not expected in all papers)
_OPTIONAL_SECTIONS = {
    "Background",
    "Problem Statement",
    "Research Gap",
    "Research Objectives",
    "Research Questions",
    "Motivation",
    "Contributions",
    "Data Collection",
    "Data Preprocessing",
    "Feature Extraction",
    "Algorithms",
    "Models",
    "Evaluation",
    "Results and Analysis",
    "Results and Discussion",
    "Findings",
    "Analysis",
    "Limitations",
    "Applications",
    "Future Work",
    "Acknowledgements",
    "Appendix",
}


# ── Public API ────────────────────────────────────────────────────────────────

def extract_section_content(pages: List[dict]) -> dict:
    """
    Run section detection (Step 6) then slice content for every section.
    Step 9 addition: if Conclusion or References were not detected by the
    main heading scanner, try conservative fallback detection before giving up.

    Parameters
    ----------
    pages : list of page dicts from clean_document() — each page must have
            at least one of: cleaned_text, raw_text, text

    Returns
    -------
    The output schema described in the module docstring.
    """
    warnings: List[str] = []

    # ── Step 6: detect boundaries ─────────────────────────────────────────────
    detection = detect_sections(pages)
    sections  = list(detection["sections"])        # mutable copy
    warnings.extend(detection.get("warnings", []))

    # ── Build flat line list (same logic as section_detector) ─────────────────
    flat_lines: List[Tuple[str, int]] = []     # (line_text, page_number)
    flat_lines_full: List[Tuple[str, int, int]] = []  # (text, page, global_idx)
    global_idx = 0

    for page in pages:
        if page.get("is_scanned", False):
            continue
        text = (page.get("cleaned_text")
                or page.get("raw_text")
                or page.get("text", ""))
        page_num = page.get("page_number", 0)
        for line in text.splitlines():
            flat_lines.append((line, page_num))
            flat_lines_full.append((line, page_num, global_idx))
            global_idx += 1

    total_lines = len(flat_lines)

    # ── Step 9: Fallback for Conclusion ───────────────────────────────────────
    found_cats = {s["standard_category"] for s in sections}

    if "Conclusion" not in found_cats:
        fb_idx, fb_line, fb_page = find_fallback_conclusion(flat_lines_full)
        if fb_idx is not None:
            # Insert the synthetic boundary in the correct position
            new_boundary = {
                "original_heading":  fb_line,
                "standard_category": "Conclusion",
                "page_number":       fb_page,
                "line_number":       fb_idx,
                "numbering":         "",
                "confidence":        "medium",
            }
            sections = _insert_boundary_sorted(sections, new_boundary)
            warnings.append(
                f"Conclusion not detected by main scanner — "
                f"fallback found: '{fb_line}' on page {fb_page}."
            )

    # ── Step 9: Fallback for References ───────────────────────────────────────
    # Re-check after possible Conclusion insertion
    found_cats = {s["standard_category"] for s in sections}

    if "References" not in found_cats:
        fb_idx, fb_line, fb_page = find_fallback_references(flat_lines_full)
        if fb_idx is not None:
            synthetic = fb_line == "References"   # True when no explicit heading found
            new_boundary = {
                "original_heading":  fb_line,
                "standard_category": "References",
                "page_number":       fb_page,
                "line_number":       fb_idx,
                "numbering":         "",
                "confidence":        "low" if synthetic else "medium",
            }
            sections = _insert_boundary_sorted(sections, new_boundary)
            if synthetic:
                warnings.append(
                    f"References heading not found — fallback detected a "
                    f"reference-list entry starting on page {fb_page}. "
                    f"Boundary inserted heuristically."
                )
            else:
                warnings.append(
                    f"References not detected by main scanner — "
                    f"fallback found: '{fb_line}' on page {fb_page}."
                )

    # ── Slice content for each section ────────────────────────────────────────
    section_content: List[dict] = []

    for idx, sec in enumerate(sections):
        start = sec["line_number"] + 1          # first line AFTER the heading

        # End is the line_number of the next section boundary (or end of doc)
        if idx + 1 < len(sections):
            end = sections[idx + 1]["line_number"]
        else:
            end = total_lines

        # Collect content lines for this section
        content_lines = [
            flat_lines[i][0]
            for i in range(start, min(end, total_lines))
        ]
        source_pages = sorted({
            flat_lines[i][1]
            for i in range(start, min(end, total_lines))
            if flat_lines[i][1]
        })

        content_text  = _join_content_lines(content_lines)
        char_count    = len(content_text)
        word_count    = len(content_text.split()) if content_text.strip() else 0
        line_count    = len([l for l in content_lines if l.strip()])
        is_empty      = char_count == 0

        if is_empty:
            warnings.append(
                f"Section '{sec['original_heading']}' has no body text "
                f"(empty between headings)."
            )

        section_content.append({
            "standard_category": sec["standard_category"],
            "original_heading":  sec["original_heading"],
            "numbering":         sec["numbering"],
            "page_number":       sec["page_number"],
            "end_page":          source_pages[-1] if source_pages else sec["page_number"],
            "source_pages":      source_pages or [sec["page_number"]],
            "confidence":        sec["confidence"],
            "content": {
                "text":       content_text,
                "summary":    _extractive_summary(content_text),
                "summary_method": "extractive",
                "char_count": char_count,
                "word_count": word_count,
                "line_count": line_count,
                "is_empty":   is_empty,
            }
        })

    # ── Compute missing standard sections ─────────────────────────────────────
    found_categories = {s["standard_category"] for s in sections}
    combined_coverage = {
        "Results and Discussion": {"Results", "Discussion"},
        "Results and Analysis": {"Results"},
        "Discussion and Conclusion": {"Discussion", "Conclusion"},
        "Conclusion and Future Work": {"Conclusion", "Future Work"},
        "Conclusion and Future Scope": {"Conclusion", "Future Work"},
        "Limitations and Future Work": {"Limitations", "Future Work"},
    }
    for category in tuple(found_categories):
        found_categories.update(combined_coverage.get(category, set()))
    missing = [
        cat for cat in CANONICAL_SECTIONS
        if cat not in found_categories
    ]

    return {
        "sections_found":            len(section_content),
        "section_content":           section_content,
        "missing_standard_sections": missing,
        "unmatched_headings":        detection.get("unmatched_headings", []),
        "warnings":                  warnings,
    }


# ── Internal helpers ──────────────────────────────────────────────────────────

def _join_content_lines(lines: List[str]) -> str:
    """
    Join content lines preserving paragraph structure.

    Rules:
      - Blank lines between content lines become a single blank line
        (paragraph separator).
      - Leading/trailing whitespace of the whole block is stripped.
      - No content is removed.
    """
    if not lines:
        return ""

    # Collapse runs of 3+ consecutive blank lines to 2 (same as text_cleaner)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extractive_summary(text: str) -> str:
    """Return up to two complete source sentences from this section only."""
    if not text.strip():
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    selected = [sentence.strip() for sentence in sentences if sentence.strip()][:2]
    return " ".join(selected)


def build_section_lookup(section_content: List[dict]) -> Dict[str, dict]:
    """
    Build a fast lookup dict: standard_category → section_content_entry.
    If the same standard category appears more than once (e.g. two Results
    sections), they are merged by appending their text with a separator.

    Useful for Step 8 (comparison) where we need to quickly fetch
    "give me the Methodology section of paper X".
    """
    lookup: Dict[str, dict] = {}

    for entry in section_content:
        cat = entry["standard_category"]
        if cat not in lookup:
            lookup[cat] = entry
        else:
            # Merge: append text with a visual separator
            existing = lookup[cat]
            merged_text = (
                existing["content"]["text"]
                + "\n\n--- (continued) ---\n\n"
                + entry["content"]["text"]
            )
            existing["content"]["text"]       = merged_text
            existing["content"]["char_count"] = len(merged_text)
            existing["content"]["word_count"] = len(merged_text.split())
            existing["content"]["line_count"] += entry["content"]["line_count"]
            existing["content"]["is_empty"]    = len(merged_text.strip()) == 0

    return lookup


def _insert_boundary_sorted(sections: List[dict], new_boundary: dict) -> List[dict]:
    """
    Insert a new section boundary into the sections list at the correct
    position (sorted by line_number ascending).

    If a boundary with the same standard_category already exists, the new
    one is NOT inserted (the existing detection takes precedence).
    """
    # Guard: do not insert if category already present
    for sec in sections:
        if sec["standard_category"] == new_boundary["standard_category"]:
            return sections

    # Insert in sorted order by line_number
    result = list(sections)
    result.append(new_boundary)
    result.sort(key=lambda s: s["line_number"])
    return result
