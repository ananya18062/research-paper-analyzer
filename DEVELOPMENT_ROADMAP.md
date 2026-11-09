# Development Roadmap

**Prepared:** 2026-11-09  
**Basis:** Current source inspection; fresh runtime tests blocked by unavailable Python.

## P0 — Restore reproducible execution

- **Work:** Install/select a supported Python version and recreate `.venv` from `backend/requirements.txt`; do not alter application code to mask the missing runtime.
- **Affected:** local environment only, then all backend modules.
- **Dependencies:** Python 3.11-compatible interpreter; network/package availability for pinned dependencies.
- **Verification:** `python -m pip check`, run `python -m unittest discover -s backend/tests -v`, start backend, check `/api/status` and `/api/rag/status`.
- **Done when:** tests and endpoints run in a clean documented environment, with versions recorded.

## P0 — Resolve project/repository identity

- **Work:** Confirm whether this Research Paper Analyzer workspace is the intended target for “FinTechAI”; locate the four model specifications if the financial application is elsewhere.
- **Affected:** scope and documentation before code changes.
- **Verification:** approved project name/objectives and named models/data targets.
- **Done when:** research scope, repo, models, and data sources are unambiguous.

## P1 — Reconcile documentation and measured behavior

- **Work:** Update README and historical documentation that conflict with source (e.g. exports described as future scope; old claim that no test suite exists) after runtime checks pass. Preserve dated historical results as such.
- **Affected:** `README.md`, existing audit/test reports.
- **Verification:** each claim links to a current source path or repeatable test.
- **Done when:** setup, features, limitations, and test claims match the current implementation.

## P1 — Evaluate extraction quality

- **Work:** Create a small representative PDF ground-truth set; measure metadata and section extraction precision/recall and record scanned/multicolumn limitations.
- **Affected:** `backend/utils/metadata_extractor.py`, `section_detector.py`, `section_extractor.py`, tests.
- **Dependencies:** annotated examples and acceptance thresholds.
- **Verification:** repeatable evaluation script with per-field/per-section metrics.

## P2 — Evaluate RAG retrieval quality

- **Work:** Annotate query-to-relevant-page/chunk examples and measure retrieval precision/recall or ranking metrics; check page/source citations and cache identity.
- **Affected:** `backend/utils/rag_chunker.py`, `rag_engine.py`, API tests.
- **Verification:** fixed query set, relevant evidence judgments, retrieval metrics, cache regression tests.

## P3 — Financial models (conditional)

- **Work:** Only if the intended project is truly FinTechAI: define four models, task type, targets, lawful datasets, features, split protocol, and baselines before implementation. Add leakage-safe pipelines and appropriate metrics; then integrate API/UI incrementally.
- **Affected:** new or clearly scoped data/model modules plus API/UI only after specifications.
- **Verification:** independent holdout results, reproducible training artifacts, prediction tests, and documented limitations. Never substitute literature mentions for implementation evidence.

## P4 — UX, exports, deployment

- **Work:** Verify browser workflows and real JSON/CSV/TXT downloads; document local-only deployment constraints and add security/performance checks appropriate to intended deployment.
- **Affected:** `frontend/js/main.js`, `backend/app.py`, docs.
- **Verification:** browser interaction and saved-file content checks; input/error cases; deployment checklist tied to actual target environment.

## Recommended next task

P0: restore a reproducible Python environment and run the existing regression suite. In parallel, resolve whether the current repository is actually the intended FinTechAI project before adding financial functionality.

## P0 environment status — 2026-11-09

The interpreter is absent; the existing virtual environment is preserved but unusable. Do not rebuild it until Python installation is explicitly authorized. Python 3.11.9 is the recorded target and the last 3.11 release with an official Windows installer; validate pinned dependency compatibility before selecting another runtime. Once available, create a recovery copy of `.venv`, then recreate it and install the unchanged requirements. Detailed evidence and blocked checks are in `ENVIRONMENT_RESTORATION.md`.
