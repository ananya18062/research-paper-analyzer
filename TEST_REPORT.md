# Test Report

**Verification date:** 2026-11-09  
**Environment:** Fresh `.venv`, Python 3.11.9, dependencies from `backend/requirements.txt`  
**Final automated result:** **11 passed, 0 failed, 0 skipped**

## Environment verification

- Base runtime: Python 3.11.9 at `C:\Users\KIIT\AppData\Local\Programs\Python\Python311\python.exe`; Authenticode signature valid, signer Python Software Foundation.
- Prior `.venv` preserved intact as `.venv.recovery-20261109`.
- Fresh `.venv` created; all declared dependencies installed from the unchanged requirements file.
- `pip check`: **No broken requirements found.**
- `python`/`py` are not registered in PATH/launcher; use `.venv\Scripts\python.exe`.

## Automated suite

Command:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
```

Each existing test passed after the targeted RAG fix:

| Test | Result |
|---|---|
| `test_all_pages_and_raw_text_are_preserved` | PASS |
| `test_chunk_page_and_section_provenance_maps_to_source` | PASS |
| `test_combined_heading_is_not_copied_to_unrelated_fields` | PASS |
| `test_content_safe_index_identity_rebuilds_changed_chunks` | PASS |
| `test_deep_dive_topic_aliases_have_distinct_intents` | PASS |
| `test_deep_dive_topics_return_relevant_cited_or_insufficient_evidence` | PASS |
| `test_metadata_title_and_authors_are_supported_by_front_matter` | PASS |
| `test_sections_summaries_and_pages_have_valid_boundaries` | PASS |
| `test_structured_fields_do_not_copy_combined_sections_across_topics` | PASS |
| `test_invalid_empty_and_oversized_uploads_are_rejected` | PASS |
| `test_status_routes_and_file_origin_cors` | PASS |

The suite was first run before the manual fix and passed; it was rerun after the fix and again passed (11 tests in 17.593 seconds). No tests were removed, skipped, or weakened.

## Manual integration checks

| Component | Result | Evidence |
|---|---|---|
| Flask startup | VERIFIED WORKING | `backend/app.py` started with `DEBUG=false`; server stopped after verification. |
| `/api/status` | VERIFIED WORKING | HTTP 200; API online, 3 MiB upload limit. |
| `/api/rag/status` | VERIFIED WORKING | HTTP 200; SentenceTransformers and FAISS ready. |
| PDF upload | VERIFIED WORKING | Existing 354.9 KB PDF accepted over HTTP; browser-originated upload also logged HTTP 200. |
| PDF extraction | VERIFIED WORKING WITH LIMITATIONS | HTTP 200; fitz; 11 pages, 49,283 chars, zero scanned pages. |
| Paper analysis | VERIFIED WORKING WITH QUALITY DEFECTS | HTTP 200; pipeline complete, 104 chunks, 52.9% structured coverage. Title incorrect; five standard sections missing; fragmented headings. |
| RAG initialization/embedding | VERIFIED WORKING | `all-MiniLM-L6-v2`; actual vector `(1,384)` float32 with norm 1.0. |
| RAG question answering | VERIFIED WORKING WITH RELEVANCE LIMITATION | HTTP 200 and cited page sources; a model query returned high/exact confidence for Applications/Future Work passages, so confidence/relevance is not trustworthy for every query. |
| Topic-specific RAG | FIXED DEFECT; VERIFIED SAFE RESPONSE | Initially HTTP 500 (`intent` undefined). After one-line fix and server restart, HTTP 200 with `NO_RELIABLE_EVIDENCE`, zero results for Methodology. |
| Frontend/backend connection | VERIFIED WORKING | Edge page rendered and showed `API Online`; server logged upload, CORS preflight, and analysis requests from the browser. |
| Report/download exports | NOT TESTED END TO END | Source has client-side JSON/CSV/TXT exporters; actual saved downloads and contents were not verified. |

## Application defect found and correction

Manual `/api/deep-dive` testing exposed `NameError: name 'intent' is not defined` in the no-retrieval path of `answer_question()`. Added one local assignment deriving `intent` from `intents` before that branch. The suite remained 11/11 passing, and the same endpoint changed from HTTP 500 to HTTP 200 with a correctly explicit no-evidence response for this sample. No feature was added.

## Known application issues (not fixed in this restoration task)

- Sample paper title extraction selected a “Cite as” line and contains a replacement character.
- Section extraction did not identify five standard sections and produced many fragmented unmatched headings.
- One RAG answer’s `high` / `EXACT_SECTION` labels overstated the relevance of retrieved Applications/Future Work passages.
- Methodology evidence was not found for this sample; the system correctly reported insufficient evidence after the fix.
- Actual export download files and contents were not verified.

See `ENVIRONMENT_RESTORATION.md` for endpoint bodies, environment paths, package versions, and sample-level measurements.
