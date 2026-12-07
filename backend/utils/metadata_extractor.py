"""
metadata_extractor.py
---------------------
Extracts bibliographic metadata from research paper text using
rule-based heuristics and regular expressions.

Design principles:
  - Never invent information. Unresolved fields → "Not found".
  - Every field has an independent extractor function.
  - Each field also reports a confidence level: "high" | "medium" | "low".
  - Works on raw extracted text — no NLP library required.
  - All logic is concentrated in the first 1-2 pages (the header block),
    except DOI and year which also scan the full document as a fallback.

Output schema (one dict per paper):
{
    "title":       { "value": str, "confidence": str },
    "authors":     { "value": list[str], "confidence": str },
    "year":        { "value": str, "confidence": str },
    "doi":         { "value": str, "confidence": str },
    "journal":     { "value": str, "confidence": str },
    "conference":  { "value": str, "confidence": str },
    "publisher":   { "value": str, "confidence": str },
    "keywords":    { "value": list[str], "confidence": str },
    "source_file": str,
    "extraction_notes": list[str]
}
"""

import re
from typing import List, Optional, Tuple


# ── Constants ─────────────────────────────────────────────────────────────────

NOT_FOUND = "Not found"

# Year must be a 4-digit number in a plausible range for academic publishing
_YEAR_MIN = 1950
_YEAR_MAX = 2030

# Context words that raise confidence when found near a year
_YEAR_CONTEXT = re.compile(
    r"(?:©|copyright|\bpublished\b|\breceived\b|\baccepted\b|"
    r"\bproceedings\b|\bjournal\b|\bvolume\b|\bvol\b\.|\bissue\b|"
    r"\bconference\b|\bworkshop\b|\bsymposium\b|\bversion\b)",
    re.IGNORECASE
)

# DOI canonical pattern: 10.NNNN/suffix
_DOI_CORE = r"10\.\d{4,9}/[^\s\"'<>\]\[,;)]+"

# Various prefix forms seen in PDFs
_DOI_RE = re.compile(
    r"(?:doi\s*:\s*|DOI\s*:\s*|https?://(?:dx\.)?doi\.org/)?"
    + _DOI_CORE,
    re.IGNORECASE
)

# Standalone DOI (no prefix required — used in fallback full-text search)
_DOI_BARE = re.compile(_DOI_CORE, re.IGNORECASE)

# Journal markers
_JOURNAL_MARKERS = re.compile(
    r"\b(?:Journal\s+of|Transactions\s+on|Letters\s+on|Letters\s+in|"
    r"Reviews\s+in|Review\s+of|Annals\s+of|Advances\s+in|"
    r"International\s+Journal|European\s+Journal|"
    r"IEEE\s+\w|ACM\s+\w|Springer|Elsevier|Wiley|Nature\s+\w|"
    r"Science\s+\w|PLOS\s+ONE|PLOS|arXiv)\b",
    re.IGNORECASE
)

# Conference markers
_CONFERENCE_MARKERS = re.compile(
    r"\b(?:Proceedings\s+of|Proceedings\s+in|Conference\s+on|"
    r"Workshop\s+on|Symposium\s+on|International\s+Conference|"
    r"Annual\s+Conference|CVPR|NeurIPS|NIPS|ICML|ICLR|AAAI|IJCAI|"
    r"ACL|EMNLP|NAACL|ECCV|ICCV|ICRA|IROS|SIGKDD|KDD|WWW|WSDM|"
    r"CIKM|SIGIR|RecSys|INTERSPEECH|ICASSP)\b",
    re.IGNORECASE
)

# Publisher names (searched in journal / conference line context)
_PUBLISHER_NAMES = [
    "IEEE", "ACM", "Springer", "Elsevier", "Wiley", "Nature",
    "PMLR", "arXiv", "USENIX", "SIAM", "Oxford University Press",
    "Cambridge University Press", "Taylor & Francis", "Hindawi",
    "MDPI", "Frontiers", "Public Library of Science"
]

# Keywords section markers
_KEYWORDS_MARKER = re.compile(
    r"^[\s\-–—]*(?:keywords?|key\s+words?|index\s+terms?)\s*[:\-–—]",
    re.IGNORECASE
)

# Lines that are definitely NOT a title
_NON_TITLE_RE = re.compile(
    r"(?:^https?://|^www\.|^\s*[+#*†‡\u2217�]+\s*|@|\bDOI\b|\bdoi\b|\bCite\s+as\s*:|"
    r"\bProceedings\b|\bJournal\b|\bConference\b|\bWorkshop\b|"
    r"\bSymposium\b|\bAbstract\b|\bKeywords?\b|\bIndex Terms\b|"
    r"\bReceived\b|\bAccepted\b|\bPublished\b|"
    r"^\d+$|^[Pp]age\s+\d+|©|\bCopyright\b|"
    r"\bUniversity\b|\bInstitute\b|\bDepartment\b|\bLaboratory\b|"
    r"\bSchool\s+of\b|\bFaculty\b|^\s*\{|\bORCID\b)",
    re.IGNORECASE
)

# Short professional-role fragments in journal front matter can resemble
# personal names to the capitalization-based author parser.
_NON_AUTHOR_ROLE_RE = re.compile(
    r"\b(?:analyst|economist|researcher|professor|lecturer|student|"
    r"consultant|editor|corresponding\s+author)\b",
    re.IGNORECASE,
)

# Author-name heuristics: "Firstname Lastname" or "F. Lastname"
_AUTHOR_NAME_RE = re.compile(
    r"^[A-Z][a-z][\w\-\.\']*(?:\s+[A-Z]\.)*\s+[A-Z][a-z][\w\-]*"
    r"(?:\s*,\s*[A-Z][a-z][\w\-\.\']*(?:\s+[A-Z]\.)*\s+[A-Z][a-z][\w\-]*)*"
    r"(?:\s*(?:and|&)\s+[A-Z][a-z][\w\-\.\']*(?:\s+[A-Z]\.)*\s+[A-Z][a-z][\w\-]*)?$"
)

# Lines that are definitely affiliations (not authors)
_AFFILIATION_RE = re.compile(
    r"(?:University|Institute|Department|School\s+of|College\s+of|"
    r"Laboratory|Lab\b|Faculty|Centre|Center|Research\s+Group|"
    r"@|\bInc\b|\bLtd\b|\bCorp\b|\bCo\.\b|"
    r"\bUSA\b|\bUK\b|\bUnited\s+States\b|\bChina\b|\bIndia\b|\bGermany\b|\bFrance\b|"
    r"\bCA\b|\bNY\b|[A-Z]{2}\s+\d{5})",
    re.IGNORECASE
)


# ── Public API ────────────────────────────────────────────────────────────────

def extract_metadata(pages: List[dict], source_file: str = "") -> dict:
    """
    Extract metadata from a list of page dicts (as returned by pdf_extractor
    or text_cleaner).

    Uses the raw_text key if available (preferred for metadata, as cleaning
    may have removed some layout cues), falls back to 'text'.

    Returns the metadata dict described in the module docstring.
    """
    notes: List[str] = []

    # ── Build the header block (pages 1 and 2, raw text preferred) ────────────
    header_pages = pages[:2]
    header_lines: List[str] = []
    full_lines:   List[str] = []

    for page in pages:
        text = page.get("raw_text") or page.get("text", "")
        lines = [l for l in text.splitlines() if l.strip()]
        full_lines.extend(lines)

    for page in header_pages:
        text = page.get("raw_text") or page.get("text", "")
        lines = [l for l in text.splitlines() if l.strip()]
        header_lines.extend(lines)

    front_matter_lines = _before_abstract(header_lines)

    # ── Extract each field ────────────────────────────────────────────────────
    title      = _extract_title(header_lines, notes)
    authors    = _extract_authors(header_lines, notes)
    year       = _extract_year(front_matter_lines, front_matter_lines, notes)
    doi        = _extract_doi(front_matter_lines, front_matter_lines, notes)
    journal    = _extract_journal(header_lines, notes)
    conference = _extract_conference(header_lines, notes)
    publisher  = _extract_publisher(header_lines, journal["value"], conference["value"], notes)
    keywords   = _extract_keywords(header_lines, full_lines, notes)

    return {
        "title":            title,
        "authors":          authors,
        "year":             year,
        "doi":              doi,
        "journal":          journal,
        "conference":       conference,
        "publisher":        publisher,
        "keywords":         keywords,
        "source_file":      source_file,
        "extraction_notes": notes,
    }


def _before_abstract(lines: List[str]) -> List[str]:
    """Restrict bibliographic date/DOI search to the paper's front matter."""
    for index, line in enumerate(lines):
        if re.match(r"^\s*(?:abstract|summary)\s*[:.]?\s*$", line, re.IGNORECASE):
            return lines[:index]
    return lines


# ── Title ─────────────────────────────────────────────────────────────────────

def _extract_title(header_lines: List[str], notes: List[str]) -> dict:
    """
    Identify the paper title from the top of page 1.

    Scoring heuristics (higher is better):
      +3  Line is in the first 15 lines of the header
      +2  Starts with a capital letter
      +2  Mixed case (not all-caps, not all-lowercase)
      +1  Length between 20 and 180 characters
      +1  Does not end with a period
      -5  Matches _NON_TITLE_RE (disqualifying patterns)
      -3  Looks like an author line
      -2  Very short (< 10 chars) or very long (> 200 chars)
    """
    candidates = []

    for idx, line in enumerate(header_lines[:40]):
        text = line.strip()
        if not text or len(text) < 8:
            continue

        score = 0

        # Disqualifying check first
        if _NON_TITLE_RE.search(text):
            continue

        # Positional bonus (earlier = more likely title)
        if idx < 5:
            score += 4
        elif idx < 10:
            score += 3
        elif idx < 15:
            score += 2
        elif idx < 25:
            score += 1

        # Capitalisation
        if text[0].isupper():
            score += 2

        # Mixed case (not ALL CAPS acronym lines)
        has_lower = any(c.islower() for c in text)
        has_upper = any(c.isupper() for c in text)
        if has_lower and has_upper:
            score += 2

        # Reasonable length
        if 20 <= len(text) <= 180:
            score += 1
        elif len(text) < 10 or len(text) > 200:
            score -= 2

        # Does not end with a period (titles rarely do)
        if not text.endswith("."):
            score += 1

        # Penalise author-like lines
        if _AUTHOR_NAME_RE.match(text):
            score -= 3

        # Penalise lines that are mostly numbers
        digit_ratio = sum(c.isdigit() for c in text) / max(len(text), 1)
        if digit_ratio > 0.3:
            score -= 3

        candidates.append((score, idx, text))

    if not candidates:
        notes.append("Title: no candidate lines found.")
        return {"value": NOT_FOUND, "confidence": "low"}

    # Sort by score descending; break ties by position (earlier = better)
    candidates.sort(key=lambda x: (-x[0], x[1]))
    best_score, best_idx, best_text = candidates[0]

    # Titles commonly wrap across several lines. Join adjacent title-like
    # fragments, stopping at author, affiliation, citation, or section cues.
    next_idx = best_idx + 1
    while next_idx < min(best_idx + 4, len(header_lines)):
        next_line = header_lines[next_idx].strip()
        if (not next_line or len(next_line) > 120
                or _NON_TITLE_RE.search(next_line)
                or _AUTHOR_NAME_RE.match(next_line)
                or _parse_author_line(next_line)
                or re.search(r",\s*[A-Z][a-z]", next_line)
                or _KEYWORDS_MARKER.match(next_line)
                or re.match(r"^(?:abstract|summary)\b", next_line, re.IGNORECASE)
                or len(best_text) + len(next_line) > 240):
            break
        # A title continuation usually follows an unclosed line; a clean,
        # short name line is a boundary even when it lacks affiliation markers.
        if best_text.endswith((".", "?", "!")):
            break
        best_text += " " + next_line
        next_idx += 1
        notes.append("Title: joined wrapped front-matter lines.")

    # Drop a trailing footnote marker that PDF extractors commonly attach to
    # the last title line; it is not part of the bibliographic title.
    best_text = re.sub(r"[\s†‡*\u2217]+$", "", best_text).strip()

    # Assign confidence based on score
    if best_score >= 7:
        confidence = "high"
    elif best_score >= 4:
        confidence = "medium"
    else:
        confidence = "low"
        notes.append(f"Title: low-confidence extraction (score={best_score}).")

    return {"value": best_text, "confidence": confidence}


# ── Authors ───────────────────────────────────────────────────────────────────

def _extract_authors(header_lines: List[str], notes: List[str]) -> dict:
    """
    Find the author line(s) — typically just after the title, before abstract.
    Returns a list of individual author name strings.
    """
    authors: List[str] = []
    confidence = "low"

    for index, line in enumerate(header_lines[:35]):
        text = line.strip()
        if not text:
            continue

        # Stop before the abstract so section headings and cited names cannot
        # leak into bibliographic metadata.
        if re.match(r"^\s*(?:abstract|summary)\b", text, re.IGNORECASE):
            break

        # Hard skip: clearly an affiliation or venue line
        if _AFFILIATION_RE.search(text) or _NON_AUTHOR_ROLE_RE.search(text):
            continue
        if _NON_TITLE_RE.search(text):
            continue

        # Attempt to parse as an author line
        parsed = _parse_author_line(text)
        nearby_lines = header_lines[max(0, index - 1):index + 3]
        author_context = any(
            re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", candidate)
            or _AFFILIATION_RE.search(candidate)
            for candidate in nearby_lines
        )
        if parsed and author_context:
            authors.extend(parsed)
            confidence = "medium"

    # Deduplicate while preserving order
    seen = set()
    unique_authors = []
    for a in authors:
        key = a.lower().strip()
        if key and key not in seen:
            seen.add(key)
            unique_authors.append(a.strip())

    if not unique_authors:
        notes.append("Authors: no author lines identified.")
        return {"value": [], "confidence": "low"}

    # If we found authors and they look like real names, upgrade confidence
    if len(unique_authors) >= 2:
        confidence = "high"
    elif len(unique_authors) == 1:
        confidence = "medium"

    return {"value": unique_authors, "confidence": confidence}


def _parse_author_line(text: str) -> List[str]:
    """
    Attempt to extract a list of author names from a single line of text.
    Returns an empty list if the line does not look like an author line.
    """
    # Remove affiliation superscripts: digits immediately after a name token
    # e.g. "John Smith1,2, Jane Doe3" → "John Smith, Jane Doe"
    cleaned = re.sub(r"(?<=[a-zA-Z])\d+(?:[,\d]*)", "", text)
    cleaned = cleaned.strip()

    # Split on common separators: comma + optional space, semicolon, " and ", " & "
    parts = re.split(r"\s*(?:,|;)\s*|\s+(?:and|&)\s+", cleaned)
    parts = [p.strip() for p in parts if p.strip()]

    valid = []
    for part in parts:
        part = re.sub(r"\s+[a-z][+#*?†‡\u2217�]*$", "", part).strip()
        part = re.sub(r"[?†‡*\u2217�]+$", "", part).strip()
        # Each part should look like a name: at least two words, each starting capital
        words = part.split()
        if len(words) < 2:
            continue
        if not all(re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'.-]*", word)
                   for word in words):
            continue
        # Each word (ignoring particles like 'de', 'van', 'von') starts with capital
        name_words = [w for w in words if len(w) > 2]
        if not name_words:
            continue
        if not all(w[0].isupper() or w.lower() in ("de", "van", "von", "der", "le", "la")
                   for w in name_words):
            continue
        # Reject if part contains institutional words
        if _AFFILIATION_RE.search(part):
            continue
        # Reject if part contains non-name characters
        if re.search(r"[@\{\}\[\]<>:=]", part):
            continue
        # Reasonable name length
        if len(part) > 60 or len(part) < 4:
            continue
        valid.append(part)

    return valid


# ── Year ──────────────────────────────────────────────────────────────────────

def _extract_year(
    header_lines: List[str],
    full_lines:   List[str],
    notes:        List[str]
) -> dict:
    """Extract the most-supported version/publication year from front matter."""
    hits = []
    for idx, line in enumerate(header_lines):
        for match in re.finditer(r"\b((?:19|20)\d{2})\b", line):
            year = int(match.group(1))
            if not (_YEAR_MIN <= year <= _YEAR_MAX):
                continue
            if re.search(r"\b(?:this version|published|copyright|accepted)\b",
                         line, re.IGNORECASE):
                context_score = 2
            elif re.search(r"\b(?:first version|version|received)\b",
                           line, re.IGNORECASE):
                context_score = 1
            else:
                context_score = 0
            hits.append((year, context_score, idx))

    if not hits:
        notes.append("Year: no 4-digit year found in the paper's front matter.")
        return {"value": NOT_FOUND, "confidence": "low"}

    hits.sort(key=lambda item: (-item[1], -item[0], item[2]))
    year, context_score, _ = hits[0]
    years = {item[0] for item in hits}
    confidence = "high" if context_score == 2 else "medium" if context_score else "low"
    if len(years) > 1:
        confidence = "medium"
        notes.append(
            "Year: multiple dates appear in the front matter; selected the "
            "best-supported version/publication date."
        )
    return {"value": str(year), "confidence": confidence}


# ── DOI ───────────────────────────────────────────────────────────────────────

def _extract_doi(
    header_lines: List[str],
    full_lines:   List[str],
    notes:        List[str]
) -> dict:
    """
    Find a DOI using the canonical 10.NNNN/suffix pattern.
    Checks header block first, then full document.
    """
    # DOI-looking strings in references may belong to cited work.
    search_lines = header_lines

    for line in search_lines:
        # Try full DOI pattern with prefix
        m = _DOI_RE.search(line)
        if m:
            doi_raw = m.group(0)
            # Ensure it actually contains the 10. core
            if re.search(_DOI_CORE, doi_raw, re.IGNORECASE):
                doi_clean = _clean_doi(doi_raw)
                return {"value": doi_clean, "confidence": "high"}

        # Fallback: bare DOI without prefix
        m2 = _DOI_BARE.search(line)
        if m2:
            doi_clean = _clean_doi(m2.group(0))
            return {"value": doi_clean, "confidence": "high"}

    notes.append("DOI: not found.")
    return {"value": NOT_FOUND, "confidence": "low"}


def _clean_doi(raw: str) -> str:
    """Strip any URL prefix from the DOI, keeping only 10.NNNN/..."""
    # Extract just the 10.xxx/... part
    m = re.search(_DOI_CORE, raw, re.IGNORECASE)
    if m:
        doi = m.group(0).rstrip(".,;)")
        return doi
    return raw.strip()


# ── Journal ───────────────────────────────────────────────────────────────────

def _extract_journal(header_lines: List[str], notes: List[str]) -> dict:
    """
    Find a journal name. Looks for lines matching journal marker patterns
    in the first page header block.
    """
    for line in header_lines:
        text = line.strip()
        if not text:
            continue
        # Skip conference lines — will be handled separately
        if _CONFERENCE_MARKERS.search(text):
            continue
        if _JOURNAL_MARKERS.search(text):
            # Clean up the line: remove volume/issue/page info after a comma
            journal = _trim_venue_line(text)
            if journal:
                return {"value": journal, "confidence": "medium"}

    notes.append("Journal: not identified.")
    return {"value": NOT_FOUND, "confidence": "low"}


# ── Conference ────────────────────────────────────────────────────────────────

def _extract_conference(header_lines: List[str], notes: List[str]) -> dict:
    """
    Find a conference name. Looks for lines matching conference marker patterns.
    """
    for line in header_lines:
        text = line.strip()
        if not text:
            continue
        if _CONFERENCE_MARKERS.search(text):
            conf = _trim_venue_line(text)
            if conf:
                return {"value": conf, "confidence": "medium"}

    notes.append("Conference: not identified.")
    return {"value": NOT_FOUND, "confidence": "low"}


def _trim_venue_line(text: str) -> str:
    """
    Remove trailing volume/issue/page/year information from a venue line.
    Example: "Journal of AI Research, Vol. 12, pp. 1-20, 2024"
             → "Journal of AI Research"
    """
    # Cut at common trailing patterns
    text = re.sub(
        r",?\s*(?:Vol(?:ume)?\.?\s*\d+|Issue\s*\d+|No\.?\s*\d+|"
        r"pp\.\s*\d+|pages?\s*\d+|\(\d{4}\)|\b\d{4}\b).*$",
        "", text, flags=re.IGNORECASE
    ).strip()
    # Remove trailing punctuation
    text = text.rstrip(".,;:-")
    return text.strip() if len(text) > 3 else ""


# ── Publisher ─────────────────────────────────────────────────────────────────

def _extract_publisher(
    header_lines: List[str],
    journal_val:  str,
    conf_val:     str,
    notes:        List[str]
) -> dict:
    """
    Identify publisher by looking for known publisher names in the header
    block, or inferring from the journal/conference name.
    """
    # First try to infer from already-found journal/conference
    combined = (journal_val + " " + conf_val).lower()
    if "ieee" in combined:
        return {"value": "IEEE", "confidence": "high"}
    if "acm" in combined:
        return {"value": "ACM", "confidence": "high"}
    if "springer" in combined:
        return {"value": "Springer", "confidence": "high"}
    if "elsevier" in combined:
        return {"value": "Elsevier", "confidence": "high"}
    if "pmlr" in combined or "proceedings of machine learning" in combined:
        return {"value": "PMLR", "confidence": "high"}
    if "arxiv" in combined:
        return {"value": "arXiv", "confidence": "high"}
    if "nature" in combined:
        return {"value": "Nature Publishing Group", "confidence": "medium"}
    if "wiley" in combined:
        return {"value": "Wiley", "confidence": "high"}

    # Search header lines for publisher names
    for line in header_lines:
        text_lower = line.lower()
        for pub in _PUBLISHER_NAMES:
            if pub.lower() in text_lower:
                return {"value": pub, "confidence": "medium"}

    notes.append("Publisher: not identified.")
    return {"value": NOT_FOUND, "confidence": "low"}


# ── Keywords ──────────────────────────────────────────────────────────────────

def _extract_keywords(
    header_lines: List[str],
    full_lines:   List[str],
    notes:        List[str]
) -> dict:
    """
    Find the keywords section. Searches for a line starting with
    "Keywords:", "Key words:", or "Index Terms:" and extracts what follows.
    """
    # Search header first, then full document
    search_lines = header_lines + [
        l for l in full_lines
        if re.search(r"keyword|index\s+term", l, re.IGNORECASE)
    ]

    for idx, line in enumerate(search_lines):
        if _KEYWORDS_MARKER.match(line):
            # Everything after the colon/dash on this line
            kw_text = re.split(r"[:\-–—]", line, maxsplit=1)[-1].strip()

            # If the keyword line is short, also grab the next line
            if len(kw_text) < 20 and idx + 1 < len(search_lines):
                next_line = search_lines[idx + 1].strip()
                # Don't grab abstract or section headers
                if (next_line
                        and not re.search(r"^\s*(?:abstract|introduction|1\.)\b",
                                          next_line, re.IGNORECASE)):
                    kw_text = (kw_text + " " + next_line).strip()

            keywords = _split_keywords(kw_text)
            if keywords:
                return {"value": keywords, "confidence": "high"}

    notes.append("Keywords: no keywords section found.")
    return {"value": [], "confidence": "low"}


def _split_keywords(text: str) -> List[str]:
    """Split a keyword string on semicolons, commas, or middle-dot separators."""
    # Try semicolon first (most unambiguous)
    if ";" in text:
        parts = text.split(";")
    elif "·" in text or "•" in text:
        parts = re.split(r"[·•]", text)
    else:
        # Comma-split — but be careful: "Natural Language Processing, Machine Learning"
        # is fine, but "Smith, J., Jones, A." is authors (won't reach here normally)
        parts = text.split(",")

    cleaned = []
    for p in parts:
        kw = p.strip().strip(".,;-–—")
        # Each keyword should be short (< 60 chars) and non-empty
        if kw and 2 <= len(kw) <= 60:
            cleaned.append(kw)
    return cleaned
