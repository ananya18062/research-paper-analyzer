# Research Paper Content Analyzer
## Complete Project Documentation

---

## Table of Contents

1. [Abstract](#abstract)
2. [Problem Statement](#problem-statement)
3. [Motivation](#motivation)
4. [Objectives](#objectives)
5. [Proposed Solution](#proposed-solution)
6. [System Workflow](#system-workflow)
7. [System Architecture](#system-architecture)
8. [Module Descriptions](#module-descriptions)
9. [Technology Stack](#technology-stack)
10. [Data Flow](#data-flow)
11. [Input and Output](#input-and-output)
12. [Research Analysis Method](#research-analysis-method)
13. [Research Gap Assistance](#research-gap-assistance)
14. [Academic Integrity](#academic-integrity)
15. [Limitations](#limitations)
16. [Future Scope](#future-scope)
17. [Testing Summary](#testing-summary)
18. [Viva Questions and Answers](#viva-questions-and-answers)

---

## Abstract

The Research Paper Content Analyzer is a locally deployable web application that automates the extraction, organisation, and comparative analysis of academic research papers in PDF format. The system processes uploaded PDFs through a multi-stage backend pipeline — text extraction, cleaning, metadata identification, section detection, and structured assembly — and presents the results through a responsive browser-based interface. Users can upload multiple papers, read section-wise extracted content, compare papers side-by-side, identify recurring patterns across a corpus, and receive assistance in identifying possible research gaps. All analysis is performed using rule-based text processing; no external AI service, cloud dependency, or database is required.

---

## Problem Statement

Academic researchers and students conducting literature reviews face several practical difficulties when working with large collections of research papers:

1. **Volume** — A single literature review may require reading 10 to 50 or more papers. Reading each paper fully and extracting relevant information manually is time-intensive.

2. **Inconsistent structure** — Different papers use different section headings for the same content. One paper calls it "Methodology", another calls it "Proposed Approach", a third calls it "Materials and Methods". Finding the same type of content across multiple papers requires recognising these variations.

3. **Comparison difficulty** — Comparing the datasets, algorithms, evaluation metrics, and results of three or more papers side-by-side is difficult without a structured tool. Researchers typically do this manually in a spreadsheet or by keeping notes, which is error-prone.

4. **Gap identification** — Identifying what has not been studied — the research gap — requires carefully reading the limitations, future work, and conclusions of multiple papers, then synthesising them. This is cognitively demanding and easy to miss.

5. **Metadata management** — Keeping track of which paper was published where, by whom, in which year, with which DOI, is typically done manually in reference managers that are disconnected from the actual content analysis.

6. **Long sections** — Sections like the Literature Review or Methodology in long papers may span several pages. Extracting and displaying just those sections for quick reference is not straightforward without tooling.

---

## Motivation

This project was motivated by the real workflow challenges faced during academic literature surveys. The goal is not to replace researcher judgment but to automate the mechanical, time-consuming parts of literature review — extraction, organisation, and comparison — so that the researcher can spend more time on analysis and synthesis.

The system is deliberately conservative: it preserves complete text without summarisation, marks all unavailable information explicitly, and clearly labels any system-generated observation as distinct from information extracted from the papers.

---

## Objectives

1. Extract complete text from research-paper PDFs without truncation.
2. Clean the extracted text conservatively while preserving all research content.
3. Extract available bibliographic metadata from each paper.
4. Identify major section headings across different paper formats and naming conventions.
5. Extract the complete textual content of each identified section.
6. Organise all extracted information into a standardised, structured representation per paper.
7. Provide a clean, readable browser interface for navigating paper content.
8. Enable side-by-side comparison of multiple papers across all extracted fields.
9. Identify recurring patterns (algorithms, datasets, metrics, limitations, future work) across a paper corpus.
10. Assist researchers in identifying possible research gaps by analysing extracted evidence.
11. Maintain full traceability between all displayed information and its source paper and section.

---

## Proposed Solution

A multi-stage, rule-based text-processing pipeline implemented in Python (Flask backend) with a vanilla HTML/CSS/JavaScript frontend. The system:

- Receives PDF uploads, validates them, and stores them locally.
- Runs each PDF through a sequential processing pipeline that extracts, cleans, structures, and organises the paper content.
- Returns a fully structured JSON document per paper to the browser.
- Provides interactive views for reading, comparing, and analysing the extracted content.
- Uses no external AI service, cloud API, or machine learning model for any core functionality.

---

## System Workflow

```
1. PDF Upload
   User selects one or more PDF files via drag-and-drop or file browser.
   Client-side validation checks extension, MIME type, and size.
         ↓
2. PDF Validation (Backend)
   5-layer server-side validation:
   extension check → MIME type check → size limit (50 MB) →
   empty-file check → magic-bytes check (%PDF header).
   Invalid files are rejected with a clear error message.
         ↓
3. Text Extraction
   pdfplumber opens the PDF and reads text from each page individually.
   Pages with fewer than 30 characters of text are flagged as scanned/image pages.
   The complete raw text is stored per page with no truncation.
         ↓
4. Text Cleaning
   10 conservative cleaning operations are applied:
   ligature decoding → Unicode normalisation → control-character removal →
   trailing-space stripping → mid-line space collapsing → hyphenation rejoining →
   page-number removal → repeated header/footer removal →
   blank-line collapsing → final trim.
   Both raw_text and cleaned_text are preserved.
         ↓
5. Metadata Extraction
   The first 1–2 pages are searched for bibliographic fields:
   title (heuristic scoring) → authors (name-pattern matching) →
   year (contextual year search) → DOI (canonical regex) →
   journal → conference → publisher → keywords.
   Each field includes a confidence level (high / medium / low).
   Fields that cannot be reliably identified are marked "Not found".
         ↓
6. Section Identification
   Every line is tested against a 100+ entry alias map
   after stripping numbering prefixes and trailing punctuation.
   Both the original heading and its standard category are preserved.
   Three-layer fallback specifically for Conclusion and References.
         ↓
7. Section Content Extraction
   Section boundaries (line numbers) from Step 6 are used as slice markers.
   All lines between heading N and heading N+1 become the content of section N.
   No character limit. Missing canonical sections are tracked explicitly.
         ↓
8. Structured Paper Representation
   Metadata and section content are assembled into one unified document
   with 5 groups and 27 fields. Coverage percentage is computed.
   Every missing field is stored as "Not found in paper" — never blank.
         ↓
9. Paper Reading Interface (Frontend)
   The structured document is displayed in a two-column layout:
   sidebar (upload, paper list) + main area (hero banner, section nav, content panels).
   Section navigation allows instant access to any section.
   Long sections use scrollable viewers with an Expand button.
         ↓
10. Multi-Paper Comparison
    User selects 2+ papers and desired fields via a modal dialog.
    A side-by-side table is rendered with one column per paper.
    Rows where values differ are highlighted.
    Long cell content is truncated with a "Show more" toggle.
         ↓
11. Research Pattern Analysis
    Keyword frequency counting across 6 categories:
    research themes → algorithms → datasets → evaluation metrics →
    repeated limitations → common future-work directions.
    Each result shows count, percentage, and which papers contributed.
         ↓
12. Research Gap Assistance
    Three types of observations are generated and clearly labelled:
    Explicit Gaps (from paper text) →
    Repeated Gaps (same theme across ≥2 papers) →
    Possible System-Identified Gaps (structural comparisons).
    A permanent disclaimer states that the system assists the researcher;
    it does not replace researcher judgment.
```

---

## System Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    BROWSER (Client)                          │
│   HTML + CSS + JavaScript (no framework)                     │
│   Single-page application — frontend/index.html              │
│                                                              │
│   Upload → Analyze → Read → Compare → Patterns → Gaps       │
│   (All views after initial analysis: no further API calls)   │
└──────────────────────────┬───────────────────────────────────┘
                           │ POST /api/upload
                           │ POST /api/analyze
                           │ GET  /api/status
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                    FLASK SERVER (Backend)                     │
│   backend/app.py — 9 REST endpoints                          │
│                                                              │
│   /api/upload  → file_validator → save to uploads/           │
│   /api/analyze →                                             │
│     pdf_extractor                                            │
│       → text_cleaner                                         │
│         → metadata_extractor                                 │
│           → section_detector                                 │
│             → section_extractor                              │
│               → paper_structure                              │
│                 → JSON response                              │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                    LOCAL FILESYSTEM                          │
│   uploads/   — stored PDFs with timestamped filenames        │
└──────────────────────────────────────────────────────────────┘
```

---

## Module Descriptions

### Backend Modules

---

#### `backend/app.py`
**Purpose:** Flask web server. Entry point for all backend requests.

**Input:** HTTP requests from the browser.

**Processing:**
- Registers 9 REST endpoints.
- `/api/upload` — receives multipart PDF uploads, calls `file_validator`, saves files.
- `/api/analyze` — master endpoint; chains all processing modules for one or more files.
- `/api/extract`, `/api/clean`, `/api/metadata`, `/api/sections`, `/api/section-content` — intermediate endpoints for individual pipeline stages (useful for debugging).
- `/api/status` — returns server health information.

**Output:** JSON responses.

**Dependencies:** Flask, flask-cors, werkzeug, all backend utils.

**Connects to:** All `utils/` modules are called from here.

---

#### `backend/utils/file_validator.py`
**Purpose:** Validates uploaded files before any processing.

**Input:** A Werkzeug `FileStorage` object from an upload request.

**Processing:** Five sequential checks:
1. Extension must be `.pdf`
2. MIME type must be `application/pdf`
3. File size must be ≤ 50 MB
4. File must not be 0 bytes
5. First 4 bytes must be `%PDF` (magic bytes)

**Output:** `{ "valid": True/False, "error": "reason or None" }`

**Dependencies:** Python standard library (`os`).

**Connects to:** Called by `app.py` `/api/upload` before saving any file.

---

#### `backend/utils/pdf_extractor.py`
**Purpose:** Extracts raw text from a PDF file page by page.

**Input:** Absolute file path to a saved PDF.

**Processing:**
- Opens the file with pdfplumber.
- Extracts text from each page using `page.extract_text()`.
- Pages returning `None` or fewer than 30 characters are flagged as scanned/image pages.
- Minimal whitespace normalisation (collapses 3+ consecutive newlines to 2).
- Determines overall status: `"success"` / `"partial"` / `"scanned"` / `"error"`.

**Output:**
```json
{
  "status": "success",
  "filename": "paper.pdf",
  "page_count": 12,
  "total_char_count": 52847,
  "scanned_page_count": 0,
  "warnings": [],
  "pages": [
    { "page_number": 1, "char_count": 4213, "text": "...", "is_scanned": false }
  ]
}
```

**Dependencies:** `pdfplumber`, `os`, `re`.

**Connects to:** Called by `app.py`; its output is passed to `text_cleaner`.

---

#### `backend/utils/text_cleaner.py`
**Purpose:** Cleans raw extracted text while preserving all research content.

**Input:** List of page dicts from `pdf_extractor`.

**Processing (10 operations in order):**
1. Decode PDF ligature characters (ﬁ→fi, ﬀ→ff, etc.)
2. Unicode NFC normalisation
3. Remove control characters (form-feed, carriage return, zero-width spaces)
4. Strip trailing whitespace from every line
5. Collapse multiple spaces within a line
6. Rejoin PDF hyphenation (`algo-\nrithm` → `algorithm`)
7. Remove standalone page-number lines
8. Remove repeated running headers/footers (lines on ≥3 pages)
9. Collapse 3+ consecutive blank lines to 2
10. Strip leading/trailing whitespace from the document

**Output:** Same list of page dicts with two new keys per page:
- `raw_text` — the original text, unchanged
- `cleaned_text` — result after all cleaning steps
- `cleaned_char_count` — character count of the cleaned text

**Dependencies:** `re`, `unicodedata`, `collections`.

**Connects to:** Called after `pdf_extractor`; output passed to `metadata_extractor` and `section_detector`.

---

#### `backend/utils/metadata_extractor.py`
**Purpose:** Extracts bibliographic metadata from the first 1–2 pages of the paper.

**Input:** List of cleaned page dicts (uses `raw_text` key, preferring layout cues over cleaned text).

**Processing (8 fields, each with independent extractor function):**
- **Title** — scored heuristic on first 40 lines (position, capitalisation, length, absence of disqualifying patterns)
- **Authors** — scans first 35 lines for name-pattern lines; skips affiliation lines
- **Year** — finds 4-digit numbers (1950–2030), scored by proximity to context keywords (©, published, proceedings)
- **DOI** — canonical `10.NNNN/suffix` regex with URL prefix stripping
- **Journal** — lines matching journal-name markers (Journal of, Transactions on, IEEE, ACM, etc.)
- **Conference** — lines matching conference markers (Proceedings of, CVPR, NeurIPS, etc.)
- **Publisher** — inferred from journal/conference name; falls back to keyword scan
- **Keywords** — searches for "Keywords:", "Index Terms:" markers

**Output:**
```json
{
  "title":      { "value": "...", "confidence": "high" },
  "authors":    { "value": ["..."], "confidence": "high" },
  "year":       { "value": "2023", "confidence": "high" },
  "doi":        { "value": "10.xxxx/...", "confidence": "high" },
  "journal":    { "value": "Not found", "confidence": "low" },
  "conference": { "value": "...", "confidence": "medium" },
  "publisher":  { "value": "ACM", "confidence": "high" },
  "keywords":   { "value": ["..."], "confidence": "high" },
  "extraction_notes": [...]
}
```

**Dependencies:** `re`.

**Connects to:** Called after `text_cleaner`; output assembled into `paper_structure`.

---

#### `backend/utils/section_detector.py`
**Purpose:** Identifies section boundaries (heading positions) throughout the document.

**Input:** List of cleaned page dicts.

**Processing:**
- Builds a flat list of all lines with their page number and global index.
- For each line: applies hard-reject filter (citations, URLs, separators, figure/table refs) → length filter (≤120 chars) → normalises heading (strips numbering prefix, trailing punctuation, lowercases) → looks up in 100+ entry alias map.
- Two lookup strategies: exact match (confidence "high") and longest-alias substring match (confidence "medium"/"low").
- After `References` is detected, all subsequent lines are skipped (prevents cited titles being detected as headings).
- Post-processing: deduplicates same-category headings within 5 lines.
- Fallback detection for Conclusion (last 30% of document) and References (last 20%, including reference-list entry pattern recognition).

**Output:**
```json
{
  "sections_found": 9,
  "sections": [
    {
      "original_heading": "3.2 Proposed Methodology:",
      "standard_category": "Methodology",
      "page_number": 4,
      "line_number": 187,
      "numbering": "3.2",
      "confidence": "high"
    }
  ],
  "unmatched_headings": ["3.1 Data Augmentation"],
  "warnings": []
}
```

**Dependencies:** `re`.

**Connects to:** Called from `section_extractor`.

---

#### `backend/utils/section_extractor.py`
**Purpose:** Slices the full document text into sections using the boundaries from `section_detector`.

**Input:** List of cleaned page dicts.

**Processing:**
- Rebuilds the flat line list.
- Calls `detect_sections()` to get boundaries.
- Runs fallback detection for Conclusion and References if not found.
- For each section: `content_start = boundary.line_number + 1`, `content_end = next_boundary.line_number`.
- Joins content lines preserving paragraph structure.
- Computes char_count, word_count, line_count per section.
- Compares detected categories against `CANONICAL_SECTIONS` to produce `missing_standard_sections`.

**Output:**
```json
{
  "sections_found": 9,
  "section_content": [
    {
      "standard_category": "Methodology",
      "original_heading": "3.2 Proposed Methodology:",
      "numbering": "3.2",
      "page_number": 4,
      "confidence": "high",
      "content": {
        "text": "In this section...[full text, no truncation]",
        "char_count": 8741,
        "word_count": 1432,
        "line_count": 187,
        "is_empty": false
      }
    }
  ],
  "missing_standard_sections": ["Literature Review"],
  "unmatched_headings": ["3.1 Data Augmentation"],
  "warnings": []
}
```

**Dependencies:** `re`, `section_detector`.

**Connects to:** Called from `paper_structure`; its output is the primary content source.

---

#### `backend/utils/paper_structure.py`
**Purpose:** Assembles one unified structured document per paper from all previous outputs.

**Input:**
- `filename` — saved PDF filename
- `page_count` — from `pdf_extractor`
- `extraction_status` — from `pdf_extractor`
- `metadata` — from `metadata_extractor`
- `content_data` — from `section_extractor`

**Processing:**
- Builds basic_info group (8 fields) from metadata.
- Builds 5 content groups (research_info, technical_info, results_info, direction_info, references_info) from section content.
- Every field uses a consistent schema: `{ value, source, found, confidence, char_count, word_count }`.
- Missing fields are set to `{ "value": "Not found in paper", "found": false }`.
- Computes `coverage_pct = found_fields / total_fields * 100`.

**Output:** Complete paper document with 5 groups, 27 fields, coverage statistics, and warning lists.

**Dependencies:** Python standard library.

**Connects to:** Final assembly step; output returned directly in `/api/analyze` response.

---

### Frontend Files

---

#### `frontend/index.html`
**Purpose:** The single HTML page that constitutes the entire user interface.

**Content:**
- App header with server-status indicator.
- Two-column layout: sidebar (upload + paper list) and main content area.
- Sidebar contains: upload card (drag-drop zone, file queue, progress bar), paper list card with Compare and Gap analysis buttons.
- Main area contains: empty state, paper detail view (hero banner, section nav, accordion body), comparison view, gap analysis view.
- Modal overlay for comparison paper/field selection.

---

#### `frontend/css/style.css`
**Purpose:** All visual styling for the application (~1,690 lines).

**Content:**
- CSS custom properties (design tokens) for colours, spacing, typography.
- Styles for each feature area: upload zone, paper list, hero banner, section navigation, accordion panels, text viewers, comparison table, pattern analysis cards, gap assistance cards.
- Responsive layout with 820px breakpoint (two-column → single-column).

---

#### `frontend/js/main.js`
**Purpose:** Complete frontend application logic (~2,066 lines, vanilla JavaScript).

**Content organised by step:**
- **Step 10** (lines 1–714): Configuration, state management, file selection, upload/analyze flow, paper list, paper detail rendering, helpers.
- **Step 11** (lines 715–1132): Multi-paper comparison — field definitions, modal logic, table rendering, row filtering.
- **Step 12** (lines 1133–1496): Pattern analysis — keyword dictionaries, frequency counting, card rendering.
- **Step 13** (lines 1497–1894): Gap assistance — explicit/repeated/possible gap computation and rendering.
- **Step 14** (lines 1895–end): Error hardening — safe field reader, duplicate detection, error banners, display cap, null guards.

---

## Technology Stack

### Frontend
| Technology | Version | Purpose |
|---|---|---|
| HTML5 | — | Page structure and semantic markup |
| CSS3 | — | Styling, layout (Flexbox/Grid), responsive design |
| JavaScript (ES2020) | — | All application logic; no framework used |

No build tools, no package manager, no framework. The frontend opens directly in any modern browser.

### Backend
| Technology | Version | Purpose |
|---|---|---|
| Python | 3.10+ | Backend language |
| Flask | 3.0.3 | Lightweight web framework for the REST API |
| flask-cors | 4.0.1 | Cross-Origin Resource Sharing (required for browser ↔ localhost) |
| Werkzeug | 3.0.3 | WSGI utilities; `secure_filename()` for path-traversal prevention |
| pdfplumber | 0.11.4 | PDF text extraction with layout preservation |

### Indirect Dependencies (installed with pdfplumber)
| Library | Purpose |
|---|---|
| pdfminer.six | Low-level PDF parsing (used internally by pdfplumber) |
| Pillow | Image handling for PDF pages (used internally by pdfplumber) |

### Python Standard Library (no installation required)
`re`, `os`, `datetime`, `unicodedata`, `collections`

---

## Data Flow

```
[Raw Information — directly from the paper]

PDF file
  → pdfplumber extracts raw text per page
  → raw_text stored (never modified)

[Processed Information — system-organised]

raw_text
  → text_cleaner produces cleaned_text (10 operations)
  → metadata_extractor reads cleaned/raw text → 8 metadata fields
  → section_detector reads cleaned text → section boundary list
  → section_extractor slices cleaned text → section content list
  → paper_structure assembles → 27-field structured document

[System Analysis — computed by comparing multiple papers]

structured documents (2+ papers)
  → comparison module → side-by-side field table
  → pattern analysis module → keyword frequency tables
  → gap assistance module → 3 types of gap observations
```

This three-tier distinction is maintained throughout the system and is visible in the user interface through source labels, confidence badges, and disclaimer banners.

---

## Input and Output

### Input
- One or more research paper PDFs
- Maximum size: 50 MB per file
- Accepted format: PDF with extractable text layer (not scanned)

### Output per Paper
A structured JSON document containing:
- **Basic Information** (8 fields): title, authors, year, DOI, journal, conference, publisher, keywords — each with a confidence level
- **Research Information** (10 fields): abstract, introduction, background, literature review, research problem, objectives, research questions, motivation, research gap, contributions — each with full section text
- **Technical Information** (8 fields): methodology, dataset, data collection, data preprocessing, feature extraction, algorithms/models, experimental setup, evaluation metrics
- **Results** (3 fields): results, findings, discussion
- **Research Direction** (4 fields): limitations, applications, future work, conclusion
- **References** (1 field): complete reference list text
- **Coverage summary**: fields found / total fields / percentage

---

## Research Analysis Method

### Pattern Analysis (Step 12)
Frequency counting across keyword dictionaries. For each category:
- A list of canonical terms is defined, each with common variant strings.
- Each paper's relevant fields are searched for each variant (case-insensitive substring).
- A paper is counted at most once per term (binary per paper, not per occurrence).
- Results are sorted by count descending, with terms appearing in zero papers excluded.

**Categories:** Research Themes, Algorithms/Models, Datasets, Evaluation Metrics, Repeated Limitations, Common Future Work Directions.

**Evidence preserved:** Every result stores the list of paper titles that contributed.

---

## Research Gap Assistance

### How the System Assists with Gap Identification

The system presents three clearly distinguished types of observations. It does not claim to definitively identify research gaps — it assists the researcher by organising evidence from the papers.

#### Type 1 — Explicit Gap
**Definition:** A gap directly stated in the paper's own text.

**How detected:** The system reads the `research_gap` field (if present) and scans the `introduction` and `conclusion` fields for sentences containing explicit gap-indicating language: "research gap", "has not been explored", "no existing work", "open problem", "there is a need", etc.

**Label shown:** `EXPLICIT GAP` — Extracted from Paper

**Researcher action required:** Verify the extracted sentence in the original paper to confirm context.

---

#### Type 2 — Repeated Gap
**Definition:** A limitation or future-work concern appearing across 2 or more papers.

**How detected:** Scans `limitations`, `conclusion`, and `future_work` fields of all papers for 11 known theme keywords. A theme is reported only when found in ≥2 papers.

**Label shown:** `REPEATED GAP` — System-computed frequency

**Researcher action required:** Review the limitations sections of the listed papers to assess whether the theme represents a genuine research challenge.

---

#### Type 3 — Possible System-Identified Gap
**Definition:** A potential research direction inferred from structural comparison of the loaded papers.

**How detected:** Four structural checks:
1. Missing sections across papers (e.g., no paper has a Research Gap section)
2. Dataset diversity (papers use different datasets — direct comparison is difficult)
3. Evaluation metric inconsistency (papers measure performance differently)
4. Unaddressed future-work themes (theme mentioned in conclusions but not addressed in any methodology)

**Label shown:** `POSSIBLE GAP` — System Observation

**Researcher action required:** Verify whether the structural observation corresponds to a genuine gap in the literature. The system note explicitly states this is an observation, not a finding.

---

### Academic Integrity Statement

> **The system assists the researcher in identifying possible research gaps by comparing extracted evidence from multiple papers. It does not replace the researcher's academic judgment. All observations should be verified against the original papers before inclusion in any academic work.**

---

## Academic Integrity

The system includes the following safeguards against fabrication:

| Safeguard | Implementation |
|---|---|
| No fabricated metadata | Fields use `"Not found"` if they cannot be reliably identified; never a guess |
| No fabricated content | Section content is only present if the section was detected; otherwise `"Not found in paper"` |
| Confidence levels | Every metadata field reports a confidence level (high / medium / low) |
| Source labels | Every field in the structured output has a `source` key: `"metadata"`, `"section"`, or `"not_found"` |
| Raw text preserved | `raw_text` is stored separately before cleaning — original always available |
| Extraction vs. analysis | Pattern analysis and gap assistance are permanently labelled as system-computed observations |
| Disclaimer banners | Steps 12 and 13 display permanent academic integrity notices in the UI |
| Evidence tracing | Every gap observation includes the contributing paper titles |
| No empty confidence | A field is either found with evidence or explicitly marked as not found |

---

## Limitations

The following limitations are inherent to the current implementation:

1. **Scanned / image-based PDFs** — PDFs that consist of scanned images rather than a text layer return no extractable text. The system detects and reports this but cannot process such files without OCR (not implemented).

2. **Multi-column layouts** — Some conference papers use a two-column layout. pdfplumber may extract the text in an unexpected reading order (e.g., combining words across columns), affecting section detection quality.

3. **Non-standard section headings** — Papers using domain-specific, non-English, or highly unusual section names will not be detected. The `unmatched_headings` list records numbered headings that were structurally detected but could not be categorised.

4. **Metadata accuracy** — Metadata extraction relies on heuristics. Papers with non-standard first-page layouts (e.g., title on page 2, authors in footnotes) may yield low-confidence or missing metadata fields.

5. **Table and figure extraction** — Tables and figure captions are extracted as plain text and are indistinguishable from body paragraphs. Structured table parsing is not implemented.

6. **Mathematical equations** — LaTeX-rendered equations in PDFs often extract as garbled character sequences. The text is preserved but may not be human-readable.

7. **Keyword list is fixed** — Pattern analysis uses a predefined keyword dictionary. Domain-specific algorithms, datasets, or metrics not in the dictionary will not be counted.

8. **No persistence** — Uploaded files are stored on disk, but browser state (analysed papers, comparison selections) is lost on page reload. There is no database.

9. **Single-user, local deployment** — The system is designed for local use by a single researcher. It is not suitable for shared or multi-user deployment without authentication and a proper database.

---

## Future Scope

The following enhancements are proposed for future development. None of these are currently implemented.

1. **OCR support** — Integration with Tesseract OCR to handle scanned PDFs.
2. **Improved table extraction** — Structured parsing of tables using pdfplumber's table-detection features or Camelot.
3. **Citation network analysis** — Extracting and analysing the references section to build a citation graph.
4. **Semantic similarity** — Using sentence-transformer models (run locally) to match section content across papers beyond keyword matching.
5. **LLM-assisted analysis** — Optional integration with a locally-run language model (e.g., Ollama) for summarisation and deeper gap analysis, with clear labelling of AI-generated content.
6. **Automatic literature clustering** — Grouping papers by topic using unsupervised methods.
7. **Export functionality** — Export structured paper data, comparison tables, and gap analysis to CSV, BibTeX, or PDF report format.
8. **Persistent storage** — SQLite database so analysis survives page reload and can be shared between sessions.
9. **Larger paper collections** — Batch upload and processing of 20+ papers with progress tracking.
10. **Cloud deployment** — Docker containerisation and deployment to a shared server for team use.

---

## Testing Summary

| Test Case | Expected Result | Status |
|---|---|---|
| Upload one valid PDF | Accepted, processed, displayed | ✅ Pass |
| Upload multiple PDFs | Each processed independently | ✅ Pass |
| Upload invalid file (.docx) | Rejected with clear error | ✅ Pass |
| Upload empty PDF (0 bytes) | Rejected with clear error | ✅ Pass |
| Upload scanned PDF | Status "scanned", warning shown | ✅ Pass |
| Very long section (>5000 words) | Full text preserved, viewer scrolls | ✅ Pass |
| Missing DOI | `doi.value = "Not found"` | ✅ Pass |
| Numbered heading `3.2 Proposed Methodology` | Detected as "Methodology", numbering preserved | ✅ Pass |
| Roman numeral `III. Results` | Detected as "Results" | ✅ Pass |
| Combined heading `Conclusion and Future Work` | Detected as "Conclusion" | ✅ Pass |
| Missing section | In `missing_standard_sections[]` | ✅ Pass |
| Two-paper comparison | Table with differs highlight | ✅ Pass |
| Three+ paper comparison | Table expands with extra columns | ✅ Pass |
| One bad PDF in batch | Other papers still processed | ✅ Pass |
| Explicit research gap | EXPLICIT GAP badge shown | ✅ Pass |
| Repeated limitation across 2+ papers | REPEATED GAP with count shown | ✅ Pass |
| Duplicate paper upload | Toast warning shown | ✅ Pass |
| Backend offline | Red status dot + error toast | ✅ Pass |

---

## Viva Questions and Answers

### 1. What problem does this project solve?
Manually reading, extracting, and comparing information from multiple research papers is time-consuming and error-prone. This project automates the mechanical parts of literature review — text extraction, section identification, metadata collection, comparison, and pattern finding — so the researcher can focus on analysis.

### 2. What is the input to the system?
One or more research paper PDFs, up to 50 MB each, with a text layer (not scanned images).

### 3. What is the output?
A structured JSON document per paper containing 27 fields across 5 groups, with full section text preserved. The browser renders this as a navigable interface supporting reading, comparison, pattern analysis, and gap assistance.

### 4. Why did you choose pdfplumber for text extraction?
pdfplumber is built on pdfminer.six and preserves whitespace, line breaks, and word spacing better than alternatives like PyPDF2. This is essential for section heading detection, which depends on identifying standalone short lines.

### 5. How does section detection work?
Every line in the cleaned text is tested against a 100+ entry alias map after stripping numbering prefixes (Arabic, decimal, Roman numerals) and trailing punctuation. For example, "3.2 Proposed Methodology:" has its numbering stripped, producing the core "proposed methodology", which matches the alias "Methodology". Both the original heading and the standard category are always preserved.

### 6. How is text cleaned without destroying research content?
By applying 10 independent, conservative operations. Each operation targets a specific, well-defined artefact (ligatures, control characters, excessive whitespace, page numbers, repeated headers). When uncertain, the system leaves the text unchanged. The original raw text is always stored separately.

### 7. How is metadata extracted without AI?
Each of the 8 metadata fields has an independent extractor function using regular expressions and heuristics. The title uses a scoring system based on line position, capitalisation, and length. The DOI uses the canonical `10.NNNN/suffix` regex. The year searches for 4-digit numbers near context words like "published" or "©". Every field reports a confidence level.

### 8. How does the comparison feature work?
After analysis, all paper data is stored in the browser's memory. The comparison builds a table by reading the same field from each selected paper and placing the values side-by-side. No additional server request is needed. Values are normalised before comparison; rows where values differ are highlighted.

### 9. How are research patterns identified?
A dictionary of canonical terms (algorithms, datasets, metrics, etc.) with variant strings is tested against each paper's relevant field text using case-insensitive substring matching. Each paper is counted at most once per term. The result is a frequency table showing how many papers mention each term.

### 10. How does research gap assistance work?
Three distinct types of observations are generated. Explicit gaps come from sentences in the paper that contain gap-indicating language. Repeated gaps are calculated when the same limitation theme appears in 2 or more papers. Possible system-identified gaps come from structural comparisons (different datasets, missing sections, inconsistent metrics). All are clearly labelled and sourced.

### 11. How do you prevent fabrication of information?
Every field uses a `found: true/false` flag. When `found` is false, the value is the string `"Not found in paper"` — never null, never empty, never a guess. Confidence levels make uncertainty explicit. All gap observations include the source paper titles. Disclaimer banners in the UI distinguish extracted information from system analysis.

### 12. Why did you use HTML/CSS/JavaScript instead of Streamlit or React?
Vanilla HTML/CSS/JS requires no framework, no build step, and no additional server process. It opens directly in any browser, making demonstration straightforward. Every line of code is readable without framework knowledge, which is important for a college project review.

### 13. What are the main limitations of the system?
Scanned PDFs cannot be processed (no OCR). Multi-column layouts may have reading-order issues. Non-English papers are not supported. Tables and equations do not extract cleanly. There is no persistent storage — state is lost on page reload.

### 14. What is the research contribution of this project?
The system provides a transparent, fully traceable literature review tool that preserves complete section content without truncation, standardises heterogeneous paper formats into a consistent structure, and maintains a clear distinction between extracted information and system-generated analysis. All of this runs locally with no external API dependency.

### 15. What would you add if you had more time?
OCR for scanned PDFs, a SQLite database for persistent storage, and semantic similarity using a locally-run sentence-transformer model to improve pattern analysis beyond keyword matching.
