"""
paper_structure.py
------------------
Step 8: Assembles the complete structured representation of a research paper
by combining outputs from Steps 3–7 into one unified document object.

Design principles:
  - Every field uses a consistent schema: { value, source, found, char_count, word_count }
  - Missing fields are never fabricated — found=False, value="Not found in paper"
  - No truncation of content. Long section text is preserved in full.
  - The structure is designed for frontend display AND later comparison (Step 9).

Field sources:
  - "metadata"   → extracted by metadata_extractor (Step 5)
  - "section"    → extracted by section_extractor (Step 7) via section_detector (Step 6)
  - "not_found"  → field was not available from any source
"""

from typing import List, Dict, Any, Optional

# The sentinel string used when a field is not found
NOT_FOUND_TEXT = "Not found in paper"

# ── Mapping: section standard_category → field key(s) it fills ───────────────
# Multiple categories can contribute to the same logical field.
# Listed in priority order: first match wins (unless merge is True).

_SECTION_TO_FIELD: List[tuple] = [
    # (standard_category, group, field_key, merge_if_duplicate)
    ("Abstract",           "research_info",   "abstract",           False),
    ("Introduction",       "research_info",   "introduction",       False),
    ("Background",         "research_info",   "background",         False),
    ("Literature Review",  "research_info",   "literature_review",  False),
    ("Related Work",       "research_info",   "literature_review",  True ),  # merge into same field
    ("Problem Statement",  "research_info",   "research_problem",   False),
    ("Research Gap",       "research_info",   "research_gap",       False),
    ("Research Objectives","research_info",   "objectives",         False),
    ("Research Questions", "research_info",   "research_questions", False),
    ("Motivation",         "research_info",   "motivation",         False),
    ("Contributions",      "research_info",   "contributions",      False),
    ("Methodology",        "technical_info",  "methodology",        False),
    ("Dataset",            "technical_info",  "dataset",            False),
    ("Data Collection",    "technical_info",  "data_collection",    False),
    ("Data Preprocessing", "technical_info",  "data_preprocessing", False),
    ("Feature Extraction", "technical_info",  "feature_extraction", False),
    ("Algorithms",         "technical_info",  "algorithms_models",  False),
    ("Models",             "technical_info",  "algorithms_models",  True ),  # merge
    ("Experimental Setup", "technical_info",  "experimental_setup", False),
    ("Evaluation",         "technical_info",  "evaluation_metrics", False),
    ("Results",            "results_info",    "results",            False),
    ("Results and Analysis","results_info",   "results",            True ),
    ("Results and Discussion","results_info", "results",            True ),
    ("Findings",           "results_info",    "findings",           False),
    ("Analysis",           "results_info",    "findings",           True ),
    ("Discussion",         "results_info",    "discussion",         False),
    ("Limitations",        "direction_info",  "limitations",        False),
    ("Applications",       "direction_info",  "applications",       False),
    ("Future Work",        "direction_info",  "future_work",        False),
    ("Conclusion",         "direction_info",  "conclusion",         False),
    ("References",         "references_info", "references",         False),
]


# ═════════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ═════════════════════════════════════════════════════════════════════════════

def build_paper_structure(
    filename:        str,
    page_count:      int,
    extraction_status: str,
    metadata:        dict,
    content_data:    dict,
) -> dict:
    """
    Assemble the complete structured document for one paper.

    Parameters
    ----------
    filename          : saved filename (e.g. "20260903_paper.pdf")
    page_count        : total pages from pdf_extractor
    extraction_status : "success" | "partial" | "scanned" | "error"
    metadata          : output of metadata_extractor.extract_metadata()
    content_data      : output of section_extractor.extract_section_content()

    Returns
    -------
    The structured document dict (schema described in module docstring).
    """
    all_warnings: List[str] = list(content_data.get("warnings", []))

    # ── Build section lookup: standard_category → section entry ──────────────
    section_lookup = _build_lookup(content_data.get("section_content", []))

    # ── 1. Basic Information (from metadata) ─────────────────────────────────
    basic_info = _build_basic_info(metadata)

    # ── 2–6. Content groups (from sections) ──────────────────────────────────
    research_info  = _empty_group("research_info")
    technical_info = _empty_group("technical_info")
    results_info   = _empty_group("results_info")
    direction_info = _empty_group("direction_info")
    references_info= _empty_group("references_info")

    groups = {
        "research_info":   research_info,
        "technical_info":  technical_info,
        "results_info":    results_info,
        "direction_info":  direction_info,
        "references_info": references_info,
    }

    # Fill fields from section content
    for (std_cat, group_key, field_key, merge) in _SECTION_TO_FIELD:
        if std_cat not in section_lookup:
            continue

        sec_entry = section_lookup[std_cat]
        content   = sec_entry.get("content", {})
        text      = content.get("text", "").strip()
        chars     = content.get("char_count", 0)
        words     = content.get("word_count", 0)
        is_empty  = content.get("is_empty", True)

        if is_empty or not text:
            continue

        target_group = groups[group_key]
        existing     = target_group.get(field_key)

        if existing is None:
            # Field not in this group's schema — skip (shouldn't happen)
            continue

        if not existing["found"]:
            # First hit — fill the field
            target_group[field_key] = _section_field(
                text=text,
                chars=chars,
                words=words,
                original_heading=sec_entry.get("original_heading", ""),
                confidence=sec_entry.get("confidence", "low"),
                page_number=sec_entry.get("page_number"),
                source_pages=sec_entry.get("source_pages", []),
                summary=content.get("summary", ""),
            )
        elif merge:
            # Merge mode: append with separator
            existing_text = existing["value"]
            merged        = (
                existing_text
                + f"\n\n[Also from: {sec_entry.get('original_heading', '')}]\n\n"
                + text
            )
            target_group[field_key]["value"]      = merged
            target_group[field_key]["char_count"] = len(merged)
            target_group[field_key]["word_count"] = len(merged.split())
            target_group[field_key]["source_pages"] = sorted(set(
                target_group[field_key].get("source_pages", [])
                + sec_entry.get("source_pages", [])
            ))
            target_group[field_key]["confidence"] = min(
                (target_group[field_key].get("confidence", "low"),
                 sec_entry.get("confidence", "low")),
                key={"low": 0, "medium": 1, "high": 2}.get,
            )
        # else: field already filled and no merge requested — keep first

    # ── Compute summary ───────────────────────────────────────────────────────
    all_fields   = _collect_all_fields(basic_info, groups)
    total_fields = len(all_fields)
    found_fields = sum(1 for f in all_fields if f.get("found", False))
    total_words  = sum(f.get("word_count", 0) for f in all_fields)
    total_chars  = sum(f.get("char_count", 0) for f in all_fields)
    coverage_pct = round((found_fields / total_fields * 100), 1) if total_fields else 0.0

    summary = {
        "total_fields":   total_fields,
        "found_fields":   found_fields,
        "missing_fields": total_fields - found_fields,
        "coverage_pct":   coverage_pct,
        "total_words":    total_words,
        "total_chars":    total_chars,
    }

    # ── Determine pipeline status ─────────────────────────────────────────────
    if extraction_status == "error":
        pipeline_status = "error"
    elif extraction_status == "scanned":
        pipeline_status = "scanned"   # entire PDF is image-based — no text
    elif coverage_pct >= 60:
        pipeline_status = "complete"
    else:
        pipeline_status = "partial"

    return {
        "source_file":       filename,
        "pipeline_status":   pipeline_status,
        "page_count":        page_count,
        "pipeline_warnings": all_warnings,

        "basic_info":        basic_info,
        "research_info":     research_info,
        "technical_info":    technical_info,
        "results_info":      results_info,
        "direction_info":    direction_info,
        "references_info":   references_info,

        "missing_standard_sections": content_data.get("missing_standard_sections", []),
        "unmatched_headings":        content_data.get("unmatched_headings", []),

        "summary": summary,
    }


# ═════════════════════════════════════════════════════════════════════════════
# GROUP BUILDERS
# ═════════════════════════════════════════════════════════════════════════════

def _build_basic_info(metadata: dict) -> dict:
    """Build the basic_info group from the metadata_extractor output."""

    def _meta_field(meta_key: str) -> dict:
        """Convert a metadata field into the standard field schema."""
        field = metadata.get(meta_key, {})
        if not field:
            return _not_found_field()

        raw_value  = field.get("value")
        confidence = field.get("confidence", "low")

        # Determine if the value is meaningful
        if raw_value is None:
            return _not_found_field()
        if isinstance(raw_value, str) and (
            not raw_value.strip() or raw_value == "Not found"
        ):
            return _not_found_field()
        if isinstance(raw_value, list) and len(raw_value) == 0:
            return _not_found_field()

        # For list values (authors, keywords): compute flat text for char/word count
        if isinstance(raw_value, list):
            flat = ", ".join(str(v) for v in raw_value)
        else:
            flat = str(raw_value)

        return {
            "value":      raw_value,
            "source":     "metadata",
            "found":      True,
            "confidence": confidence,
            "char_count": len(flat),
            "word_count": len(flat.split()),
        }

    return {
        "title":      _meta_field("title"),
        "authors":    _meta_field("authors"),
        "year":       _meta_field("year"),
        "doi":        _meta_field("doi"),
        "journal":    _meta_field("journal"),
        "conference": _meta_field("conference"),
        "publisher":  _meta_field("publisher"),
        "keywords":   _meta_field("keywords"),
    }


def _empty_group(group_name: str) -> dict:
    """
    Return a group dict with all fields initialised to not-found.
    Keys are determined by _SECTION_TO_FIELD entries for that group.
    """
    field_keys = sorted({
        fk for (_, gk, fk, _) in _SECTION_TO_FIELD
        if gk == group_name
    })
    return {fk: _not_found_field() for fk in field_keys}


# ═════════════════════════════════════════════════════════════════════════════
# FIELD CONSTRUCTORS
# ═════════════════════════════════════════════════════════════════════════════

def _not_found_field() -> dict:
    return {
        "value":      NOT_FOUND_TEXT,
        "source":     "not_found",
        "found":      False,
        "confidence": "low",
        "char_count": 0,
        "word_count": 0,
    }


def _section_field(
    text: str,
    chars: int,
    words: int,
    original_heading: str,
    confidence: str = "low",
    page_number: Optional[int] = None,
    source_pages: Optional[List[int]] = None,
    summary: str = "",
) -> dict:
    return {
        "value":            text,
        "source":           "section",
        "found":            True,
        "confidence":       confidence,
        "original_heading": original_heading,
        "page_number":      page_number,
        "source_pages":     source_pages or ([page_number] if page_number else []),
        "summary":          summary,
        "char_count":       chars,
        "word_count":       words,
    }


# ═════════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS
# ═════════════════════════════════════════════════════════════════════════════

def _build_lookup(section_content: List[dict]) -> Dict[str, dict]:
    """
    Build standard_category → section entry dict.
    If a category appears more than once, entries are merged (text appended).
    """
    lookup: Dict[str, dict] = {}
    for entry in section_content:
        cat = entry.get("standard_category", "")
        if not cat:
            continue
        if cat not in lookup:
            lookup[cat] = entry
        else:
            # Merge duplicate section
            existing = lookup[cat]
            add_text = entry.get("content", {}).get("text", "")
            if add_text.strip():
                existing_text = existing["content"]["text"]
                merged = (
                    existing_text
                    + "\n\n--- (continued) ---\n\n"
                    + add_text
                )
                existing["content"]["text"]       = merged
                existing["content"]["char_count"] = len(merged)
                existing["content"]["word_count"] = len(merged.split())
    return lookup


def _collect_all_fields(basic_info: dict, groups: dict) -> List[dict]:
    """Collect every field dict from basic_info and all content groups."""
    fields = list(basic_info.values())
    for group in groups.values():
        fields.extend(group.values())
    return fields
