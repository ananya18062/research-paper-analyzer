# Environment Restoration Report

**Verification date:** 2026-11-09  
**Project:** Research Paper Content Analyzer

## Result

**Environment restored and verified.** Python 3.11.9 was already installed at the exact base path recorded by the prior environment, but it was not on `PATH` and was not registered with the Python launcher. Its Authenticode signature is valid and names the Python Software Foundation. I used that runtime instead of installing a duplicate over the existing installation.

The old virtual environment was preserved at `.venv.recovery-20261109`. A fresh `.venv` was created and the unchanged `backend/requirements.txt` installed successfully. `pip check` reported no broken requirements. All 11 tests passed after a small directly necessary RAG runtime bug fix.

## Runtime and environment steps

- Direct interpreter: `C:\Users\KIIT\AppData\Local\Programs\Python\Python311\python.exe`
- `--version`: **Python 3.11.9**
- Authenticode status: **Valid**, signer `Python Software Foundation`
- `python --version` and `py -0p` still do not discover the install; use `.venv\Scripts\python.exe` for this project.
- The signed official 3.11.9 x64 installer was downloaded from [python.org](https://www.python.org/downloads/release/python-3119/) and signature-checked while diagnosing the missing interpreter. It was not run because the official 3.11.9 interpreter was already present and runnable.
- The old `.venv` was moved intact to `.venv.recovery-20261109`; its `pyvenv.cfg` and packages remain available for recovery. A new `.venv` was created from the verified base runtime.
- No source module was rewritten. One-line bug fix in `backend/utils/rag_engine.py`: define the classified `intent` before using it in the no-retrieval response branch.

## Dependency installation

Installed with:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Declared direct package versions resolved as pinned:

| Package | Installed version |
|---|---:|
| Flask | 3.0.3 |
| Flask-CORS | 4.0.1 |
| Werkzeug | 3.0.3 |
| pdfplumber | 0.11.4 |
| PyMuPDF | 1.24.9 |
| sentence-transformers | 3.0.1 |
| faiss-cpu | 1.8.0 |
| NumPy | 1.26.4 |

`pip check`: **No broken requirements found.** Transitive dependencies are not pinned in the manifest; the exact resolved environment is available from `.venv\Scripts\python.exe -m pip list --format=freeze`.

## Backend and health endpoints

Started the existing entry point `backend/app.py` with `DEBUG=false` on port 5000. After the code fix, the server was restarted, verified, and stopped; port 5000 is released.

| Endpoint | HTTP | Response evidence |
|---|---:|---|
| `/api/status` | 200 | `api: online`, configured 3 MiB upload limit. |
| `/api/rag/status` | 200 | `ready: true`, `sentence_transformers: true`, `faiss: true`, model `all-MiniLM-L6-v2`, configured embedding dimension 384. |

## PDF and analysis verification

Used the existing tax-compliance research PDF, uploaded through `/api/upload` (accepted, 354.9 KB), producing the ignored timestamped test copy in `uploads/`.

- `/api/extract`: HTTP 200; status `success`; PyMuPDF (`fitz`); 11 pages; 49,283 extracted characters; zero scanned pages.
- `/api/analyze`: HTTP 200; `pipeline_status: complete`; 11 pages; 104 chunks; no pipeline warnings; 18/34 structured fields found (52.9% coverage).
- Section parsing returned five standard sections as missing and many unmatched/fragmented headings. The detected title is incorrect and includes a Unicode replacement character (`Cite as: Olabanji… �Transforming Tax`). These are observed application quality defects, despite the pipeline’s `complete` label.

## RAG verification

- SentenceTransformer initialized and produced an embedding with shape **(1, 384)**, type `float32`, L2 norm `1.0`.
- `/api/ask` returned HTTP 200 and source/page citations. A future-directions query returned `medium` confidence and `RELATED_CONTENT` evidence, including page 7 Recommendations and related passages on pages 2–4.
- A model-identification query returned HTTP 200 but had a relevance/confidence problem: it labeled evidence `high` / `EXACT_SECTION` while returning passages categorized as Applications and Future Work. Retrieval quality is therefore functional but not reliable enough to treat the confidence label as validation.
- Before the targeted fix, `/api/deep-dive` returned HTTP 500: `name 'intent' is not defined`. The fix derives `intent` from the already classified intents. After restart it returned HTTP 200; a Methodology query returned zero retrieved passages and the intended `NO_RELIABLE_EVIDENCE` answer rather than crashing.
- This is template-based, source-grounded response construction, not generative LLM answer generation and not a trained financial prediction model.

## Frontend integration and exports

Opened `frontend/index.html` in Edge. The page rendered and its API badge displayed **API Online**. The live browser session then submitted a selected research PDF: server logs show `/api/upload` 200, CORS `OPTIONS /api/analyze` 200, and `/api/analyze` 200. This verifies the frontend-to-backend upload/analysis path at the HTTP level; a full visual review of the resulting paper page was not captured.

The frontend source contains JSON, CSV, and text Blob exporters. Actual browser download creation, saved file existence, and downloaded contents were **not tested**. No backend report-generation endpoint was found.

## Automated tests

The full 11-test suite passed in the fresh environment after the one-line RAG fix. Individual results are recorded in `TEST_REPORT.md`.

## Remaining failures and limitations

1. Metadata title extraction is wrong on the sampled PDF.
2. Section detection fragments headings and misses five standard sections on that sample.
3. One RAG question had misleading high/exact confidence for weakly matched evidence.
4. Methodology deep dive now fails safely with no evidence for this paper; no claim is made that a methodology section exists.
5. Actual browser export/download contents remain unverified.
6. To use Python in this project, call the venv interpreter directly; PATH and `py` launcher registration were not changed.
