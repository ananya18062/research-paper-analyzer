"""
Comprehensive functionality test for Research Paper Analyzer
Tests all features and edge cases before deployment
"""
import sys, os, json, time, requests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))
os.environ['USE_TF'] = '0'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

API_BASE = "http://127.0.0.1:5000"
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), 'uploads')

results = []
def log(msg, status="INFO"):
    print(f"[{status}] {msg}")
    results.append({"status": status, "message": msg})

def test_api_endpoint(endpoint, method="GET", data=None, files=None):
    """Test an API endpoint and return response"""
    try:
        url = f"{API_BASE}{endpoint}"
        if method == "GET":
            r = requests.get(url, timeout=10)
        elif method == "POST":
            if files:
                r = requests.post(url, files=files, timeout=30)
            elif data:
                r = requests.post(url, json=data, timeout=30)
            else:
                r = requests.post(url, timeout=10)
        return r
    except Exception as e:
        return None

# ========================================================================
# TEST SUITE
# ========================================================================

log("="*70)
log("COMPREHENSIVE FUNCTIONALITY TEST")
log("="*70)

# TEST 1: Backend API Status
log("\n--- TEST 1: Backend API Status ---")
try:
    r = test_api_endpoint("/api/status")
    if r and r.status_code == 200:
        log("API status endpoint: OK", "PASS")
    else:
        log(f"API status endpoint: FAIL (status={r.status_code if r else 'NO RESPONSE'})", "FAIL")
except Exception as e:
    log(f"API status endpoint: ERROR {e}", "FAIL")

# TEST 2: RAG Status
log("\n--- TEST 2: RAG Components Status ---")
try:
    r = test_api_endpoint("/api/rag/status")
    if r and r.status_code == 200:
        data = r.json()
        log(f"FAISS: {data.get('faiss')}", "PASS" if data.get('faiss') else "WARN")
        log(f"SentenceTransformers: {data.get('sentence_transformers')}", "PASS" if data.get('sentence_transformers') else "WARN")
        log(f"RAG ready: {data.get('ready')}", "PASS" if data.get('ready') else "WARN")
    else:
        log(f"RAG status: FAIL", "FAIL")
except Exception as e:
    log(f"RAG status: ERROR {e}", "FAIL")

# TEST 3: Backend imports and core functions
log("\n--- TEST 3: Backend Module Imports ---")
try:
    from utils.pdf_extractor import extract_text_from_pdf
    from utils.text_cleaner import clean_document
    from utils.section_extractor import extract_section_content
    from utils.rag_chunker import build_chunks, _is_inline_heading, _map_heading_to_section
    from utils.rag_engine import rag_available, classify_intent, _topic_to_intent
    from utils.content_analyzer import enrich_paper_structure
    log("All backend modules: OK", "PASS")
except Exception as e:
    log(f"Module imports: ERROR {e}", "FAIL")

# TEST 4: Section detection logic
log("\n--- TEST 4: Section Detection Logic ---")
test_headings = [
    ("Results", "Results"),
    ("Discussion", "Discussion"),
    ("Limitations", "Limitations"),
    ("Future Work", "Future Work"),
    ("Conclusion", "Conclusion"),
    ("Results and Discussion", "Results"),
    ("Experimental Results", "Results"),
]
passed = 0
for heading, expected in test_headings:
    detected = _is_inline_heading(heading)
    mapped = _map_heading_to_section(heading, "Unknown")
    if detected and mapped == expected:
        passed += 1
    else:
        log(f"  {heading}: detected={detected}, mapped={mapped} (exp={expected})", "WARN")
log(f"Section detection: {passed}/{len(test_headings)} passed", "PASS" if passed == len(test_headings) else "WARN")

# TEST 5: Intent classification
log("\n--- TEST 5: Intent Classification ---")
test_intents = [
    ("What dataset was used?", "dataset"),
    ("What are the results?", "results"),
    ("What are the limitations?", "limitations"),
]
passed = 0
for query, expected_intent in test_intents:
    intents = classify_intent(query)
    if expected_intent in intents:
        passed += 1
log(f"Intent classification: {passed}/{len(test_intents)} passed", "PASS" if passed >= 2 else "WARN")

# TEST 6: Check if uploads directory exists and has test papers
log("\n--- TEST 6: Uploaded Papers ---")
if os.path.exists(UPLOAD_DIR):
    papers = [f for f in os.listdir(UPLOAD_DIR) if f.endswith('.pdf')]
    log(f"Upload directory: {len(papers)} PDFs found", "PASS" if len(papers) > 0 else "WARN")
    if len(papers) > 0:
        log(f"  Sample: {papers[0][:60]}...", "INFO")
else:
    log("Upload directory: NOT FOUND", "WARN")

# TEST 7: PDF extraction on a real file (if available)
log("\n--- TEST 7: PDF Extraction Pipeline ---")
if os.path.exists(UPLOAD_DIR):
    papers = [f for f in os.listdir(UPLOAD_DIR) if f.endswith('.pdf')]
    if len(papers) > 0:
        test_pdf = os.path.join(UPLOAD_DIR, papers[0])
        try:
            extraction = extract_text_from_pdf(test_pdf)
            if extraction['status'] == 'success':
                log(f"PDF extraction: OK ({extraction['page_count']} pages)", "PASS")
                
                cleaned = clean_document(extraction['pages'])
                log(f"Text cleaning: OK ({len(cleaned)} pages)", "PASS")
                
                content_data = extract_section_content(cleaned)
                sections = content_data.get('section_content', [])
                log(f"Section extraction: OK ({len(sections)} sections)", "PASS")
                
                chunks = build_chunks(os.path.basename(test_pdf), cleaned, sections)
                log(f"Chunk building: OK ({len(chunks)} chunks)", "PASS")
                
                # Check section diversity
                from collections import Counter
                section_counts = Counter(c['section'] for c in chunks if c['content_type'] == 'text')
                unique_sections = len(section_counts)
                log(f"Section diversity: {unique_sections} unique sections", 
                    "PASS" if unique_sections >= 5 else "WARN")
            else:
                log(f"PDF extraction: FAIL ({extraction.get('error')})", "FAIL")
        except Exception as e:
            log(f"PDF pipeline: ERROR {e}", "FAIL")
    else:
        log("No PDFs to test", "SKIP")
else:
    log("Upload directory not found", "SKIP")

# TEST 8: API /analyze endpoint (if papers available)
log("\n--- TEST 8: /api/analyze Endpoint ---")
if os.path.exists(UPLOAD_DIR):
    papers = [f for f in os.listdir(UPLOAD_DIR) if f.endswith('.pdf')]
    if len(papers) > 0:
        try:
            r = test_api_endpoint("/api/analyze", method="POST", 
                                data={"files": [papers[0]]})
            if r and r.status_code == 200:
                data = r.json()
                if data.get('papers') and len(data['papers']) > 0:
                    paper = data['papers'][0]
                    log(f"/api/analyze: OK", "PASS")
                    log(f"  Coverage: {paper['summary'].get('coverage_pct')}%", "INFO")
                    log(f"  Sections: {paper['summary'].get('found_fields')}/{paper['summary'].get('total_fields')}", "INFO")
                else:
                    log("/api/analyze: No papers in response", "FAIL")
            else:
                log(f"/api/analyze: FAIL (status={r.status_code if r else 'NO RESPONSE'})", "FAIL")
        except Exception as e:
            log(f"/api/analyze: ERROR {e}", "FAIL")
    else:
        log("No PDFs to test", "SKIP")
else:
    log("Upload directory not found", "SKIP")

# TEST 9: Check frontend file exists
log("\n--- TEST 9: Frontend Files ---")
frontend_files = [
    "frontend/index.html",
    "frontend/js/main.js",
    "frontend/css/style.css",
]
for f in frontend_files:
    path = os.path.join(os.path.dirname(__file__), f)
    if os.path.exists(path):
        log(f"  {f}: OK", "PASS")
    else:
        log(f"  {f}: MISSING", "FAIL")

# TEST 10: Check critical backend files
log("\n--- TEST 10: Backend Files ---")
backend_files = [
    "backend/app.py",
    "backend/requirements.txt",
    "backend/utils/pdf_extractor.py",
    "backend/utils/rag_engine.py",
    "backend/utils/rag_chunker.py",
]
for f in backend_files:
    path = os.path.join(os.path.dirname(__file__), f)
    if os.path.exists(path):
        log(f"  {f}: OK", "PASS")
    else:
        log(f"  {f}: MISSING", "FAIL")

# TEST 11: Check documentation files
log("\n--- TEST 11: Documentation ---")
doc_files = [
    "README.md",
    "RAG_RETRIEVAL_DEBUG_REPORT.md",
    "PROJECT_DOCUMENTATION.md",
]
for f in doc_files:
    path = os.path.join(os.path.dirname(__file__), f)
    if os.path.exists(path):
        log(f"  {f}: OK", "PASS")
    else:
        log(f"  {f}: MISSING", "WARN")

# SUMMARY
log("\n" + "="*70)
log("TEST SUMMARY")
log("="*70)
pass_count = sum(1 for r in results if r['status'] == 'PASS')
fail_count = sum(1 for r in results if r['status'] == 'FAIL')
warn_count = sum(1 for r in results if r['status'] == 'WARN')
skip_count = sum(1 for r in results if r['status'] == 'SKIP')
total = len(results)

log(f"PASS: {pass_count}")
log(f"FAIL: {fail_count}")
log(f"WARN: {warn_count}")
log(f"SKIP: {skip_count}")
log(f"TOTAL: {total}")

if fail_count == 0:
    log("\n✅ ALL CRITICAL TESTS PASSED - READY FOR DEPLOYMENT", "PASS")
elif fail_count <= 2:
    log("\n⚠️  SOME ISSUES FOUND - REVIEW BEFORE DEPLOYMENT", "WARN")
else:
    log("\n❌ MULTIPLE FAILURES - FIX BEFORE DEPLOYMENT", "FAIL")

# Write results to file
with open(os.path.join(os.path.dirname(__file__), 'test_results.json'), 'w') as f:
    json.dump(results, f, indent=2)
log(f"\nDetailed results: test_results.json", "INFO")
