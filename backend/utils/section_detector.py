"""
section_detector.py
-------------------
Identifies logical sections present in a research paper by scanning
the full document text line by line.

Design goals:
  - Preserve the ORIGINAL heading text exactly as it appears in the PDF.
  - Map it to a STANDARD CATEGORY for later comparison across papers.
  - Handle all common numbering styles:
      1.  /  1.2  /  III.  /  Section 3:  /  no number at all
  - Handle all capitalisation styles:
      Introduction / INTRODUCTION / introduction / Introduction:
  - Never extract section body content — detect WHERE sections begin only.
  - Be conservative: a false negative (missing a heading) is preferable to
    a false positive (flagging a body sentence as a heading).

Output schema:
{
    "sections_found":     int,
    "sections": [
        {
            "original_heading":   str,   # exact line from the PDF
            "standard_category":  str,   # normalised standard name
            "page_number":        int,   # 1-based
            "line_number":        int,   # 0-based position in full flat text
            "numbering":          str,   # e.g. "3.2" or "III" or ""
            "confidence":         str    # "high" | "medium" | "low"
        }
    ],
    "unmatched_headings": [str],         # heading-like lines with no category match
    "warnings":           [str]
}
"""

import re
from typing import List, Tuple, Optional


# ═════════════════════════════════════════════════════════════════════════════
# CATEGORY ALIAS MAP
# Keys   : lowercase normalised aliases (all variations)
# Values : standard category name (used consistently across papers)
# ═════════════════════════════════════════════════════════════════════════════

_CATEGORY_MAP: dict[str, str] = {
    # ── Abstract ────────────────────────────────────────────────────────────
    "abstract":                          "Abstract",
    "summary":                           "Abstract",
    "executive summary":                 "Abstract",

    # ── Introduction ────────────────────────────────────────────────────────
    "introduction":                      "Introduction",
    "overview":                          "Introduction",
    "paper overview":                    "Introduction",

    # ── Background ──────────────────────────────────────────────────────────
    "background":                        "Background",
    "background and motivation":         "Background",
    "background knowledge":              "Background",
    "preliminaries":                     "Background",
    "preliminary":                       "Background",
    "theoretical background":            "Background",
    "theoretical framework":             "Background",
    "foundations":                       "Background",
    "fundamental concepts":              "Background",
    "basic concepts":                    "Background",
    "prior knowledge":                   "Background",

    # ── Literature Review / Related Work ────────────────────────────────────
    "literature review":                 "Literature Review",
    "review of literature":              "Literature Review",
    "literature survey":                 "Literature Review",
    "survey of literature":              "Literature Review",
    "review of related work":            "Literature Review",
    "related work":                      "Related Work",
    "related works":                     "Related Work",
    "prior work":                        "Related Work",
    "previous work":                     "Related Work",
    "existing work":                     "Related Work",
    "state of the art":                  "Related Work",
    "state-of-the-art":                  "Related Work",

    # ── Research Problem / Gap / Motivation ─────────────────────────────────
    "research problem":                  "Problem Statement",
    "problem statement":                 "Problem Statement",
    "problem definition":                "Problem Statement",
    "problem formulation":               "Problem Statement",
    "problem description":               "Problem Statement",
    "statement of the problem":          "Problem Statement",
    "research gap":                      "Research Gap",
    "gap analysis":                      "Research Gap",
    "identified gaps":                   "Research Gap",
    "gaps in literature":                "Research Gap",
    "research motivation":               "Motivation",
    "motivation":                        "Motivation",
    "motivation and problem statement":  "Motivation",
    "research objectives":               "Research Objectives",
    "objectives":                        "Research Objectives",
    "research goals":                    "Research Objectives",
    "goals and objectives":              "Research Objectives",
    "aim":                               "Research Objectives",
    "aims":                              "Research Objectives",
    "aims and objectives":               "Research Objectives",
    "purpose":                           "Research Objectives",
    "research purpose":                  "Research Objectives",
    "research questions":                "Research Questions",
    "research questions and hypotheses": "Research Questions",
    "hypotheses":                        "Research Questions",
    "research hypothesis":               "Research Questions",
    "contributions":                     "Contributions",
    "research contributions":            "Contributions",
    "our contributions":                 "Contributions",
    "main contributions":                "Contributions",
    "key contributions":                 "Contributions",
    "paper contributions":               "Contributions",
    "novelty":                           "Contributions",

    # ── Methodology ─────────────────────────────────────────────────────────
    "methodology":                       "Methodology",
    "methods":                           "Methodology",
    "method":                            "Methodology",
    "proposed method":                   "Methodology",
    "proposed methodology":              "Methodology",
    "proposed approach":                 "Methodology",
    "proposed framework":                "Methodology",
    "proposed model":                    "Methodology",
    "proposed system":                   "Methodology",
    "proposed algorithm":                "Methodology",
    "our method":                        "Methodology",
    "our approach":                      "Methodology",
    "our framework":                     "Methodology",
    "materials and methods":             "Methodology",
    "materials & methods":               "Methodology",
    "research methodology":              "Methodology",
    "research design":                   "Methodology",
    "system design":                     "Methodology",
    "system architecture":               "Methodology",
    "approach":                          "Methodology",
    "framework":                         "Methodology",
    "technical approach":                "Methodology",
    "fundamentals":                      "Background",
    "fundamentals of ml":                "Background",
    "fundamentals of machine learning":  "Background",
    "fundamentals of deep learning":     "Background",
    "machine learning fundamentals":    "Background",
    "technical background":              "Background",
    "supervised learning":               "Background",
    "unsupervised learning":             "Background",
    "reinforcement learning":            "Background",
    "deep learning":                     "Background",
    "machine learning":                  "Background",
    "approaches":                        "Background",

    # ── Data ────────────────────────────────────────────────────────────────
    "dataset":                           "Dataset",
    "datasets":                          "Dataset",
    "data":                              "Dataset",
    "data description":                  "Dataset",
    "data overview":                     "Dataset",
    "data and methods":                  "Dataset",
    "study data":                        "Dataset",
    "data collection":                   "Data Collection",
    "data gathering":                    "Data Collection",
    "data sources":                      "Data Collection",
    "data acquisition":                  "Data Collection",
    "data preprocessing":                "Data Preprocessing",
    "data pre-processing":               "Data Preprocessing",
    "data preparation":                  "Data Preprocessing",
    "data cleaning":                     "Data Preprocessing",
    "preprocessing":                     "Data Preprocessing",
    "pre-processing":                    "Data Preprocessing",
    "data processing":                   "Data Preprocessing",
    "feature extraction":                "Feature Extraction",
    "feature engineering":               "Feature Extraction",
    "feature selection":                 "Feature Extraction",
    "features":                          "Feature Extraction",

    # ── Algorithms / Models ─────────────────────────────────────────────────
    "algorithms":                        "Algorithms",
    "algorithm":                         "Algorithms",
    "models":                            "Models",
    "baseline":                          "Models",
    "baselines":                         "Models",
    "baseline models":                   "Models",
    "comparative models":                "Models",
    "machine learning models":           "Models",
    "deep learning models":              "Models",
    "neural networks":                   "Models",
    "classifiers":                       "Models",
    "model selection":                   "Models",
    "model comparison":                  "Models",

    # ── Experimental Setup ──────────────────────────────────────────────────
    "experimental setup":                "Experimental Setup",
    "experimental settings":             "Experimental Setup",
    "experimental design":               "Experimental Setup",
    "experiment setup":                  "Experimental Setup",
    "experiments":                       "Experimental Setup",
    "experiment":                        "Experimental Setup",
    "implementation details":            "Experimental Setup",
    "implementation":                    "Experimental Setup",
    "setup":                             "Experimental Setup",
    "experimental configuration":        "Experimental Setup",
    "simulation setup":                  "Experimental Setup",
    "training setup":                    "Experimental Setup",
    "test setup":                        "Experimental Setup",

    # ── Evaluation ──────────────────────────────────────────────────────────
    "evaluation":                        "Evaluation",
    "evaluation metrics":                "Evaluation",
    "performance metrics":               "Evaluation",
    "metrics":                           "Evaluation",
    "performance evaluation":            "Evaluation",
    "benchmarks":                        "Evaluation",
    "benchmark":                         "Evaluation",
    "performance analysis":              "Evaluation",
    "comparative evaluation":            "Evaluation",
    "comparative analysis":              "Evaluation",
    "quantitative evaluation":           "Evaluation",
    "qualitative evaluation":            "Evaluation",
    "model evaluation":                  "Evaluation",
    "system evaluation":                 "Evaluation",

    # ── Results ─────────────────────────────────────────────────────────────
    "results":                           "Results",
    "results and analysis":              "Results and Analysis",
    "results and discussion":            "Results and Discussion",
    "result":                            "Results",
    "experimental results":              "Results",
    "findings":                          "Findings",
    "key findings":                      "Findings",
    "analysis":                          "Analysis",
    "quantitative results":              "Results",
    "qualitative results":               "Results",
    "performance results":               "Results",
    "empirical results":                 "Results",
    "numerical results":                 "Results",
    "comparison of results":             "Results",
    "observed results":                  "Results",

    # ── Discussion ──────────────────────────────────────────────────────────
    "discussion":                        "Discussion",
    "discussion and analysis":           "Discussion",
    "discussion and findings":           "Discussion",
    "discussion and implications":       "Discussion",
    "discussion of results":             "Discussion",
    "interpretation":                    "Discussion",
    "interpretation of results":         "Discussion",
    "implications":                      "Discussion",

    # ── Limitations ─────────────────────────────────────────────────────────
    "limitations":                       "Limitations",
    "limitations and future work":       "Limitations",
    "limitations of the study":          "Limitations",
    "threats to validity":               "Limitations",
    "challenges and limitations":        "Limitations",
    "limitations caveats and drawbacks": "Limitations",
    "limitations, caveats, and drawbacks": "Limitations",
    "limitations and challenges":        "Limitations",
    "constraints":                       "Limitations",
    "drawbacks":                         "Limitations",

    # ── Applications ────────────────────────────────────────────────────────
    "applications":                      "Applications",
    "application":                       "Applications",
    "use cases":                         "Applications",
    "use case":                          "Applications",
    "practical applications":            "Applications",
    "real-world applications":           "Applications",
    "industry applications":             "Applications",
    "domain applications":               "Applications",

    # ── Future Work ─────────────────────────────────────────────────────────
    "future work":                       "Future Work",
    "future research":                   "Future Work",
    "future directions":                 "Future Work",
    "open problems":                     "Future Work",
    "open issues":                       "Future Work",
    "future prospects":                  "Future Work",
    "future scope":                      "Future Work",
    "scope for future work":             "Future Work",
    "future research directions":        "Future Work",
    "recommendations for future":        "Future Work",
    "directions for future research":    "Future Work",

    # ── Conclusion ──────────────────────────────────────────────────────────
    "conclusion":                        "Conclusion",
    "conclusions":                       "Conclusion",
    "concluding remarks":                "Conclusion",
    "concluding observations":           "Conclusion",
    "concluding notes":                  "Conclusion",
    "final remarks":                     "Conclusion",
    "final observations":                "Conclusion",
    "closing remarks":                   "Conclusion",
    "conclusion and future work":        "Conclusion",
    "conclusion and future research":    "Conclusion",
    "conclusion and future directions":  "Conclusion",
    "conclusions and future work":       "Conclusion",
    "conclusions and future directions": "Conclusion",
    "conclusions and future research":   "Conclusion",
    "summary and conclusion":            "Conclusion",
    "summary and conclusions":           "Conclusion",
    "summary and future work":           "Conclusion",
    "overall conclusion":                "Conclusion",
    "general conclusion":                "Conclusion",

    # ── References ──────────────────────────────────────────────────────────
    "references":                           "References",
    "reference":                            "References",
    "bibliography":                         "References",
    "works cited":                          "References",
    "references and bibliography":          "References",
    "references and further reading":       "References",
    "references and notes":                 "References",
    "literature cited":                     "References",
    "cited references":                     "References",

    # ── Acknowledgements ────────────────────────────────────────────────────
    "acknowledgements":                  "Acknowledgements",
    "acknowledgments":                   "Acknowledgements",
    "acknowledgement":                   "Acknowledgements",
    "acknowledgment":                    "Acknowledgements",
    "funding":                           "Acknowledgements",

    # ── Appendix ────────────────────────────────────────────────────────────
    "appendix":                          "Appendix",
    "appendices":                        "Appendix",
    "supplementary material":            "Appendix",
    "supplementary materials":           "Appendix",
    "supplemental material":             "Appendix",
}

# ── Compiled alias lookup sorted longest-first (greedy match) ────────────────
# Sorting by length descending ensures "results and discussion" is tried
# before "results" so we get the more specific match.
_SORTED_ALIASES: List[Tuple[str, str]] = sorted(
    _CATEGORY_MAP.items(), key=lambda kv: len(kv[0]), reverse=True
)


# ═════════════════════════════════════════════════════════════════════════════
# NUMBERING PATTERNS
# ═════════════════════════════════════════════════════════════════════════════

# Matches leading numbering in all common forms:
#   1.   1.2   1.2.3   III.   IV   Section 3:   Section III.
_NUMBERING_RE = re.compile(
    r"^"
    r"(?:Section\s+)?"                          # optional "Section" prefix
    r"("
    r"(?:[IVXLCDM]+\.|[IVXLCDM]+(?=\s))\s*"  # Roman numeral token must end at punctuation/space
    r"|"
    r"\d+(?:\.\d+)*\.?\s*"                      # Arabic: 1  1.  1.2  1.2.3
    r")"
    r"(?=[A-Za-z\s])",                          # must be followed by text
    re.IGNORECASE
)

# Trailing punctuation to strip after removing numbering
_TRAILING_PUNCT_RE = re.compile(r"[\s:.\-–—]+$")

# Lines that are definitely not headings regardless of content
_HARD_REJECT_RE = re.compile(
    r"(?:"
    r"\[[\d,\s]+\]"              # citation like [1] or [1,2,3]
    r"|^\s*\d+\s*$"              # bare page number
    r"|https?://"                # URL
    r"|www\."                    # URL
    r"|@"                        # email
    r"|={3,}"                    # separator line ===
    r"|-{3,}"                    # separator line ---
    r"|\*{3,}"                   # separator line ***
    r"|^\s*[|│]"                 # table row
    r"|fig(?:ure)?\.?\s*\d+"     # "Figure 3" / "Fig. 3"
    r"|tab(?:le)?\.?\s*\d+"      # "Table 2"
    r"|eq(?:uation)?\.?\s*\d+"   # "Equation 1"
    r")",
    re.IGNORECASE
)

# Maximum line length for a valid heading (headings are short)
_MAX_HEADING_LEN = 120

# Minimum length of the core text (after stripping numbering)
_MIN_CORE_LEN = 3


# ═════════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ═════════════════════════════════════════════════════════════════════════════

def detect_sections(pages: List[dict]) -> dict:
    """
    Detect section headings in a paper given a list of page dicts.

    Accepts page dicts as produced by pdf_extractor or text_cleaner.
    Uses cleaned_text if available, else raw_text, else text.

    Returns the output schema described in the module docstring.
    """
    warnings:           List[str] = []
    sections:           List[dict] = []
    unmatched_headings: List[str] = []

    # ── Build a flat list of (line_text, page_number, global_line_index) ─────
    flat_lines: List[Tuple[str, int, int]] = []
    global_idx = 0

    for page in pages:
        if page.get("is_scanned", False):
            continue
        # Prefer cleaned_text → raw_text → text
        text = (page.get("cleaned_text")
                or page.get("raw_text")
                or page.get("text", ""))
        page_num = page.get("page_number", 0)
        for line in text.splitlines():
            flat_lines.append((line, page_num, global_idx))
            global_idx += 1

    if not flat_lines:
        warnings.append("No extractable text found — section detection skipped.")
        return _build_result(sections, unmatched_headings, warnings)

    # ── Track whether we are past the References section ─────────────────────
    # Lines inside the References section body are skipped to avoid false
    # positives from cited paper titles containing section-like words.
    in_references = False

    for line_text, page_num, line_idx in flat_lines:
        stripped = line_text.strip()

        # Skip blank lines
        if not stripped:
            continue

        # ── Hard reject filter ────────────────────────────────────────────────
        if _HARD_REJECT_RE.search(stripped):
            continue

        # ── Length filter ─────────────────────────────────────────────────────
        if len(stripped) > _MAX_HEADING_LEN:
            continue

        # ── Normalize: extract numbering and core text ────────────────────────
        numbering, core = _normalize_heading(stripped)

        if len(core) < _MIN_CORE_LEN:
            continue

        # ── Look up core in the alias map ─────────────────────────────────────
        category, confidence = _lookup_category(core, bool(numbering))

        # A bare alias followed by sentence punctuation is usually body text
        # (e.g. a line-wrapped sentence ending in "evaluation."). Do not
        # promote it to a section boundary merely because its final word is
        # also an alias. Numbered academic headings keep their normal path.
        if (not numbering and stripped.endswith((".", "?", "!"))):
            category = None

        # ── References guard: once we enter References, stop matching body ────
        if in_references:
            continue

        if category == "References":
            in_references = True
            sections.append(_make_section(
                original_heading=stripped,
                standard_category=category,
                page_number=page_num,
                line_number=line_idx,
                numbering=numbering,
                confidence=confidence
            ))
            continue

        if category:
            sections.append(_make_section(
                original_heading=stripped,
                standard_category=category,
                page_number=page_num,
                line_number=line_idx,
                numbering=numbering,
                confidence=confidence
            ))
        elif _looks_like_heading(stripped, numbering):
            # Numbered line that passed all filters but has no alias match
            unmatched_headings.append(stripped)

    # ── Post-processing: deduplicate consecutive identical categories ─────────
    sections = _deduplicate_sections(sections, warnings)

    if not sections:
        warnings.append(
            "No standard sections were identified. "
            "The paper may use non-standard heading names."
        )

    return _build_result(sections, unmatched_headings, warnings)


# ═════════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS
# ═════════════════════════════════════════════════════════════════════════════

def _normalize_heading(line: str) -> Tuple[str, str]:
    """
    Strip leading numbering and trailing punctuation from a heading line.

    Returns (numbering, core):
        numbering : the extracted number string, e.g. "3.2" or "III" or ""
        core      : the remaining text, lowercase, stripped
    """
    text = line.strip()

    # Extract leading numbering
    numbering = ""
    m = _NUMBERING_RE.match(text)
    if m:
        numbering = m.group(1).strip().rstrip(".")
        text = text[m.end():].strip()

    # Remove "Section" prefix if it remains (e.g. "Section Introduction")
    text = re.sub(r"^Section\s+", "", text, flags=re.IGNORECASE).strip()

    # Strip trailing punctuation
    text = _TRAILING_PUNCT_RE.sub("", text).strip()

    return numbering, text.lower()


def _lookup_category(core: str, has_number: bool) -> Tuple[Optional[str], str]:
    """
    Look up the core text in the alias map.

    Strategy (in order):
      1. Exact match against the alias map keys.
      2. Longest-alias substring match only when the alias covers most of the
         candidate line. Otherwise it is too weak to classify safely.

    Returns (category_or_None, confidence_string).
    """
    # 1. Exact match
    if core in _CATEGORY_MAP:
        return _CATEGORY_MAP[core], "high"

    # Unnumbered body prose often contains section vocabulary ("applications
    # in finance", "we discuss limitations"). Only exact unnumbered aliases
    # are safe; fuzzy matching is reserved for explicitly numbered headings.
    if not has_number:
        return None, "low"

    # 2. Substring match (longest alias first)
    for alias, category in _SORTED_ALIASES:
        # Use word-boundary aware search to avoid "model" matching "remodelling"
        pattern = r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])"
        if re.search(pattern, core, re.IGNORECASE):
            # The core contains the alias — but is it mostly the alias?
            ratio = len(alias) / max(len(core), 1)
            if ratio >= 0.6:
                # Alias covers ≥60% of the core → medium confidence
                return category, "medium"
            # Lower-coverage matches (for example "classification" in a JEL
            # line, or "applications" in prose) are not section evidence.

    return None, "low"


def _looks_like_heading(line: str, numbering: str) -> bool:
    """
    Return True if a line looks structurally like a heading even though it
    didn't match any known alias.  Used only for unmatched_headings list.

    Requirements:
      - Must have a numbering prefix (unnumbered unknown lines = body text)
      - Must be short enough
      - Must start with a capital letter after numbering
    """
    if not numbering:
        return False
    # After numbering was stripped, the remaining core should start with capital
    core_start = re.sub(r"^" + re.escape(numbering) + r"\.?\s*", "", line).strip()
    if not core_start:
        return False
    return core_start[0].isupper() and len(line) <= _MAX_HEADING_LEN


def _deduplicate_sections(sections: List[dict], warnings: List[str]) -> List[dict]:
    """
    Remove duplicate detections of the same section heading.

    Two sections are considered duplicates if:
      - They have the same standard_category AND
      - They appear within 5 lines of each other
      (This handles cases where a heading spans two rendered lines in the PDF.)

    When duplicates are found, keep the one with higher confidence.
    """
    if len(sections) <= 1:
        return sections

    result = [sections[0]]
    for current in sections[1:]:
        prev = result[-1]
        same_cat = prev["standard_category"] == current["standard_category"]
        close_lines = abs(current["line_number"] - prev["line_number"]) <= 5

        if same_cat and close_lines:
            # Keep the higher-confidence one
            conf_order = {"high": 2, "medium": 1, "low": 0}
            if conf_order.get(current["confidence"], 0) > conf_order.get(prev["confidence"], 0):
                result[-1] = current
            warnings.append(
                f"Duplicate heading detected near line {current['line_number']}: "
                f"'{current['original_heading']}' — kept higher-confidence match."
            )
        else:
            result.append(current)

    return result


def _make_section(
    original_heading:  str,
    standard_category: str,
    page_number:       int,
    line_number:       int,
    numbering:         str,
    confidence:        str
) -> dict:
    return {
        "original_heading":   original_heading,
        "standard_category":  standard_category,
        "page_number":        page_number,
        "line_number":        line_number,
        "numbering":          numbering,
        "confidence":         confidence,
    }


def _build_result(
    sections:           List[dict],
    unmatched_headings: List[str],
    warnings:           List[str]
) -> dict:
    return {
        "sections_found":     len(sections),
        "sections":           sections,
        "unmatched_headings": unmatched_headings,
        "warnings":           warnings,
    }


# ═════════════════════════════════════════════════════════════════════════════
# FALLBACK DETECTION — Conclusion and References
# ═════════════════════════════════════════════════════════════════════════════
#
# Used by section_extractor when the normal heading-scan did not find a
# Conclusion or References section. These are conservative regex patterns
# that match the most common standalone-heading forms not already caught.
#
# Both functions return a (line_index, original_line) tuple if found,
# or (None, None) if not found.
# ─────────────────────────────────────────────────────────────────────────────

# Conclusion fallback: matches a short line (≤80 chars) that consists almost
# entirely of a conclusion-related phrase — with or without numbering — and no
# body-text words that would indicate it is a sentence rather than a heading.
_CONCLUSION_FALLBACK_RE = re.compile(
    r"^"
    r"(?:(?:[IVXLCDM]+|[\d]+(?:\.\d+)*)[\.\s]+)?"   # optional numbering
    r"\s*"
    r"("
    r"conclusion[s]?"
    r"|concluding\s+(?:remarks?|observations?|notes?)"
    r"|final\s+(?:remarks?|observations?|thoughts?|words?)"
    r"|closing\s+remarks?"
    r"|summary\s+and\s+conclusion[s]?"
    r"|conclusion\s+and\s+future\s+(?:work|research|directions?)"
    r"|conclusions?\s+and\s+future\s+(?:work|research|directions?)"
    r"|overall\s+conclusion[s]?"
    r")"
    r"\s*[:\.\-–—]?\s*$",
    re.IGNORECASE
)

# References fallback: matches a short line that is purely a references heading.
_REFERENCES_FALLBACK_RE = re.compile(
    r"^"
    r"(?:(?:[IVXLCDM]+|[\d]+(?:\.\d+)*)[\.\s]+)?"   # optional numbering
    r"\s*"
    r"("
    r"references?(?:\s+and\s+(?:bibliography|further\s+reading|notes?))?"
    r"|bibliography"
    r"|works?\s+cited"
    r"|literature\s+cited"
    r"|cited\s+references?"
    r")"
    r"\s*[:\.\-–—]?\s*$",
    re.IGNORECASE
)

# Reference-list line pattern: used to identify where a reference list STARTS
# even when there is no explicit heading. Matches common citation-list formats:
#   [1] Author...        (numbered bracket style)
#   1. Author...         (numbered dot style)
#   Author, A. (2020)... (author-date style)
_REF_ENTRY_RE = re.compile(
    r"^(?:"
    r"\[\d+\]\s+[A-Z]"           # [1] Author
    r"|\d+\.\s+[A-Z]"            # 1. Author
    r"|[A-Z][a-z]+,\s+[A-Z]\."  # Smith, J.
    r")"
)


def find_fallback_conclusion(flat_lines: List[Tuple[str, int, int]]) -> Tuple[Optional[int], Optional[str], Optional[int]]:
    """
    Search the last 30% of the document for a conclusion-like heading line
    that was not caught by the main detector.

    Parameters
    ----------
    flat_lines : list of (line_text, page_number, global_line_index)

    Returns
    -------
    (global_line_index, original_line_text, page_number)  or  (None, None, None)
    """
    if not flat_lines:
        return None, None, None

    # Only search the final 30% of lines
    start_search = max(0, int(len(flat_lines) * 0.70))

    for line_text, page_num, line_idx in flat_lines[start_search:]:
        stripped = line_text.strip()
        if not stripped or len(stripped) > 80:
            continue
        if _CONCLUSION_FALLBACK_RE.match(stripped):
            return line_idx, stripped, page_num

    return None, None, None


def find_fallback_references(flat_lines: List[Tuple[str, int, int]]) -> Tuple[Optional[int], Optional[str], Optional[int]]:
    """
    Search the last 20% of the document for either:
      (a) a References heading line not caught by the main detector, OR
      (b) the first line that looks like a reference-list entry (no heading exists).

    Returns
    -------
    (global_line_index, original_line_text, page_number)  or  (None, None, None)

    When a heading line is found, original_line_text is the heading itself.
    When only a reference-list entry is found, original_line_text is set to
    "References"  (synthetic heading) so the caller can create a boundary.
    """
    if not flat_lines:
        return None, None, None

    start_search = max(0, int(len(flat_lines) * 0.80))

    # Pass 1: look for an explicit heading
    for line_text, page_num, line_idx in flat_lines[start_search:]:
        stripped = line_text.strip()
        if not stripped or len(stripped) > 80:
            continue
        if _REFERENCES_FALLBACK_RE.match(stripped):
            return line_idx, stripped, page_num

    # Pass 2: look for the first reference-list entry line
    for line_text, page_num, line_idx in flat_lines[start_search:]:
        stripped = line_text.strip()
        if _REF_ENTRY_RE.match(stripped):
            # Use a synthetic heading so the caller knows this is heuristic
            return line_idx, "References", page_num

    return None, None, None
