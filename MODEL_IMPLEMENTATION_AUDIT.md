# Model Implementation Audit

**Audit date:** 2026-11-09

## Scope finding

The supplied request refers to four intended FinTechAI models but does not name them, and the inspected project is a research-paper analyzer. No four-model financial ML suite was found in source, tests, model files, or dependency/configuration files. The four-model comparison below therefore records the evidence-based status of the requested financial model functionality rather than guessing model names.

| Intended model slot | Algorithm, data, features, target | Training, split, tuning, artifact | Prediction, metrics, API/UI | Status |
|---|---|---|---|---|
| Financial model 1 (unspecified) | No financial training pipeline/dataset/features/target located | No train/test split, tuning, saved model | No financial prediction route or UI | NOT IMPLEMENTED |
| Financial model 2 (unspecified) | Same finding | Same finding | Same finding | NOT IMPLEMENTED |
| Financial model 3 (unspecified) | Same finding | Same finding | Same finding | NOT IMPLEMENTED |
| Financial model 4 (unspecified) | Same finding | Same finding | Same finding | NOT IMPLEMENTED |

## ML-like component actually present

`backend/utils/rag_engine.py` loads the SentenceTransformer `all-MiniLM-L6-v2` to encode paper chunks and query text, normalizes vectors, and indexes them with FAISS. This is pretrained embedding-based information retrieval. The repository does not train/fine-tune this embedding model. Its “target” is not a supervised label; it computes similarity for retrieval. Its relevant evidence is retrieval chunks/pages, not financial prediction metrics. No accuracy, precision, recall, F1, confusion matrix, ROC-AUC, PR-AUC, or cross-validation result is applicable or claimed for the finance-model slots.

Historical `PROJECT_AUDIT_REPORT.md` describes a previous RAG execution on one PDF, including a single topic retrieval. That does not constitute a financial model evaluation or a current reproducible run.

## Required inputs before implementing the four models

The project owner/research specification must identify the four model names/use cases, their intended target variables, approved datasets and licenses, feature definitions, and research evaluation protocol. Without these, model selection and metrics would be fabricated. A robust financial classification evaluation should include class prevalence, train/validation/test separation, leakage controls, confusion matrix, precision/recall/F1, ROC-AUC and PR-AUC where applicable, and threshold rationale. Regression or forecasting needs task-appropriate error and time-aware validation.

## Verification status

Source inspection found no training or prediction implementation. Runtime tests could not be run: `.venv\Scripts\python.exe` failed to launch because it references a missing Python 3.11 path; `py -0p` listed no installed Python. No model-performance numbers are reported.

## Environment follow-up — 2026-11-09

The current `.venv` cannot launch: its `pyvenv.cfg` points to a missing Python 3.11.9 installation at `C:\Users\KIIT\AppData\Local\Programs\Python\Python311\python.exe`. No installed Python was found via `python`, `py -0p`, or `where.exe python`. The 11 existing tests were not executed, and no model load, embedding, retrieval, or predictive metrics were verified in this run. See `ENVIRONMENT_RESTORATION.md`. No financial predictive model was found in source.
