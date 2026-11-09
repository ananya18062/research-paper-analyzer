# Test Report

**Audit date:** 2026-11-09

## Tests attempted in this audit

| Check | Result | Evidence |
|---|---|---|
| `\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v` | BLOCKED before test discovery | Launcher error: unable to create process using `C:\Users\KIIT\AppData\Local\Programs\Python\Python311\python.exe`. |
| `py -0p` | No Python installations reported | Python launcher output: `No installed Pythons found!` |
| Source/test inventory | Completed by inspection | `backend/tests/test_research_pipeline.py` contains 11 unittest methods; no test was executed. |
| API health `/api/status`, `/api/rag/status` | NOT RUN | Backend could not be launched with available interpreter. |
| Browser integration / exports / saved download contents | NOT RUN | No live server/browser verification in this audit. |

## Existing automated coverage found (not run)

The test file includes checks for page/raw text preservation, metadata support from front matter, section/page boundaries, chunk provenance, combined-section behavior, deep-dive evidence and intent aliases, cache identity, status/CORS, and invalid/empty/oversized upload rejection. The presence of these tests is not a pass result.

## Historical results

`PROJECT_AUDIT_REPORT.md`, `FINAL_TEST_REPORT.md`, `RAG_RETRIEVAL_DEBUG_REPORT.md`, and text output artifacts record earlier tests. Those dated results should not be merged with current results. The prior audit itself reports that environment repair/install occurred at that time; the current launcher target is now missing.

## Blocking condition and next verification

Install or select Python 3.11, recreate the virtual environment using `backend/requirements.txt`, then run the documented unittest command. If dependency installation or model downloads fail, record those separately and proceed with tests that do not require unavailable optional dependencies. After tests, start Flask and verify the health/RAG endpoints plus upload, analysis, RAG, and browser-side export behavior. No fresh success is claimed in this report.

## Current verification update — 2026-11-09

The complete suite was attempted with `.venv\Scripts\python.exe -m unittest discover -s backend\tests -v`; process creation failed before test discovery because the base interpreter path in `.venv\pyvenv.cfg` does not exist. This is an environment block, not an application test failure. `python`, `py -0p`, and `where.exe python` found no usable Python installation. All 11 test methods are unrun. Backend, endpoints, PDF/RAG, browser integration, and exports were also not tested. See `ENVIRONMENT_RESTORATION.md` for exact diagnostics and next steps.
