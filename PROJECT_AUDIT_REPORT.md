# Project Audit Report

**Audit date:** 2026-10-18  
**Scope:** Current project source, configuration, available PDF files, browser-opened frontend, and a documented backend startup attempt.  
**Task 1 modification policy:** Only this report was created. During Task 2, the existing `.venv` was reconfigured to Python 3.11 and its declared dependencies were installed; no application code or requirements file was changed.  
**Status rule:** `WORKING` is reserved for behavior confirmed by a relevant test during this audit. Source-code presence alone is not proof of runtime behavior.

> **Task 2 update:** The initial audit below recorded the backend as unavailable. That environment blocker has since been resolved and the backend/PDF pipeline were tested. The Task 2 results below supersede earlier `NOT VERIFIED`/`BROKEN` statuses where they conflict. The actual frontend page-level fetch was not verified because permission to run the browser-side connectivity check was denied.

## 1. Executive Summary

The project contains a substantial static HTML/CSS/JavaScript frontend and a Python Flask backend design. Its source implements PDF ingestion, PyMuPDF/pdfplumber extraction, page-wise text handling, heuristic metadata and section extraction, structured paper objects, chunk generation, SentenceTransformer embeddings, a FAISS index, single-paper RAG question answering, and client-side multi-paper analysis.

The initial backend blocker was the Python 3.14 `.venv` containing only pip. The existing `.venv` was reconfigured to the installed Python 3.11.9 runtime, the stale pip files left by the interpreter switch were repaired, and all existing pinned requirements installed successfully (`pip check`: no broken requirements). Flask started and `/api/status` and `/api/rag/status` returned HTTP 200. Upload, extraction, cleaning, metadata, section detection, structured analysis, chunks, and one RAG Deep Dive were exercised with the existing 81-page `MachineLearninginFinance.pdf`.

The actual frontend browser-side fetch could not be confirmed: permission to run a browser JavaScript connectivity check was denied. A direct API request with `Origin: null` did return HTTP 200 and `Access-Control-Allow-Origin: null`, confirming that the configured local-file origin is allowed at the HTTP/CORS layer. Metadata extraction and section attribution show concrete heuristic errors, and the topic retrieval was grounded in current PDF chunks but only medium-confidence/related-content evidence. No automated test suite exists.

Important source-level findings:

- The visible **Deep Dive** does not call `/api/deep-dive`; it renders fields already returned by `/api/analyze`. A separate RAG Deep Dive endpoint exists, but the frontend is not wired to it.
- Combined-section enrichment copies the same complete section body to multiple fields when a combined heading is detected. This is a confirmed source-level duplicate-content path, but the same-content result was not reproduced against an available PDF in this audit.
- The paper ID used for the RAG index is based on the filename after stripping its upload timestamp. Different versions with the same original basename can therefore share a paper ID and index/cache key unless the cache is invalidated.
- `full_raw_text` in `/api/clean` is assembled by a helper that substitutes a placeholder for every page classified as scanned. That can omit any short but non-empty extracted text from the returned “full raw” field.
- Existing docs and a saved test trace are historical evidence only. They do not replace a current run; some documentation also contradicts current source.

No accuracy percentage is claimed. There is no defined evaluation dataset or automated regression suite.

## 2. Project Structure

Project source and data observed:

- `frontend/index.html` — single-page application shell and navigation/modals.
- `frontend/css/style.css` — application styling.
- `frontend/js/main.js` — upload workflow, paper rendering, Deep Dive UI, RAG Q&A UI, library, comparison, patterns, gap assistance, and exports.
- `backend/app.py` — Flask application, upload and analysis API routes, cache, `/api/ask`, and `/api/deep-dive`.
- `backend/utils/file_validator.py` — PDF extension/MIME/size/magic-byte validation.
- `backend/utils/pdf_extractor.py` — PyMuPDF primary extraction and pdfplumber fallback.
- `backend/utils/text_cleaner.py` — page-wise cleaning while retaining raw extracted text.
- `backend/utils/metadata_extractor.py` — heuristic bibliographic metadata extraction.
- `backend/utils/section_detector.py` and `backend/utils/section_extractor.py` — heading detection and section body slicing.
- `backend/utils/paper_structure.py` — structured field assembly.
- `backend/utils/content_analyzer.py` — content-derived enrichment, technical entity heuristics, and a port of the notebook-style text scraper.
- `backend/utils/rag_chunker.py` and `backend/utils/rag_engine.py` — chunking, embeddings, FAISS index, retrieval, and evidence responses.
- `uploads/` — 11 PDF files were present at audit time.
- `backend/.rag_cache/` — FAISS and pickle cache artifacts were present for two paper IDs; their validity was not checked.
- Root documentation and artifacts: `README.md`, `PROJECT_DOCUMENTATION.md`, `FINAL_TEST_REPORT.md`, `RAG_RETRIEVAL_DEBUG_REPORT.md`, `TECHNICAL_FUNCTIONALITY_AUDIT.md`, `TEXT_SCRAPER_INTEGRATION_REPORT.md`, `test_output.txt`, and `test_out.txt`.
- No application test source files or test-runner configuration were found. The `test*.txt` files and report documents are artifacts, not an executable automated test suite.

The repository tree also contains a local `.venv`; it is excluded from the application source inventory. There is no frontend package manifest/build pipeline, database, or backend test directory in the project tree inspected.

## 3. Technologies Actually Used

- **Frontend:** browser-native HTML, CSS, and JavaScript; no framework or frontend build step.
- **Backend:** Python 3.11.9 with Flask and Flask-CORS (the project's declared requirements were installed in the existing `.venv` for Task 2).
- **PDF extraction:** PyMuPDF (`fitz`) as primary engine and `pdfplumber` as fallback; the primary path was exercised with the selected PDF.
- **Text processing:** custom Python regular expressions and rule-based section/content heuristics.
- **RAG:** `sentence-transformers` using `all-MiniLM-L6-v2`, NumPy, and FAISS `IndexFlatIP` with normalized vectors (dependencies installed; one topic-retrieval path was exercised).
- **Persistence:** uploaded PDFs on disk; structured papers cached in process memory; RAG indexes and chunk data saved to `.rag_cache/`. No database or persistent frontend library state is implemented.
- **Generation:** no LLM API or generative model call is present in the inspected answer path. RAG answers are templates around retrieved source chunks.

## 4. Frontend and Backend Entry Points

- **Frontend entry:** `frontend/index.html`, which loads `css/style.css` and `js/main.js`. It opens directly as a local `file:///.../frontend/index.html` URL. This page was opened successfully in the integrated browser and rendered its initial UI.
- **Frontend API base:** `http://127.0.0.1:5000` in `frontend/js/main.js` (`API_BASE`).
- **Backend entry:** `backend/app.py`; `if __name__ == "__main__"` starts Flask on `0.0.0.0:5000`. The README documents `python backend/app.py`.
- **Backend URL:** `http://127.0.0.1:5000`; `/api/status` and `/api/rag/status` returned HTTP 200 during Task 2 verification. The server was stopped after testing.
- **Observed browser result:** the page rendered and earlier showed “API Offline” while the backend was unavailable. The subsequent browser-side check was denied, so the live page status after startup is not verified.

## 5. Feature-by-Feature Status Table

| Area / requirement | Status | Evidence and audit qualification |
|---|---|---|
| Static frontend page load | **WORKING** | Opened `frontend/index.html` in the browser; initial UI rendered. This does not verify connected features. |
| Backend startup in the configured environment | **WORKING** | After reconfiguring the existing `.venv` to Python 3.11.9 and installing the declared requirements, `backend/app.py` started and served `/api/status`; no code or requirements change was needed. |
| Single PDF upload and analysis | **PARTIALLY WORKING** | Existing finance PDF was accepted at `/api/upload`; extraction and structured analysis ran. Metadata errors and imperfect section mappings remain. |
| Multiple PDF upload and independent analysis | **NOT VERIFIED** | Multipart list and per-file loops exist; not exercised. |
| Non-PDF, invalid PDF, corrupt, empty, or oversized upload handling | **NOT VERIFIED** | Happy-path PDF upload was tested, but these validation/error cases were not exercised. |
| Every-page extraction and page-number preservation | **WORKING for tested text PDF** | Existing 81-page finance paper returned 81 numbered pages (1–81), 187,835 extracted characters, and zero pages classified as scanned. |
| Raw/cleaned text preservation and full-document output | **PARTIALLY WORKING** | `/api/clean` returned 81 per-page raw/cleaned entries and full text (187,835 raw; 177,392 cleaned characters). The previously identified scanned-page placeholder limitation remains for other PDFs. |
| Scanned PDF handling / OCR | **PARTIALLY WORKING** | Low-text pages are marked scanned and warned; OCR is not implemented. Short genuine text pages may also fall below the threshold. |
| Reuse of a separate original scraper | **NOT VERIFIED** | `content_analyzer.run_text_scraper()` ports notebook-style logic; no separate original scraper module is present to compare or prove reuse. |
| Metadata extraction | **PARTIALLY WORKING** | Tested output was inaccurate: title was truncated to `Machine Learning Methods in Finance:`, author candidates included non-authors, year was 2022, and DOI was not found. |
| Section/subsection detection and section body extraction | **PARTIALLY WORKING** | `/api/sections` returned 19 headings. Some classifications were questionable (e.g., JEL classification as Methodology); hierarchy remains incomplete. |
| Structured paper fields and explicit missing values | **PARTIALLY WORKING** | `/api/analyze` returned 16/34 fields (47.1% coverage), including abstract, methodology, results, conclusion, and references; heuristic errors persist. |
| Structure-aware chunks and chunk metadata | **WORKING for tested paper** | `/api/chunks` returned 231 chunks spanning pages 1–81 with chunk IDs and provenance; some category labels are imperfect. |
| Embeddings and vector index | **WORKING for tested paper** | `/api/rag/status` reported FAISS and sentence-transformers available and `ready: true`; topic retrieval ran. |
| Single-paper RAG Q&A | **NOT VERIFIED** | `/api/ask` source path exists and frontend calls it, but Task 2 did not issue a Q&A request. |
| Topic-specific RAG endpoint | **PARTIALLY WORKING** | `/api/deep-dive` returned eight medium-confidence/related-content evidence chunks for Methodology; retrieval ran, but relevance and section labeling were mixed and the frontend does not call this route. |
| Visible Deep Dive across requested topics | **PARTIALLY WORKING** | It renders structured fields and technical entities from `/api/analyze`; it is not the topic-retrieval UI described by the backend RAG endpoint. Topic content quality was not tested. |
| Evidence and page citations | **PARTIALLY WORKING** | RAG QA response schema carries chunk page/section and sources. Static Deep Dive fields do not include page citations; no citation was verified against a PDF. |
| Paper library, search, and filters | **PARTIALLY WORKING** | Client-side in-memory list/search/year/author/keyword filters are implemented; state is not persisted and behavior was not exercised. |
| Multi-paper comparison | **PARTIALLY WORKING** | Client-side field comparison and row filters are implemented; no live analysis data was available to test. |
| Research pattern analysis | **PARTIALLY WORKING** | Client-side curated keyword frequency matching is implemented and labelled as system-detected; not a semantic or empirically validated analysis. Not executed. |
| Research-gap assistance | **PARTIALLY WORKING** | Explicit/repeated/possible gap categories and caveat labels are implemented; rule-based heuristics and no page-level citations limit reliability. Not executed. |
| Multi-paper RAG retrieval | **NOT IMPLEMENTED** | `retrieve_multi_paper()` exists as a helper, but no Flask route or frontend call wires it into multi-paper comparison/analysis. |
| JSON / CSV / plain-text export | **PARTIALLY WORKING** | Client-side exporters exist; downloads were not tested. |
| Excel export | **NOT IMPLEMENTED** | No Excel/XLSX exporter or dependency exists. |
| Persistent paper library/database | **NOT IMPLEMENTED** | The frontend list is in-memory; the README also notes reset on reload. |
| Automated regression tests | **NOT IMPLEMENTED** | No test source files or test-runner configuration found. Existing text logs and Markdown test reports are not executable tests. |

## 6. Text Scraper and Extraction Audit

**Data flow found in source:** `app.upload_papers()` validates and saves files; downstream routes call `extract_text_from_pdf()`. `pdf_extractor.extract_text_from_pdf()` uses PyMuPDF first and falls back to pdfplumber if PyMuPDF is unavailable or returns fewer than 100 total characters and pdfplumber returns more text. Both engines iterate PDF pages, assign 1-based page numbers, preserve page text, and flag pages under 30 characters as scanned. `text_cleaner.clean_document()` copies extracted text into `raw_text`, creates `cleaned_text`, then removes repeated header/footer lines from the cleaned copy. `/api/analyze` uses cleaned pages for metadata, section slicing, enrichment, chunks, and the frontend's structured result.

The raw extraction text is already whitespace-normalized by `pdf_extractor._normalise_whitespace()`; “raw” therefore means pre-`text_cleaner` extracted text, not byte-for-byte PDF content. The extractor retains per-page text, but `/api/analyze` does not return the complete per-page raw text. `/api/clean` does return per-page raw/cleaned strings and full text fields.

**Observed code limitation:** `text_cleaner.build_full_text(..., use_cleaned=False)` delegates to a helper that replaces every `is_scanned` page with a placeholder. Since a page is marked scanned based only on fewer than 30 extracted characters, a page containing 1–29 real extracted characters is omitted from `full_raw_text` even though the per-page `raw_text` retains it. The selected PDF had no pages classified as scanned, so this edge case was not exercised.

**Validation code:** `file_validator.validate_pdf()` checks filename extension, browser-reported MIME type, size (50 MB limit), and `%PDF` magic bytes. A signature check is not a full parse; malformed PDFs that pass the signature check are handled later by the extractor. The backend MIME check requires exactly `application/pdf`, whereas frontend validation accepts an empty browser MIME type. This can reject a PDF accepted by the client-side queue in browsers that report an empty or generic MIME type.

**OCR:** none found. Scanned pages are flagged and warned; they are not OCRed.

**Existing scraper reuse:** no separate legacy scraper file was found. `content_analyzer.run_text_scraper()` is described and implemented as a port of notebook-style heading segmentation. It is invoked by `analyze_papers()` after `full_text` is constructed, in parallel with the main `section_extractor` pipeline. Thus the PDF extractor is a shared component, but there are two heading-segmentation paths. Whether this is the exact “original scraper” intended by the project owner cannot be proven from the current source tree.

**Runtime status:** the existing `uploads\20260908_000446_MachineLearninginFinance.pdf` was tested in Task 2. PyMuPDF extracted 81 numbered pages and 187,835 characters with zero pages classified as scanned; the first page included the paper title. A previous exploratory upload candidate was also accepted. Historical traces in `test_output.txt` remain separate from the current results.

## 7. Metadata and Section Extraction Audit

`metadata_extractor.extract_metadata()` uses the first two pages for title/authors and searches all extracted lines for year, DOI, and keywords. Missing metadata generally returns explicit “Not found”/empty-list values with low confidence and notes. This avoids deliberate fabrication, but regex/position heuristics are not a substitute for bibliographic validation:

- `_extract_year()` falls back to any year in the full document and sorts toward the most recent year when no contextual year is found; a cited publication year can therefore be selected instead of the analyzed paper's year.
- `_extract_doi()` searches DOI-like strings beyond the header and returns the first matching result; it can select a DOI from a reference rather than the current paper.
- Title and author extraction use line-position and capitalization heuristics; no extraction evaluation set or accuracy measurement exists.

`section_detector.detect_sections()` scans lines, maps recognized aliases to canonical categories, and reports unmatched numbered headings. `section_extractor.extract_section_content()` slices the flattened line stream between section boundaries and includes fallback searches for conclusion and references. It returns complete detected section bodies, warnings, and missing canonical sections. Section/subsection hierarchy is not preserved by this section output; the chunker separately treats numbered headings as subsection labels.

`paper_structure.build_paper_structure()` assembles metadata plus research, technical, results, direction, and references groups. `content_analyzer.enrich_paper_structure()` then applies combined-section mapping and keyword/context sentence matching. Derived fields retain a detection method, confidence, evidence, and source heading, but these rules can miss unconventional headings or assign a relevant sentence to a field without proving the author used that exact conceptual label. “Missing section” is therefore “not detected by these rules,” not proof the paper lacks the information.

Task 2 executed these paths on the selected finance PDF. The API reported 19 detected headings and structured analysis populated 16/34 fields (47.1% coverage). The title was truncated (`Machine Learning Methods in Finance:`), author candidates included non-authors (`Recent Applications` and `1. Introduction`), year was reported as 2022, and DOI was not found. Some section labels were questionable (including JEL classification as Methodology). These are observed outputs for this one paper, not an estimate of general accuracy.

## 8. RAG Architecture and Implementation Status

RAG components are present in source:

1. `rag_chunker.build_chunks()` works page-by-page from cleaned pages and the section extractor output.
2. Each chunk has a generated `chunk_id`, `paper_id`, filename, page number, section, subsection, actual heading, content, content type, length fields, index, and keyword-derived `relevant_aspects`.
3. Chunks above size thresholds are split at paragraph/sentence boundaries. A trailing buffer shorter than `CHUNK_MIN_CHARS` (80) is discarded from the RAG chunk list; it remains in extracted source text where returned.
4. `rag_engine.PaperIndex` filters out heading-only chunks and content shorter than 40 characters, embeds the remaining text with `all-MiniLM-L6-v2`, normalizes vectors, and indexes them with FAISS `IndexFlatIP`.
5. `retrieve()` combines semantic similarity with keyword, section, and topic-exclusive keyword boosts, then de-duplicates chunk IDs and applies evidence states. `answer_question()` returns quoted source content, evidence chunks, confidence, and source page/section details. Answer synthesis is template-based, not LLM-generated.
6. `retrieve_multi_paper()` can merge results across provided indexes, but the inspected Flask API and frontend do not call it.

**Traceability/correctness limitations:**

- `_make_paper_id()` removes the timestamp prefix and uses the remaining original filename. `get_or_build_index()` caches indexes by this ID without a content fingerprint. Different uploads with the same basename can collide and reuse stale embeddings/chunks unless the global cache was cleared.
- `_build_page_section_map()` re-derives the active section from extractor boundaries for each page, then scans only the current page's first 20 lines for an inline heading. An inline correction is not carried forward to later pages if the main section detector missed the boundary, despite the helper's stated intent to correct subsequent pages.
- Chunking can omit small final content blocks; topic filtering is keyword/heading substring scoring, not a guarantee of semantic relevance.
- Confidence thresholds are hard-coded and have not been calibrated or evaluated.
- Disk cache uses pickle for stored chunk/index metadata. It is currently a local cache; do not treat it as safe to load if untrusted parties can modify its files.

**Runtime status:** `/api/rag/status` returned `ready: true`. The selected PDF produced 231 chunks over pages 1–81. A Methodology Deep Dive returned eight evidence chunks with `confidence=medium` and `evidence_state=RELATED_CONTENT`; cited pages were 34–37 and 59. The first five chunk IDs and contents matched `/api/chunks`, and normalized prefixes matched the corresponding cleaned page text. This verifies chunk/page traceability for those items, not general retrieval precision or answer correctness. One query does not verify deduplication, insufficient-evidence behavior, or topic distinctness.

## 9. Deep Dive Accuracy Audit

The visible frontend's `renderDeepDive()` iterates `DD_TOPICS` and `_buildDdCard()` obtains content from `paper.basic_info`, `paper.technical_entities`, or `getFieldData()` against the structured fields in the `/api/analyze` response. It does not submit each topic to `/api/deep-dive`, and it does not render retrieval chunk IDs or per-chunk page citations. Long card bodies are initially shortened to 320 characters with a “Show full content” control; this is presentation truncation with an expansion path.

The backend `/api/deep-dive` is a separate route that calls `deep_dive_topic()`, which builds a topic query and requests topic-specific retrieval. The frontend does not call this route. The separate “Ask This Paper” panel does call `/api/ask` and renders the backend's RAG response; it is not the visible Deep Dive feature.

`DD_TOPICS` includes the requested research, literature, methodological, experimental, results, limitations, future work, conclusion, and reference fields. But coverage of those labels does not demonstrate that each returns distinct or relevant content. Current source uses section matches, full combined section bodies, rule-based sentence matches, and technical entity regexes; it is not a validated deep research analysis.

One backend Methodology topic query was run and its evidence was checked against `/api/chunks` and cleaned source pages as described in Section 13. The requested six-topic runtime test was **NOT RUN**. The visible frontend Deep Dive was not exercised and still does not call the topic-RAG route. No conclusion that the application displays duplicate topic content for the tested PDF is claimed.

## 10. Duplicate Content Root Cause, if identified

**Confirmed source-level duplicate path; current-PDF reproduction not verified.**

- `content_analyzer._apply_combined_sections()` takes a single combined section's entire `text` and assigns that same text to each target field when those fields are empty. The map includes, for example, “Results and Discussion” → Results and Discussion, “Discussion and Conclusion” → Discussion and Conclusion, and “Conclusion and Future Work” → Conclusion and Future Work. No sentence-level separation is performed before this copy. A paper with such a heading can therefore display identical complete content in multiple Deep Dive topic cards.
- `content_analyzer._apply_content_based_detection()` can also assign matching evidence sentences from section text to missing fields. It stores only selected evidence sentences rather than the entire section, reducing but not eliminating the possibility of overlap.
- The visible Deep Dive renders these structured fields directly, so it will preserve any duplication already present in the API's structured document.
- Separately, the RAG `/api/deep-dive` path independently retrieves for each topic, but is not wired into the visible Deep Dive UI. Its actual distinctness cannot be assessed without running it.

**Observed behavior:** deterministic whole-section reuse is established by the source for listed combined-heading mappings. The Task 2 test did not exercise the visible Deep Dive or run enough topics to determine whether this particular PDF triggers duplicate display. Treat this as a confirmed conditional source defect/limitation, not a confirmed runtime result for the tested PDF.

## 11. Multi-Paper Feature Audit

- **Library and viewing:** the frontend appends `/api/analyze` results to `analyzedPapers` in JavaScript memory. Paper cards and reading views are implemented; reload persistence is absent.
- **Search and filters:** title, author, keyword, venue, DOI, year, abstract, and introductory text can be searched; year/author/keyword selectors are present. Search is client-side and only covers selected metadata and snippets of the abstract/introduction.
- **Comparison:** selected papers and fields are compared in a client-side table; “found in all” and “differs” filters are implemented. This is direct field comparison, not semantic or statistical harmonization.
- **Pattern analysis:** client-side keyword dictionaries count mentions in structured fields and preserve paper/field/evidence snippets. Results are explicitly labelled as system-detected patterns, not author claims. The approach can miss unlisted terms or match incidental mentions.
- **Research-gap assistance:** code separates explicitly extracted gap sentences, repeated heuristic themes, and system-inferred “possible gaps.” The possible-gap section is explicitly labelled as a system observation, which is preferable to presenting it as author-stated. The repeated/possible sections do not provide reliable page-level citations, and “missing heading” can be a detector false negative.
- **Multi-paper RAG:** helper implementation exists, but no route or frontend integration was found.
- **Export:** JSON, CSV, and plain-text browser downloads are implemented. Excel is absent. Exports and quoting/large-content behavior were not exercised.

Live multi-paper behaviors remain unverified; Task 2 exercised one PDF only.

## 12. Frontend/Backend Integration

The frontend's upload flow posts multiple `papers` fields to `/api/upload`, clears server caches, then posts accepted saved names to `/api/analyze`. It appends returned paper objects to its in-memory state and renders the first new paper. The backend route shapes and this consumer are aligned at source level.

The frontend additionally calls `/api/status`, `/api/rag/status`, and `/api/ask`. A source search found no frontend call to `/api/deep-dive`, `/api/chunks`, or the other diagnostic/extraction routes. Therefore, Deep Dive is not wired to the backend topic-RAG endpoint.

**Observed integration result:** the backend returned HTTP 200 for `/api/status` and `/api/rag/status`. A direct request with `Origin: null` returned HTTP 200 and `Access-Control-Allow-Origin: null`. Browser-side fetch and the live frontend upload/render workflow were not verified because permission to run the browser connectivity test was denied. The earlier audit's offline badge/refused connection was observed before the backend environment was restored.

**CORS and paths:** backend uses unrestricted `CORS(app)` and binds `0.0.0.0:5000`; frontend is hardcoded to `127.0.0.1:5000`. These work together for the documented local usage if the server starts, but broad CORS and a network-interface bind are risky outside a trusted local demo. The README's frontend procedure opens `index.html` directly rather than serving it over HTTP.

## 13. Test Cases and Actual Results

| Test | Actual result |
|---|---|
| Reconfigure existing `.venv` | **PASS** — `py -3.11 -m venv --upgrade .venv`; direct interpreter check confirmed Python 3.11.9. |
| Repair pip after interpreter switch | **PASS** — stale pip code/metadata were removed only from the existing `.venv`; `python -m ensurepip --upgrade --default-pip` restored pip 24.0. |
| Install declared dependencies | **PASS** — `.venv\Scripts\python.exe -m pip install -r backend\requirements.txt` completed; `pip check` reported “No broken requirements found.” |
| Start backend | **PASS** — from project root: `Set-Location backend; ..\.venv\Scripts\python.exe app.py`. Flask bound to port 5000. |
| `GET http://127.0.0.1:5000/api/status` | **PASS** — HTTP 200; JSON reported `"api":"online"` and `"step":9`. |
| `GET http://127.0.0.1:5000/api/rag/status` | **PASS** — HTTP 200; FAISS and sentence-transformers available; `"ready":true`. |
| CORS for the local-file origin | **PASS at HTTP layer only** — request with `Origin: null` returned `Access-Control-Allow-Origin: null`; browser JavaScript fetch was not permitted/verified. |
| Open frontend entry point | **PASS for static rendering only** — local `frontend/index.html` rendered the application shell and controls. |
| Upload existing `uploads\20260908_000446_MachineLearninginFinance.pdf` | **PASS** — `/api/upload` accepted the existing PDF; test-generated upload copy was removed afterward. |
| Extraction / pages / text | **PASS for selected PDF** — 81 pages, 187,835 extracted characters, 0 scanned pages; numbering 1–81; first page contained the paper title. `/api/clean` returned 81 pages, 187,835 raw and 177,392 cleaned characters; raw page 1 matched extraction output. |
| Metadata / section detection / structured analysis | **PARTIAL** — 19 headings detected; analysis coverage 16/34 (47.1%). Metadata title/author/year values were inaccurate or questionable; DOI was not found; category mappings included questionable assignments. |
| Chunking / RAG | **PASS with relevance caveat** — 231 chunks over pages 1–81; RAG reported ready. Methodology Deep Dive returned 8 evidence chunks (medium confidence, `RELATED_CONTENT`), citing pages 34–37 and 59. The first five IDs/content matched `/api/chunks`, and normalized content prefixes were found in the cited cleaned pages. |
| Non-PDF, invalid, corrupt, empty, scanned and multi-PDF cases | **NOT RUN** — Task 2's requested one-PDF verification did not exercise these cases. OCR is not implemented. |
| Six Deep Dive topics / cross-topic duplication | **NOT RUN** — one Methodology query was run; no broad distinctness/duplication test was performed. |
| Browser-connected workflow and frontend/backend response comparison | **NOT VERIFIED** — browser-side fetch was denied; HTTP/CORS checks are not equivalent to live frontend integration. |
| Run automated tests | **NOT RUN / no suite found** — no test source files or test runner config in the project tree. |

The startup command used was `Set-Location backend; ..\.venv\Scripts\python.exe app.py`. The requirements file was unchanged. The existing `.venv` was modified (Python 3.11.9 and installed declared dependencies). Two upload copies created by the API tests were removed; the original fixture PDF and pre-existing `.rag_cache` were preserved. `FINAL_TEST_REPORT.md` and saved text traces remain historical artifacts, not executable tests.

## 14. Critical Bugs

No separate critical-severity security incident or data-loss event was confirmed in this audit. The initial startup blocker was missing installed dependencies and is resolved for the existing environment during Task 2; unrelated current application findings are listed below.

## 15. High-Priority Bugs

### H1. Backend environment startup blocker (RESOLVED)

- **Severity:** HIGH while present; resolved during Task 2.
- **Evidence:** Initial startup failed with `ModuleNotFoundError: No module named 'flask'`. The existing `.venv` was reconfigured to Python 3.11.9 and the unchanged `backend/requirements.txt` installed; `pip check` passed and the app served `/api/status`.
- **File/function:** Existing `.venv` environment and `backend/app.py` entry point. No source or dependency-manifest file changed.
- **Observed behavior:** Backend startup and status routes succeeded after environment restoration.
- **Expected behavior:** The project environment should reproducibly install compatible declared dependencies and start the API.
- **Remaining action:** Document the verified Python version and install/start commands; establish a clean-environment procedure in README. Python 3.14 compatibility remains untested.

### H2. User-facing Deep Dive is not connected to topic-specific RAG

- **Severity:** HIGH (feature semantics and evidence traceability do not match the separate RAG implementation).
- **Evidence:** `frontend/js/main.js` `renderDeepDive()` / `_buildDdCard()` render `DD_TOPICS` from the `/api/analyze` paper object via `getFieldData()` and `technical_entities`. The only frontend `/api/` retrieval calls found are `/api/status`, `/api/rag/status`, and `/api/ask`; there is no `/api/deep-dive` call. `backend/app.py` `deep_dive()` does call `deep_dive_topic()`.
- **Observed behavior:** The visible Deep Dive is structured-field presentation; it does not present topic-specific retrieved chunks, pages, or RAG evidence.
- **Expected behavior:** Each displayed topic should invoke topic retrieval or otherwise clearly identify itself as extracted structured content rather than RAG Deep Dive.
- **Smallest safe fix:** Wire the existing `/api/deep-dive` route into the topic UI and render its evidence/source metadata, or relabel the current view as structured extraction and keep the separate RAG capability explicit.

### H3. RAG index identity can collide between different PDF versions

- **Severity:** HIGH (can return another version's cached vectors/chunks).
- **Evidence:** `rag_chunker._make_paper_id()` strips the timestamp prefix and derives identity from the original filename. `rag_engine.get_or_build_index()` reuses `_INDEX_REGISTRY[paper_id]` or disk cache without comparing the current chunk content or a content hash.
- **Observed behavior:** Different files uploaded under the same original basename can map to the same paper ID/index key; if cache invalidation has not run, the prior index can be reused.
- **Expected behavior:** An index should be tied to the content/version of the PDF, not just its original basename.
- **Smallest safe fix:** Include a stable file-content fingerprint or unique upload ID in the index/cache key and validate cached metadata before reuse.

### H4. Combined-section enrichment duplicates the entire source body

- **Severity:** HIGH for topic-level answer correctness; conditional on combined section headings.
- **Evidence:** `backend/utils/content_analyzer.py` `_COMBINED_SECTION_MAP` and `_apply_combined_sections()` assign the same `sec_data["text"]` to every mapped field. Examples include Results and Discussion, Discussion and Conclusion, and Conclusion and Future Work. The frontend then renders those fields separately in `_buildDdCard()`.
- **Observed behavior:** For a matching combined heading with multiple empty target fields, cards can contain the same complete section text under multiple topics. This is a source-level deterministic path; a current PDF reproduction was **not verified**.
- **Expected behavior:** Split content by subsection/semantic evidence, or clearly show one combined source section rather than implying each complete body is unique topic-specific analysis.
- **Smallest safe fix:** Avoid copying the entire body into each field; use detected subsection boundaries or topic-specific evidence sentences and keep the original combined section available once.

## 16. Medium- and Low-Priority Issues

### M1. “Full raw text” may omit short non-empty page text

- **Severity:** MEDIUM.
- **Evidence:** `backend/utils/text_cleaner.py` `build_full_text()` replaces any `is_scanned` page with a placeholder; `backend/utils/pdf_extractor.py` marks any page with fewer than 30 extracted characters as scanned. `backend/app.py` `clean_papers()` uses this helper to produce `full_raw_text`.
- **Observed behavior:** The per-page `raw_text` can contain 1–29 characters while the full raw string contains only a placeholder for that page.
- **Expected behavior:** Full raw output should preserve all extractable characters and identify scanned status separately.
- **Smallest safe fix:** Build archival raw full text from page `raw_text` regardless of scan classification; keep a separate warning/placeholder presentation for scanned pages.

### M2. Inline section correction is not carried to subsequent pages

- **Severity:** MEDIUM (RAG section attribution can be wrong).
- **Evidence:** `backend/utils/rag_chunker.py` `_build_page_section_map()` initializes the active section from `section_content` independently for each page and scans the first 20 lines of only that page. Its inline correction is stored in that page's result; it does not update later pages' active section state.
- **Observed behavior:** If the main detector misses a heading and the inline scan corrects page N, later pages without a repeated heading can revert to the previous extractor-derived category.
- **Expected behavior:** A detected section boundary should remain active until another section begins.
- **Smallest safe fix:** Carry the corrected active section/heading forward while iterating pages, with tests for a boundary on one page and body continuation on the next.

### M3. Full-text fallback can label heuristic matches as topic fields

- **Severity:** MEDIUM (academic false-positive risk).
- **Evidence:** `backend/utils/content_analyzer.py` `_apply_content_based_detection()` searches a broadened pool of other detected sections when primary group matching finds nothing, then labels the selected sentence `FALLBACK_SEARCH`; `stricter_min` is set to the same `aspect["min_matches"]`, not a stricter threshold. Confidence is set to low, but the field is still marked found.
- **Observed behavior:** A topic field may be populated by matching sentences from a different section rather than an author-labelled topic section. This may also create overlapping evidence between related fields.
- **Expected behavior:** Fallback content should remain clearly distinguished from explicit author-stated sections and should not be described as an exact topic extraction.
- **Smallest safe fix:** Keep the provenance/confidence visible in every rendered/exported view and use a separately calibrated stricter fallback criterion.

### M4. Metadata year and DOI can be taken from references

- **Severity:** MEDIUM.
- **Evidence:** `backend/utils/metadata_extractor.py` `_extract_year()` searches all document lines and prefers the most recent year if no contextual year is found; `_extract_doi()` also searches DOI-like strings outside the header and returns the first match.
- **Observed behavior:** A citation's year or DOI can be mistaken for the analyzed paper's own metadata.
- **Expected behavior:** Prefer publisher/PDF metadata or explicit header/first-page bibliographic context; flag ambiguous results rather than assigning them as certain.
- **Smallest safe fix:** Restrict primary metadata search to the paper's header/front matter and expose document-wide matches only as low-confidence candidates.

### M5. Invalid `top_k` string can produce an unhandled API error

- **Severity:** MEDIUM.
- **Evidence:** `backend/app.py` `ask_paper()` calls `int(body.get("top_k", 6))` without handling `TypeError`/`ValueError`; numeric values outside 1–20 are reset, but non-numeric input fails before that guard.
- **Observed behavior:** A malformed `top_k` can escape the route's validation and become a Flask error response rather than a documented 400.
- **Expected behavior:** Invalid input should receive a clear client error or a documented default.
- **Smallest safe fix:** Validate the JSON type and integer conversion explicitly before invoking retrieval.

### M6. Deep Dive topic fields do not expose page-level citations

- **Severity:** MEDIUM.
- **Evidence:** `paper_structure._section_field()` and `content_analyzer._content_field()` preserve source heading/evidence but not a source page field. `frontend/js/main.js` `_buildDdCard()` renders heading and word count, not page number. The separate RAG evidence schema does carry page numbers.
- **Observed behavior:** Users cannot trace a static Deep Dive card directly to the source page.
- **Expected behavior:** Every extracted or inferred finding should identify source page(s), section, and whether it is explicit or inferred.
- **Smallest safe fix:** Preserve page provenance in structured fields and render it beside the source heading, including for derived evidence.

### L1. No current automated tests; historical test reports overstate verification

- **Severity:** LOW (process/documentation risk; feature impact is higher where tests are absent).
- **Evidence:** No test code or runner configuration was found. `FINAL_TEST_REPORT.md` describes a prior “live server verification,” but several “actual” entries cite code/function presence rather than captured output. Current startup independently fails in this environment.
- **Observed behavior:** The project has no repeatable test suite that can substantiate its broad PASS claims.
- **Expected behavior:** Tests should run from a clean documented environment and assert endpoint responses, output schemas, page/citation traceability, and duplicate-topic behavior.
- **Smallest safe fix:** Add a small automated backend suite after the environment is reproducible; revise historical claims to identify the exact test method and environment.

### L2. Documentation does not match current implementation

- **Severity:** LOW.
- **Evidence:** `README.md` describes pdfplumber as the extraction engine, omits PyMuPDF and RAG APIs, and lists LLM analysis/export as future scope. Current `backend/utils/pdf_extractor.py` uses PyMuPDF first with pdfplumber fallback; `backend/utils/rag_engine.py` implements FAISS retrieval; `frontend/js/main.js` implements JSON/CSV/text export.
- **Observed behavior:** Setup/feature documentation gives an incomplete or stale view of current code.
- **Expected behavior:** README and setup instructions should describe current code and dependency/runtime constraints.
- **Smallest safe fix:** Update README after confirming a clean install and successful run; do not infer working status solely from these source implementations.

## 17. Missing Features

- OCR for scanned PDFs.
- Multi-paper RAG API/UI integration; `retrieve_multi_paper()` is not wired to a route or frontend.
- User-facing topic-specific RAG Deep Dive integration.
- Persistent paper library/database; browser state is lost on reload.
- Excel/XLSX export.
- Automated test suite and reproducible CI/test command.
- A calibrated extraction/retrieval evaluation set with measured precision/recall or another defined metric.
- Confirmed page-level provenance for all structured/enriched Deep Dive fields.
- Robust support for non-English papers, tables, complex equations, and difficult multi-column reading order (README already lists related limitations).

## 18. Dependencies and Configuration

`backend/requirements.txt` declares pinned dependencies:

- `flask==3.0.3`
- `flask-cors==4.0.1`
- `werkzeug==3.0.3`
- `pdfplumber==0.11.4`
- `pymupdf==1.24.9`
- `sentence-transformers==3.0.1`
- `faiss-cpu==1.8.0`
- `numpy==1.26.4`

The existing `.venv` was reconfigured to Python 3.11.9 and the unchanged pinned `backend/requirements.txt` installed successfully. The prior interpreter was Python 3.14; compatibility of the pinned stack with Python 3.14 was not tested. `pip check` reported no broken requirements. The pip package files needed targeted repair after the interpreter switch; `ensurepip` restored pip 24.0. Direct checks of `.venv\Scripts\python.exe` and `.venv\pyvenv.cfg` confirmed Python 3.11.9.

There is no package lock or test/development requirements file. README claims Python 3.10+; compatibility of that full range with the pinned native/scientific RAG packages was not verified. `frontend/js/main.js` hardcodes API address `http://127.0.0.1:5000`; backend defaults to port 5000 and `0.0.0.0`.

## 19. Security and Error Handling

- **Upload validation:** extension, browser MIME, 50 MB size, and PDF magic-byte checks exist. MIME exact-match behavior can reject otherwise valid PDFs reported with a generic/empty MIME type. Signature checking does not parse the PDF; extraction is the later validity check.
- **Path handling:** uploads use Werkzeug `secure_filename`; analysis routes reduce supplied names to `os.path.basename`.
- **CORS/network exposure:** `CORS(app)` permits all origins; Flask binds `0.0.0.0`. This is broader than necessary for a local-only app and should be constrained before shared deployment.
- **Debug mode:** `backend/app.py` defaults `DEBUG` to `"true"` and enables Flask debug mode unless the environment variable is exactly false. Debug mode should not be exposed on a network.
- **Persistence/retention:** uploaded PDFs remain in `uploads/`; no retention/deletion workflow or authentication was found. Appropriate for a local demo only if users understand where files are stored.
- **RAG cache:** FAISS metadata is persisted with pickle. The cache is local in the observed project; loading pickle from a directory writable by an untrusted party would be unsafe.
- **Error handling present:** PDF extractor returns structured errors; routes validate missing/empty request fields; `/api/ask` and `/api/deep-dive` return explicit RAG/embedding/retrieval errors in their guarded paths.
- **Error handling gaps:** `top_k` conversion can throw on invalid input. `get_scraped_topics()` suppresses enrichment exceptions with `except Exception: pass`; the frontend silently ignores cache-clear failures; cache deletion also suppresses per-file exceptions. These paths can hide failures or degrade results without useful diagnostics.
- **No secrets were found in the inspected configuration output; no credentials are reproduced here.**

## 20. Recommended Completion Order

1. **Add focused automated tests:** validator cases; text and scanned/corrupt PDFs; page/raw text invariants; section and metadata extraction; API response schemas; one-/multi-PDF request handling.
2. **Document reproducible runtime setup:** pin the verified Python 3.11 runtime/setup instructions, confirm a clean environment can install declared requirements, and rerun `/api/status` from documented steps.
3. **Resolve Deep Dive behavior:** decide whether Deep Dive is structured extraction or RAG; wire the existing topic endpoint if RAG is required, show source pages/chunks, and test at least six topics against a real PDF.
4. **Fix source provenance and duplication:** stop copying complete combined-section bodies into multiple unrelated fields; retain section/page provenance through enrichment; test topic overlap.
5. **Make RAG index identity content-safe:** use version/content identity, test two distinct same-basename PDFs, and verify page/section labels across page boundaries.
6. **Harden and qualify academic output:** constrain CORS/debug for intended deployment, validate API input types, resolve year/DOI ambiguity, label inferred gaps, and ensure missing headings are not presented as proof of absent content.
7. **Finish adjacent features/documentation:** add multi-paper retrieval if required, persistence and XLSX only if in scope, and update README/test report to reflect demonstrated behavior.

## 21. Exact Files and Functions Requiring Attention

| File | Function(s) / area | Reason |
|---|---|---|
| Existing `.venv` | interpreter and installed dependencies | Reconfigured to Python 3.11.9 during Task 2; no requirements manifest changed. |
| `backend/requirements.txt` | pinned runtime dependencies | Installed successfully in Python 3.11.9 `.venv`; Python 3.14 compatibility remains unverified. |
| `backend/app.py` | module imports / `__main__`, `upload_papers()`, `clean_papers()`, `ask_paper()`, `deep_dive()`, `get_scraped_topics()` | Startup blocked by environment; input conversion, full-text output, silent exception handling, and API wiring deserve tests. |
| `backend/utils/file_validator.py` | `allowed_mime()`, `validate_pdf()` | MIME mismatch between client/server; test validation and parse failures. |
| `backend/utils/pdf_extractor.py` | `extract_text_from_pdf()`, `_extract_with_fitz()`, `_determine_status()` | Verify real PDF page text, scan threshold, parse errors, and full raw data. |
| `backend/utils/text_cleaner.py` | `clean_document()`, `build_full_text()` | Preserve raw text and avoid dropping short non-empty pages in complete output. |
| `backend/utils/metadata_extractor.py` | `_extract_year()`, `_extract_doi()`, `_extract_title()`, `_extract_authors()` | Header/reference false matches and heuristic accuracy. |
| `backend/utils/section_detector.py` | `detect_sections()` and alias/heading helpers | Heading false negatives, false positives, and hierarchy coverage. |
| `backend/utils/section_extractor.py` | `extract_section_content()` | Validate slicing, conclusion/reference fallbacks, and subsection provenance. |
| `backend/utils/paper_structure.py` | `build_paper_structure()`, `_section_field()` | Preserve source page/section provenance and avoid overclaiming completeness. |
| `backend/utils/content_analyzer.py` | `_apply_combined_sections()`, `_apply_content_based_detection()`, `_extract_technical_entities()`, `run_text_scraper()` | Duplicate full-body mapping, heuristic fallback overlap, regex entity validity, and parallel scraper path. |
| `backend/utils/rag_chunker.py` | `build_chunks()`, `_build_page_section_map()`, `_flush_buffer()`, `_make_paper_id()` | Short chunk loss, section carry-forward, ID collision, and metadata correctness. |
| `backend/utils/rag_engine.py` | `get_or_build_index()`, `retrieve()`, `retrieve_multi_paper()`, `deep_dive_topic()`, `_topic_to_intent()` | Cache identity, retrieval evaluation, multi-paper API integration, topic mappings, and confidence calibration. |
| `frontend/js/main.js` | `runUploadAndAnalyze()`, `renderDeepDive()`, `_buildDdCard()`, `renderAskPanel()`, `computePatterns()`, `computeGaps()`, `exportJSON()`, `exportCSV()`, `exportText()` | Connect Deep Dive to the intended backend behavior; verify citations, client-side heuristics, exports, and error paths. |
| `README.md`, `FINAL_TEST_REPORT.md` | setup/feature/testing claims | Align claims with actual source and reproducible tests; current report is historical. |

## 22. Final Project Status

**Overall status: PARTIALLY IMPLEMENTED; BACKEND RUNTIME RESTORED AND ONE EXISTING PDF VERIFIED THROUGH THE AVAILABLE BACKEND PIPELINE.**

- **Working in Task 2:** existing `.venv` runs Python 3.11.9; declared requirements installed; `pip check` clean; Flask served `/api/status` and `/api/rag/status` on port 5000; one existing 81-page text PDF completed upload, extraction, cleaning, section detection, structured analysis, chunking, and one topic-RAG query.
- **Partially working:** metadata and section categorization showed errors; structured coverage was 16/34 fields; retrieval evidence matched chunks and source pages for the checked items but was only medium confidence/related content. Frontend/browser integration was not verified.
- **Broken:** the initial missing-Flask environment was repaired. No remaining hard backend startup failure was observed during Task 2.
- **Not implemented:** OCR, multi-paper RAG route/UI, persistent paper library/database, Excel export, and automated tests.
- **Deep Dive duplication:** whole combined-section bodies can be assigned to multiple fields in source, so the conditional duplication path is confirmed. Runtime duplication for the tested PDF is **NOT VERIFIED**; only one Methodology topic query was run, and the visible UI does not call `/api/deep-dive`.
- **URLs:** backend `http://127.0.0.1:5000` was live and `/api/status` returned HTTP 200 during verification; server was stopped after tests. Frontend local-file entry `file:///C:/Users/KIIT/OneDrive/3rd%20yr/tech%20approach%20for%20researcg%20paper/frontend/index.html` rendered earlier, but a browser fetch to the restored backend was not verified.
- **Five highest-priority remaining tasks:** (1) add backend regression tests for extraction, metadata, sections, chunks, citations, and upload validation; (2) document/reproduce the Python 3.11 environment from a clean setup; (3) connect the visible Deep Dive UI to topic-specific retrieval or clearly label its structured-extraction behavior; (4) prevent or disambiguate whole combined-section duplication and preserve page provenance; (5) correct bibliographic metadata/section classification and test on a varied PDF set.
- **Recommended exact next task:** add a focused automated integration test that uploads the existing finance PDF and asserts page count, page provenance, structured response shape, and chunk-to-page correspondence; then run a six-topic Deep Dive distinctness test before changing retrieval behavior.

Task 2 is complete to the extent allowed: backend and one-PDF backend pipeline were verified, and this report was updated. Browser-side frontend connectivity remains an explicit unverified completion limitation. No application code was changed and no follow-on implementation task was started.

## 23. Task 3 Implementation and Verification Update (2026-10-18)

This update supersedes the earlier implementation-status and “not verified” statements above where they conflict. The original Task 1/Task 2 observations remain as historical audit evidence.

### Root causes addressed

| Area | Root cause established from source/runtime | Change and current result |
|---|---|---|
| Upload size and validation | Frontend used a hard-coded size while the backend limit was not exposed as configuration/status data. Browser MIME values can also be empty or generic for valid PDFs. | Backend defaults to `MAX_PDF_SIZE_MB=3`, publishes the byte/MB limit at `/api/status`, and still validates extension, MIME where explicit, size, and PDF signature. Frontend adopts the reported byte limit, shows per-file sizes, and rejects invalid, empty, or oversized selections with visible errors. |
| Title and authors | A wrapped title was not consistently joined unless the first line ended in a colon; a valid author name ending in the PDF-extracted `U+2217` footnote marker failed strict token validation. A trailing title footnote marker was also rendered as part of the title. | `_extract_title()` now joins title continuations and removes trailing footnote markers; `_parse_author_line()` strips the corresponding author marker before validating names. On the fixture, the title and both authors are now extracted and the DOI remains “Not found.” |
| Section headings | Weak substring/fuzzy matches allowed body prose and labels such as JEL classification to be treated as headings. Reference matching could run after entering an existing References body. | Unnumbered text now requires an exact known alias; fuzzy matching is kept for numbered headings, prose ending in sentence punctuation is rejected, and reference-list content is no longer rescanned for new top-level headings. |
| Section provenance and summary | Section entries did not carry their page range or a section-local summary. | Each section now retains its source page list/range, and its extractive summary consists of source sentences from that section only. Full extracted page text remains preserved. |
| Cross-topic structured output | The combined-section path could copy one entire combined body to multiple topic fields; content enrichment also allowed a combined heading to seed unrelated topic matching. | Enrichment no longer invokes the whole-body combined-section assignment path and excludes combined headings from content-match pools. A focused regression test confirms a synthetic Results and Discussion section does not populate either unrelated field wholesale. |
| RAG cache identity | In-process and disk index reuse was keyed by a paper ID derived from a filename, so changed content with the same paper ID could reuse a stale index. | Index identity includes a digest of ordered chunk IDs, pages, sections, and content. A test with changed content under the same paper ID verifies a distinct index is built and the chunks differ. |
| Research-gap retrieval | The topic had no exclusive evidence terms, allowing semantic similarity alone to return generic passages from unrelated sections as apparent gap evidence. | Research-gap retrieval now requires either a Research Gap heading or explicit gap-language in the passage. For the tested paper, which has no explicit gap heading or qualifying statement, the result is `NO_RELIABLE_EVIDENCE` with the existing insufficient-evidence response. This is not a claim that the paper contains no implicit gap. |
| Frontend post-analysis error | A live browser run showed `ensureDashboardButton()` inserting before `#compare-action` in the empty `#tools-card` placeholder, even though the compare node belongs to `#tools-section-label`. This raised `NotFoundError` after the `/api/analyze` response and caused the UI to show a misleading failure toast despite the paper being analyzed. | Dashboard and pattern injection now target the actual tools section and only call `insertBefore` when the target is the node’s parent. The stale placeholder is no longer toggled as the tools container. A repeat live browser upload completed successfully, displayed one analyzed 81-page paper, and showed the success toast. |
| Deep Dive presentation | The visible cards did not retrieve their own topic evidence from `/api/deep-dive`. | Content Deep Dive cards now retrieve evidence on demand, show page/heading citations and distinguish exact-section evidence from related passages. They explicitly state when no reliable evidence is available and do not label retrieved text as a generated conclusion. The live Methodology card returned cited passages through the browser. |

### Files changed and reason

- `backend/utils/file_validator.py` — configurable 3 MiB default per-file limit and browser-compatible generic MIME acceptance with mandatory PDF signature checks.
- `backend/app.py` — publishes active upload limit, hashes file contents for analysis cache identity, avoids timestamp collisions, and returns a client error for malformed `top_k`.
- `backend/utils/metadata_extractor.py` — wrapped-title/footnote cleanup, author-marker parsing, author-context checks, and front-matter-limited date/DOI search.
- `backend/utils/section_detector.py` — stricter unnumbered heading matching, reduced false positives, and a reference-body guard.
- `backend/utils/section_extractor.py` — page-range provenance, section-local extractive summaries, and combined-heading coverage for missing-section reporting.
- `backend/utils/paper_structure.py` — carries section confidence, summaries, and page provenance into section-derived fields; combined result headings map to a single result field.
- `backend/utils/content_analyzer.py` — prevents combined-section whole-body duplication and excludes combined headings from unrelated content matching.
- `backend/utils/rag_engine.py` — content-versioned index identity and explicit research-gap evidence gating.
- `backend/utils/rag_chunker.py`, `backend/utils/pdf_extractor.py`, `backend/utils/text_cleaner.py` — preserve page/section carry-forward and complete raw page text, including short non-empty extracted pages.
- `frontend/index.html`, `frontend/js/main.js`, `frontend/css/style.css` — display upload limits/sizes/errors, section summaries/page ranges, accessible evidence retrieval controls/citations, and fix runtime insertion into the wrong DOM container.
- `backend/tests/test_research_pipeline.py` — focused regression suite using the existing project PDF and Flask test client.
- `README.md` — Python 3.11 setup/startup, upload-size configuration, endpoint checks, frontend opening, and test command.
- `PROJECT_AUDIT_REPORT.md` — this implementation and verification update.
- `backend/requirements.txt` was **not changed**; no dependency was installed for this task.

### Commands and actual results

Environment and dependency check:

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip check
```

Observed: Python `3.11.9`; `No broken requirements found.`

Focused regression suite (run from `backend`):

```powershell
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Observed: **9 tests passed**. Coverage includes all 81 page numbers and raw page text, title/authors/year/DOI, section ranges and extractive summaries, section/chunk page mappings, evidence-backed structured fields, combined-section non-duplication, content-safe index rebuilds, six Deep Dive topics, and invalid/empty/fake/oversized upload rejection through both the validator and `/api/upload`.

The six real topic checks were Methodology, Algorithms / Models, Limitations, Future Work, Conclusion, and Research Gap. Five returned cited evidence with distinct top chunk IDs. The Research Gap query returned `NO_RELIABLE_EVIDENCE` because the tested PDF did not provide an explicit gap heading or matching gap statement. Some evidence is classified as related rather than exact; this is retrieval verification, not a measured accuracy benchmark.

Live backend startup command (run from the project root):

```powershell
.\.venv\Scripts\python.exe .\backend\app.py
```

Observed live responses:

- `GET http://127.0.0.1:5000/api/status` — HTTP 200; `api=online`, `max_upload_bytes=3145728`, `max_upload_mb=3.0`.
- `GET http://127.0.0.1:5000/api/rag/status` — HTTP 200; `ready=true`, `faiss=true`, `sentence_transformers=true`, model `all-MiniLM-L6-v2`.
- The frontend was opened from `file:///C:/Users/KIIT/OneDrive/3rd%20yr/tech%20approach%20for%20researcg%20paper/frontend/index.html`. A browser `fetch()` to `/api/status` returned HTTP 200 from the `file://` origin; the UI status displayed “API Online.”
- A browser-selected existing 81-page PDF (2.6 MB as displayed) was uploaded and analyzed. The UI displayed the extracted title/authors, 2023 year, 81 pages, and a successful completion toast. Two temporary uploaded copies created during live verification were removed.
- The visible Methodology Deep Dive card called `/api/deep-dive` and rendered page-cited passages (including pages 59, 61, and 65), marked as related passages rather than an exact section match.
- A JavaScript syntax-only command could not run because Node.js is not installed in this environment. The browser successfully loaded the frontend and exercised its upload, analysis, and Deep Dive paths. A `NotFoundError` observed in the first live upload attempt was traced to the tools-card DOM mismatch described above; it did not recur after the fix.

### Remaining limitations

- Scanned/image PDFs are still unsupported; no OCR was added. This task verified only the existing text-based PDF.
- The 3 MB default is interpreted as 3 MiB (`3 * 1024 * 1024` bytes); the exact active limit is returned by `/api/status`.
- Heading detection, metadata extraction, heuristic topic classification, and retrieval are not calibrated against a broader gold-labelled corpus. No precision/recall or accuracy percentage is claimed.
- Five topics returned evidence, but some were related passages rather than exact sections; topic-level evidence still requires expert review. An unlabelled/inferred research gap is not fabricated when the evidence gate finds no explicit support.
- All structured-derived fields do not yet carry equally strong page-level provenance; RAG evidence does include page/section and chunk traceability.
- Multi-paper RAG, persistent library storage, OCR, Excel export, and a broader cross-layout/language test corpus remain out of scope or unimplemented.
- The final live API URLs are `http://127.0.0.1:5000/api/status` and `http://127.0.0.1:5000/api/rag/status`. The backend was stopped after verification.

**Current status:** The Python 3.11 backend starts, both status endpoints respond, browser-to-backend connectivity and one real frontend upload/analysis flow were verified, and the focused regression suite passes. The project remains partially implemented overall because the limitations above remain.

## 24. Connectivity and Research Topic Accuracy Update (2026-10-18)

### Root causes confirmed and addressed

- **Cold-start connectivity:** During a controlled restart, the frontend's initial `GET /api/status` received `ERR_CONNECTION_REFUSED` before Flask accepted connections. Once the backend finished binding, the same endpoint returned HTTP 200. The old client retried only on its 30-second interval, leaving the visible status stale after an early failed probe. The client now reports the failing API base and startup command and retries with bounded exponential delays (2 seconds up to 30 seconds). Browser verification confirmed the Offline detail appeared while Flask was stopped and the UI returned to “API Online” automatically after restart.
- **Debug reloader:** Flask startup now sets `use_reloader=False`, avoiding the extra debug-reloader restart cycle. A startup/bind timing window can still exist, so the frontend retry is the user-visible recovery mechanism.
- **Topic-routing overlap:** The previous topic map aliased Literature Review and Related Work to Research Gap, Findings to Discussion, and Data Collection to Dataset. Several requested topics had no distinct intent. They now route to separate intents and queries.
- **Retrieval candidate and ranking issues:** Keyword and section matching only reranked semantic candidates, so relevant passages outside that candidate set could be missed; broad preferred sections could also be labeled exact, and reference chunks could surface for literature searches. Retrieval now adds topic-matched candidates from the paper's chunks, requires topic evidence or an exact topic heading, labels exact matches only for exact topic headings, and excludes reference-section chunks from non-reference topics.

### Files changed and reason

- `backend/app.py` — disable the debug auto-reloader to remove a restart cycle from backend startup.
- `backend/utils/rag_engine.py` — add separate topic aliases, section preferences, topic-specific queries and evidence filters; expand lexical candidates; improve exact-section labeling and keep reference chunks out of unrelated topic results.
- `backend/tests/test_research_pipeline.py` — expand real-PDF checks to 21 Deep Dive topics, assert topic-specific top evidence and page/section citations or a truthful insufficient-evidence response, check distinct routing, and test status/CORS routes.
- `frontend/index.html` — add an accessible status-detail element for connectivity errors.
- `frontend/js/main.js` — show endpoint and startup guidance, retry failed health checks with bounded backoff, surface RAG/API errors, and wire research questions, literature review, related work, experimental setup, feature extraction, and applications cards to the topic endpoint.
- `frontend/css/style.css` — style the visible status detail.
- `PROJECT_AUDIT_REPORT.md` — record this task's evidence and remaining limitations.

No dependency was added or installed, and `backend/requirements.txt` was not changed.

### Commands and actual results

Run from the project root:

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
.\.venv\Scripts\python.exe .\backend\app.py
```

- Python reported `3.11.9`.
- The focused suite reported **11 tests passed**. It verifies 81 pages/raw text, metadata, section and chunk provenance, non-duplicated structured fields, content-safe indexing, all 21 topic outcomes, invalid/empty/fake/oversized uploads, status routes, and CORS for `Origin: null`.
- `GET http://127.0.0.1:5000/api/status` returned HTTP 200 with `api=online` and a 3 MiB upload limit. `GET http://127.0.0.1:5000/api/rag/status` returned HTTP 200 with `ready=true`, FAISS and sentence-transformers available, and `all-MiniLM-L6-v2`.
- A live CORS preflight to `/api/deep-dive` with `Origin: null` returned HTTP 200 and `Access-Control-Allow-Origin: null`.
- The existing `uploads/20260908_000446_MachineLearninginFinance.pdf` was used for the live `/api/deep-dive` calls; it was not re-uploaded in this task. Live API checks covered 22 distinct topics. Each non-empty response included a source page/section matching its top evidence chunk.
- On that PDF, Research Gap, Research Problem, and Preprocessing returned `NO_RELIABLE_EVIDENCE`; the application did not fabricate an answer. Other tested topics returned cited evidence. Examples include Dataset/Data Collection (page 15, Methodology), Methodology (page 12), Algorithms / Models and Feature Extraction (page 13), Results and Experimental Setup (page 76, Appendix), Conclusion (page 40), and Applications (page 6).
- A browser opened the existing `file://` frontend and fetched `/api/status` successfully; it displayed “API Online.” In the controlled offline/restart check, the browser displayed the actual URL and Flask startup command while offline, then recovered to “API Online” via the new retry behavior.
- Diagnostics reported no errors in the modified Python, JavaScript, HTML, or CSS files.

### Remaining limitations

- Topic retrieval remains heuristic. The focused tests assert manually selected evidence markers and source traceability, not human-judged precision/recall; no numerical accuracy claim is made.
- Several returned items are `RELATED_CONTENT`, not exact heading matches. Review the cited excerpt in context before relying on it academically.
- Research-gap and problem-statement content was not explicit enough in the tested PDF for reliable retrieval; those topics correctly return insufficient evidence rather than an inferred gap.
- Preprocessing was not explicitly supported by this paper's retrieved chunks and likewise returns insufficient evidence. Scanned PDFs, OCR, and a broader labeled evaluation corpus remain untested/out of scope.
- The browser outage simulation intentionally produced `ERR_CONNECTION_REFUSED`; this is the expected offline error, not an unresolved online connectivity failure. The final live API and browser checks succeeded after startup.

**Current status:** Backend startup and browser-to-backend recovery are verified; `/api/status`, `/api/rag/status`, CORS preflight, and all mapped Deep Dive topic families were exercised. The 11-test focused suite passes. Topic evidence remains paper-dependent and should be reviewed in context.

## 25. Research Gap, Research Problem, and Preprocessing Retrieval Update (2026-10-18)

### Root cause and changes

The three weak topics were not all failing for the same reason. Research Gap had no dedicated heading in this PDF, so the evidence must be presented as an inference from cited author statements. Research Problem used broad phrases such as “prediction problem” and “pricing problem,” which also matched generic taxonomy discussion elsewhere in the paper. Preprocessing included general discussion of nonlinear transformations and variable selection on pages 9–10, although those passages do not document the sample-preparation steps used in the paper's real-estate analysis.

- Research Problem retrieval now favors the paper-specific high-dimensional asset-pricing problem, the stated pricing problem for financial or real assets, and the question of whether ML produces better real-estate price estimates.
- Preprocessing retrieval no longer treats generic model-selection/transformation discussion as evidence of applied data preparation.
- The real-PDF regression now requires Research Problem evidence to contain the paper-specific problem language and requires preprocessing evidence to come from pages 70–71, including the split missing-value/truncation passage and log-price target.
- Research Gap remains explicitly labeled as a system inference, not an author-labeled section or statement.

### Files changed

- `backend/utils/rag_engine.py` — narrow Research Problem cues and remove unrelated general-modeling cues from preprocessing retrieval.
- `backend/tests/test_research_pipeline.py` — strengthen real-PDF assertions for the Research Problem and constrain preprocessing evidence to the pages describing the actual sample construction.
- `PROJECT_AUDIT_REPORT.md` — record the confirmed cause, live results, and remaining limitations.

### Commands and actual results

Run from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
.\.venv\Scripts\python.exe .\backend\app.py
```

- The regression command completed with **11 tests passed**.
- With the updated backend running, `GET /api/status` returned `api=online` and `max_upload_bytes=3145728`; `GET /api/rag/status` returned `ready=true` with `all-MiniLM-L6-v2`.
- The existing `uploads/20260908_000446_MachineLearninginFinance.pdf` was queried through `/api/deep-dive` for all **22 topics**. All 22 returned cited evidence; 4 were labeled `EXACT_SECTION`, and the other 18 were `RELATED_CONTENT`. For every returned evidence item, a source citation matched its page and section (0 mismatches). No two complete answers were identical; two topic pairs shared a top chunk (Methodology/Algorithms / Models and Dataset/Data Collection), so topic separation is not absolute.
- Research Gap returned pages 6, 16, and 19 and was labeled `inferred_from_cited_statements`. The cited content includes the authors' selective-review limitation, the comparison to prior real-estate studies, and the comparison to other ML-finance surveys.
- Research Problem returned pages 3, 4, and 15. The returned passages describe the high-dimensional asset-pricing problem, pricing financial or real assets, and whether ML improves real-estate price estimates. These are related passages, not an explicitly labeled “Research Problem” section.
- Data Preprocessing returned only pages 70–71 after refinement. The passages state that observations with missing values in continuous variables were eliminated, continuous variables were truncated at the 0.01st and 99.99th percentiles to reduce outliers/data errors, and log list price was used as the prediction target.

### Remaining limitations

- Research Gap remains an evidence-based system interpretation; the paper has no dedicated Research Gap section.
- Most topic responses are `RELATED_CONTENT`. Citations establish source traceability, not that every passage is a complete or uniquely relevant answer.
- A pair of related topics still shares a top-ranked chunk in two instances, as listed above. Retrieval is topic-specific, but not guaranteed to produce wholly disjoint evidence.
- The verified preprocessing passages establish missing-value removal, truncation, and the target transformation. They do not establish that normalization or a separate applied feature-selection procedure was performed; absence elsewhere in the full paper has not been proven.
- Results are for this one text-based PDF and are not a general accuracy measurement.

**Current status:** The three weak topics now return traceable passages for this PDF, and preprocessing evidence excludes the previously retrieved general-modeling discussion. The topic retrieval remains heuristic and the research gap is explicitly inferential.

## 26. Topic Distinctness and Section Evidence Validation (2026-10-18)

### Root causes and changes

- **Methodology / Algorithms overlap:** The section taxonomy treated headings such as “Supervised Learning,” “Unsupervised Learning,” and “Approaches” as `Methodology`. In this tested paper these are explanatory or taxonomy headings, not the authors' explicit methodology heading. Their category boost made explanatory model passages rank first for both topics. They now map conservatively to `Background`; those passages remain eligible as `RELATED_CONTENT`, and algorithm evidence is still retrieved for Algorithms / Models.
- **False exact-section labels:** Exactness was previously inferred from the chunk's broad `section` category alone. A paragraph under a mapped `Methodology` category could therefore be labeled `EXACT_SECTION` even when the literal heading was “2.2 Unsupervised Learning.” Exact classification now checks the normalized literal heading against topic-specific section names, including headings whose exact topic title has a descriptive suffix. A matching parent category alone is insufficient.
- **Dataset / Data Collection overlap:** Both topics rank `machinelearninginfinance_chunk_0049` first. The passage states that the data provider's dataset covers more than 95% of public listings during the period; it genuinely supports both dataset coverage and provenance/collection context. It was retained rather than artificially filtered from either topic.
- **Section and evidence verification:** Tests now verify section summaries are extractive from their own section, section source-page ranges agree with their boundaries, chunk text belongs to its cited page, every returned evidence item has a page/section source, exact labels correspond to literal topic headings, and displayed answer excerpts match the retrieved evidence text.

### Files changed

- `backend/utils/section_detector.py` — reclassify general learning-paradigm and `Approaches` headings as `Background`, rather than asserting they are the paper's methodology.
- `backend/utils/rag_chunker.py` — align inline `Approaches` mapping with the section detector.
- `backend/utils/rag_engine.py` — determine `EXACT_SECTION` using the literal normalized heading instead of the broad inherited category.
- `backend/tests/test_research_pipeline.py` — cover all 22 Deep Dive topics, page/section citations for each evidence item, answer/evidence consistency, exact-heading semantics, section and chunk provenance, and shared-top-chunk relevance.
- `PROJECT_AUDIT_REPORT.md` — document causes, changes, measured results, and remaining limitations.

### Commands and actual results

Run from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
.\.venv\Scripts\python.exe .\backend\app.py
```

- The regression suite completed with **11 tests passed**. Its PDF-backed Deep Dive test now exercises 22 topics, including Discussion.
- The existing `uploads/20260908_000446_MachineLearninginFinance.pdf` was queried live for all **22 topics**. All returned evidence. `GET /api/status` reported `api=online`; `GET /api/rag/status` reported `ready=true`.
- Across live responses, **0 evidence items** lacked a matching source page/section citation, **0 displayed answer blocks** failed to match their returned source evidence, and **0 complete answers** were identical.
- Three topic responses were labeled `EXACT_SECTION` (Limitations, Applications, Conclusion); the other 19 were `RELATED_CONTENT`. The latter label is intentional when the source passage is relevant but the heading does not explicitly match that topic.
- One top-chunk overlap remains: Dataset and Data Collection share `machinelearninginfinance_chunk_0049` (page 15). Its data-provider coverage statement is relevant to both; full answers and evidence sets are not identical.
- The previous Methodology / Algorithms top-chunk overlap no longer occurs after correcting the section category. In this paper, Methodology now returns related passages about study/sample procedures; it is not marked as an exact methodology section.
- Section-level checks confirmed the 81-page PDF remains present, extracted summaries consist of source sentences from their own section, source-page ranges align with section boundaries, and chunk page provenance still maps to source page text.

### Remaining limitations

- Topic relevance checks are evidence-marker and source-traceability assertions, not a human-labeled relevance benchmark. No accuracy percentage is inferred from these checks.
- The paper does not have an explicitly named methodology section in the detected headings used here; Methodology therefore remains `RELATED_CONTENT`.
- The Dataset / Data Collection overlap is valid for this passage and intentionally retained. Other papers may produce other legitimate overlap patterns.
- `EXACT_SECTION` now depends on a literal heading match; heading extraction itself remains heuristic and can miss or misclassify non-standard layouts.
- This verification covers one text-based PDF. It does not establish general heading or retrieval quality for other papers, scanned PDFs, or languages.

**Current status:** The reproduced Methodology / Algorithms overlap was traced to overly broad section labels and corrected; the remaining Dataset / Data Collection overlap is evidence-supported. All 22 live answers and their citations were checked, and exact-section labels now require a literal topic-matching heading.

## 27. UI/UX Redesign and Frontend Verification (2026-10-18)

### Changes made

- `frontend/css/style.css` — refined the existing dashboard styling and responsive layouts, enforced the browser `hidden` attribute so inactive flex-based views remain hidden, and explicitly kept the horizontally scrollable header navigation visible on narrow screens. The latter fixes the pre-existing mobile rule that hid navigation despite the newer responsive navigation layout.
- `frontend/index.html` — exposed an Export header link and connected it to the existing export action. When no paper is available, it uses the existing toast feedback rather than presenting a nonfunctional control.
- `PROJECT_AUDIT_REPORT.md` — this verification update.
- No JavaScript workflow, backend, RAG, section extraction, upload limit, or dependency was changed.

### Verification performed

| Area | Actual result |
|---|---|
| Python/backend regression suite | `.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v` — **11 tests passed**. The editor test runner did not discover this Python suite, so it was run with the project's configured virtual-environment interpreter instead. |
| Backend status | `GET http://127.0.0.1:5000/api/status` returned `api=online`, `max_upload_bytes=3145728`, and `max_upload_mb=3.0`. `GET /api/rag/status` returned `ready=true`, with FAISS and sentence-transformers available. |
| Frontend connection | The frontend was opened from its existing `file://` entry point. After Flask was started, the status indicator changed to **API Online**; upload, analysis, Q&A, and Deep Dive requests reached the backend successfully. The API was stopped after testing. No separate HTTP frontend server was started or verified. |
| Responsive layout | At a narrow mobile viewport, the document scroll width matched its client width (no page-level horizontal overflow); navigation remained visible and horizontally scrollable. At the available desktop viewport, the page also had no document-level horizontal overflow. Inactive `[hidden]` elements computed to `display:none`. These were visual/browser checks, not a formal accessibility audit. |
| Upload and analysis | Uploaded the existing `uploads/20260908_000446_MachineLearninginFinance.pdf` through the UI. It is 2,721,164 bytes (2.595 MiB); the queue displayed 2.6 MB. `/api/upload` and `/api/analyze` both returned HTTP 200. The resulting paper entry showed **81 pages** and 38.2% extracted-field coverage. The generated test-upload copies were removed after verification. |
| Deep Dive | The UI's Research Gap “Retrieve cited evidence” action reached `/api/deep-dive` and returned HTTP 200 with `RELATED_CONTENT`, three evidence items, and page/section citations (pages 19, 16, and 6). The UI displayed the returned evidence with page citations. This single interactive check is not a replacement for the 22-topic regression checks documented above. |
| Ask Paper | Asked “What dataset does the paper use?” in the UI. `/api/ask` returned HTTP 200 with `RELATED_CONTENT`; the response cited pages 15 and 74. |
| Compare Papers | Selected two available papers and ran the existing comparison UI. The comparison view rendered **2 papers · 25 fields** and a **31-row** comparison table. |
| Export | The new header link opened the existing export dialog; JSON export completed its existing handler and displayed “Export complete — 1 paper(s) as JSON.” The browser automation did not observe a download event, so successful delivery of the downloaded JSON file is **NOT VERIFIED**. CSV and Plain Text were not exercised. |
| Diagnostics | Editor diagnostics reported no errors in `frontend/index.html`, `frontend/css/style.css`, or `frontend/js/main.js`. During this browser session, the initial status request occurred before Flask was started and showed the existing offline/error state; after startup, tested API requests succeeded. |

### Remaining limitations

- Visual checks covered one narrow mobile viewport and the browser's available desktop viewport; tablet-specific layouts and a wider range of devices were not exhaustively tested.
- No automated accessibility scanner or full keyboard-only walkthrough was run.
- Comparison was exercised with two available papers, but this was a UI smoke test rather than a correctness review of all comparison fields.
- JSON export reported completion in the UI, but the actual downloaded file was not captured or inspected; CSV and Plain Text exports remain unverified in this UI run.
- Deep Dive and Ask Paper were exercised with one query/topic each in the browser. The regression suite continues to provide the broader topic and provenance checks described in section 26.
- The app initially displayed the expected API-offline message when Flask was not yet running. Starting the documented Flask backend changed the status to online; the API process was stopped after testing.

**Current status:** The responsive dashboard, mobile navigation, hidden-view behavior, upload-to-analysis flow, one cited Deep Dive retrieval, one cited Q&A response, and two-paper comparison were verified in the browser. JSON export invoked its completion path, but file delivery was not verified. No backend, RAG, or extraction behavior was changed in this UI task.

## 28. Final Integration Testing and Export Verification (2026-10-18)

### Files changed

- `PROJECT_AUDIT_REPORT.md` — this final integration-test update.
- No application code or dependency files were changed. Export delivery could not be established as a reproducible application defect, so no speculative code change was made.

### Commands and actual results

Run from the project root:

```powershell
.\.venv\Scripts\python.exe .\backend\app.py
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
```

- The Flask backend started with the existing virtual-environment interpreter.
- `GET http://127.0.0.1:5000/api/status` returned `api=online`, `max_upload_bytes=3145728`, and `max_upload_mb=3.0`.
- `GET http://127.0.0.1:5000/api/rag/status` returned `ready=true`; FAISS and sentence-transformers were available.
- The existing frontend entry point at `frontend/index.html` connected to the backend. Status, upload, analysis, Deep Dive, Q&A, and comparison requests completed in the browser.
- Existing regression suite: **11 tests passed**.
- Uploaded and analyzed the existing 81-page `MachineLearninginFinance.pdf` (2,721,164 bytes) and 11-page tax-compliance PDF (363,453 bytes) through the UI.
- Queried all **22 Deep Dive topics** for the 81-page paper. All returned HTTP 200 with evidence and page/section citations matching the returned evidence. There were **0 identical complete answers**. Dataset and Data Collection shared a top-ranked chunk, consistent with the evidence-overlap note in section 26.
- The Q&A UI displayed page-cited evidence for a dataset question, including pages 15, 74, 16, 73, and 80.
- Two-paper comparison rendered **2 papers**, **25 fields**, and **31 rows**.
- Responsive checks at the browser's effective viewport widths of approximately 312, 614, and 1,152 CSS pixels showed no document-level horizontal overflow. These checks do not constitute exhaustive device or accessibility testing.

### Export delivery verification

- A physical file, `C:\Users\KIIT\Downloads\research_analysis_1papers.json`, exists (183,388 bytes). It parsed as JSON and contains the expected 81-page paper, source filename, and extracted title. This verifies delivery and validity for this JSON file.
- Browser-side inspection of generated export payloads confirmed that the JSON payload parsed, the CSV payload had 38 columns with expected paper metadata, and the text payload included source, metadata, and content sections.
- A CSV export was invoked through the UI and the application displayed “Export complete — 1 paper(s) as CSV.” However, no CSV file appeared in Downloads and the browser automation reported no download event. No physical plain-text export was confirmed either.
- The browser automation also failed to observe a download event for a standalone Blob-download smoke test. This indicates that the available browser/download instrumentation may not reliably report or deliver these downloads; it does **not** establish whether browser policy or application behavior caused the missing CSV/text files.
- In `frontend/js/main.js`, the export confirmation handler reports completion immediately after calling the format-specific exporter. `downloadFile()` creates a Blob URL and clicks a temporary `<a download>` element, but the application has no signal confirming that the browser saved the file. Thus the “Export complete” toast is not proof of delivery. No reproducible application-side failure was isolated, and the JSON file demonstrates that at least one download succeeded.

### Remaining limitations and status

- **JSON:** one physical 81-page-paper file was validated; repeat and multi-paper delivery were not established.
- **CSV:** generated payload structure was inspected and the UI handler was exercised, but physical download and file parsing remain **NOT VERIFIED**.
- **Plain text:** generated payload contents were inspected, but physical download remains **NOT VERIFIED**.
- The export-download event was not observed in the integrated browser, including for a standalone Blob smoke test. Consequently, the CSV/text delivery requirement remains incomplete; no export-delivery fix can be claimed.
- The frontend was opened from its existing `file://` entry point. The verified backend URL is `http://127.0.0.1:5000`; no separate frontend HTTP URL was required or verified.
- The isolated Edge/CDP attempt did not reach an analyzed-paper state and contributed no export verification.
- Test uploads created for this run were removed by their exact generated filenames. The temporary Flask and frontend-server processes were stopped after verification.

**Final status:** Backend connectivity, the existing regression suite, two-PDF upload/analysis, 22-topic Deep Dive evidence/citations, Q&A citations, comparison, and responsive smoke checks were verified. JSON delivery was verified for one file. CSV and plain-text payloads were inspected but their physical downloads were not verified; export delivery is therefore **PARTIALLY VERIFIED**, not complete.

## 29. UI Consistency, Export Hardening, and Final Checks (2026-10-18)

### Changes and causes

- `frontend/css/style.css` — consolidated the academic palette, spacing/radius/shadow/layout tokens into the single root token block; removed the later duplicate token declaration. Added shared final rules for app/page headers, cards, navigation, action buttons, form controls, tabs, and focus colors. Page headers and colored action variants now use the shared navy/primary palette rather than unrelated per-feature gradients/colors; semantic success/warning/error colors remain distinct.
- `frontend/index.html` — header navigation now sets and clears `aria-current="page"` and an active class when its corresponding navigation action succeeds. This addresses the previously absent top-level active state while preserving the existing IDs and action handlers.
- `frontend/js/main.js` — changed the export toast from an unverified “Export complete” claim to “Download requested,” extended temporary Blob URL cleanup from 5 to 60 seconds and anchor removal to 1 second to avoid premature cleanup races, and made CSV quoting cover CR-only line breaks as well as LF.
- `PROJECT_AUDIT_REPORT.md` — this update.

The export handler has no browser-level confirmation that a file was saved. The earlier success toast was therefore misleading. The Blob-anchor pattern is standard and no reproducible application-side delivery defect was isolated; this update hardens cleanup timing but does not claim to fix a confirmed browser-delivery failure.

No extraction, section detection, RAG ranking, citations, API routes, backend code, dependencies, or project architecture were changed. The live Q&A sample below returned medium-confidence `RELATED_CONTENT` and included a page-69 passage about a global dataset and fraud reduction alongside the dataset passages. Its citation points to source text, but topical relevance of that individual passage is weak; retrieval tuning was not changed based on a single example.

### Commands and actual results

Run from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
.\.venv\Scripts\python.exe .\backend\app.py
```

- Regression suite: **11 tests passed**. This includes the 81-page preservation, section/chunk provenance, combined-section and structured-field isolation, content-safe index identity, all 22 Deep Dive topic intents/evidence checks, metadata support, upload validation, and status/CORS tests.
- The current `.venv` interpreter was reported as Python **3.14.0**. Tests and Flask ran successfully with it; the historical report's Python 3.11 environment note remains inconsistent and was not changed as part of this frontend-focused task.
- `GET http://127.0.0.1:5000/api/status` returned `api=online`, `max_upload_bytes=3145728`, and `max_upload_mb=3.0`. `GET /api/rag/status` returned `ready=true` with FAISS and sentence-transformers available.
- The frontend was served temporarily at `http://127.0.0.1:8000/`; its live status showed **API Online**. Two existing PDFs (81-page finance paper and 11-page tax paper) uploaded and analyzed successfully.
- The comparison UI rendered **2 papers · 25 fields**.
- An Ask Paper question about the dataset returned medium-confidence `RELATED_CONTENT` with six evidence passages and citations to pages **15, 70, 69, 74, 73, and 16**. The page citations displayed in the UI matched the cited passages; page 69 remains a relevance caveat, not a citation mismatch.
- The all-22-topic Deep Dive, page/section citation consistency, answer/evidence consistency, and overlap regression checks passed in the 11-test suite. No claim of human-judged topic accuracy is made.
- The header Library navigation action set `aria-current="page"` and the active class. Narrow, medium, and wide browser checks reported effective viewports of **312×675**, **614×720**, and **921×576** CSS pixels; all had no document-level horizontal overflow. These are browser smoke checks, not exhaustive device or accessibility coverage.
- Editor diagnostics reported no errors in `frontend/index.html`, `frontend/css/style.css`, or `frontend/js/main.js`.

### Export payload and delivery results

- **JSON payload:** Parsed successfully in-browser; one record, expected 81-page source/title, and 26 content fields.
- **CSV payload:** Parsed with balanced quoting; one data record and 38 columns, including expected source and 81-page value. CR/LF quoting is now explicitly handled by `csvCell()`.
- **Plain-text payload:** Included the expected source filename, page count, and content-sections block.
- All three export UI actions displayed the new truthful “Download requested” message. A real download event was not observed in the integrated browser for a Blob download from either `file://` or the temporary HTTP-served frontend. After the tests, `Downloads` contained only the earlier JSON file (183,388 bytes, last modified at 03:28); no current-run JSON, CSV, or TXT file was present. The old JSON file was not treated as evidence of a new download in this run.
- **Physical delivery is NOT VERIFIED for JSON, CSV, and TXT in this run.** The previous JSON file remains a separate historical success. The payloads are valid, but browser/tool restrictions versus actual delivery behavior could not be distinguished; this run does not claim that CSV/TXT delivery is fixed.

### Remaining limitations

- Browser download instrumentation did not emit an event and no new file appeared on disk for any current-run format. The app now reports only that a download was requested; actual user-browser delivery still needs manual verification in a normal browser/download environment.
- Q&A evidence remains heuristic. The page-69 passage cited above is weaker topical evidence than the other dataset passages; no ranking change was made because a safe general fix was not established.
- The 22-topic retrieval regression tests establish traceability and evidence-shape/relevance markers, not human-validated answer accuracy across papers.
- No confirmed extraction, metadata, or citation bug was found in this targeted review, so those subsystems were left untouched.
- Backend and temporary frontend test servers were stopped after checks; test-upload copies were removed by their exact generated paths.

**Final status:** Shared visual colors, active navigation state, backend connectivity, two-paper comparison, cited Q&A, responsive smoke checks, and all 11 regression tests passed. Export payloads were structurally valid, but physical downloads were not verified in this browser/tool environment; export delivery remains unresolved.
