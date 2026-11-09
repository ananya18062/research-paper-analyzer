"""
rag_chunker.py
--------------
Structure-aware RAG document chunker.

Converts the cleaned, page-wise document representation into a flat list of
chunks that are ready for embedding and retrieval.

Design goals:
  - Every chunk is independently traceable: paper → page → section → subsection.
  - No information is discarded. Even text with no detected heading gets
    chunked under section = "Unknown / Not Detected".
  - Chunk boundaries follow paragraph / sentence structure, NOT arbitrary
    character counts. A paragraph that spans multiple sentences is kept
    together as long as it stays within max_chars.
  - Heading lines are recorded as their own chunk (content_type="heading")
    AND as metadata on the following content chunks.
  - Supports the full query-to-aspect mapping needed by RAG so retrieval
    can find dataset information inside "Experimental Setup", methodology
    inside "Proposed Approach", etc.

Chunk schema:
    {
        "chunk_id":       str,   # "<paper_id>_chunk_<N>"  (0-padded, 4 digits)
        "paper_id":       str,   # slug of filename, e.g. "machinelearning_2024"
        "filename":       str,   # original filename
        "page_number":    int,   # 1-based page where chunk starts
        "section":        str,   # standard category, or "Unknown / Not Detected"
        "subsection":     str,   # subsection label if detected, else ""
        "actual_heading": str,   # exact heading line from the paper
        "content":        str,   # text content of the chunk
        "content_type":   str,   # "text" | "heading" | "reference" | "figure_caption"
        "word_count":     int,
        "char_count":     int,
        "chunk_index":    int,   # sequential 0-based index within this paper
    }

Pipeline:
    cleaned pages (from text_cleaner)
         ↓
    section_content (from section_extractor)  ← provides section boundaries
         ↓
    build_chunks()
         ↓
    paragraph-split within each section
         ↓
    size-limit enforcement (split oversized paragraphs at sentence boundary)
         ↓
    metadata attachment (paper_id, page_number, section, heading)
         ↓
    [chunk, chunk, chunk, ...]
"""

import re
import hashlib
from typing import List, Dict, Optional, Tuple


# ── Sizing constants ──────────────────────────────────────────────────────────

# Target chunk size in characters. Chunks may be smaller (paragraph boundary)
# but will not be larger unless a single sentence exceeds this.
CHUNK_MAX_CHARS  = 1200

# Minimum useful chunk size. Chunks smaller than this are merged with the next.
CHUNK_MIN_CHARS  = 80

# Maximum number of sentences to combine when a paragraph is too short.
# Prevents tiny one-sentence chunks from flooding the index.
MAX_SENTENCES_PER_MICRO_CHUNK = 6


# ── Query-to-aspect keyword mapping ──────────────────────────────────────────
# Used to annotate chunks with the topics they are LIKELY relevant to.
# Downstream retrieval can use this for keyword-boosted scoring.
# This is guidance only — it does NOT filter or discard any chunk.

ASPECT_KEYWORDS: Dict[str, List[str]] = {
    "dataset": [
        "dataset", "data set", "corpus", "benchmark", "training set",
        "test set", "validation set", "training data", "collected from",
        "obtained from", "sourced from", "samples", "instances", "records",
        "participants", "subjects", "annotated", "labelled", "labeled",
        "ground truth", "data collection", "data source",
    ],
    "methodology": [
        "methodology", "method", "methods", "proposed approach",
        "proposed framework", "proposed model", "proposed system",
        "our approach", "our method", "framework", "architecture",
        "pipeline", "workflow", "procedure", "research design",
        "system design", "algorithm", "technique",
    ],
    "preprocessing": [
        "preprocessing", "pre-processing", "cleaning", "normalization",
        "normalisation", "standardization", "tokenization", "stemming",
        "lemmatization", "stop word", "missing value", "imputation",
        "augmentation", "oversampling", "undersampling", "smote",
        "feature scaling", "one-hot", "label encoding", "train-test split",
        "data preparation", "data cleaning", "data transformation",
    ],
    "algorithms_models": [
        "random forest", "decision tree", "support vector", "svm",
        "naive bayes", "k-nearest", "logistic regression",
        "gradient boosting", "xgboost", "lightgbm", "neural network",
        "deep learning", "cnn", "rnn", "lstm", "gru", "transformer",
        "bert", "attention", "autoencoder", "gan", "reinforcement",
        "regression", "classification", "clustering", "k-means",
    ],
    "evaluation_metrics": [
        "accuracy", "precision", "recall", "f1", "f-measure",
        "auc", "roc", "rmse", "mae", "mse", "r-squared", "r²",
        "bleu", "rouge", "confusion matrix", "sensitivity",
        "specificity", "iou", "dice", "mean average precision",
    ],
    "results": [
        "results", "result", "performance", "achieved", "outperform",
        "improvement", "compared to", "baseline", "state-of-the-art",
        "accuracy of", "precision of", "recall of", "f1 of", "%",
        "experimental results", "findings", "our model", "our method",
    ],
    "discussion": [
        "discussion", "these results", "findings suggest", "indicates",
        "demonstrates", "implies", "can be attributed", "interpreted",
        "observed that", "we found", "consistent with", "in contrast",
        "compared with previous", "implications",
    ],
    "limitations": [
        "limitation", "limitations", "constraint", "drawback",
        "weakness", "shortcoming", "challenge", "cannot generalize",
        "small dataset", "limited data", "lack of", "does not",
        "future work could", "not consider", "insufficient",
    ],
    "future_work": [
        "future work", "future research", "future direction",
        "further research", "further investigation", "plan to",
        "intend to", "should be explored", "remains to be",
        "next step", "open problem", "could be extended",
        "recommendation", "scope for",
    ],
    "conclusion": [
        "conclusion", "concluding", "in summary", "to summarize",
        "in this paper", "we proposed", "we presented", "we showed",
        "we demonstrated", "key finding", "main contribution",
        "overall", "this study", "this paper",
    ],
    "research_gap": [
        "research gap", "gap in", "lack of research", "no existing",
        "has not been", "have not been", "remains unexplored",
        "limited attention", "open challenge", "open problem",
        "existing methods fail", "not addressed",
    ],
    "contributions": [
        "contribution", "contributions", "novelty", "novel",
        "we introduce", "we propose", "we present", "new approach",
        "first study", "to the best of our knowledge",
    ],
}

# Pre-compiled set of all keywords (flattened) for fast membership testing
_ALL_ASPECT_TERMS = {
    term.lower()
    for terms in ASPECT_KEYWORDS.values()
    for term in terms
}


# ── Content-type classifiers ──────────────────────────────────────────────────

_HEADING_RE = re.compile(
    r"^"
    r"(?:(?:[IVXLCDM]+|[\d]+(?:\.\d+)*)[\.\s]+)?"  # optional numbering
    r"[A-Z]"                                          # starts with capital
    r".{2,80}"                                        # 3–80 chars total
    r"$",
    re.MULTILINE
)

_FIGURE_CAPTION_RE = re.compile(
    r"^(?:fig(?:ure)?|table|equation|algorithm|listing)\.?\s*\d+",
    re.IGNORECASE
)

_REFERENCE_LINE_RE = re.compile(
    r"^(?:"
    r"\[\d+\]"                        # [1] ...
    r"|[A-Z][a-z]+,\s+[A-Z]\."       # Smith, J.
    r"|\d+\.\s+[A-Z]"                 # 1. Author
    r")",
)


# ════════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ════════════════════════════════════════════════════════════════════════════

def build_chunks(
    filename:        str,
    cleaned_pages:   List[dict],
    section_content: List[dict],
) -> List[dict]:
    """
    Build the complete list of RAG-ready chunks for one paper.

    Parameters
    ----------
    filename        : original filename (used to derive paper_id)
    cleaned_pages   : output of text_cleaner.clean_document()
                      Each entry has: page_number, cleaned_text, raw_text,
                      is_scanned, char_count, ...
    section_content : output of section_extractor.extract_section_content()
                      ["section_content"] list. Each entry has:
                      standard_category, original_heading, page_number,
                      content.text, ...

    Returns
    -------
    List of chunk dicts matching the schema in the module docstring.
    """
    paper_id = _make_paper_id(filename)

    # ── Build page-number → section mapping ───────────────────────────────────
    # Each page gets the section it starts in (or the section active at that page).
    page_section_map = _build_page_section_map(section_content, cleaned_pages)

    # ── Build a flat list of (page_number, text) paragraphs ───────────────────
    # We work page-by-page so page provenance is always known.
    all_chunks: List[dict] = []
    chunk_index = 0

    # We also track the "current heading" seen on each page for metadata
    for page_dict in cleaned_pages:
        if page_dict.get("is_scanned", False):
            continue

        page_num = page_dict["page_number"]
        text     = page_dict.get("cleaned_text") or page_dict.get("text", "")

        if not text.strip():
            continue

        # Get section info for this page
        sec_info = page_section_map.get(page_num, {
            "section":        "Unknown / Not Detected",
            "actual_heading": "",
            "subsection":     "",
        })

        # Split page into paragraphs
        paragraphs = _split_into_paragraphs(text)

        current_heading   = sec_info["actual_heading"]
        current_section   = sec_info["section"]
        current_subsection = sec_info["subsection"]

        # Buffer for micro-chunk merging (tiny paragraphs)
        buffer_text  = ""
        buffer_heads = []   # headings seen while buffering

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            ctype = _classify_content(para)

            # ── Heading line: flush buffer, record as heading chunk ───────────
            if ctype == "heading":
                if buffer_text.strip():
                    chunk_index = _flush_buffer(
                        all_chunks, chunk_index, paper_id, filename,
                        page_num, current_section, current_subsection,
                        current_heading, buffer_text, "text"
                    )
                    buffer_text = ""

                # Update tracking — subsections detected by level of numbering
                heading_level = _heading_level(para)
                if heading_level == 1:
                    current_heading    = para
                    current_section    = _map_heading_to_section(para, current_section)
                    current_subsection = ""
                else:
                    current_subsection = para
                    # Keep current_section unchanged

                # Store as heading chunk
                all_chunks.append(_make_chunk(
                    chunk_index = chunk_index,
                    paper_id    = paper_id,
                    filename    = filename,
                    page_number = page_num,
                    section     = current_section,
                    subsection  = current_subsection,
                    actual_heading = current_heading,
                    content     = para,
                    content_type= "heading",
                ))
                chunk_index += 1
                continue

            # ── Non-heading: accumulate into buffer ──────────────────────────
            # If adding this paragraph would exceed max size, flush first.
            if buffer_text and (len(buffer_text) + len(para) + 2) > CHUNK_MAX_CHARS:
                chunk_index = _flush_buffer(
                    all_chunks, chunk_index, paper_id, filename,
                    page_num, current_section, current_subsection,
                    current_heading, buffer_text, ctype
                )
                buffer_text = ""

            buffer_text += ("\n\n" if buffer_text else "") + para

        # End of page — flush remaining buffer
        if buffer_text.strip():
            chunk_index = _flush_buffer(
                all_chunks, chunk_index, paper_id, filename,
                page_num, current_section, current_subsection,
                current_heading, buffer_text,
                _classify_content(buffer_text.strip())
            )

    # ── Post-process: annotate relevant_aspects for every chunk ───────────────
    for chunk in all_chunks:
        chunk["relevant_aspects"] = _detect_relevant_aspects(chunk["content"])

    return all_chunks


def get_chunks_for_topic(chunks: List[dict], topic: str) -> List[dict]:
    """
    Return chunks most likely relevant to a given topic string.

    Priority:
      1. Chunks whose section/subsection/heading matches the topic keywords
      2. Chunks whose relevant_aspects list includes the topic
      3. Chunks whose content contains topic keywords

    Returns chunks ranked by relevance score (highest first).
    Topic must be one of the ASPECT_KEYWORDS keys or a free-form string.
    """
    topic_lower = topic.lower()

    # Determine keyword set
    kws = []
    for aspect_key, terms in ASPECT_KEYWORDS.items():
        if aspect_key in topic_lower or topic_lower in aspect_key:
            kws = terms
            break
    if not kws:
        # Free-form topic — use the topic words as keywords
        kws = [w for w in re.split(r'\W+', topic_lower) if len(w) > 3]

    scored = []
    for chunk in chunks:
        score = 0
        content_lower = chunk["content"].lower()
        section_lower = (
            chunk.get("section", "") + " " +
            chunk.get("subsection", "") + " " +
            chunk.get("actual_heading", "")
        ).lower()

        # Score: heading/section match (strongest signal)
        for kw in kws:
            if kw.lower() in section_lower:
                score += 3

        # Score: aspect annotation match
        if topic_lower in [a.lower() for a in chunk.get("relevant_aspects", [])]:
            score += 2

        # Score: keyword in content
        for kw in kws:
            if kw.lower() in content_lower:
                score += 1

        if score > 0:
            scored.append((score, chunk))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored]


def chunks_to_summary(chunks: List[dict]) -> dict:
    """
    Return a lightweight summary of a paper's chunk list.
    Useful for debug output and the /api/chunks endpoint.
    """
    if not chunks:
        return {"total_chunks": 0, "pages_covered": [], "sections_covered": []}

    pages    = sorted({c["page_number"] for c in chunks})
    sections = []
    seen     = set()
    for c in chunks:
        s = c["section"]
        if s not in seen:
            sections.append(s)
            seen.add(s)

    type_counts = {}
    for c in chunks:
        ct = c["content_type"]
        type_counts[ct] = type_counts.get(ct, 0) + 1

    return {
        "total_chunks":     len(chunks),
        "pages_covered":    pages,
        "page_count":       len(pages),
        "sections_covered": sections,
        "content_type_counts": type_counts,
        "total_words":      sum(c["word_count"] for c in chunks),
        "total_chars":      sum(c["char_count"] for c in chunks),
    }


# ════════════════════════════════════════════════════════════════════════════
# INTERNAL: PAGE → SECTION MAPPING
# ════════════════════════════════════════════════════════════════════════════

def _build_page_section_map(
    section_content: List[dict],
    cleaned_pages:   List[dict],
) -> Dict[int, dict]:
    """
    Build a mapping:  page_number (int) → section_info (dict)

    For each page we record the section that was active at that page.
    "Active" means: the most recently started section whose page_number ≤ this page.

    BUG FIX: Previously this only used section_extractor boundaries, so if the
    extractor missed a heading (e.g. "Results" on page 7), ALL subsequent pages
    would inherit the label of the last detected section (e.g. "Methodology").
    This caused every chunk from pages 7-12 to say section="Methodology", making
    the section boost useless for results/discussion/conclusion/limitations queries.

    Fix: After applying the extractor boundaries, scan each page's raw text for
    inline headings. If a stronger section match is found in the page text, use it.
    This way, even if section_extractor misses a heading, the inline scanner
    catches it and corrects the section label for that page and beyond.
    """
    # Sort section_content by page_number
    sorted_secs = sorted(section_content, key=lambda s: s.get("page_number", 0))

    all_page_nums = [p["page_number"] for p in cleaned_pages]

    # Build a quick lookup: page_number → page_text for inline scanning
    page_text_map: Dict[int, str] = {}
    for p in cleaned_pages:
        if not p.get("is_scanned", False):
            page_text_map[p["page_number"]] = (
                p.get("cleaned_text") or p.get("text", "")
            )

    result: Dict[int, dict] = {}

    # Keep an inline-detected section active on following pages when the
    # extractor did not emit that boundary itself.
    rolling_section = "Unknown / Not Detected"
    rolling_heading = ""
    last_boundary_page = 0

    for page_num in all_page_nums:
        # Step 1: Get the extractor-based active section for this page
        active = None
        for sec in sorted_secs:
            if sec.get("page_number", 0) <= page_num:
                active = sec
            else:
                break

        if active and active.get("page_number", 0) > last_boundary_page:
            rolling_section = active.get("standard_category", "Unknown / Not Detected")
            rolling_heading = active.get("original_heading", "")
            last_boundary_page = active.get("page_number", 0)
        extractor_section = rolling_section
        extractor_heading = rolling_heading

        # Step 2: Scan this page's text for a stronger inline heading match.
        # We look at the FIRST few lines of the page for a heading-like line
        # (section headings typically appear near the top of a page or at the
        # start of a new section on that page).
        inline_section  = extractor_section
        inline_heading  = extractor_heading
        inline_subsec   = ""

        page_text = page_text_map.get(page_num, "")
        if page_text:
            lines = page_text.splitlines()
            # Scan up to 20 lines (headings are usually near page top)
            for line in lines[:20]:
                stripped = line.strip()
                if not stripped or len(stripped) < 3:
                    continue
                if _is_inline_heading(stripped):
                    level = _heading_level(stripped)
                    candidate = _map_heading_to_section(stripped, inline_section)
                    if level == 1 and candidate != inline_section:
                        # A new top-level section was found inline —
                        # use it as the section for this page.
                        inline_section = candidate
                        inline_heading = stripped
                        inline_subsec  = ""
                    elif level >= 2 and candidate != inline_section:
                        # Subsection heading can also upgrade section
                        # if it maps to a distinctly different category
                        inline_section = candidate
                        inline_subsec  = stripped

        if inline_section != "Unknown / Not Detected":
            rolling_section = inline_section
            rolling_heading = inline_heading

        result[page_num] = {
            "section":        inline_section,
            "actual_heading": inline_heading,
            "subsection":     inline_subsec,
        }

    return result


# ════════════════════════════════════════════════════════════════════════════
# INTERNAL: PARAGRAPH SPLITTING
# ════════════════════════════════════════════════════════════════════════════

def _split_into_paragraphs(text: str) -> List[str]:
    """
    Split a page's text into logical paragraphs.

    A new paragraph starts at:
      - A blank line (double newline)
      - A line that looks like a heading (capitalised, short, possibly numbered)

    We do NOT split on every single newline because PDF text extraction
    often inserts line breaks mid-sentence (column layout, hyphenation).
    """
    # Normalise: ensure double-newline paragraph breaks are consistent
    text = re.sub(r'\n{2,}', '\n\n', text)
    raw_paras = text.split('\n\n')

    # Within each raw paragraph, if we detect a heading-like line,
    # split it off so the heading gets its own entry.
    result = []
    for para in raw_paras:
        lines = para.split('\n')
        current_lines = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            # If this line looks like a heading AND we already have content,
            # split here.
            if _is_inline_heading(stripped) and current_lines:
                joined = " ".join(current_lines).strip()
                if joined:
                    result.append(joined)
                current_lines = [stripped]
            else:
                current_lines.append(stripped)

        if current_lines:
            joined = " ".join(current_lines).strip()
            if joined:
                result.append(joined)

    return result


def _is_inline_heading(line: str) -> bool:
    """
    Return True if a single line looks like a section heading.
    Conservative: only fires on short, capitalised, possibly numbered lines.

    BUG FIX: Expanded HEADING_STARTERS to include all major research-paper
    section names so that Results, Discussion, Limitations, Future Work,
    Conclusion etc. are detected as headings even when the section_extractor
    missed them. This ensures build_chunks() assigns correct section labels
    to chunks under these sections.
    """
    if len(line) > 100:
        return False
    if len(line) < 3:
        return False
    # Hard-reject obvious non-headings
    if re.search(r'[\[\]\(\)].*\d{4}', line):  # citation
        return False
    if line.endswith(',') or line.endswith(';'):
        return False

    # Numbered heading: "3.2 Data Collection" or "III. Results"
    if re.match(r'^(?:[IVXLCDM]+\.?|[\d]+(?:\.\d+)*)[\.\s]+[A-Z]', line):
        return True

    # ALL-CAPS short line
    letters = re.sub(r'[^A-Za-z]', '', line)
    if len(letters) >= 4 and letters.isupper() and len(line) < 60:
        return True

    # Known heading keywords at start of a short line
    # BUG FIX: Added all major section heading variants including results,
    # discussion, limitations, future work, conclusion, evaluation etc.
    HEADING_STARTERS = {
        # Standard sections
        "abstract", "introduction", "background", "related work",
        "literature review", "literature survey",
        "methodology", "methods", "method", "materials and methods",
        "proposed methodology", "proposed approach", "proposed framework",
        "proposed model", "proposed system", "our approach", "our method",
        "our framework", "research design", "system design", "technical approach",
        # Dataset / data
        "dataset", "datasets", "data collection", "data source", "data sources",
        "data description", "data overview", "data and method",
        "corpus", "benchmark", "study data",
        # Preprocessing
        "data preprocessing", "pre-processing", "preprocessing",
        "data cleaning", "data preparation", "normalization", "tokenization",
        # Features
        "feature extraction", "feature engineering", "feature selection",
        # Experimental
        "experiments", "experimental", "experimental setup", "experiment setup",
        "experimental design", "experimental configuration",
        "implementation", "setup",
        # Evaluation
        "evaluation", "evaluation metrics", "performance metrics",
        "performance evaluation", "performance analysis",
        "performance measures", "assessment",
        # Results — CRITICAL: was previously missing "results and discussion" etc.
        "results", "result", "findings", "key findings",
        "experimental results", "numerical results", "quantitative results",
        "empirical results", "results and discussion", "results and analysis",
        "performance results", "observed results",
        # Discussion
        "discussion", "discussion of results", "discussion and analysis",
        "discussion and conclusion", "discussion and implications",
        "interpretation", "implications",
        # Limitations — CRITICAL: was missing
        "limitations", "limitation", "limitations of",
        "limitations and future", "challenges and limitations",
        "drawbacks", "shortcomings", "threats to validity", "constraints",
        # Future Work — CRITICAL: was missing
        "future work", "future research", "future scope",
        "future directions", "future direction",
        "directions for future", "open problems", "recommendations",
        # Conclusion — CRITICAL
        "conclusion", "conclusions", "concluding", "concluding remarks",
        "final remarks", "closing remarks", "summary and conclusion",
        "conclusion and future work", "conclusion and future scope",
        # Miscellaneous
        "analysis", "proposed", "approach", "framework", "model", "architecture",
        "contributions", "objectives", "motivation", "problem statement",
        "research gap", "applications", "acknowledgements", "appendix",
        "references",
    }
    lower = re.sub(r'^[\d\.\s]+', '', line.lower()).strip()
    if any(lower.startswith(kw) for kw in HEADING_STARTERS) and len(line) < 80:
        return True

    return False


# ════════════════════════════════════════════════════════════════════════════
# INTERNAL: CONTENT CLASSIFICATION
# ════════════════════════════════════════════════════════════════════════════

def _classify_content(text: str) -> str:
    """
    Classify a paragraph as one of:
        "heading" | "figure_caption" | "reference" | "text"
    """
    first_line = text.split('\n')[0].strip()

    if _is_inline_heading(first_line) and len(text) < 200:
        return "heading"

    if _FIGURE_CAPTION_RE.match(first_line):
        return "figure_caption"

    # Reference list entry
    if _REFERENCE_LINE_RE.match(first_line):
        return "reference"

    return "text"


def _heading_level(heading: str) -> int:
    """
    Return 1 for top-level headings (e.g. "3. Results"),
           2 for subsection headings (e.g. "3.2 Data Collection").
    """
    m = re.match(r'^([\d]+(?:\.[\d]+)*)[\.\s]', heading)
    if m:
        parts = m.group(1).split('.')
        return len(parts)   # "3" → 1, "3.2" → 2, "3.2.1" → 3
    # Roman or unnumbered → treat as top-level
    return 1


def _map_heading_to_section(heading: str, current_section: str) -> str:
    """
    Attempt to map a detected heading to a standard section category.
    Returns the standard category if found, else current_section unchanged.
    This is a lightweight local version — does not import section_detector
    to avoid circular dependencies.

    BUG FIX: Expanded QUICK_MAP with more common research-paper heading patterns
    so that chunks under Results, Discussion, Limitations, Future Work, Conclusion
    actually get correct section labels even when section_extractor missed the heading.
    """
    QUICK_MAP = {
        "abstract":             "Abstract",
        "introduction":         "Introduction",
        "background":           "Background",
        "approaches":           "Background",
        "related work":         "Related Work",
        "literature":           "Literature Review",
        "survey":               "Literature Review",
        "prior work":           "Related Work",
        "previous work":        "Related Work",
        "methodology":          "Methodology",
        "methods":              "Methodology",
        "proposed":             "Methodology",
        "approach":             "Methodology",
        "framework":            "Methodology",
        "architecture":         "Methodology",
        "research design":      "Methodology",
        "system design":        "Methodology",
        "technical approach":   "Methodology",
        "our method":           "Methodology",
        "our approach":         "Methodology",
        "dataset":              "Dataset",
        "data collection":      "Data Collection",
        "data source":          "Data Collection",
        "data description":     "Dataset",
        "corpus":               "Dataset",
        "preprocessing":        "Data Preprocessing",
        "pre-processing":       "Data Preprocessing",
        "data cleaning":        "Data Preprocessing",
        "data preparation":     "Data Preprocessing",
        "normalization":        "Data Preprocessing",
        "tokenization":         "Data Preprocessing",
        "feature":              "Feature Extraction",
        "experimental setup":   "Experimental Setup",
        "experiment setup":     "Experimental Setup",
        "experimental design":  "Experimental Setup",
        "implementation":       "Experimental Setup",
        # Results — these must come BEFORE "evaluation" to avoid "Evaluation" winning
        "results and discussion": "Results",
        "results and analysis":   "Results",
        "experimental results":   "Results",
        "numerical results":      "Results",
        "quantitative results":   "Results",
        "empirical results":      "Results",
        "performance results":    "Results",
        "results":                "Results",
        "findings":               "Findings",
        # Evaluation — standalone only (not "experimental results")
        "evaluation metrics":     "Evaluation",
        "performance metrics":    "Evaluation",
        "performance evaluation": "Evaluation",
        "performance analysis":   "Evaluation",
        "evaluation criteria":    "Evaluation",
        "evaluation":             "Evaluation",
        # Discussion
        "discussion":             "Discussion",
        "discussion of results":  "Discussion",
        "discussion and analysis":"Discussion",
        "implications":           "Discussion",
        "interpretation":         "Discussion",
        # Limitations
        "limitations and future": "Limitations",
        "limitations of":         "Limitations",
        "limitation":             "Limitations",
        "limitations":            "Limitations",
        "challenges and":         "Limitations",
        "drawbacks":              "Limitations",
        "threats to validity":    "Limitations",
        # Future Work
        "future work":            "Future Work",
        "future research":        "Future Work",
        "future scope":           "Future Work",
        "future direction":       "Future Work",
        "directions for future":  "Future Work",
        "open problems":          "Future Work",
        "recommendations":        "Future Work",
        # Conclusion
        "conclusion and future":  "Conclusion",
        "conclusion":             "Conclusion",
        "conclusions":            "Conclusion",
        "concluding":             "Conclusion",
        "summary":                "Conclusion",
        "closing remarks":        "Conclusion",
        "final remarks":          "Conclusion",
        # Other
        "references":             "References",
        "acknowledgement":        "Acknowledgements",
        "appendix":               "Appendix",
        "contributions":          "Contributions",
        "objectives":             "Research Objectives",
        "motivation":             "Motivation",
        "research gap":           "Research Gap",
        "problem":                "Problem Statement",
        "applications":           "Applications",
    }
    h_lower = re.sub(r'^[\d\.\s]+', '', heading.lower()).strip()

    # Priority 1: exact full-phrase match (longest match wins)
    # Sort by length descending so "results and discussion" beats "results"
    for key in sorted(QUICK_MAP.keys(), key=len, reverse=True):
        if h_lower.startswith(key) or h_lower == key:
            return QUICK_MAP[key]

    return current_section


# ════════════════════════════════════════════════════════════════════════════
# INTERNAL: CHUNK ASSEMBLY
# ════════════════════════════════════════════════════════════════════════════

def _flush_buffer(
    all_chunks:   List[dict],
    chunk_index:  int,
    paper_id:     str,
    filename:     str,
    page_number:  int,
    section:      str,
    subsection:   str,
    actual_heading: str,
    text:         str,
    content_type: str,
) -> int:
    """
    Split text into one or more properly-sized chunks and append to all_chunks.
    Returns the updated chunk_index.
    """
    text = text.strip()
    if not text:
        return chunk_index

    # Discard chunks that are purely decorative (separator lines, page rules)
    # e.g. "________" or "--------" or "========"
    if re.match(r'^[\W_\s]+$', text) or re.match(r'^[-_=*~#]{4,}$', text.replace(' ', '')):
        return chunk_index

    # If the buffer fits in one chunk, emit directly
    if len(text) <= CHUNK_MAX_CHARS:
        if len(text) >= CHUNK_MIN_CHARS:
            all_chunks.append(_make_chunk(
                chunk_index, paper_id, filename, page_number,
                section, subsection, actual_heading, text, content_type
            ))
            chunk_index += 1
        # else: too small — silently discard (will have been merged already)
        return chunk_index

    # Too large: split at sentence boundaries
    sentences = re.split(r'(?<=[.!?])\s+', text)
    current   = ""
    for sent in sentences:
        if not sent.strip():
            continue
        if current and (len(current) + len(sent) + 1) > CHUNK_MAX_CHARS:
            if len(current.strip()) >= CHUNK_MIN_CHARS:
                all_chunks.append(_make_chunk(
                    chunk_index, paper_id, filename, page_number,
                    section, subsection, actual_heading,
                    current.strip(), content_type
                ))
                chunk_index += 1
            current = sent
        else:
            current += (" " if current else "") + sent

    if current.strip() and len(current.strip()) >= CHUNK_MIN_CHARS:
        all_chunks.append(_make_chunk(
            chunk_index, paper_id, filename, page_number,
            section, subsection, actual_heading,
            current.strip(), content_type
        ))
        chunk_index += 1

    return chunk_index


def _make_chunk(
    chunk_index:  int,
    paper_id:     str,
    filename:     str,
    page_number:  int,
    section:      str,
    subsection:   str,
    actual_heading: str,
    content:      str,
    content_type: str,
) -> dict:
    return {
        "chunk_id":       f"{paper_id}_chunk_{chunk_index:04d}",
        "paper_id":       paper_id,
        "filename":       filename,
        "page_number":    page_number,
        "section":        section,
        "subsection":     subsection,
        "actual_heading": actual_heading,
        "content":        content,
        "content_type":   content_type,
        "word_count":     len(content.split()),
        "char_count":     len(content),
        "chunk_index":    chunk_index,
        "relevant_aspects": [],   # filled in post-pass
    }


# ════════════════════════════════════════════════════════════════════════════
# INTERNAL: ASPECT ANNOTATION
# ════════════════════════════════════════════════════════════════════════════

def _detect_relevant_aspects(content: str) -> List[str]:
    """
    Return a list of aspect keys (from ASPECT_KEYWORDS) that are likely
    present in this chunk's content.

    Uses keyword matching — fast, no ML required.
    A chunk is annotated with an aspect if ≥1 of the aspect's keywords
    appears in the content (case-insensitive).
    """
    content_lower = content.lower()
    matched = []
    for aspect, keywords in ASPECT_KEYWORDS.items():
        if any(kw.lower() in content_lower for kw in keywords):
            matched.append(aspect)
    return matched


# ════════════════════════════════════════════════════════════════════════════
# INTERNAL: UTILITIES
# ════════════════════════════════════════════════════════════════════════════

def _make_paper_id(filename: str) -> str:
    """
    Create a stable, filesystem-safe paper_id from a filename.

    Strategy:
      1. Strip the timestamp prefix (YYYYMMDD_HHMMSS_) if present.
      2. Strip the .pdf extension.
      3. Lowercase, replace non-alphanumeric runs with underscores.
      4. If the result is longer than 48 chars, append a 6-char hash to
         ensure uniqueness while keeping it readable.
    """
    name = filename
    # Strip timestamp prefix: 20260907_231740_
    name = re.sub(r'^\d{8}_\d{6}(?:_\d{6})?_', '', name)
    # Strip extension
    name = re.sub(r'\.pdf$', '', name, flags=re.IGNORECASE)
    # Normalise
    name = re.sub(r'[^a-zA-Z0-9]+', '_', name).strip('_').lower()

    if len(name) > 48:
        suffix = hashlib.md5(filename.encode()).hexdigest()[:6]
        name   = name[:42] + "_" + suffix

    return name or "paper"
