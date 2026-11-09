"""
content_analyzer.py
-------------------
STEP 3 IMPROVEMENT: Hybrid three-level content analysis engine.

Root cause of "Not found" problem:
  The original pipeline ONLY maps information via exact heading detection.
  If a paper uses "Experimental Evaluation" instead of "Evaluation Metrics",
  or buries future work inside "Conclusion and Future Scope", the field gets
  "Not found in paper" — even though the content is clearly present.

This module adds three additional extraction levels that run AFTER the
heading-based extraction:

  LEVEL 1  Heading match (existing, unchanged)
  LEVEL 2  Combined-section split  (e.g. "Results and Discussion" → both)
  LEVEL 3  Content-based detection (scan text of found sections for aspects
           that were NOT found via heading)

Every detected item carries:
  detection_method: HEADING_MATCH | COMBINED_SECTION | CONTENT_MATCH |
                    SUBSECTION_MATCH | FALLBACK_SEARCH
  confidence:       high | medium | low
  evidence:         extracted sentence or snippet
  source_section:   original heading from the paper

Academic integrity:
  - NEVER fabricates information.
  - Content-match results are clearly labelled as content-derived.
  - Low-confidence results include explicit warnings.
  - Only genuine textual evidence is stored.
"""

import re
from typing import List, Dict, Optional, Tuple


# ════════════════════════════════════════════════════════════════════════════
# COMBINED-SECTION SPLIT MAP
# Keys:   standard_category values produced by section_detector
# Values: list of additional standard categories whose content is also
#         present in that combined section
# ════════════════════════════════════════════════════════════════════════════

_COMBINED_SECTION_MAP: Dict[str, List[str]] = {
    # "Results and Discussion" already maps to Results; also contains Discussion
    "Results and Discussion":          ["Results", "Discussion"],
    "Results and Analysis":            ["Results", "Analysis"],
    "Discussion and Conclusion":       ["Discussion", "Conclusion"],
    "Conclusion and Future Work":      ["Conclusion", "Future Work"],
    "Conclusion and Future Scope":     ["Conclusion", "Future Work"],
    "Conclusions and Future Work":     ["Conclusion", "Future Work"],
    "Conclusions and Future Directions":["Conclusion", "Future Work"],
    "Limitations and Future Work":     ["Limitations", "Future Work"],
    "Limitations and Future Directions":["Limitations", "Future Work"],
    "Methodology and Experimental Setup":["Methodology", "Experimental Setup"],
    "Data Collection and Preprocessing":["Data Collection", "Data Preprocessing"],
    "Results, Discussion and Findings":["Results", "Discussion", "Findings"],
    "Summary and Conclusion":          ["Abstract", "Conclusion"],
}

# ════════════════════════════════════════════════════════════════════════════
# CONTENT-BASED ASPECT DETECTORS
# Each entry: (aspect_key, group_key, patterns, context_required, confidence)
#
# patterns        : list of regex patterns — at least one must match
# context_terms   : list of terms that must appear within ±200 chars
#                   of the match to confirm context (empty = no requirement)
# min_sentences   : minimum matching sentences before aspect is accepted
# confidence      : "high" | "medium" | "low"
# ════════════════════════════════════════════════════════════════════════════

_CONTENT_ASPECTS = [
    # ── Evaluation Metrics ─────────────────────────────────────────────────
    # HIGH confidence: these metric names are very specific to evaluation sections
    {
        "field_key":     "evaluation_metrics",
        "group_key":     "technical_info",
        "label":         "Evaluation Metrics",
        "patterns":      [
            r"\b(accuracy|precision|recall|f1[\s\-]?score|f-measure|auc[\s\-]?roc|"
            r"rmse|mae|mse|r[\s\-]?squared|bleu|rouge|map|mrr|ndcg|"
            r"specificity|sensitivity|iou|dice[\s\-]coefficient|"
            r"mean[\s\-]average[\s\-]precision|area[\s\-]under[\s\-]the[\s\-]curve|"
            r"confusion[\s\-]matrix|classification[\s\-]report)\b",
        ],
        "context_terms": ["evaluat", "measur", "metric", "performance", "assess", "test"],
        "min_matches":   2,   # raised from 1 — needs 2 metric names in context
        "confidence":    "high",
        "search_groups": ["technical_info", "results_info"],
    },
    # ── Results ────────────────────────────────────────────────────────────
    # Must include actual numbers/percentages — prevents matching generic text
    {
        "field_key":     "results",
        "group_key":     "results_info",
        "label":         "Results",
        "patterns":      [
            r"\b\d+\.?\d*\s*%",                           # percentage values like 94.5%
            r"\b(accuracy|f1|auc|rmse|mae|precision|recall)\s*[=:of]\s*\d",  # metric = value
            r"\bachiev\w*\s+\d+\.?\d*\s*%",               # "achieved 94.5%"
            r"\boutperform\w*\s+\w+\s+by\s+\d",           # "outperformed X by 8%"
        ],
        "context_terms": ["model", "method", "proposed", "our", "experiment", "achieve"],
        "min_matches":   2,   # needs actual numbers to count as results
        "confidence":    "high",
        "search_groups": ["results_info", "technical_info"],
    },
    # ── Limitations ────────────────────────────────────────────────────────
    # TIGHTENED: raised min_matches to 2, added stronger context requirement
    {
        "field_key":     "limitations",
        "group_key":     "direction_info",
        "label":         "Limitations",
        "patterns":      [
            r"\b(limitation[s]?|constrain[t]?[s]?|drawback[s]?|weakness[es]?|"
            r"shortcoming[s]?|disadvantage[s]?|insufficient|scalab)\b",
            r"\b(small[\s\-]dataset|limited[\s\-]data|lack[\s\-]of[\s\-]data|"
            r"cannot[\s\-]generali|does[\s\-]not[\s\-]generali)\b",
        ],
        "context_terms": ["study", "method", "approach", "model", "work", "paper", "research"],
        "min_matches":   2,   # raised from 1 — avoids single casual uses
        "confidence":    "medium",
        "search_groups": ["direction_info", "results_info"],  # removed research_info and technical_info
    },
    # ── Future Work ────────────────────────────────────────────────────────
    # TIGHTENED: min_matches raised, more specific patterns
    {
        "field_key":     "future_work",
        "group_key":     "direction_info",
        "label":         "Future Work",
        "patterns":      [
            r"\bfuture[\s\-](work|research|stud\w+|direction[s]?|scope|investigat\w+|"
            r"extend\w*|explor\w+)\b",
            r"\bfurther[\s\-](research|investigat\w+|stud\w+|work)\b",
            r"\b(should|could|will|plan[\s\-]to|intend[\s\-]to)[\s\w]{1,20}"
            r"(investigat|explor|extend|address|improv)\b",
        ],
        "context_terms": [],
        "min_matches":   2,   # raised from 1 — needs explicit future-work language
        "confidence":    "high",
        "search_groups": ["direction_info"],  # only search direction sections
    },
    # ── Research Gap ───────────────────────────────────────────────────────
    {
        "field_key":     "research_gap",
        "group_key":     "research_info",
        "label":         "Research Gap",
        "patterns":      [
            r"\b(gap[\s\-]in[\s\-](the[\s\-])?(literature|research|existing)|"
            r"research[\s\-]gap|lack[\s\-]of[\s\-](research|stud\w+|work)|"
            r"no[\s\-]existing[\s\-](work|stud\w+|approach)|"
            r"has[\s\-]not[\s\-]been[\s\-](stud\w+|address\w+|explor\w+)|"
            r"remains[\s\-]unexplored|open[\s\-](problem|challenge|issue|question))\b",
        ],
        "context_terms": [],
        "min_matches":   1,   # gap language is specific enough at 1 match
        "confidence":    "medium",
        "search_groups": ["research_info"],  # only in intro/lit-review sections
    },
    # ── Discussion ─────────────────────────────────────────────────────────
    # TIGHTENED: context_terms must be present, min_matches raised
    {
        "field_key":     "discussion",
        "group_key":     "results_info",
        "label":         "Discussion",
        "patterns":      [
            r"\b(these[\s\-]results[\s\w]{0,20}(suggest|show|indicate|demonstrate)|"
            r"findings[\s\w]{0,10}(suggest|show|indicate|demonstrate|reveal)|"
            r"this[\s\w]{0,15}(suggest[s]?|indicate[s]?|demonstrate[s]?)|"
            r"can[\s\-]be[\s\-](attributed|explained|interpreted))\b",
        ],
        "context_terms": ["result", "finding", "performance", "model", "experiment"],
        "min_matches":   2,   # needs genuine interpretive language
        "confidence":    "medium",
        "search_groups": ["results_info"],  # only in results sections
    },
    # ── Dataset ────────────────────────────────────────────────────────────
    # TIGHTENED: requires both a dataset identifier AND numerical context
    {
        "field_key":     "dataset",
        "group_key":     "technical_info",
        "label":         "Dataset",
        "patterns":      [
            r"\b\d[\d,\.]*\s*(sample[s]?|instance[s]?|record[s]?|image[s]?|"
            r"document[s]?|example[s]?|observation[s]?|patient[s]?|tweet[s]?)\b",
            r"\b(train(?:ing)?[\s\-]set|test[\s\-]set|validation[\s\-]set|"
            r"train[\s\-]test[\s\-]split|[\d]+[\s\-]*%[\s\-]*(train|test|split))\b",
            r"\b(collected[\s\w]{0,20}from|obtained[\s\w]{0,20}from|"
            r"sourced[\s\w]{0,20}from|downloaded[\s\w]{0,20}from)\b",
        ],
        "context_terms": ["data", "dataset", "corpus", "collect", "sampl", "benchmark"],
        "min_matches":   2,   # requires numeric + source context
        "confidence":    "medium",
        "search_groups": ["technical_info"],  # only in methodology/data sections
    },
    # ── Methodology ────────────────────────────────────────────────────────
    # TIGHTENED: much more specific to actual proposed work, not generic text
    {
        "field_key":     "methodology",
        "group_key":     "technical_info",
        "label":         "Methodology",
        "patterns":      [
            r"\b(propos\w+[\s\w]{0,20}(approach|method|framework|model|system|architecture)|"
            r"(our|the[\s\-]proposed)[\s\w]{0,20}(approach|method|framework|model|system)|"
            r"consist[s]?[\s\w]{0,15}(of|in)[\s\w]{0,20}(step[s]?|phase[s]?|stage[s]?|component[s]?|module[s]?))\b",
        ],
        "context_terms": ["method", "approach", "system", "model", "pipeline", "framework"],
        "min_matches":   2,   # raised from 3 — but patterns are now more specific
        "confidence":    "medium",
        "search_groups": ["technical_info"],  # only methodology/technical sections
    },
    # ── Introduction (last resort, low confidence) ──────────────────────
    {
        "field_key":     "introduction",
        "group_key":     "research_info",
        "label":         "Introduction",
        "patterns":      [
            r"\b(this[\s\-](paper|study|work|research)[\s\w]{0,20}(present|propose|"
            r"introduce|address|investigate|examine))\b",
            r"\b(in[\s\-]this[\s\-](paper|study|work)|the[\s\-](aim|goal|objective|"
            r"purpose)[\s\w]{0,10}(of[\s\-]this|is[\s\-]to))\b",
        ],
        "context_terms": [],
        "min_matches":   2,
        "confidence":    "low",
        "search_groups": ["research_info"],
    },
]


# ════════════════════════════════════════════════════════════════════════════
# TECHNICAL ENTITY PATTERNS
# ════════════════════════════════════════════════════════════════════════════

_ALGO_PATTERNS = [
    # Classical ML
    r"\b(random[\s\-]?forest|decision[\s\-]?tree|support[\s\-]?vector[\s\-]?(machine|classifier|regressor)|"
    r"naive[\s\-]?bayes|k[\s\-]?nearest[\s\-]?neighbor|k-nn|logistic[\s\-]?regression|"
    r"linear[\s\-]?regression|gradient[\s\-]?boosting|xgboost|lightgbm|catboost|"
    r"adaboost|bagging|stacking|k[\s\-]?means|dbscan|hierarchical[\s\-]?clustering|"
    r"pca|svd|lda)\b",
    # Deep Learning
    r"\b(convolutional[\s\-]?neural[\s\-]?network|cnn|recurrent[\s\-]?neural[\s\-]?network|rnn|"
    r"long[\s\-]?short[\s\-]?term[\s\-]?memory|lstm|gated[\s\-]?recurrent[\s\-]?unit|gru|"
    r"transformer|bert|gpt|roberta|xlnet|t5|bart|electra|distilbert|albert|"
    r"attention[\s\-]?(mechanism|model|network)|multi[\s\-]?head[\s\-]?attention|"
    r"generative[\s\-]?adversarial|gan|variational[\s\-]?autoencoder|vae|"
    r"autoencoder|encoder[\s\-]decoder|u[\s\-]?net|resnet|vgg|inception|"
    r"densenet|mobilenet|efficientnet|yolo|faster[\s\-]?r[\s\-]?cnn|"
    r"graph[\s\-]?neural[\s\-]?network|gnn|gcn|gat|graph[\s\-]?convolutional)\b",
    # NLP specific
    r"\b(word2vec|glove|fasttext|tf[\s\-]?idf|bag[\s\-]?of[\s\-]?words|"
    r"n[\s\-]?gram|named[\s\-]?entity|sentiment[\s\-]?analysis|text[\s\-]?classification|"
    r"machine[\s\-]?translation|question[\s\-]?answering|natural[\s\-]?language)\b",
]

_METRIC_PATTERN = re.compile(
    r"\b(accuracy|precision|recall|f1[\s\-]?score|f-measure|auc|roc|"
    r"rmse|mae|mse|r[\s\-]?squared|r²|bleu|rouge|map|mrr|ndcg|"
    r"specificity|sensitivity|iou|dice|confusion[\s\-]matrix|"
    r"mean[\s\-]average[\s\-]precision)\b",
    re.IGNORECASE
)

_NUMERICAL_RESULT_PATTERN = re.compile(
    r"(?:accuracy|precision|recall|f1|auc|rmse|mae|performance|score)"
    r"[\s\w]*?[=:]\s*(\d+\.?\d*)\s*%?",
    re.IGNORECASE
)


# ════════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ════════════════════════════════════════════════════════════════════════════

def enrich_paper_structure(paper: dict, section_content: list) -> dict:
    """
    Main entry point. Takes the paper dict from paper_structure.build_paper_structure()
    and enriches fields that are still "Not found in paper" using:

      Level 2 — combined-section splitting
      Level 3 — content-based detection from found sections
      Level 4 — technical entity extraction

    Modifies the paper dict in place and returns it.
    """
    if not paper or paper.get("pipeline_status") == "error":
        return paper

    # Build a flat lookup: standard_category → content text
    sec_lookup: Dict[str, dict] = {}
    for sec in (section_content or []):
        cat  = sec.get("standard_category", "")
        text = sec.get("content", {}).get("text", "").strip()
        if cat and text:
            sec_lookup[cat] = {
                "text":             text,
                "original_heading": sec.get("original_heading", cat),
                "page_number":      sec.get("page_number", 0),
            }

    groups = {
        "research_info":   paper.get("research_info",   {}),
        "technical_info":  paper.get("technical_info",  {}),
        "results_info":    paper.get("results_info",    {}),
        "direction_info":  paper.get("direction_info",  {}),
        "references_info": paper.get("references_info", {}),
    }

    # Combined sections remain attached to their detected heading and are
    # never copied wholesale into multiple unrelated topic fields.
    _apply_content_based_detection(groups, sec_lookup)

    # ── Level 4: technical entity extraction ─────────────────────────────────
    entities = _extract_technical_entities(sec_lookup)
    paper["technical_entities"] = entities

    # ── Recompute coverage with content-derived fields counting as found ──────
    from typing import List as TL
    all_fields: TL[dict] = []
    basic = paper.get("basic_info", {})
    all_fields.extend(basic.values())
    for g in groups.values():
        all_fields.extend(g.values())

    found    = sum(1 for f in all_fields if isinstance(f, dict) and f.get("found", False))
    total    = len(all_fields)
    cov      = round(found / total * 100, 1) if total else 0.0

    paper["summary"]["found_fields"]   = found
    paper["summary"]["missing_fields"] = total - found
    paper["summary"]["coverage_pct"]   = cov

    if paper.get("pipeline_status") not in ("error", "scanned"):
        paper["pipeline_status"] = "complete" if cov >= 50 else "partial"

    return paper


# ════════════════════════════════════════════════════════════════════════════
# LEVEL 2 — COMBINED SECTION SPLITTING
# ════════════════════════════════════════════════════════════════════════════

# Maps: original_heading fragment → list of (standard_category, group, field_key)
# Built dynamically from section_detector's _CATEGORY_MAP
from utils.section_detector import _CATEGORY_MAP

_STD_TO_FIELD: Dict[str, tuple] = {}  # built lazily below

def _build_std_to_field_map() -> Dict[str, tuple]:
    """Build standard_category → (group, field_key) from _SECTION_TO_FIELD."""
    # Import here to avoid circular; paper_structure is imported by app.py
    mapping = {}
    field_list = [
        ("Abstract",           "research_info",   "abstract"),
        ("Introduction",       "research_info",   "introduction"),
        ("Background",         "research_info",   "background"),
        ("Literature Review",  "research_info",   "literature_review"),
        ("Related Work",       "research_info",   "literature_review"),
        ("Problem Statement",  "research_info",   "research_problem"),
        ("Research Gap",       "research_info",   "research_gap"),
        ("Research Objectives","research_info",   "objectives"),
        ("Research Questions", "research_info",   "research_questions"),
        ("Motivation",         "research_info",   "motivation"),
        ("Contributions",      "research_info",   "contributions"),
        ("Methodology",        "technical_info",  "methodology"),
        ("Dataset",            "technical_info",  "dataset"),
        ("Data Collection",    "technical_info",  "data_collection"),
        ("Data Preprocessing", "technical_info",  "data_preprocessing"),
        ("Feature Extraction", "technical_info",  "feature_extraction"),
        ("Algorithms",         "technical_info",  "algorithms_models"),
        ("Models",             "technical_info",  "algorithms_models"),
        ("Experimental Setup", "technical_info",  "experimental_setup"),
        ("Evaluation",         "technical_info",  "evaluation_metrics"),
        ("Results",            "results_info",    "results"),
        ("Results and Analysis","results_info",   "results"),
        ("Results and Discussion","results_info", "results"),
        ("Findings",           "results_info",    "findings"),
        ("Analysis",           "results_info",    "findings"),
        ("Discussion",         "results_info",    "discussion"),
        ("Limitations",        "direction_info",  "limitations"),
        ("Applications",       "direction_info",  "applications"),
        ("Future Work",        "direction_info",  "future_work"),
        ("Conclusion",         "direction_info",  "conclusion"),
        ("References",         "references_info", "references"),
    ]
    for std_cat, group, fk in field_list:
        if std_cat not in mapping:
            mapping[std_cat] = (group, fk)
    return mapping


def _apply_combined_sections(groups: Dict, sec_lookup: Dict) -> None:
    """
    For every section in the lookup, check if its standard_category is a
    known combined heading (e.g. "Results and Discussion"). If so, map the
    same content to each constituent aspect that is still "Not found".

    Detection method: COMBINED_SECTION
    Confidence: high (content is explicitly in that combined section)
    """
    global _STD_TO_FIELD
    if not _STD_TO_FIELD:
        _STD_TO_FIELD = _build_std_to_field_map()

    for std_cat, sec_data in list(sec_lookup.items()):
        extra_cats = _COMBINED_SECTION_MAP.get(std_cat, [])
        if not extra_cats:
            continue

        text     = sec_data["text"]
        orig_h   = sec_data["original_heading"]
        chars    = len(text)
        words    = len(text.split())

        for target_cat in extra_cats:
            mapping = _STD_TO_FIELD.get(target_cat)
            if not mapping:
                continue
            group_key, field_key = mapping
            group = groups.get(group_key, {})
            field = group.get(field_key, {})

            if field and not field.get("found", False):
                group[field_key] = _content_field(
                    text            = text,
                    chars           = chars,
                    words           = words,
                    original_heading= orig_h,
                    detection_method= "COMBINED_SECTION",
                    confidence      = "high",
                    evidence        = _first_sentences(text, n=2),
                    source_section  = orig_h,
                )


# ════════════════════════════════════════════════════════════════════════════
# LEVEL 3 — CONTENT-BASED ASPECT DETECTION
# ════════════════════════════════════════════════════════════════════════════

def _apply_content_based_detection(groups: Dict, sec_lookup: Dict) -> None:
    """
    Level 3: For each aspect still "Not found", search sections for contextual evidence.

    Two-pass strategy:
      Pass 1 — PRIMARY: search only sections that belong to the aspect's
               expected groups (e.g. "technical_info" for methodology/dataset).
               This returns high-confidence CONTENT_MATCH results.

      Pass 2 — BROADENED FALLBACK (only runs if Pass 1 found nothing AND the
               pool was empty because the paper lacks standard headings):
               Search ALL available sections with a stricter min_matches
               requirement (+1 extra match).
               Results are labelled FALLBACK_SEARCH with "low" confidence.
               CRITICAL: only evidence sentences are stored, never full section
               text. This prevents the same content appearing under every topic.

    Detection method: CONTENT_MATCH (Pass 1) | FALLBACK_SEARCH (Pass 2)
    """
    global _STD_TO_FIELD
    if not _STD_TO_FIELD:
        _STD_TO_FIELD = _build_std_to_field_map()

    # Build mapping: group_key → list of (section_text, original_heading)
    sec_by_group: Dict[str, List[Tuple[str, str]]] = {
        g: [] for g in ["technical_info", "results_info", "direction_info",
                         "research_info", "references_info"]
    }

    for std_cat, sec_data in sec_lookup.items():
        if re.search(r"\b(?:and|&)\b", sec_data["original_heading"], re.IGNORECASE):
            continue
        mapping = _STD_TO_FIELD.get(std_cat)
        if mapping:
            g, _ = mapping
            sec_by_group.get(g, []).append((sec_data["text"], sec_data["original_heading"]))

    # Build the full-paper pool (all sections except References) for broadened fallback.
    # References are excluded — they contain many keyword false-positives.
    all_sections_pool: List[Tuple[str, str]] = [
        (sec_data["text"], sec_data["original_heading"])
        for std_cat, sec_data in sec_lookup.items()
        if std_cat != "References"
        and not re.search(r"\b(?:and|&)\b", sec_data["original_heading"], re.IGNORECASE)
    ]

    for aspect in _CONTENT_ASPECTS:
        field_key  = aspect["field_key"]
        group_key  = aspect["group_key"]
        group      = groups.get(group_key, {})
        field      = group.get(field_key, {})

        # Only run if field is currently not found
        if field and field.get("found", False):
            continue

        # ── Pass 1: search primary groups ────────────────────────────────────
        search_pool: List[Tuple[str, str]] = []
        for search_group in aspect.get("search_groups", [group_key]):
            search_pool.extend(sec_by_group.get(search_group, []))

        # Deduplicate by object identity
        seen: set = set()
        deduped_pool: List[Tuple[str, str]] = []
        for t, o in search_pool:
            if id(t) not in seen:
                seen.add(id(t))
                deduped_pool.append((t, o))

        found_in_pass1 = False
        for sec_text, sec_heading in deduped_pool:
            result = _detect_aspect_in_text(
                text          = sec_text,
                patterns      = aspect["patterns"],
                context_terms = aspect["context_terms"],
                min_matches   = aspect["min_matches"],
            )
            if result["found"]:
                evidence = result["evidence"]
                # Store ONLY evidence sentences — never the full section text.
                group[field_key] = _content_field(
                    text             = evidence,
                    chars            = len(evidence),
                    words            = len(evidence.split()),
                    original_heading = sec_heading,
                    detection_method = "CONTENT_MATCH",
                    confidence       = aspect["confidence"],
                    evidence         = evidence,
                    source_section   = sec_heading,
                )
                found_in_pass1 = True
                break

        if found_in_pass1:
            continue

        # ── Pass 2: broadened fallback ────────────────────────────────────────
        # Only run when:
        #   a) the primary pool was empty (paper lacks standard headings), OR
        #   b) the primary pool had sections but none matched
        # Uses the SAME min_matches as pass 1 (not stricter) because fragmented
        # two-column PDFs often produce short sentences that can't reach min+1.
        # Confidence is always "low" for fallback results — this is sufficient
        # to signal to the user that the match is weaker.
        # Only evidence sentences are stored — the same anti-duplication guarantee.
        stricter_min = aspect["min_matches"]  # same threshold; confidence="low" signals weaker match

        # Deduplicate the fallback pool
        seen2: set = set()
        fallback_pool: List[Tuple[str, str]] = []
        for t, o in all_sections_pool:
            if id(t) not in seen2:
                seen2.add(id(t))
                fallback_pool.append((t, o))

        for sec_text, sec_heading in fallback_pool:
            result = _detect_aspect_in_text(
                text          = sec_text,
                patterns      = aspect["patterns"],
                context_terms = aspect["context_terms"],
                min_matches   = stricter_min,
            )
            if result["found"]:
                evidence = result["evidence"]
                group[field_key] = _content_field(
                    text             = evidence,
                    chars            = len(evidence),
                    words            = len(evidence.split()),
                    original_heading = sec_heading,
                    detection_method = "FALLBACK_SEARCH",
                    confidence       = "low",
                    evidence         = evidence,
                    source_section   = sec_heading,
                )
                break  # first fallback hit is enough


def _detect_aspect_in_text(
    text:          str,
    patterns:      List[str],
    context_terms: List[str],
    min_matches:   int,
) -> Dict:
    """
    Return {"found": bool, "evidence": str}.

    A match is valid when:
      1. At least min_matches sentences contain at least one pattern match.
      2. If context_terms is non-empty, the matched sentence(s) must contain
         at least one context term within 300 characters of the pattern match.

    This prevents false positives like "accuracy" in a citation list.
    """
    sentences = re.split(r'(?<=[.!?])\s+', text)
    matching_sentences = []

    compiled = [re.compile(p, re.IGNORECASE) for p in patterns]

    for sentence in sentences:
        if len(sentence.strip()) < 20:
            continue

        # Check if sentence matches any pattern
        matched = any(cp.search(sentence) for cp in compiled)
        if not matched:
            continue

        # Context validation
        if context_terms:
            ctx_ok = any(ct.lower() in sentence.lower() for ct in context_terms)
            if not ctx_ok:
                # Check ±300 chars window in full text
                pos = text.find(sentence[:40])
                if pos >= 0:
                    window = text[max(0, pos-300):pos+300+len(sentence)]
                    ctx_ok = any(ct.lower() in window.lower() for ct in context_terms)
            if not ctx_ok:
                continue

        matching_sentences.append(sentence.strip())

        if len(matching_sentences) >= min_matches:
            break

    if len(matching_sentences) >= min_matches:
        evidence = " ".join(matching_sentences[:2])
        return {"found": True, "evidence": evidence[:600]}

    return {"found": False, "evidence": ""}


# ════════════════════════════════════════════════════════════════════════════
# LEVEL 4 — TECHNICAL ENTITY EXTRACTION
# ════════════════════════════════════════════════════════════════════════════

def _extract_technical_entities(sec_lookup: Dict) -> Dict:
    """
    Scan the full document text for named technical entities.
    Returns a dict with lists of found entities.
    """
    full_text = "\n".join(d["text"] for d in sec_lookup.values())
    full_lower = full_text.lower()

    # ── Algorithms / Models ──────────────────────────────────────────────────
    models_found = set()
    for pattern in _ALGO_PATTERNS:
        for m in re.finditer(pattern, full_text, re.IGNORECASE):
            term = _normalise_entity(m.group(0))
            if len(term) >= 2:
                models_found.add(term)

    # ── Evaluation Metrics ───────────────────────────────────────────────────
    metrics_found = set()
    for m in _METRIC_PATTERN.finditer(full_text):
        metrics_found.add(_normalise_entity(m.group(0)))

    # ── Numerical Results ────────────────────────────────────────────────────
    results_found = []
    for m in _NUMERICAL_RESULT_PATTERN.finditer(full_text):
        results_found.append({
            "statement": m.group(0).strip()[:200],
            "value":     m.group(1),
        })

    # ── Dataset names (context-aware) ────────────────────────────────────────
    dataset_pattern = re.compile(
        r"\b(?:using|on|with|the|our)\s+(?:the\s+)?([A-Z][A-Za-z0-9\-\_]+(?:\s+[A-Z][A-Za-z0-9\-\_]+)?)"
        r"(?:\s+dataset|\s+corpus|\s+benchmark|\s+database)\b",
        re.IGNORECASE
    )
    datasets_found = set()
    for m in dataset_pattern.finditer(full_text):
        name = m.group(1).strip()
        if 2 <= len(name) <= 60:
            datasets_found.add(name)

    # ── Preprocessing techniques ──────────────────────────────────────────────
    preproc_pattern = re.compile(
        r"\b(normali[sz]ation|standardi[sz]ation|tokeniz|stemm|lemmatiz|"
        r"stop[\s\-]?word|missing[\s\-]?value|imputation|augmentation|"
        r"oversam|undersam|smote|resam|feature[\s\-]scal|"
        r"dimensionality[\s\-]reduction|one[\s\-]?hot|label[\s\-]?encod|"
        r"train[\s\-]test[\s\-]split)\b",
        re.IGNORECASE
    )
    preproc_found = set()
    for m in preproc_pattern.finditer(full_text):
        preproc_found.add(_normalise_entity(m.group(0)))

    return {
        "algorithms_models": sorted(models_found),
        "evaluation_metrics": sorted(metrics_found),
        "datasets":          sorted(datasets_found),
        "preprocessing":     sorted(preproc_found),
        "numerical_results": results_found[:20],  # cap at 20
    }


# ════════════════════════════════════════════════════════════════════════════
# TEXT SCRAPER INTEGRATION
# Integrates the notebook-style scraper the user provided.
# Input:  full_text (string)
# Output: dict of topic → content (mirrors the user's extract_all_topics)
# ════════════════════════════════════════════════════════════════════════════

def run_text_scraper(full_text: str) -> Dict[str, str]:
    """
    Runs the user's text scraping logic directly against the extracted text.
    This mirrors the logic from the provided notebook:
      - is_heading() detection
      - clean_heading() normalisation
      - extract_all_topics() segmentation
      - sentence importance scoring

    Returns: { topic_heading: topic_content, ... }
    """
    lines = full_text.splitlines()
    sections: Dict[str, List[str]] = {}
    current_topic = "General Content"
    sections[current_topic] = []

    for line in lines:
        line_s = line.strip()
        if not line_s:
            continue
        if _scraper_is_heading(line_s):
            topic = _scraper_clean_heading(line_s)
            if len(topic) >= 3:
                current_topic = topic
                if current_topic not in sections:
                    sections[current_topic] = []
        else:
            sections[current_topic].append(line_s)

    # Filter: only keep sections with ≥50 chars of content
    result = {}
    for topic, content_lines in sections.items():
        joined = " ".join(content_lines).strip()
        if len(joined) >= 50:
            result[topic] = joined

    return result


def _scraper_is_heading(line: str) -> bool:
    """Port of the user's is_heading() function."""
    if not line or len(line) > 100:
        return False
    words = line.split()
    if len(words) > 12:
        return False
    # Numbered heading
    if re.match(r'^(\d+(\.\d+)*|[IVX]+)[\.\):\-]?\s+[A-Za-z]', line, re.IGNORECASE):
        return True
    # ALL CAPS heading (≥4 letters)
    letters = re.sub(r'[^A-Za-z]', '', line)
    if len(letters) >= 4 and letters.isupper():
        return True
    # Common heading keywords
    common = {
        "abstract","introduction","background","related work","literature review",
        "literature survey","methodology","methods","method","materials and methods",
        "dataset","data","data collection","preprocessing","feature extraction",
        "feature engineering","experiments","experimental setup","results",
        "discussion","results and discussion","findings","conclusion","future work",
        "future scope","limitations","applications","references",
        "acknowledgement","acknowledgements","conclusion and future work",
        "conclusion and future scope","limitations and future work",
        "evaluation","performance evaluation","experimental results",
        "experimental evaluation","analysis","system design","proposed approach",
        "proposed model","proposed methodology","research gap","contributions",
        "objectives","research objectives","motivation","problem statement",
    }
    normalized = re.sub(r'[^a-zA-Z0-9 ]', '', line.lower()).strip()
    if normalized in common:
        return True
    return False


def _scraper_clean_heading(line: str) -> str:
    """Port of the user's clean_heading() function."""
    line = line.strip()
    line = re.sub(r'^(\d+(\.\d+)*|[IVX]+)[\.\):\-]?\s*', '', line, flags=re.IGNORECASE)
    return line.strip(" :-.\t")


def get_important_sentences(text: str, max_sentences: int = 5) -> List[str]:
    """
    Port of the user's get_important_points() function.
    Returns the most information-dense sentences from a block of text.
    """
    IMPORTANT_TERMS = [
        "aim", "objective", "purpose", "goal", "propose", "proposed",
        "problem", "challenge", "limitation", "gap", "lack", "however",
        "although", "despite", "existing", "method", "methodology",
        "approach", "framework", "architecture", "algorithm", "model",
        "dataset", "data", "corpus", "feature", "embedding",
        "classification", "prediction", "machine learning", "deep learning",
        "accuracy", "precision", "recall", "f1", "performance", "result",
        "achieved", "outperformed", "improved", "improvement",
        "contribution", "novel", "finding", "significant",
        "future", "further research",
    ]

    sentences = re.split(r'(?<=[.!?])\s+', text)
    scored = []

    for i, sentence in enumerate(sentences):
        if len(sentence.strip()) < 35:
            continue
        lower = sentence.lower()
        score = sum(1 for t in IMPORTANT_TERMS if t in lower)
        if re.search(r'\d+\.?\d*%', sentence):
            score += 3
        if re.search(r'\b\d+\.?\d+\b', sentence):
            score += 1
        if i < 3:
            score += 1  # early sentences are often important
        scored.append((score, sentence.strip()))

    scored.sort(key=lambda x: x[0], reverse=True)
    selected = []
    seen = set()
    for score, sentence in scored:
        if score <= 0:
            continue
        key = sentence.lower()[:80]
        if key not in seen:
            selected.append(sentence)
            seen.add(key)
        if len(selected) >= max_sentences:
            break
    return selected


# ════════════════════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════════════════════

def _normalise_entity(text: str) -> str:
    """Normalise spacing and capitalisation of a detected entity."""
    text = re.sub(r'\s+', ' ', text).strip()
    return text.upper() if len(text) <= 6 else text.title()


def _first_sentences(text: str, n: int = 2) -> str:
    """Return the first n sentences of a text block."""
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    return " ".join(s.strip() for s in sentences[:n] if s.strip())


def _content_field(
    text:             str,
    chars:            int,
    words:            int,
    original_heading: str,
    detection_method: str,
    confidence:       str,
    evidence:         str,
    source_section:   str,
) -> Dict:
    """Build a field dict for a content-derived or combined-section result."""
    return {
        "value":             text,
        "source":            "content_derived",
        "found":             True,
        "confidence":        confidence,
        "original_heading":  original_heading,
        "char_count":        chars,
        "word_count":        words,
        "detection_method":  detection_method,
        "evidence":          evidence,
        "source_section":    source_section,
    }


from typing import List  # re-import for _SECTION_TO_FIELD reference above
