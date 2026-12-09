# Research Paper Content Analyzer

A web application that automates the extraction, organisation, comparison, and analysis of academic research papers in PDF format.

**Live demo:** [research-paper-analyzer.vercel.app](https://research-paper-analyzer.vercel.app) *(available after Vercel deployment)*  
**GitHub:** [github.com/ananya18062/research-paper-analyzer](https://github.com/ananya18062/research-paper-analyzer)

---

## Features

- **PDF Upload** — Drag-and-drop or file-browser upload with 5-layer validation and a configurable 3 MB per-file limit
- **Text Extraction** — Full page-by-page text extraction using pdfplumber; detects scanned pages
- **Text Cleaning** — 10 conservative cleaning operations; raw text always preserved
- **Metadata Extraction** — Extracts title, authors, year, DOI, journal, conference, publisher, keywords with confidence levels
- **Section Detection** — 100+ heading aliases; handles numbered, Roman numeral, and unnumbered headings
- **Section Content** — Full section text extracted and preserved; no truncation
- **Structured Output** — 27-field structured document per paper with 5 logical groups
- **Paper Reading Interface** — Section navigation, extractive section summaries, page ranges, accordion panels, and Expand button for long content
- **Deep Dive and RAG** — Topic-specific retrieval from the selected paper with source passages and page citations
- **Multi-Paper Comparison** — Side-by-side table with "differs" highlighting and row filtering
- **Pattern Analysis** — Frequency analysis of algorithms, datasets, metrics, limitations, and future work
- **Research Gap Assistance** — Three academically distinct gap types with source evidence

---

## Technology Stack

| Layer | Technology | Version |
|---|---|---|
| Frontend | HTML, CSS, JavaScript (no framework) | — |
| Backend | Python, Flask | 3.11, 3.0.3 |
| PDF Extraction | pdfplumber | 0.11.4 |
| Cross-origin | flask-cors | 4.0.1 |
| Security | Werkzeug | 3.0.3 |

---

## Project Structure

```
research-paper-analyzer/
├── api/
│   └── index.py                  # Vercel serverless entry point
├── backend/
│   ├── app.py                    # Flask API server (13 endpoints)
│   ├── requirements.txt          # Python dependencies
│   └── utils/
│       ├── file_validator.py     # 5-layer PDF upload validation
│       ├── pdf_extractor.py      # pdfplumber text extraction
│       ├── text_cleaner.py       # Conservative text cleaning
│       ├── metadata_extractor.py # Bibliographic metadata extraction
│       ├── section_detector.py   # Section heading identification
│       ├── section_extractor.py  # Section content slicing
│       ├── paper_structure.py    # Unified 27-field document assembly
│       ├── rag_chunker.py        # Structure-aware chunking for RAG
│       └── rag_engine.py         # FAISS semantic search + QA
├── frontend/
│   ├── index.html                # Single-page application
│   ├── css/style.css             # All styles
│   └── js/main.js                # All frontend logic
├── uploads/                      # Uploaded PDFs (local only; .gitignore'd)
├── vercel.json                   # Vercel deployment config
├── requirements.txt              # Root-level deps for Vercel build
├── Procfile                      # Gunicorn start command (alternative hosting)
├── render.yaml                   # Render.com config (alternative hosting)
├── .gitignore
└── README.md
```

---

## Deployment (Vercel — free, always on)

The app runs on Vercel's free hobby plan with no sleep or cold-start penalties beyond the first request after a long idle period.

### One-time setup

1. Go to [vercel.com](https://vercel.com) and sign in with your GitHub account.
2. Click **"Add New Project"** → import **`ananya18062/research-paper-analyzer`**.
3. Leave all settings as defaults — Vercel reads `vercel.json` automatically.
4. Click **"Deploy"**.

Build time is roughly 3–5 minutes (downloads `sentence-transformers` model on first request). Once live, you get a permanent URL like `https://research-paper-analyzer.vercel.app`.

### Notes on the free tier

| Concern | Behaviour |
|---------|-----------|
| **Uploaded files** | Stored in `/tmp` — ephemeral per function instance. Files persist while the instance is warm (minutes to hours) but disappear on cold start. For a demo/academic tool this is fine. |
| **RAG index** | Rebuilt per warm instance; cached in `/tmp/.rag_cache` within that instance. Fast after the first query on a warm instance. |
| **Function size** | `maxLambdaSize: 50mb` set in `vercel.json` to accommodate `faiss-cpu` and `sentence-transformers`. |
| **Always on** | Vercel does not spin down hobby deployments. Functions cold-start on first hit after idle, then stay warm. |

---

## Setup Instructions (local)

### 1. Prerequisites

- Python 3.11 (tested with 3.11.9)
- pip
- A modern browser (Chrome or Edge recommended)

### 2. Create and activate a virtual environment

Run these commands from the project root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, invoke the environment's Python directly in the following commands.

### 3. Install the declared dependencies

```powershell
python -m pip install -r backend\requirements.txt
python -m pip check
```

### 4. Configure the per-file PDF size (optional)

The default limit is **3 MiB per PDF**. Set `MAX_PDF_SIZE_MB` before starting Flask to change it; the backend publishes the active limit at `/api/status` and the frontend uses that value for its client-side checks.

```powershell
$env:MAX_PDF_SIZE_MB = "3"
```

### 5. Start the Flask backend

Run from the project root:

```powershell
python backend\app.py
```

The API listens on `http://127.0.0.1:5000`. Verify the service and optional RAG dependencies with:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/status
Invoke-RestMethod http://127.0.0.1:5000/api/rag/status
```

### 6. Open the frontend

Open `frontend\index.html` in a modern browser. The page calls the local API at `http://127.0.0.1:5000`; the status indicator reports whether the browser can reach it.

### 7. Run the focused regression tests

With the virtual environment active, from the project root run:

```powershell
python -m unittest discover -s backend\tests -v
```

---

## How to Use

1. **Upload** — Drag one or more PDF files onto the drop zone, or click "Browse". Click "⬆ Analyze Papers".
2. **Read** — Select a paper from the sidebar. Use the section navigation bar to jump to any section. Click accordion panels to expand content.
3. **Compare** — With 2+ papers loaded, click "⚖️ Compare Papers", select papers and fields, and click "Run Comparison".
4. **Patterns** — With 2+ papers loaded, click "🔬 Research Pattern Analysis" to see frequency tables.
5. **Gaps** — Click "🔍 Research Gap Assistance" to see three types of gap observations with source evidence.

---

## System Workflow

```
PDF Upload → Validation → Text Extraction → Text Cleaning
→ Metadata Extraction → Section Detection → Section Content Extraction
→ Structured Paper Output → Reading Interface
→ Multi-Paper Comparison → Pattern Analysis → Gap Assistance
```

---

## Limitations

- Scanned (image-based) PDFs cannot be processed — no OCR implemented
- Multi-column PDF layouts may have reading-order issues
- Non-English papers are not supported
- Table and equation extraction produces plain text only
- No persistent storage — browser state resets on page reload

---

## Future Scope

- OCR support for scanned PDFs
- Persistent database storage
- Semantic similarity for pattern analysis
- Export to CSV/BibTeX/PDF report
- LLM-assisted analysis (local model)
- Multi-language paper support

---

## Documentation

See [PROJECT_DOCUMENTATION.md](PROJECT_DOCUMENTATION.md) for the full project documentation including:
- Complete module descriptions
- Data flow diagrams
- Academic integrity safeguards
- Testing summary
- Viva questions and answers
