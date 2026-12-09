"""
Research Paper Content Analyzer - Backend
Complete pipeline (Steps 2–14): Upload → Extract → Clean → Metadata →
Section Detection → Section Content → Structured Output → Frontend →
Comparison → Pattern Analysis → Research Gap Assistance
"""

import os
import datetime
import hashlib
from flask import Flask, jsonify, request
from flask_cors import CORS
from werkzeug.utils import secure_filename

from utils.file_validator     import MAX_FILE_SIZE_BYTES, MAX_FILE_SIZE_MB, validate_pdf
from utils.pdf_extractor      import extract_text_from_pdf, build_full_text_with_boundaries
from utils.text_cleaner       import clean_document, build_full_text
from utils.metadata_extractor import extract_metadata
from utils.section_detector   import detect_sections
from utils.section_extractor  import extract_section_content
from utils.paper_structure    import build_paper_structure
from utils.content_analyzer   import enrich_paper_structure, run_text_scraper
from utils.rag_chunker        import build_chunks, chunks_to_summary, get_chunks_for_topic
from utils.rag_engine         import (
    get_or_build_index, answer_question, deep_dive_topic,
    invalidate_index, rag_available, PaperIndex,
)

# ── App setup ────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "..", "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
CORS(app)

# Folder where uploaded PDFs are saved.
# On Vercel (and any read-only filesystem), only /tmp is writable.
# Locally we keep the sibling uploads/ directory for convenience.
_IS_VERCEL  = os.environ.get("VERCEL") == "1"
UPLOAD_DIR  = "/tmp/uploads" if _IS_VERCEL else os.path.join(BASE_DIR, "..", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── Simple in-process result cache ───────────────────────────────────────────
# Maps  saved_filename → structured paper dict
# Avoids re-running the full pipeline when the same file is requested again
# within the same server session (e.g. refresh, multiple calls from frontend).
# Cache is cleared automatically when the server restarts.
_PAPER_CACHE: dict = {}

def _cache_key(filename: str) -> str:
    """Key cached extraction results by file content, not timestamp granularity."""
    path = os.path.join(UPLOAD_DIR, filename)
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        return f"{filename}@{digest.hexdigest()}"
    except OSError:
        return filename


# ── Helpers ──────────────────────────────────────────────────────────────────
def timestamped_filename(original_name: str) -> str:
    """Prefix sanitised filename with a timestamp to avoid collisions."""
    safe  = secure_filename(original_name)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    return f"{stamp}_{safe}"


def human_readable_size(num_bytes: int) -> str:
    """Convert raw bytes to a human-readable string."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    elif num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    else:
        return f"{num_bytes / (1024 ** 2):.1f} MB"


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/", methods=["GET"])
def home():
    """Serve the frontend in production; return JSON on API ping."""
    # If the client wants HTML (browser navigation), serve the SPA.
    accept = request.headers.get("Accept", "")
    if "text/html" in accept:
        return app.send_static_file("index.html")
    return jsonify({
        "status":  "ok",
        "message": "Research Paper Analyzer API is running.",
        "version": "1.0.0-final"
    })


@app.route("/index.html")
def index_html():
    return app.send_static_file("index.html")


@app.route("/api/status", methods=["GET"])
def status():
    """Status endpoint — frontend connectivity check."""
    return jsonify({
        "api":         "online",
        "step":        9,
        "description": "Full pipeline ready including robust conclusion and references extraction.",
        "max_upload_bytes": MAX_FILE_SIZE_BYTES,
        "max_upload_mb": MAX_FILE_SIZE_MB,
    })


# ── Step 2: Upload ────────────────────────────────────────────────────────────

@app.route("/api/upload", methods=["POST"])
def upload_papers():
    """
    Accept one or more PDF files (field name: 'papers').
    Validates and saves each file to uploads/.

    Returns JSON:
    {
        "total": int, "accepted": int, "rejected": int,
        "files": [{ "original_name", "saved_as", "size", "status", "error?" }]
    }
    """
    uploaded_files = request.files.getlist("papers")

    if not uploaded_files or all(f.filename == "" for f in uploaded_files):
        return jsonify({"error": "No files were included in the request."}), 400

    results  = []
    accepted = 0
    rejected = 0

    for file_storage in uploaded_files:
        original_name = file_storage.filename
        validation    = validate_pdf(file_storage)

        if not validation["valid"]:
            results.append({
                "original_name": original_name,
                "status":        "rejected",
                "error":         validation["error"]
            })
            rejected += 1
            continue

        save_name  = timestamped_filename(original_name)
        save_path  = os.path.join(UPLOAD_DIR, save_name)
        file_storage.save(save_path)
        saved_size = os.path.getsize(save_path)

        results.append({
            "original_name": original_name,
            "saved_as":      save_name,
            "size":          human_readable_size(saved_size),
            "status":        "accepted"
        })
        accepted += 1

    return jsonify({
        "total":    len(results),
        "accepted": accepted,
        "rejected": rejected,
        "files":    results
    }), 200


# ── Step 3: Extract ───────────────────────────────────────────────────────────

@app.route("/api/extract", methods=["POST"])
def extract_papers():
    """
    Extract text from one or more previously uploaded PDF files.

    Expects JSON body:
    {
        "files": ["20260902_153045_paper.pdf", ...]   // saved_as names from /api/upload
    }

    Returns JSON:
    {
        "total": int,
        "results": [
            {
                "filename":           "...",
                "status":             "success" | "partial" | "scanned" | "error",
                "page_count":         int,
                "total_char_count":   int,
                "scanned_page_count": int,
                "warnings":           [...],
                "pages": [
                    {
                        "page_number": int,
                        "char_count":  int,
                        "text":        "...",
                        "is_scanned":  bool
                    }
                ],
                "error": "..."   // only present when status == "error"
            }
        ]
    }
    """
    body = request.get_json(silent=True)

    # ── Input validation ──────────────────────────────────────────────────────
    if not body or "files" not in body:
        return jsonify({
            "error": "Request body must be JSON with a 'files' list."
        }), 400

    file_list = body["files"]

    if not isinstance(file_list, list) or len(file_list) == 0:
        return jsonify({
            "error": "'files' must be a non-empty list of filenames."
        }), 400

    results = []

    for saved_name in file_list:
        # Prevent path-traversal: use only the basename
        safe_name = os.path.basename(str(saved_name))
        file_path = os.path.join(UPLOAD_DIR, safe_name)

        # Run extraction (handles all internal errors gracefully)
        extraction = extract_text_from_pdf(file_path)
        results.append(extraction)

    return jsonify({
        "total":   len(results),
        "results": results
    }), 200


# ── Step 4: Clean ────────────────────────────────────────────────────────────

@app.route("/api/clean", methods=["POST"])
def clean_papers():
    """
    Extract AND clean text from one or more previously uploaded PDF files.
    Combines extraction (Step 3) + cleaning (Step 4) in one call.

    Expects JSON body:
    {
        "files": ["20260902_153045_paper.pdf", ...]
    }

    Returns JSON:
    {
        "total": int,
        "results": [
            {
                "filename":            "...",
                "status":              "success" | "partial" | "scanned" | "error",
                "page_count":          int,
                "total_raw_chars":     int,
                "total_cleaned_chars": int,
                "chars_removed":       int,
                "scanned_page_count":  int,
                "warnings":            [...],
                "pages": [
                    {
                        "page_number":        int,
                        "is_scanned":         bool,
                        "raw_text":           "...",
                        "cleaned_text":       "...",
                        "raw_char_count":     int,
                        "cleaned_char_count": int
                    }
                ],
                "full_raw_text":     "...",   // all pages joined, raw
                "full_cleaned_text": "...",   // all pages joined, cleaned
                "error": "..."               // only when status == "error"
            }
        ]
    }
    """
    body = request.get_json(silent=True)

    if not body or "files" not in body:
        return jsonify({
            "error": "Request body must be JSON with a 'files' list."
        }), 400

    file_list = body["files"]
    if not isinstance(file_list, list) or len(file_list) == 0:
        return jsonify({
            "error": "'files' must be a non-empty list of filenames."
        }), 400

    results = []

    for saved_name in file_list:
        safe_name = os.path.basename(str(saved_name))
        file_path = os.path.join(UPLOAD_DIR, safe_name)

        # ── Step 3: extract ───────────────────────────────────────────────────
        extraction = extract_text_from_pdf(file_path)

        if extraction["status"] == "error":
            results.append(extraction)
            continue

        # ── Step 4: clean ─────────────────────────────────────────────────────
        cleaned_pages = clean_document(extraction["pages"])

        # Build totals
        total_raw     = sum(p.get("char_count", 0)         for p in cleaned_pages)
        total_cleaned = sum(p.get("cleaned_char_count", 0) for p in cleaned_pages)

        # Build full-document concatenations
        full_raw     = build_full_text(cleaned_pages, use_cleaned=False)
        full_cleaned = build_full_text(cleaned_pages, use_cleaned=True)

        # Build per-page output (only fields the frontend needs)
        pages_out = []
        for p in cleaned_pages:
            pages_out.append({
                "page_number":        p["page_number"],
                "is_scanned":         p.get("is_scanned", False),
                "raw_text":           p.get("raw_text", ""),
                "cleaned_text":       p.get("cleaned_text", ""),
                "raw_char_count":     p.get("char_count", 0),
                "cleaned_char_count": p.get("cleaned_char_count", 0),
            })

        results.append({
            "filename":            extraction["filename"],
            "status":              extraction["status"],
            "page_count":          extraction["page_count"],
            "total_raw_chars":     total_raw,
            "total_cleaned_chars": total_cleaned,
            "chars_removed":       max(0, total_raw - total_cleaned),
            "scanned_page_count":  extraction.get("scanned_page_count", 0),
            "warnings":            extraction.get("warnings", []),
            "pages":               pages_out,
            "full_raw_text":       full_raw,
            "full_cleaned_text":   full_cleaned,
        })

    return jsonify({
        "total":   len(results),
        "results": results
    }), 200


# ── Step 5: Metadata ─────────────────────────────────────────────────────────

@app.route("/api/metadata", methods=["POST"])
def extract_papers_metadata():
    """
    Extract + clean + extract metadata from one or more uploaded PDFs.
    Runs the full pipeline: Steps 3 + 4 + 5 in one request.

    Expects JSON body:
    {
        "files": ["20260902_153045_paper.pdf", ...]
    }

    Returns JSON:
    {
        "total": int,
        "results": [
            {
                "filename":  "...",
                "metadata": {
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
                },
                "page_count":   int,
                "status":       "success" | "partial" | "scanned" | "error",
                "error":        str  // only if extraction failed
            }
        ]
    }
    """
    body = request.get_json(silent=True)

    if not body or "files" not in body:
        return jsonify({
            "error": "Request body must be JSON with a 'files' list."
        }), 400

    file_list = body["files"]
    if not isinstance(file_list, list) or len(file_list) == 0:
        return jsonify({
            "error": "'files' must be a non-empty list of filenames."
        }), 400

    results = []

    for saved_name in file_list:
        safe_name = os.path.basename(str(saved_name))
        file_path = os.path.join(UPLOAD_DIR, safe_name)

        # Step 3: extract text
        extraction = extract_text_from_pdf(file_path)
        if extraction["status"] == "error":
            results.append({
                "filename": safe_name,
                "status":   "error",
                "error":    extraction["error"],
                "metadata": None
            })
            continue

        # Step 4: clean text (gives us raw_text + cleaned_text per page)
        cleaned_pages = clean_document(extraction["pages"])

        # Step 5: extract metadata from cleaned page dicts
        metadata = extract_metadata(cleaned_pages, source_file=safe_name)

        results.append({
            "filename":   extraction["filename"],
            "status":     extraction["status"],
            "page_count": extraction["page_count"],
            "metadata":   metadata,
        })

    return jsonify({
        "total":   len(results),
        "results": results
    }), 200


# ── Step 6: Sections ─────────────────────────────────────────────────────────

@app.route("/api/sections", methods=["POST"])
def detect_paper_sections():
    """
    Detect logical sections in one or more uploaded PDFs.
    Runs pipeline: Steps 3 + 4 + 6.

    Expects JSON body:
    {
        "files": ["20260902_153045_paper.pdf", ...]
    }

    Returns JSON:
    {
        "total": int,
        "results": [
            {
                "filename":    "...",
                "status":      "success" | "partial" | "scanned" | "error",
                "page_count":  int,
                "sections_found": int,
                "sections": [
                    {
                        "original_heading":   str,
                        "standard_category":  str,
                        "page_number":        int,
                        "line_number":        int,
                        "numbering":          str,
                        "confidence":         str
                    }
                ],
                "unmatched_headings": [str],
                "warnings":           [str],
                "error": str   // only if pipeline failed
            }
        ]
    }
    """
    body = request.get_json(silent=True)

    if not body or "files" not in body:
        return jsonify({
            "error": "Request body must be JSON with a 'files' list."
        }), 400

    file_list = body["files"]
    if not isinstance(file_list, list) or len(file_list) == 0:
        return jsonify({
            "error": "'files' must be a non-empty list of filenames."
        }), 400

    results = []

    for saved_name in file_list:
        safe_name = os.path.basename(str(saved_name))
        file_path = os.path.join(UPLOAD_DIR, safe_name)

        # Step 3: extract
        extraction = extract_text_from_pdf(file_path)
        if extraction["status"] == "error":
            results.append({
                "filename": safe_name,
                "status":   "error",
                "error":    extraction["error"],
            })
            continue

        # Step 4: clean
        cleaned_pages = clean_document(extraction["pages"])

        # Step 6: detect sections
        section_data = detect_sections(cleaned_pages)

        results.append({
            "filename":           extraction["filename"],
            "status":             extraction["status"],
            "page_count":         extraction["page_count"],
            "sections_found":     section_data["sections_found"],
            "sections":           section_data["sections"],
            "unmatched_headings": section_data["unmatched_headings"],
            "warnings":           section_data["warnings"],
        })

    return jsonify({
        "total":   len(results),
        "results": results
    }), 200


# ── Step 7: Section Content ───────────────────────────────────────────────────

@app.route("/api/section-content", methods=["POST"])
def get_section_content():
    """
    Extract full section-by-section content from one or more uploaded PDFs.
    Runs pipeline: Steps 3 + 4 + 6 + 7.

    Expects JSON body:
    {
        "files": ["20260902_153045_paper.pdf", ...]
    }

    Returns JSON:
    {
        "total": int,
        "results": [
            {
                "filename":     str,
                "status":       str,
                "page_count":   int,
                "sections_found": int,
                "section_content": [
                    {
                        "standard_category": str,
                        "original_heading":  str,
                        "numbering":         str,
                        "page_number":       int,
                        "confidence":        str,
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
                "warnings":                  [str],
                "error": str   // only if pipeline failed
            }
        ]
    }
    """
    body = request.get_json(silent=True)

    if not body or "files" not in body:
        return jsonify({
            "error": "Request body must be JSON with a 'files' list."
        }), 400

    file_list = body["files"]
    if not isinstance(file_list, list) or len(file_list) == 0:
        return jsonify({
            "error": "'files' must be a non-empty list of filenames."
        }), 400

    results = []

    for saved_name in file_list:
        safe_name = os.path.basename(str(saved_name))
        file_path = os.path.join(UPLOAD_DIR, safe_name)

        # Step 3: extract
        extraction = extract_text_from_pdf(file_path)
        if extraction["status"] == "error":
            results.append({
                "filename": safe_name,
                "status":   "error",
                "error":    extraction["error"],
            })
            continue

        # Step 4: clean
        cleaned_pages = clean_document(extraction["pages"])

        # Steps 6 + 7: detect sections then extract content
        content_data = extract_section_content(cleaned_pages)

        results.append({
            "filename":                  extraction["filename"],
            "status":                    extraction["status"],
            "page_count":                extraction["page_count"],
            "sections_found":            content_data["sections_found"],
            "section_content":           content_data["section_content"],
            "missing_standard_sections": content_data["missing_standard_sections"],
            "unmatched_headings":        content_data["unmatched_headings"],
            "warnings":                  content_data["warnings"],
        })

    return jsonify({
        "total":   len(results),
        "results": results
    }), 200


# ── Step 8: Full Structured Output ───────────────────────────────────────────

@app.route("/api/analyze", methods=["POST"])
def analyze_papers():
    """
    MASTER ENDPOINT — runs the complete pipeline (Steps 3–8) for one or more
    uploaded PDFs and returns the fully structured paper document.

    Expects JSON body:
    {
        "files": ["20260902_153045_paper.pdf", ...]
    }

    Returns JSON:
    {
        "total": int,
        "papers": [
            {
                "source_file":       str,
                "pipeline_status":   "complete" | "partial" | "error",
                "page_count":        int,
                "pipeline_warnings": [str],

                "basic_info": {
                    "title":      { value, source, found, confidence, char_count, word_count },
                    "authors":    { value (list), ... },
                    "year":       { ... },
                    "doi":        { ... },
                    "journal":    { ... },
                    "conference": { ... },
                    "publisher":  { ... },
                    "keywords":   { value (list), ... }
                },

                "research_info": {
                    "abstract":           { value (full text), source, found, ... },
                    "introduction":       { ... },
                    "background":         { ... },
                    "literature_review":  { ... },
                    "research_problem":   { ... },
                    "objectives":         { ... },
                    "research_questions": { ... },
                    "motivation":         { ... },
                    "research_gap":       { ... },
                    "contributions":      { ... }
                },

                "technical_info": {
                    "methodology":        { ... },
                    "dataset":            { ... },
                    "data_collection":    { ... },
                    "data_preprocessing": { ... },
                    "feature_extraction": { ... },
                    "algorithms_models":  { ... },
                    "experimental_setup": { ... },
                    "evaluation_metrics": { ... }
                },

                "results_info": {
                    "results":    { ... },
                    "findings":   { ... },
                    "discussion": { ... }
                },

                "direction_info": {
                    "limitations":  { ... },
                    "applications": { ... },
                    "future_work":  { ... },
                    "conclusion":   { ... }
                },

                "references_info": {
                    "references": { ... }
                },

                "missing_standard_sections": [str],
                "unmatched_headings":        [str],

                "summary": {
                    "total_fields":   int,
                    "found_fields":   int,
                    "missing_fields": int,
                    "coverage_pct":   float,
                    "total_words":    int,
                    "total_chars":    int
                }
            }
        ]
    }
    """
    body = request.get_json(silent=True)

    if not body or "files" not in body:
        return jsonify({
            "error": "Request body must be JSON with a 'files' list."
        }), 400

    file_list = body["files"]
    if not isinstance(file_list, list) or len(file_list) == 0:
        return jsonify({
            "error": "'files' must be a non-empty list of filenames."
        }), 400

    papers = []

    for saved_name in file_list:
        safe_name = os.path.basename(str(saved_name))
        file_path = os.path.join(UPLOAD_DIR, safe_name)

        # ── Check cache first (Step 21 performance fix) ───────────────────────
        ck = _cache_key(safe_name)
        if ck in _PAPER_CACHE:
            papers.append(_PAPER_CACHE[ck])
            continue

        # ── Step 3: extract raw text ──────────────────────────────────────────
        extraction = extract_text_from_pdf(file_path)
        if extraction["status"] == "error":
            # Build minimal error document
            error_doc = {
                "source_file":     safe_name,
                "pipeline_status": "error",
                "error":           extraction["error"],
                "page_count":      0,
                "summary": {
                    "total_fields": 0, "found_fields": 0,
                    "missing_fields": 0, "coverage_pct": 0.0,
                    "total_words": 0,   "total_chars": 0,
                }
            }
            papers.append(error_doc)
            continue

        # ── Step 4: clean text ────────────────────────────────────────────────
        cleaned_pages = clean_document(extraction["pages"])

        # ── Step 5: extract metadata ──────────────────────────────────────────
        metadata = extract_metadata(cleaned_pages, source_file=safe_name)

        # ── Steps 6 + 7: detect sections and extract content ─────────────────
        content_data = extract_section_content(cleaned_pages)

        # ── Step 8: assemble structured document ─────────────────────────────
        paper = build_paper_structure(
            filename          = extraction["filename"],
            page_count        = extraction["page_count"],
            extraction_status = extraction["status"],
            metadata          = metadata,
            content_data      = content_data,
        )

        # ── Step 3 improvement: hybrid content enrichment ─────────────────────
        # Run Level 2 (combined-section splitting), Level 3 (content-based
        # detection) and Level 4 (technical entity extraction) to recover
        # fields that heading-only matching marks as "Not found in paper".
        # Also integrates the user's text-scraping model logic.
        try:
            paper = enrich_paper_structure(paper, content_data.get("section_content", []))
            # Store scraper output for debug/traceability
            full_text = build_full_text(cleaned_pages, use_cleaned=True)
            paper["scraped_topics"] = run_text_scraper(full_text)
        except Exception as enrich_err:
            # Never crash the pipeline if enrichment fails
            paper.setdefault("pipeline_warnings", []).append(
                f"Content enrichment warning: {type(enrich_err).__name__}: {enrich_err}"
            )

        # ── RAG chunking ──────────────────────────────────────────────────────
        # Build structure-aware chunks with full page/section metadata.
        # Chunks are stored on the paper object and served via /api/chunks.
        # The full_text_paged field (===== PAGE N =====) is also preserved
        # so every piece of content is traceable to its exact source page.
        try:
            chunks = build_chunks(
                filename        = safe_name,
                cleaned_pages   = cleaned_pages,
                section_content = content_data.get("section_content", []),
            )
            paper["chunks"]       = chunks
            paper["chunk_summary"] = chunks_to_summary(chunks)
            # Paged full text — mirrors Colab reference output exactly
            paper["full_text_paged"] = build_full_text_with_boundaries(
                cleaned_pages, use_cleaned=True
            )
            paper["extractor_used"] = extraction.get("extractor_used", "unknown")
        except Exception as chunk_err:
            paper.setdefault("pipeline_warnings", []).append(
                f"Chunking warning: {type(chunk_err).__name__}: {chunk_err}"
            )
            paper["chunks"]        = []
            paper["chunk_summary"] = {}
            paper["full_text_paged"] = ""

        # ── Store in cache ────────────────────────────────────────────────────
        _PAPER_CACHE[ck] = paper
        papers.append(paper)

    return jsonify({
        "total":  len(papers),
        "papers": papers,
    }), 200


# ── Chunks: RAG-ready document representation ─────────────────────────────────

@app.route("/api/chunks", methods=["POST"])
def get_paper_chunks():
    """
    Return the RAG-ready chunks for one uploaded PDF.

    Expects JSON body:
    {
        "file":  "saved_filename.pdf",
        "topic": "dataset"            // optional — filter by topic
    }

    Returns JSON:
    {
        "filename":      str,
        "paper_id":      str,
        "extractor":     str,
        "page_count":    int,
        "chunk_summary": { total_chunks, pages_covered, sections_covered, ... },
        "chunks": [
            {
                "chunk_id":       str,
                "paper_id":       str,
                "filename":       str,
                "page_number":    int,
                "section":        str,
                "subsection":     str,
                "actual_heading": str,
                "content":        str,
                "content_type":   str,
                "word_count":     int,
                "char_count":     int,
                "chunk_index":    int,
                "relevant_aspects": [str]
            },
            ...
        ]
    }

    When 'topic' is provided, only chunks relevant to that topic are returned,
    ranked by relevance score.
    """
    body = request.get_json(silent=True)
    if not body or "file" not in body:
        return jsonify({"error": "Provide {'file': 'saved_filename.pdf'}"}), 400

    safe_name = os.path.basename(str(body["file"]))
    file_path = os.path.join(UPLOAD_DIR, safe_name)
    topic     = body.get("topic", "").strip()

    # Check cache first — chunks are stored on the cached paper object
    ck = _cache_key(safe_name)
    if ck in _PAPER_CACHE and "chunks" in _PAPER_CACHE[ck]:
        cached = _PAPER_CACHE[ck]
        chunks = cached["chunks"]
        if topic:
            chunks = get_chunks_for_topic(chunks, topic)
        return jsonify({
            "filename":      safe_name,
            "paper_id":      chunks[0]["paper_id"] if chunks else "",
            "extractor":     cached.get("extractor_used", "unknown"),
            "page_count":    cached.get("page_count", 0),
            "chunk_summary": cached.get("chunk_summary", {}),
            "topic_filter":  topic or None,
            "chunks":        chunks,
        }), 200

    # Not in cache — run full extraction pipeline
    if not os.path.isfile(file_path):
        return jsonify({"error": f"File not found: {safe_name}"}), 404

    extraction = extract_text_from_pdf(file_path)
    if extraction["status"] == "error":
        return jsonify({"error": extraction["error"]}), 400

    cleaned_pages = clean_document(extraction["pages"])
    content_data  = extract_section_content(cleaned_pages)

    chunks = build_chunks(
        filename        = safe_name,
        cleaned_pages   = cleaned_pages,
        section_content = content_data.get("section_content", []),
    )

    if topic:
        filtered = get_chunks_for_topic(chunks, topic)
    else:
        filtered = chunks

    paper_id = chunks[0]["paper_id"] if chunks else ""

    return jsonify({
        "filename":      safe_name,
        "paper_id":      paper_id,
        "extractor":     extraction.get("extractor_used", "unknown"),
        "page_count":    extraction["page_count"],
        "chunk_summary": chunks_to_summary(chunks),
        "topic_filter":  topic or None,
        "chunks":        filtered,
    }), 200


# ── Cache management ─────────────────────────────────────────────────────────

@app.route("/api/cache/clear", methods=["POST"])
def clear_cache():
    """
    Clear the in-process paper cache and all RAG indexes.
    Called after new uploads or when re-indexing is required.

    BUG FIX: Also clears FAISS disk cache (.rag_cache/*.faiss and .pkl files)
    so that stale chunk-section-label indexes are rebuilt with the corrected
    _build_page_section_map and _is_inline_heading logic.
    """
    _PAPER_CACHE.clear()
    # Clear in-memory RAG indexes
    from utils.rag_engine import _INDEX_REGISTRY, _CACHE_DIR
    _INDEX_REGISTRY.clear()
    # Clear disk cache so indexes are rebuilt with corrected section labels
    import glob as _glob
    cleared_disk = 0
    for pattern in ("*.faiss", "*.pkl"):
        for path in _glob.glob(str(_CACHE_DIR / pattern)):
            try:
                os.remove(path)
                cleared_disk += 1
            except Exception:
                pass
    return jsonify({"cleared": True, "disk_cache_files_removed": cleared_disk}), 200


# ── Debug: extraction trace ───────────────────────────────────────────────────

@app.route("/api/debug/extraction", methods=["POST"])
def debug_extraction():
    """
    Returns a full extraction trace for one uploaded file.
    Shows: raw headings detected, section_content, fields found/missing,
    and content_analyzer enrichment.

    Expects JSON: { "file": "saved_filename.pdf" }
    Only for development — does NOT use the cache.
    """
    body = request.get_json(silent=True)
    if not body or "file" not in body:
        return jsonify({"error": "Provide {'file': 'saved_filename.pdf'}"}), 400

    safe_name = os.path.basename(str(body["file"]))
    file_path = os.path.join(UPLOAD_DIR, safe_name)

    extraction    = extract_text_from_pdf(file_path)
    if extraction["status"] == "error":
        return jsonify({"error": extraction["error"]}), 400

    cleaned_pages = clean_document(extraction["pages"])
    metadata      = extract_metadata(cleaned_pages, source_file=safe_name)
    content_data  = extract_section_content(cleaned_pages)

    trace = {
        "filename":            safe_name,
        "page_count":          extraction["page_count"],
        "extraction_status":   extraction["status"],
        "detected_headings":   [
            {
                "original":  s["original_heading"],
                "standard":  s["standard_category"],
                "page":      s["page_number"],
                "confidence":s["confidence"],
            }
            for s in content_data.get("section_content", [])
        ],
        "unmatched_headings":  content_data.get("unmatched_headings", []),
        "missing_standard":    content_data.get("missing_standard_sections", []),
        "warnings":            content_data.get("warnings", []),
        "fields_before_enrichment": {},
        "fields_after_enrichment":  {},
    }

    # Before enrichment
    paper_before = build_paper_structure(
        filename=safe_name, page_count=extraction["page_count"],
        extraction_status=extraction["status"],
        metadata=metadata, content_data=content_data,
    )
    for grp in ["research_info","technical_info","results_info","direction_info","references_info"]:
        for k, v in paper_before.get(grp, {}).items():
            trace["fields_before_enrichment"][k] = {
                "found": v.get("found", False),
                "source": v.get("source", ""),
            }

    # After enrichment
    import copy
    paper_after = copy.deepcopy(paper_before)
    paper_after = enrich_paper_structure(paper_after, content_data.get("section_content", []))
    for grp in ["research_info","technical_info","results_info","direction_info","references_info"]:
        for k, v in paper_after.get(grp, {}).items():
            before_found = trace["fields_before_enrichment"].get(k, {}).get("found", False)
            trace["fields_after_enrichment"][k] = {
                "found":            v.get("found", False),
                "detection_method": v.get("detection_method", "HEADING_MATCH" if v.get("found") else ""),
                "confidence":       v.get("confidence", ""),
                "evidence_snippet": v.get("evidence", "")[:200] if v.get("evidence") else "",
                "source_section":   v.get("source_section", v.get("original_heading", "")),
                "newly_recovered":  v.get("found", False) and not before_found,
            }

    trace["technical_entities"]  = paper_after.get("technical_entities", {})
    trace["coverage_before"]     = paper_before.get("summary", {}).get("coverage_pct", 0)
    trace["coverage_after"]      = paper_after.get("summary", {}).get("coverage_pct", 0)
    trace["newly_recovered_count"] = sum(
        1 for v in trace["fields_after_enrichment"].values() if v.get("newly_recovered")
    )

    return jsonify(trace), 200


# ── RAG: Ask This Paper ──────────────────────────────────────────────────────

@app.route("/api/ask", methods=["POST"])
def ask_paper():
    """
    Grounded question answering over a single uploaded paper.

    Expects JSON body:
    {
        "file":  "saved_filename.pdf",   // paper to query
        "query": "What dataset was used?",
        "top_k": 6                        // optional, default 6
    }

    Returns JSON:
    {
        "query":          str,
        "intent":         [str],
        "answer":         str,         // paper-grounded answer with inline citations
        "evidence":       [            // ranked retrieved chunks
            {
                "rank":           int,
                "chunk_id":       str,
                "page_number":    int,
                "section":        str,
                "subsection":     str,
                "actual_heading": str,
                "content":        str,
                "score":          float,
                "semantic_score": float,
                "evidence_state": "EXACT_SECTION"|"RELATED_CONTENT"
            }
        ],
        "confidence":     "high"|"medium"|"low"|"none",
        "evidence_state": "EXACT_SECTION"|"RELATED_CONTENT"|"NO_RELIABLE_EVIDENCE",
        "sources":        [{"paper", "page", "section", "subsection", "heading"}],
        "paper_title":    str,
        "debug":          {"retrieved_count", "top_score", "intents", "preferred_sections"},
        "rag_available":  bool
    }
    """
    ra = rag_available()
    if not ra["ready"]:
        return jsonify({
            "error": "RAG components not available. "
                     "Install: pip install sentence-transformers faiss-cpu",
            "rag_available": False,
        }), 503

    body = request.get_json(silent=True)
    if not body or "file" not in body or "query" not in body:
        return jsonify({"error": "Provide {'file': '...', 'query': '...'}"}), 400

    safe_name = os.path.basename(str(body["file"]))
    query     = str(body.get("query", "")).strip()
    try:
        top_k = int(body.get("top_k", 6))
    except (TypeError, ValueError):
        return jsonify({"error": "'top_k' must be an integer between 1 and 20."}), 400

    if not query:
        return jsonify({"error": "Query cannot be empty."}), 400
    if top_k < 1 or top_k > 20:
        top_k = 6

    # ── Get paper from cache or re-run pipeline ───────────────────────────────
    ck = _cache_key(safe_name)
    if ck in _PAPER_CACHE and _PAPER_CACHE[ck].get("chunks"):
        paper  = _PAPER_CACHE[ck]
        chunks = paper["chunks"]
    else:
        file_path = os.path.join(UPLOAD_DIR, safe_name)
        if not os.path.isfile(file_path):
            return jsonify({"error": f"File not found: {safe_name}"}), 404
        extraction    = extract_text_from_pdf(file_path)
        if extraction["status"] == "error":
            return jsonify({"error": extraction["error"]}), 400
        cleaned_pages = clean_document(extraction["pages"])
        content_data  = extract_section_content(cleaned_pages)
        chunks = build_chunks(safe_name, cleaned_pages,
                              content_data.get("section_content", []))
        paper = {"source_file": safe_name, "basic_info": {}}

    # ── Build / reuse FAISS index ─────────────────────────────────────────────
    paper_id = chunks[0]["paper_id"] if chunks else safe_name
    try:
        paper_index = get_or_build_index(paper_id, chunks)
    except Exception as e:
        return jsonify({"error": f"Embedding error: {e}"}), 500

    # ── Answer ────────────────────────────────────────────────────────────────
    try:
        result = answer_question(
            query        = query,
            chunks       = chunks,
            paper_meta   = paper,
            top_k        = top_k,
            paper_index  = paper_index,
        )
    except Exception as e:
        return jsonify({"error": f"Retrieval error: {e}"}), 500

    result["rag_available"] = True
    return jsonify(result), 200


# ── RAG: Deep Dive ────────────────────────────────────────────────────────────

@app.route("/api/deep-dive", methods=["POST"])
def deep_dive():
    """
    Deep-dive retrieval for a specific topic in an uploaded paper.

    Expects JSON body:
    {
        "file":   "saved_filename.pdf",
        "topic":  "Dataset"             // or Methodology, Results, Limitations, etc.
    }

    Returns same schema as /api/ask but optimised for the topic
    and with a higher chunk count.
    """
    ra = rag_available()
    if not ra["ready"]:
        return jsonify({
            "error": "RAG components not available.",
            "rag_available": False,
        }), 503

    body = request.get_json(silent=True)
    if not body or "file" not in body or "topic" not in body:
        return jsonify({"error": "Provide {'file': '...', 'topic': '...'}"}), 400

    safe_name = os.path.basename(str(body["file"]))
    topic     = str(body.get("topic", "")).strip()

    if not topic:
        return jsonify({"error": "Topic cannot be empty."}), 400

    # ── Get chunks ────────────────────────────────────────────────────────────
    ck = _cache_key(safe_name)
    if ck in _PAPER_CACHE and _PAPER_CACHE[ck].get("chunks"):
        paper  = _PAPER_CACHE[ck]
        chunks = paper["chunks"]
    else:
        file_path = os.path.join(UPLOAD_DIR, safe_name)
        if not os.path.isfile(file_path):
            return jsonify({"error": f"File not found: {safe_name}"}), 404
        extraction    = extract_text_from_pdf(file_path)
        if extraction["status"] == "error":
            return jsonify({"error": extraction["error"]}), 400
        cleaned_pages = clean_document(extraction["pages"])
        content_data  = extract_section_content(cleaned_pages)
        chunks = build_chunks(safe_name, cleaned_pages,
                              content_data.get("section_content", []))
        paper = {"source_file": safe_name, "basic_info": {}}

    paper_id = chunks[0]["paper_id"] if chunks else safe_name
    try:
        paper_index = get_or_build_index(paper_id, chunks)
    except Exception as e:
        return jsonify({"error": f"Embedding error: {e}"}), 500

    try:
        result = deep_dive_topic(
            topic        = topic,
            chunks       = chunks,
            paper_meta   = paper,
            paper_index  = paper_index,
        )
    except Exception as e:
        return jsonify({"error": f"Deep-dive error: {e}"}), 500

    result["rag_available"] = True
    return jsonify(result), 200


# ── RAG: Status ───────────────────────────────────────────────────────────────

@app.route("/api/rag/status", methods=["GET"])
def rag_status():
    """Return whether RAG (embeddings + FAISS) is available and ready."""
    return jsonify(rag_available()), 200


# ── Debug: scraped topics ─────────────────────────────────────────────────────

@app.route("/api/scraped-topics", methods=["POST"])
def get_scraped_topics():
    """
    Return the full run_text_scraper() output for one uploaded PDF.
    Useful for verifying what the text scraper detects vs what the structured
    extraction pipeline produces.

    Expects JSON body:
    {
        "file": "saved_filename.pdf"
    }

    Returns JSON:
    {
        "filename":       str,
        "page_count":     int,
        "extractor_used": str,
        "scraped_topics": {
            "<heading>": "<content>",
            ...
        },
        "topic_count":    int,
        "structured_fields": {
            "<group>.<field>": {
                "found":            bool,
                "detection_method": str,
                "word_count":       int,
                "original_heading": str
            },
            ...
        },
        "unmatched_headings": [str],
        "section_content": [
            {
                "standard_category": str,
                "original_heading":  str,
                "page_number":       int,
                "word_count":        int
            }
        ]
    }
    """
    body = request.get_json(silent=True)
    if not body or "file" not in body:
        return jsonify({"error": "Provide {'file': 'saved_filename.pdf'}"}), 400

    safe_name = os.path.basename(str(body["file"]))

    # Use cached paper if available
    ck = _cache_key(safe_name)
    if ck in _PAPER_CACHE:
        paper = _PAPER_CACHE[ck]
        scraped = paper.get("scraped_topics", {})

        # Build structured_fields summary
        structured = {}
        for grp in ["research_info", "technical_info", "results_info",
                    "direction_info", "references_info"]:
            for fk, fv in paper.get(grp, {}).items():
                structured[f"{grp}.{fk}"] = {
                    "found":            fv.get("found", False),
                    "detection_method": fv.get("detection_method", "HEADING_MATCH" if fv.get("found") else ""),
                    "word_count":       fv.get("word_count", 0),
                    "original_heading": fv.get("original_heading", ""),
                    "source_section":   fv.get("source_section", ""),
                }

        # Rebuild section_content summary from chunk_summary
        sections_summary = [
            {
                "standard_category": s.get("section",""),
                "original_heading":  s.get("actual_heading",""),
                "page_number":       s.get("page_number", 0),
                "word_count":        s.get("word_count", 0),
            }
            for s in (paper.get("chunks", []))
            if s.get("content_type") == "heading"
        ]

        return jsonify({
            "filename":          safe_name,
            "page_count":        paper.get("page_count", 0),
            "extractor_used":    paper.get("extractor_used", "unknown"),
            "scraped_topics":    scraped,
            "topic_count":       len(scraped),
            "structured_fields": structured,
            "unmatched_headings": paper.get("unmatched_headings", []),
            "section_content": sections_summary[:50],
        }), 200

    # Not cached — run minimal pipeline to get scraped_topics
    file_path = os.path.join(UPLOAD_DIR, safe_name)
    if not os.path.isfile(file_path):
        return jsonify({"error": f"File not found: {safe_name}"}), 404

    extraction    = extract_text_from_pdf(file_path)
    if extraction["status"] == "error":
        return jsonify({"error": extraction["error"]}), 400

    cleaned_pages = clean_document(extraction["pages"])
    content_data  = extract_section_content(cleaned_pages)
    full_text     = build_full_text(cleaned_pages, use_cleaned=True)
    scraped       = run_text_scraper(full_text)

    # Structured fields summary
    metadata  = extract_metadata(cleaned_pages, source_file=safe_name)
    paper_obj = build_paper_structure(
        filename=safe_name, page_count=extraction["page_count"],
        extraction_status=extraction["status"],
        metadata=metadata, content_data=content_data,
    )
    try:
        paper_obj = enrich_paper_structure(paper_obj, content_data.get("section_content", []))
    except Exception:
        pass

    structured = {}
    for grp in ["research_info", "technical_info", "results_info",
                "direction_info", "references_info"]:
        for fk, fv in paper_obj.get(grp, {}).items():
            structured[f"{grp}.{fk}"] = {
                "found":            fv.get("found", False),
                "detection_method": fv.get("detection_method", "HEADING_MATCH" if fv.get("found") else ""),
                "word_count":       fv.get("word_count", 0),
                "original_heading": fv.get("original_heading", ""),
            }

    section_content_summary = [
        {
            "standard_category": s.get("standard_category",""),
            "original_heading":  s.get("original_heading",""),
            "page_number":       s.get("page_number", 0),
            "word_count":        s.get("content",{}).get("word_count", 0),
        }
        for s in content_data.get("section_content", [])
    ]

    return jsonify({
        "filename":           safe_name,
        "page_count":         extraction["page_count"],
        "extractor_used":     extraction.get("extractor_used", "unknown"),
        "scraped_topics":     scraped,
        "topic_count":        len(scraped),
        "structured_fields":  structured,
        "unmatched_headings": content_data.get("unmatched_headings", []),
        "section_content":    section_content_summary,
    }), 200


# ── Entry point ───────────────────────────────────────────────────────────────
# debug=True is acceptable for a local academic/demo project.
# Set DEBUG=False in an environment variable for any shared deployment.
if __name__ == "__main__":
    debug_mode = os.environ.get("DEBUG", "true").lower() != "false"
    # The debugger reloader creates a parent/child restart window during which
    # the frontend's first health check can fail even though Flask is starting.
    app.run(debug=debug_mode, host="0.0.0.0", port=5000, use_reloader=False)
