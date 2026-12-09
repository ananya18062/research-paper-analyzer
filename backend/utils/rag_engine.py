"""
rag_engine.py
-------------
Phase 4–8: Embeddings → Vector Store → Hybrid Retrieval → Grounded QA

Pipeline:
    chunks (from rag_chunker)
        ↓
    embed_paper()          — encode all text chunks → float32 vectors
        ↓
    PaperIndex             — FAISS IndexFlatIP (cosine sim via L2-norm)
        ↓
    retrieve()             — hybrid: semantic + keyword + section-priority
        ↓
    answer_question()      — grounded QA: build context → structured answer
        ↓
    {answer, evidence, sources, confidence}

Design rules:
  - NO hallucination: if evidence is insufficient, say so.
  - Every answer references the exact chunk(s) it was built from.
  - Three evidence states: EXACT_SECTION / RELATED_CONTENT / NO_RELIABLE_EVIDENCE
  - Academic labelling: PAPER CONTENT vs SYSTEM ANALYSIS are distinct.
  - Works completely offline — no external API calls.
  - Embedding model: all-MiniLM-L6-v2 (384-dim, fast, good semantic quality)
  - One FAISS index per paper (indexed by paper_id). Multi-paper queries merge indexes.

Environment:
  Set USE_TF=0 and TF_ENABLE_ONEDNN_OPTS=0 before import to avoid
  TensorFlow / protobuf conflict on this machine.
"""

import os
import re
import math
import time
import pickle
import hashlib
import json
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple

# ── Suppress TF/oneDNN noise before heavy imports ─────────────────────────────
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import numpy as np

try:
    import faiss as _faiss
    _FAISS_OK = True
except ImportError:
    _FAISS_OK = False

try:
    from sentence_transformers import SentenceTransformer as _ST
    _ST_OK = True
except ImportError:
    _ST_OK = False

log = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ════════════════════════════════════════════════════════════════════════════

# Embedding model — small, fast, good at semantic similarity
_MODEL_NAME = "all-MiniLM-L6-v2"
_EMBED_DIM  = 384

# Retrieval
TOP_K_DEFAULT       = 6   # chunks returned per query
TOP_K_DEEP_DIVE     = 8   # chunks for deep-dive topics (broader context)
MIN_SCORE_THRESHOLD = 0.20 # cosine similarity floor — below this = noise

# Section-priority boosts (additive to cosine score)
# When the chunk's section matches the query intent, rank it higher.
_SECTION_BOOST: Dict[str, float] = {
    "methodology":          0.15,
    "dataset":              0.15,
    "data collection":      0.15,
    "data preprocessing":   0.12,
    "feature extraction":   0.10,
    "experimental setup":   0.12,
    "evaluation":           0.12,
    "results":              0.12,
    "findings":             0.10,
    "limitations":          0.13,
    "future work":          0.13,
    "conclusion":           0.10,
    "discussion":           0.10,
    "abstract":             0.05,
    "unknown / not detected": -0.05,  # penalise unlabelled chunks
}

# ── BUG FIX: Per-topic exclusive content keywords ────────────────────────────
# These are highly specific keywords that strongly indicate a chunk belongs to
# a particular topic. Used to BOOST chunks that contain these terms AND to
# PENALISE chunks that contain ZERO of a topic's exclusive keywords when
# the topic query is very specific.
#
# This prevents the same globally-top-ranked chunks (e.g. from Methodology)
# from appearing under every topic just because they score highest semantically.
_TOPIC_EXCLUSIVE_KEYWORDS: Dict[str, List[str]] = {
    "research_problem": [
        "research problem", "problem statement", "problem addressed",
        "problem we address", "challenge addressed", "issue addressed",
        "we address the problem", "this paper addresses the problem",
        "aim of this paper", "high-dimensional asset pricing problem",
        "fundamental problem of pricing financial or real assets",
        "adequate market prices",
        "we study whether and how", "fundamental problem of pricing",
    ],
    "research_questions": [
        "research question", "we ask", "question of how",
        "we address the following questions", "we ask the following questions",
        "hypothesis",
    ],
    "objectives": [
        "research objective", "objective of this study", "objective is",
        "aim of this study", "aim of this paper", "our aim",
        "we aim", "we seek to", "we first establish",
        "we systematically analyze", "we first review",
    ],
    "literature_review": [
        "literature review", "review of the literature", "previous studies",
        "prior studies", "existing studies", "overview papers", "we review",
        "review the literature", "previous research", "research on",
    ],
    "related_work": [
        "related work", "related studies", "previous studies", "prior studies",
        "existing studies", "previous research", "prior work",
    ],
    "dataset": [
        "dataset", "data set", "training set", "test set", "validation set",
        "collected from", "obtained from",
        "benchmark", "corpus", "annotated", "labelled", "ground truth",
        "participants", "training data", "testing data", "data source",
        "sample period", "sample consists", "sample covers",
    ],
    "data_collection": [
        "data collection", "collected from", "obtained from", "data source",
        "sample period", "sample consists", "we collect", "data provider",
        "observations", "sample covers",
    ],
    "feature_extraction": [
        "feature extraction", "feature engineering", "feature selection",
        "dimensionality reduction", "principal component analysis",
        "representation learning", "pca",
    ],
    "applications": [
        "applications in", "application of", "applied to", "use case",
        "application area", "real estate pricing", "finance applications",
    ],
    "experimental_setup": [
        "experimental setup", "train-test split", "training set", "test set",
        "validation set", "experimental design", "held-out",
    ],
    "methodology": [
        "proposed approach", "proposed method", "proposed framework",
        "proposed model", "proposed system", "our approach", "our method",
        "pipeline", "workflow", "procedure", "research design",
        "system design", "the following steps", "the following phases",
        "consist of", "architecture of", "we design", "we develop",
    ],
    "preprocessing": [
        "preprocessing", "pre-processing", "normalization", "normalisation",
        "tokenization", "stemming", "lemmatization", "missing value", "imputation",
        "augmentation", "oversampling", "undersampling", "smote",
        "feature scaling", "one-hot", "label encoding", "data cleaning",
        "data transformation", "train-test split",
        "missing values", "eliminate observations with missing",
        "eliminate observations", "truncate all continuous variables",
        "outliers and data errors", "natural logarithm of the list price",
        "winsorize",
    ],
    "algorithms_models": [
        "random forest", "decision tree", "support vector", "svm",
        "naive bayes", "logistic regression", "gradient boosting",
        "xgboost", "lightgbm", "neural network", "deep learning",
        "cnn", "rnn", "lstm", "gru", "transformer", "bert",
        "attention", "autoencoder", "regression", "classification",
        "k-means", "clustering",
    ],
    "evaluation_metrics": [
        "accuracy", "precision", "recall", "f1", "f-measure",
        "auc", "roc", "rmse", "mae", "r-squared",
        "confusion matrix", "sensitivity", "specificity",
        "bleu", "rouge", "mean average precision",
    ],
    "results": [
        "achieved", "accuracy of", "f1 of", "score of",
        "outperform", "improvement", "compared to",
        "baseline", "state-of-the-art", "our model", "our method",
        "experimental results", "performance of", "%",
    ],
    "findings": [
        "we find", "our findings", "main finding", "results show",
        "results indicate", "evidence suggests", "we document",
        "we observe", "we demonstrate",
    ],
    "discussion": [
        "suggest", "indicate", "demonstrates", "can be attributed",
        "consistent with", "in contrast", "compared with previous",
        "implications", "these results", "findings suggest",
        "this indicates", "we observe", "interpretation",
    ],
    "limitations": [
        "limitation", "constrain", "drawback", "weakness",
        "shortcoming", "challenge", "cannot generali", "small dataset",
        "limited data", "lack of", "insufficient", "not consider",
        "future work could", "does not",
    ],
    "future_work": [
        "future work", "future research", "further research",
        "further investigation", "plan to", "intend to",
        "should be explored", "remains to be", "next step",
        "open problem", "could be extended", "recommendation",
        "scope for",
    ],
    "conclusion": [
        "conclusion", "in summary", "to summarize", "in this paper",
        "we proposed", "we presented", "we showed", "we demonstrated",
        "key finding", "main contribution", "overall", "this study concludes",
        "this paper concludes",
    ],
    "research_gap": [
        "research gap", "gap in", "lack of research", "no existing",
        "has not been", "have not been", "remains unexplored",
        "limited attention", "limited research", "few studies",
        "little research", "underexplored", "not yet studied",
        "not addressed", "open challenge", "open problem",
        "our study differs from these studies", "differs from these studies",
        "none of the existing reviews", "not consider important papers",
        "review is necessarily selective", "narrow regions",
        "scale of prior work", "frequently overlooked",
        "scarcity of existing research", "missing comparison",
    ],
    "contributions": [
        "contribution", "our contributions", "main contribution", "we contribute",
        "novelty", "we introduce", "we propose", "we survey",
        "we categorize", "we identify",
    ],
}

# Where to cache FAISS indexes + embeddings between server restarts.
# On Vercel only /tmp is writable; use it when the VERCEL env var is set.
_BASE_DIR   = Path(__file__).parent.parent
_CACHE_DIR  = Path("/tmp/.rag_cache") if os.environ.get("VERCEL") == "1" \
              else _BASE_DIR / ".rag_cache"
_CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Query intent → preferred sections mapping
_INTENT_SECTIONS: Dict[str, List[str]] = {
    "research_problem":   ["Problem Statement", "Research Problem", "Introduction",
                           "Abstract", "Motivation", "Background"],
    "research_questions": ["Research Questions", "Introduction", "Abstract"],
    "objectives":         ["Research Objectives", "Objectives", "Introduction",
                           "Abstract", "Motivation"],
    "literature_review":  ["Literature Review", "Introduction", "Background"],
    "related_work":       ["Related Work", "Literature Review", "Introduction"],
    "dataset":            ["Dataset", "Data Collection", "Data Preprocessing",
                           "Experimental Setup", "Methodology"],
    "data_collection":    ["Data Collection", "Dataset", "Experimental Setup",
                           "Methodology"],
    "feature_extraction": ["Feature Extraction", "Feature Engineering",
                           "Methodology"],
    "applications":       ["Applications", "Introduction", "Conclusion"],
    "experimental_setup": ["Experimental Setup", "Evaluation", "Results",
                           "Methodology"],
    "methodology":        ["Methodology", "Experimental Setup", "Data Collection",
                           "Data Preprocessing", "Feature Extraction"],
    "preprocessing":      ["Data Preprocessing", "Methodology", "Feature Extraction",
                           "Experimental Setup"],
    "algorithms_models":  ["Methodology", "Experimental Setup", "Results",
                           "Feature Extraction"],
    "evaluation_metrics": ["Evaluation", "Results", "Experimental Setup",
                           "Methodology"],
    "results":            ["Results", "Evaluation", "Experimental Setup",
                           "Discussion", "Findings"],
    "findings":           ["Findings", "Results", "Discussion", "Conclusion"],
    "discussion":         ["Discussion", "Results", "Conclusion", "Findings"],
    "limitations":        ["Limitations", "Discussion", "Conclusion",
                           "Future Work"],
    "future_work":        ["Future Work", "Conclusion", "Discussion",
                           "Limitations"],
    "conclusion":         ["Conclusion", "Discussion", "Future Work",
                           "Abstract"],
    "research_gap":       ["Introduction", "Literature Review", "Related Work",
                           "Research Gap", "Limitations", "Future Work",
                           "Conclusion", "Discussion"],
    "contributions":      ["Introduction", "Abstract", "Conclusion",
                           "Contributions"],
    "research_problem":   ["Introduction", "Abstract", "Problem Statement",
                           "Motivation", "Background"],
    "objectives":         ["Introduction", "Abstract", "Research Objectives",
                           "Motivation"],
}

_INTENT_EXACT_SECTIONS: Dict[str, List[str]] = {
    "research_problem": ["Problem Statement", "Research Problem"],
    "research_questions": ["Research Questions"],
    "objectives": ["Research Objectives", "Objectives"],
    "literature_review": ["Literature Review"],
    "related_work": ["Related Work", "Related Studies"],
    "dataset": ["Dataset"],
    "data_collection": ["Data Collection"],
    "feature_extraction": ["Feature Extraction", "Feature Engineering"],
    "applications": ["Applications"],
    "experimental_setup": ["Experimental Setup"],
    "preprocessing": ["Data Preprocessing", "Data Cleaning", "Data Preparation",
                      "Feature Selection", "Feature Engineering"],
    "methodology": ["Methodology", "Methods", "Materials and Methods"],
    "algorithms_models": ["Algorithms", "Models"],
    "evaluation_metrics": ["Evaluation", "Evaluation Metrics"],
    "results": ["Results", "Experimental Results"],
    "findings": ["Findings"],
    "discussion": ["Discussion"],
    "limitations": ["Limitations"],
    "future_work": ["Future Work"],
    "conclusion": ["Conclusion"],
    "contributions": ["Contributions"],
    "research_gap": ["Research Gap", "Research Gaps", "Gap Analysis",
                     "Identified Gaps", "Gaps in Literature"],
}

# Intent keyword patterns — used for lightweight query classification
_INTENT_PATTERNS: List[Tuple[str, List[str]]] = [
    ("research_questions", ["research question", "we ask", "hypothesis"]),
    ("experimental_setup", ["experimental setup", "experimental design"]),
    ("literature_review", ["literature review", "review of the literature"]),
    ("related_work",      ["related work", "related studies"]),
    ("research_problem",  ["research problem", "problem statement"]),
    ("research_gap", ["research gap", "gap in literature", "missing comparison",
                      "none of the existing reviews"]),
    ("feature_extraction", ["feature extraction", "feature engineering"]),
    ("applications", ["applications", "application of"]),
    ("objectives",        ["research objectives", "objectives", "objective"]),
    ("dataset",            ["dataset", "data", "corpus", "training set",
                            "test set", "samples", "records", "collected",
                            "participants", "annotated", "benchmark"]),
    ("methodology",        ["methodology", "method", "approach", "framework",
                            "architecture", "pipeline", "proposed", "procedure",
                            "workflow", "technique", "system"]),
    ("preprocessing",      ["preprocessing", "pre-processing", "cleaning",
                            "normalization", "tokenization", "stemming",
                            "augmentation", "feature engineering", "transform"]),
    ("algorithms_models",  ["algorithm", "model", "classifier", "neural",
                            "deep learning", "machine learning", "svm", "cnn",
                            "lstm", "transformer", "random forest", "xgboost"]),
    ("evaluation_metrics", ["metric", "evaluation", "accuracy", "precision",
                            "recall", "f1", "auc", "rmse", "mae", "measure"]),
    ("results",            ["result", "performance", "achieved", "outperform",
                            "comparison", "experiment", "finding", "score",
                            "improvement", "best", "worst"]),
    ("findings",           ["finding", "we find", "key finding"]),
    ("discussion",         ["discussion", "implication", "interpretation",
                            "suggest", "indicate", "explain", "finding"]),
    ("limitations",        ["limitation", "constraint", "drawback", "weakness",
                            "shortcoming", "challenge", "cannot", "problem"]),
    ("future_work",        ["future", "further", "next step", "recommend",
                            "plan", "extend", "improve", "open problem"]),
    ("conclusion",         ["conclusion", "summary", "summarize", "overall",
                            "in conclusion", "conclude"]),
    ("research_gap",       ["gap", "missing", "unexplored", "lack",
                            "no existing", "has not been", "open challenge"]),
    ("contributions",      ["contribution", "novelty", "novel", "introduce",
                            "propose", "present", "first", "new approach"]),
    ("research_problem",   ["problem", "motivation", "why", "purpose",
                            "objective", "goal", "aim", "challenge"]),
    ("objectives",         ["objective", "goal", "aim", "purpose",
                            "target", "research question", "hypothesis"]),
]

# ════════════════════════════════════════════════════════════════════════════
# SINGLETON EMBEDDING MODEL
# ════════════════════════════════════════════════════════════════════════════

_model_instance: Optional[object] = None

def _get_model():
    """Return the singleton SentenceTransformer, loading on first call."""
    global _model_instance
    if _model_instance is None:
        if not _ST_OK:
            raise RuntimeError(
                "sentence-transformers is not installed. "
                "Run: pip install sentence-transformers"
            )
        log.info("Loading embedding model %s …", _MODEL_NAME)
        t0 = time.time()
        _model_instance = _ST(_MODEL_NAME)
        log.info("Embedding model loaded in %.1fs", time.time() - t0)
    return _model_instance


def encode(texts: List[str]) -> np.ndarray:
    """
    Encode a list of strings into L2-normalised float32 vectors.
    Returns array of shape (N, 384).
    """
    if not texts:
        return np.zeros((0, _EMBED_DIM), dtype=np.float32)
    model = _get_model()
    vecs = model.encode(texts, convert_to_numpy=True,
                        show_progress_bar=False, batch_size=64)
    vecs = vecs.astype(np.float32)
    if _FAISS_OK:
        _faiss.normalize_L2(vecs)
    else:
        norms = np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-10
        vecs /= norms
    return vecs


# ════════════════════════════════════════════════════════════════════════════
# PAPER INDEX
# ════════════════════════════════════════════════════════════════════════════

class PaperIndex:
    """
    Per-paper FAISS index + original chunks.

    Stores:
        self.paper_id  : str
        self.chunks    : List[dict]   (from rag_chunker, text-type only)
        self.index     : faiss.Index  (IndexFlatIP — cosine after L2-norm)
        self.vectors   : np.ndarray   shape (N, 384)
    """

    def __init__(self, paper_id: str, chunks: List[dict]):
        self.paper_id = paper_id
        # Index only text/figure_caption chunks — skip bare heading lines
        self.chunks = [
            c for c in chunks
            if c.get("content_type") in ("text", "figure_caption", "reference")
            and len(c.get("content", "").strip()) >= 40
        ]
        self.vectors: Optional[np.ndarray] = None
        self.index = None
        self._built = False

    # ── Build ──────────────────────────────────────────────────────────────────

    def build(self) -> None:
        """Encode all chunks and add to a FAISS IndexFlatIP."""
        if not _FAISS_OK:
            raise RuntimeError("faiss-cpu is not installed.")
        if not self.chunks:
            log.warning("PaperIndex %s: no chunks to embed.", self.paper_id)
            self._built = True
            return

        texts = [c["content"] for c in self.chunks]
        log.info("Embedding %d chunks for paper %s …", len(texts), self.paper_id)
        t0 = time.time()
        self.vectors = encode(texts)
        log.info("Embedded in %.1fs", time.time() - t0)

        self.index = _faiss.IndexFlatIP(_EMBED_DIM)
        self.index.add(self.vectors)
        self._built = True

    # ── Persist ────────────────────────────────────────────────────────────────

    def save(self, cache_dir: Path) -> None:
        """Persist index and chunks to disk."""
        if not self._built:
            return
        prefix = cache_dir / self.paper_id
        # Save FAISS index
        if self.index is not None:
            _faiss.write_index(self.index, str(prefix) + ".faiss")
        # Save chunks + vectors as pickle
        with open(str(prefix) + ".pkl", "wb") as f:
            pickle.dump({
                "paper_id": self.paper_id,
                "chunks":   self.chunks,
                "vectors":  self.vectors,
            }, f, protocol=4)

    @classmethod
    def load(cls, paper_id: str, cache_dir: Path) -> Optional["PaperIndex"]:
        """Load from disk. Returns None if cache miss."""
        prefix = cache_dir / paper_id
        idx_path = str(prefix) + ".faiss"
        pkl_path = str(prefix) + ".pkl"
        if not (os.path.exists(idx_path) and os.path.exists(pkl_path)):
            return None
        try:
            with open(pkl_path, "rb") as f:
                data = pickle.load(f)
            if data.get("paper_id") != paper_id:
                return None
            obj = cls.__new__(cls)
            obj.paper_id = data["paper_id"]
            obj.chunks   = data["chunks"]
            obj.vectors  = data["vectors"]
            obj.index    = _faiss.read_index(idx_path)
            obj._built   = True
            return obj
        except Exception as exc:
            log.warning("Failed to load cached index for %s: %s", paper_id, exc)
            return None

    # ── Search ─────────────────────────────────────────────────────────────────

    def search(self, query_vec: np.ndarray, k: int) -> List[Tuple[float, dict]]:
        """
        Return up to k (score, chunk) pairs sorted by descending cosine score.
        query_vec must already be L2-normalised, shape (1, 384).
        """
        if not self._built or self.index is None or self.index.ntotal == 0:
            return []
        k = min(k, self.index.ntotal)
        D, I = self.index.search(query_vec, k)
        results = []
        for score, idx in zip(D[0], I[0]):
            if idx < 0 or idx >= len(self.chunks):
                continue
            if float(score) < MIN_SCORE_THRESHOLD:
                continue
            results.append((float(score), self.chunks[idx]))
        return results


# ════════════════════════════════════════════════════════════════════════════
# INDEX REGISTRY  (in-process, survives for the Flask session lifetime)
# ════════════════════════════════════════════════════════════════════════════

_INDEX_REGISTRY: Dict[str, PaperIndex] = {}


def get_or_build_index(paper_id: str, chunks: List[dict]) -> PaperIndex:
    """
    Return a ready PaperIndex for this paper ID and exact chunk content.

    Priority:
      1. In-memory registry (fastest)
      2. Disk cache (.rag_cache/)
      3. Build fresh (embed + index)
    """
    content_hash = hashlib.sha256(json.dumps(
        [
            (chunk.get("chunk_id"), chunk.get("page_number"),
             chunk.get("section"), chunk.get("content"))
            for chunk in chunks
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")).hexdigest()[:20]
    index_id = f"{paper_id}_{content_hash}"

    if index_id in _INDEX_REGISTRY:
        return _INDEX_REGISTRY[index_id]

    # Try disk cache
    cached = PaperIndex.load(index_id, _CACHE_DIR)
    if cached is not None:
        _INDEX_REGISTRY[index_id] = cached
        log.info("Loaded cached index for %s (%d chunks)", index_id, len(cached.chunks))
        return cached

    # Build fresh
    idx = PaperIndex(index_id, chunks)
    idx.build()
    try:
        idx.save(_CACHE_DIR)
    except Exception as exc:
        log.warning("Could not save index to disk: %s", exc)
    _INDEX_REGISTRY[index_id] = idx
    return idx


def invalidate_index(paper_id: str) -> None:
    """Remove every content-version index associated with a paper ID."""
    for index_id in list(_INDEX_REGISTRY):
        if index_id == paper_id or index_id.startswith(paper_id + "_"):
            _INDEX_REGISTRY.pop(index_id, None)
    for ext in (".faiss", ".pkl"):
        paths = [_CACHE_DIR / (paper_id + ext)]
        paths.extend(_CACHE_DIR.glob(paper_id + "_*" + ext))
        for path in paths:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                log.warning("Could not remove cached index %s: %s", path, exc)


# ════════════════════════════════════════════════════════════════════════════
# QUERY UNDERSTANDING
# ════════════════════════════════════════════════════════════════════════════

def classify_intent(query: str) -> List[str]:
    """
    Return a ranked list of intent keys (from _INTENT_PATTERNS) that best
    match the query.  Returns at most 3 intents.

    Uses keyword matching — fast, no ML, good enough for research queries.
    """
    q = query.lower()
    scores: Dict[str, int] = {}
    for intent, keywords in _INTENT_PATTERNS:
        hit = sum(1 for kw in keywords if kw in q)
        if hit > 0:
            scores[intent] = scores.get(intent, 0) + hit
    ranked = sorted(scores, key=lambda k: scores[k], reverse=True)
    return ranked[:3]


def preferred_sections_for_query(query: str) -> List[str]:
    """Return the ordered list of preferred section names for a query."""
    intents = classify_intent(query)
    seen, result = set(), []
    for intent in intents:
        for sec in _INTENT_SECTIONS.get(intent, []):
            if sec not in seen:
                result.append(sec)
                seen.add(sec)
    return result


# ════════════════════════════════════════════════════════════════════════════
# HYBRID RETRIEVAL
# ════════════════════════════════════════════════════════════════════════════

def retrieve(
    query:       str,
    paper_index: PaperIndex,
    top_k:       int = TOP_K_DEFAULT,
    intent_hint: Optional[str] = None,
) -> List[dict]:
    """
    Hybrid retrieval for a single-paper query.

    Strategy:
      1. Semantic search (FAISS cosine similarity) → raw candidates
      2. Keyword overlap boost
      3. Section-priority boost (query intent → preferred sections)
      4. Topic-exclusive keyword boost (strongly topic-specific terms)
      5. Deduplicate by chunk_id
      6. Apply MIN_SCORE_THRESHOLD
      7. Return top-k ranked chunks, each annotated with retrieval metadata

    BUG FIX: Added step 4 — topic-exclusive keyword boost/penalty.
    Previously, all topics retrieved from the same globally-top-ranked chunk
    pool because only semantic similarity was used. Now, chunks that contain
    topic-exclusive keywords score significantly higher, and chunks that
    contain zero exclusive keywords receive a mild penalty.
    This ensures Results queries find results-related chunks, Limitations
    queries find limitations-related chunks, etc.

    Returns list of chunk dicts (copy) with extra keys:
        "_score"          float  combined retrieval score
        "_semantic_score" float  raw cosine similarity
        "_evidence_state" str    "EXACT_SECTION" | "RELATED_CONTENT" | "NO_RELIABLE_EVIDENCE"
    """
    if not paper_index._built or not paper_index.chunks:
        return []

    # ── Encode query ──────────────────────────────────────────────────────────
    q_vec = encode([query])   # shape (1, 384), already L2-normalised

    # ── Semantic candidates (retrieve more than top_k for re-ranking) ─────────
    semantic_candidates = paper_index.search(
        q_vec, k=min(top_k * 5, len(paper_index.chunks))
    )

    if not semantic_candidates:
        return []

    # ── Determine intents and preferred sections ──────────────────────────────
    intents = classify_intent(query) if not intent_hint else [intent_hint]
    preferred = set()
    for intent in intents:
        preferred.update(_INTENT_SECTIONS.get(intent, []))

    # Get topic-exclusive keywords for the primary intent
    primary_intent = intents[0] if intents else ""
    exclusive_kws  = _TOPIC_EXCLUSIVE_KEYWORDS.get(primary_intent, [])

    # Add lexical topic matches beyond the semantic top-k window. This lets a
    # specific dataset/result passage survive even when its wording is unlike
    # the query embedding's nearest neighbors.
    raw_by_id = {chunk["chunk_id"]: (score, chunk)
                 for score, chunk in semantic_candidates}
    exact_sections = {
        section.lower()
        for section in _INTENT_EXACT_SECTIONS.get(primary_intent, [])
    }
    for chunk in paper_index.chunks:
        content_lower = chunk.get("content", "").lower()
        exact_section_match = _heading_matches_exact_section(
            chunk.get("actual_heading", ""),
            exact_sections,
        )
        section_context_match = _heading_matches_exact_section(
            chunk.get("section", ""), exact_sections
        )
        topic_terms = [
            term for term in exclusive_kws
            if _contains_topic_term(content_lower, term)
        ]
        if exact_section_match or section_context_match or topic_terms:
            raw_by_id.setdefault(chunk["chunk_id"], (0.0, chunk))

    # ── Re-rank with keyword + section + exclusive-keyword boosts ─────────────
    q_words = set(re.findall(r'\b\w{3,}\b', query.lower()))
    ranked = []

    for sem_score, chunk in raw_by_id.values():
        content_lower = chunk["content"].lower()
        section_lower = chunk.get("section", "").lower()
        topic_terms = [
            term for term in exclusive_kws
            if _contains_topic_term(content_lower, term)
        ]
        exact_topic_section = _heading_matches_exact_section(
            chunk.get("actual_heading", ""),
            exact_sections,
        )
        section_context_match = _heading_matches_exact_section(
            chunk.get("section", ""), exact_sections
        )
        if (exclusive_kws and not exact_topic_section and not section_context_match
                and not topic_terms and sem_score < 0.50):
            # Low-similarity candidates with neither topic terms nor a matching
            # section are weak evidence. High semantic matches and exact
            # section matches remain eligible even when the lexicon misses.
            continue
        # Keep semantically retrieved passages even when the fixed topic
        # vocabulary misses their wording. The topic feature is a ranking
        # signal, not a relevance gate: one paragraph may support multiple
        # tabs, and papers frequently use alternative terminology.
        if (
            "reference" in section_lower
            or chunk.get("content_type", "").lower() == "reference"
        ) and not exact_topic_section:
            continue

        # Keyword overlap boost: fraction of query words found in chunk
        kw_hits = sum(1 for w in q_words if w in content_lower)
        kw_boost = min(kw_hits / max(len(q_words), 1) * 0.15, 0.15)

        # Section priority boost — check all section-related fields
        sec_boost = 0.0
        full_section_text = (
            section_lower + " " +
            chunk.get("subsection", "").lower() + " " +
            chunk.get("actual_heading", "").lower()
        )
        for sec in preferred:
            if sec.lower() in full_section_text:
                # Use the largest applicable boost
                candidate_boost = _SECTION_BOOST.get(sec.lower(), 0.08)
                if candidate_boost > sec_boost:
                    sec_boost = candidate_boost
                break
        if exact_topic_section:
            sec_boost = max(sec_boost, 0.15)

        # Unknown section penalty
        if "unknown" in section_lower or "not detected" in section_lower:
            sec_boost += _SECTION_BOOST.get("unknown / not detected", -0.05)

        # ── BUG FIX: Topic-exclusive keyword boost ────────────────────────────
        # If the primary intent has exclusive keywords, score how many appear
        # in this chunk. Give a meaningful boost — enough to overcome the
        # global-popularity bias that caused all topics to get the same chunks.
        exclusive_boost  = 0.0
        exclusive_penalty = 0.0
        if exclusive_kws:
            exclusive_hits = len(topic_terms)
            if exclusive_hits > 0:
                exclusive_boost = min(exclusive_hits * 0.05, 0.25)
                if sem_score == 0:
                    exclusive_boost += 0.12
            elif sem_score < 0.50:
                # If semantic score is weak AND no topic terms are present,
                # apply a penalty without discarding the candidate.
                exclusive_penalty = -0.22

        # Content-type penalty: references are lower priority
        type_penalty = -0.05 if chunk.get("content_type") == "reference" else 0.0

        combined = (sem_score + kw_boost + sec_boost +
                    exclusive_boost + exclusive_penalty + type_penalty)
        if exact_topic_section and sem_score == 0:
            combined += MIN_SCORE_THRESHOLD
        ranked.append((combined, sem_score, chunk, exact_topic_section))

    ranked.sort(key=lambda x: x[0], reverse=True)

    # ── Deduplicate by chunk_id ───────────────────────────────────────────────
    seen_ids: set = set()
    results: List[dict] = []

    for combined, sem_score, chunk, exact_topic_section in ranked:
        cid = chunk["chunk_id"]
        if cid in seen_ids:
            continue
        seen_ids.add(cid)

        # Evidence state classification
        if exact_topic_section:
            ev_state = "EXACT_SECTION"
        elif combined >= MIN_SCORE_THRESHOLD:
            ev_state = "RELATED_CONTENT"
        else:
            continue   # below threshold — discard

        enriched = dict(chunk)
        enriched["_score"]          = round(combined, 4)
        enriched["_semantic_score"] = round(sem_score, 4)
        enriched["_evidence_state"] = ev_state
        results.append(enriched)

        if len(results) >= top_k:
            break

    return results


def _contains_topic_term(text: str, term: str) -> bool:
    """Match topic phrases as words, allowing line breaks and simple plurals."""
    phrase = re.escape(term.lower()).replace(r"\ ", r"[\s-]+")
    return re.search(r"(?<!\w)" + phrase + r"s?(?!\w)", text.lower()) is not None


def _normalize_heading_for_exact_match(heading: str) -> str:
    """Normalize a literal heading without treating its broad parent category as exact."""
    normalized = re.sub(
        r"^\s*(?:section\s+)?(?:[ivxlcdm]+|\d+(?:\.\d+)*)\.?\s+",
        "",
        heading.strip(),
        flags=re.IGNORECASE,
    )
    return re.sub(r"[\s:.\-–—]+$", "", normalized).strip().lower()


def _heading_matches_exact_section(heading: str, exact_sections: set[str]) -> bool:
    """Accept an exact section title and descriptive extensions of that title."""
    normalized = _normalize_heading_for_exact_match(heading)
    return any(
        re.match(
            r"^" + re.escape(section) + r"(?=$|[\s:,\-–—(])",
            normalized,
        )
        for section in exact_sections
    )


def retrieve_multi_paper(
    query:    str,
    indexes:  List[PaperIndex],
    top_k:    int = TOP_K_DEFAULT,
    paper_ids_filter: Optional[List[str]] = None,
) -> List[dict]:
    """
    Hybrid retrieval across multiple papers.

    If paper_ids_filter is provided, only those papers are searched.
    Results are merged and re-ranked globally by combined score.
    Each chunk gets a _paper_id tag for source attribution.
    """
    if paper_ids_filter:
        indexes = [ix for ix in indexes if ix.paper_id in paper_ids_filter]

    all_results: List[dict] = []
    per_paper_k = max(top_k, 4)   # get enough from each paper to allow global reranking

    for ix in indexes:
        hits = retrieve(query, ix, top_k=per_paper_k)
        all_results.extend(hits)

    # Global re-rank
    all_results.sort(key=lambda c: c["_score"], reverse=True)

    # Deduplicate chunk_ids globally
    seen: set = set()
    deduped: List[dict] = []
    for c in all_results:
        cid = c["chunk_id"]
        if cid not in seen:
            seen.add(cid)
            deduped.append(c)
        if len(deduped) >= top_k:
            break

    return deduped


# ════════════════════════════════════════════════════════════════════════════
# GROUNDED QUESTION ANSWERING
# ════════════════════════════════════════════════════════════════════════════

# Topic-specific answer templates
_TOPIC_PREFIXES: Dict[str, str] = {
    "dataset":            "Based on the retrieved paper content, the following dataset information was found:",
    "data_collection":    "The following data collection details are supported by the paper:",
    "feature_extraction":"The following feature extraction or engineering details are supported by the paper:",
    "applications":      "The paper describes the following application areas:",
    "experimental_setup":"The following experimental setup details are supported by the paper:",
    "methodology":        "The following methodology-related content was retrieved from the paper:",
    "preprocessing":      "The paper explicitly describes the following data preparation and transformation steps:",
    "algorithms_models":  "The following models and algorithms are described in the paper:",
    "evaluation_metrics": "The following evaluation metrics are mentioned in the paper:",
    "results":            "The following results are reported in the paper:",
    "findings":           "The following findings are explicitly supported by the retrieved paper content:",
    "discussion":         "The paper discusses the following findings and interpretations:",
    "limitations":        "The following limitations are identified in the paper:",
    "future_work":        "The paper suggests the following future research directions:",
    "conclusion":         "The paper concludes with the following statements:",
    "research_gap":       "Cited evidence relevant to a potential research gap:",
    "contributions":      "The paper claims the following contributions:",
    "research_problem":   "The following cited passages describe the research problem and context:",
    "research_questions":"The following research question or hypothesis evidence was found:",
    "objectives":         "The paper states the following objectives:",
    "literature_review":  "The following literature review evidence was found:",
    "related_work":       "The following related-work evidence was found:",
}

_NO_EVIDENCE_RESPONSE = (
    "The uploaded paper does not provide enough evidence in the retrieved "
    "content to answer this reliably. The relevant information may not be "
    "present, or may use terminology not captured by the current retrieval."
)

_LOW_CONFIDENCE_NOTE = (
    "⚠ Evidence confidence is low. The retrieved content may not directly "
    "address the question — treat this as related context only."
)


def answer_question(
    query:       str,
    chunks:      List[dict],   # ALL chunks for the paper (from rag_chunker)
    paper_meta:  dict,         # basic_info, etc. from the paper object
    top_k:       int = TOP_K_DEFAULT,
    intent_hint: Optional[str] = None,
    paper_index: Optional[PaperIndex] = None,
) -> dict:
    """
    Main RAG QA function.

    Parameters
    ----------
    query       : the researcher's question
    chunks      : all chunks for the paper (used to build/get the index)
    paper_meta  : the structured paper dict (for metadata like title, authors)
    top_k       : max chunks to retrieve
    intent_hint : pre-classified intent (optional, speeds up retrieval)
    paper_index : pre-built PaperIndex (optional, avoids re-building)

    Returns
    -------
    {
        "query":         str,
        "intent":        [str],          # classified query intents
        "answer":        str,            # synthesised answer (paper-grounded)
        "evidence":      [evidence_dict],# list of source chunks with metadata
        "confidence":    str,            # "high" | "medium" | "low" | "none"
        "evidence_state": str,           # "EXACT_SECTION" | "RELATED_CONTENT" | "NO_RELIABLE_EVIDENCE"
        "sources":       [source_dict],  # page + section + heading citations
        "paper_title":   str,
        "debug": {
            "retrieved_count": int,
            "top_score":       float,
            "intents":         [str],
            "preferred_sections": [str],
        }
    }
    """
    # ── Build or reuse index ──────────────────────────────────────────────────
    paper_id = _derive_paper_id_from_chunks(chunks)
    if paper_index is None:
        paper_index = get_or_build_index(paper_id, chunks)

    # ── Query understanding ───────────────────────────────────────────────────
    intents   = classify_intent(query) if not intent_hint else [intent_hint]
    intent    = intents[0] if intents else ""
    preferred = preferred_sections_for_query(query)

    # ── Retrieve ──────────────────────────────────────────────────────────────
    retrieved = retrieve(query, paper_index, top_k=top_k,
                         intent_hint=intents[0] if intents else None)

    # ── Build answer ──────────────────────────────────────────────────────────
    paper_title = _get_paper_title(paper_meta)

    if not retrieved:
        if intent == "preprocessing":
            return _build_response(
                query=query,
                intents=intents,
                answer=(
                    "No explicit data-preparation or preprocessing details were "
                    "found in the retrieved paper text. This does not prove that "
                    "the paper omits them; review the source pages before treating "
                    "the topic as unspecified."
                ),
                evidence=[],
                confidence="none",
                ev_state="NO_RELIABLE_EVIDENCE",
                sources=[],
                preferred=preferred,
                retrieved_n=0,
                top_score=0.0,
                paper_title=paper_title,
            )
        return _build_response(
            query        = query,
            intents      = intents,
            answer       = _NO_EVIDENCE_RESPONSE,
            evidence     = [],
            confidence   = "none",
            ev_state     = "NO_RELIABLE_EVIDENCE",
            sources      = [],
            preferred    = preferred,
            retrieved_n  = 0,
            top_score    = 0.0,
            paper_title  = paper_title,
        )

    top_score    = retrieved[0]["_score"]
    ev_states    = [c["_evidence_state"] for c in retrieved]
    best_state   = "EXACT_SECTION" if "EXACT_SECTION" in ev_states else (
                   "RELATED_CONTENT" if "RELATED_CONTENT" in ev_states else
                   "NO_RELIABLE_EVIDENCE")

    # Confidence from score + evidence state
    if best_state == "EXACT_SECTION" and top_score >= 0.45:
        confidence = "high"
    elif best_state in ("EXACT_SECTION", "RELATED_CONTENT") and top_score >= 0.30:
        confidence = "medium"
    elif top_score >= MIN_SCORE_THRESHOLD:
        confidence = "low"
    else:
        confidence = "none"

    # ── Synthesise answer ─────────────────────────────────────────────────────
    answer = _synthesise_answer(query, intents, retrieved, confidence)

    # ── Format evidence and sources ───────────────────────────────────────────
    evidence = _format_evidence(retrieved)
    sources  = _format_sources(retrieved, paper_title)

    return _build_response(
        query        = query,
        intents      = intents,
        answer       = answer,
        evidence     = evidence,
        confidence   = confidence,
        ev_state     = best_state,
        sources      = sources,
        preferred    = preferred,
        retrieved_n  = len(retrieved),
        top_score    = top_score,
        paper_title  = paper_title,
    )


def deep_dive_topic(
    topic:       str,
    chunks:      List[dict],
    paper_meta:  dict,
    paper_index: Optional[PaperIndex] = None,
) -> dict:
    """
    Deep-dive analysis for a single topic (e.g. "Dataset", "Methodology").

    Returns more chunks (TOP_K_DEEP_DIVE) and a richer structured response
    than a general question.  The topic maps directly to ASPECT_KEYWORDS.

    BUG FIX: Each call builds its OWN query and retrieves independently.
    The intent_hint is passed so retrieve() applies topic-exclusive keyword
    boosts that prevent the same globally-top chunks from appearing under
    every topic.

    Returns
    -------
    {
        "topic":          str,
        "answer":         str,
        "evidence":       [evidence_dict],
        "sources":        [source_dict],
        "confidence":     str,
        "evidence_state": str,
        "retrieved_count": int,
        "paper_title":    str,
        "debug": {
            "topic":              str,
            "intent":             str,
            "query":              str,
            "retrieved_count":    int,
            "top_score":          float,
            "chunk_ids":          [str],
            "pages":              [int],
            "sections":           [str],
            "preferred_sections": [str],
            "first_200_chars":    [str],
        }
    }
    """
    # Translate display topic to intent key
    intent = _topic_to_intent(topic)

    # Build a natural query for this topic — each topic gets its OWN query
    query = _topic_to_query(topic)

    log.info("Deep-dive: topic=%r  intent=%r  query=%r", topic, intent, query[:60])

    result = answer_question(
        query        = query,
        chunks       = chunks,
        paper_meta   = paper_meta,
        top_k        = TOP_K_DEEP_DIVE,
        intent_hint  = intent,
        paper_index  = paper_index,
    )

    result["topic"] = topic
    result["retrieved_count"] = result["debug"]["retrieved_count"]
    exact_heading_evidence = any(
        evidence.get("evidence_state") == "EXACT_SECTION"
        for evidence in result.get("evidence", [])
    )
    if not result.get("evidence"):
        result["evidence_interpretation"] = {
            "kind": "insufficient_evidence",
            "note": (
                "No reliable supporting passage was retrieved. Do not treat "
                "this as proof that the source paper omits the topic."
            ),
        }
    elif intent == "research_gap" and not exact_heading_evidence:
        result["evidence_interpretation"] = {
            "kind": "inferred_from_cited_statements",
            "note": (
                "The cited passages are author-stated prior-work or coverage "
                "limitations. Organizing them as a potential research gap is "
                "a system inference; the retrieved text is not from a dedicated "
                "Research Gap heading."
            ),
        }
        result["answer"] = (
            "Interpretation: a potential gap inferred from the cited author "
            "statements below. This is a system-generated interpretation, not "
            "an author-labeled research gap.\n\n" + result["answer"]
        )
    elif exact_heading_evidence:
        result["evidence_interpretation"] = {
            "kind": "explicit_section",
            "note": "Evidence comes from a section explicitly matching this topic.",
        }
    else:
        result["evidence_interpretation"] = {
            "kind": "related_cited_context",
            "note": (
                "The excerpts are source-paper text relevant to the topic, "
                "but are not from an exact matching section heading."
            ),
        }

    # ── Enhance debug info with topic-specific retrieval details ─────────────
    evidence = result.get("evidence", [])
    result["debug"]["topic"]           = topic
    result["debug"]["intent"]          = intent
    result["debug"]["query"]           = query
    result["debug"]["chunk_ids"]       = [e["chunk_id"] for e in evidence]
    result["debug"]["pages"]           = sorted({e["page_number"] for e in evidence if e.get("page_number")})
    result["debug"]["sections"]        = list({e["section"] for e in evidence if e.get("section")})
    result["debug"]["first_200_chars"] = [e["content"][:200] for e in evidence[:3]]

    log.info(
        "Deep-dive result: topic=%r  retrieved=%d  pages=%s  sections=%s  confidence=%s",
        topic,
        result["retrieved_count"],
        result["debug"].get("pages", []),
        result["debug"].get("sections", []),
        result.get("confidence", "?"),
    )

    return result


# ════════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS — ANSWER SYNTHESIS
# ════════════════════════════════════════════════════════════════════════════

def _synthesise_answer(
    query:      str,
    intents:    List[str],
    retrieved:  List[dict],
    confidence: str,
) -> str:
    """
    Build the answer string from retrieved chunks.

    This is template-based (no LLM).  The answer is directly assembled from
    the paper's own text — nothing is invented.

    Structure:
        [prefix line]
        [evidence paragraph 1]
        [evidence paragraph 2]
        ...
        [confidence note if low]
    """
    if not retrieved:
        return _NO_EVIDENCE_RESPONSE

    intent = intents[0] if intents else ""
    prefix = _TOPIC_PREFIXES.get(intent, "The following relevant content was retrieved from the paper:")

    # Select the best chunks for display (prefer EXACT_SECTION, then RELATED_CONTENT)
    exact   = [c for c in retrieved if c["_evidence_state"] == "EXACT_SECTION"]
    related = [c for c in retrieved if c["_evidence_state"] == "RELATED_CONTENT"]
    display = (exact or related)[:5]  # show at most 5 evidence blocks

    paragraphs = []
    for chunk in display:
        content = chunk["content"].strip()
        # Remove very short fragments
        if len(content) < 50:
            continue
        section  = chunk.get("section", "")
        heading  = chunk.get("actual_heading", "")
        page     = chunk.get("page_number", "?")

        # Build a grounded paragraph with inline citation
        label = heading if heading else section
        if label:
            entry = f'[Page {page} — {label}]\n{content}'
        else:
            entry = f'[Page {page}]\n{content}'
        paragraphs.append(entry)

    if not paragraphs:
        return _NO_EVIDENCE_RESPONSE

    body = "\n\n".join(paragraphs)
    answer = f"{prefix}\n\n{body}"

    if confidence == "low":
        answer += f"\n\n{_LOW_CONFIDENCE_NOTE}"
    elif confidence == "none":
        answer = _NO_EVIDENCE_RESPONSE

    return answer


def _format_evidence(retrieved: List[dict]) -> List[dict]:
    """Convert retrieved chunks into clean evidence dicts for the API response."""
    evidence = []
    for rank, chunk in enumerate(retrieved, 1):
        evidence.append({
            "rank":           rank,
            "chunk_id":       chunk["chunk_id"],
            "page_number":    chunk.get("page_number"),
            "section":        chunk.get("section", ""),
            "subsection":     chunk.get("subsection", ""),
            "actual_heading": chunk.get("actual_heading", ""),
            "content":        chunk["content"],
            "content_type":   chunk.get("content_type", "text"),
            "score":          chunk["_score"],
            "semantic_score": chunk["_semantic_score"],
            "evidence_state": chunk["_evidence_state"],
        })
    return evidence


def _format_sources(retrieved: List[dict], paper_title: str) -> List[dict]:
    """Format source citations from retrieved chunks."""
    # Deduplicate by (page, section)
    seen  = set()
    sources = []
    for chunk in retrieved:
        page = chunk.get("page_number")
        sec  = chunk.get("section", "")
        sub  = chunk.get("subsection", "")
        head = chunk.get("actual_heading", "")
        key  = (page, sec)
        if key not in seen:
            seen.add(key)
            sources.append({
                "paper":    paper_title,
                "page":     page,
                "section":  sec,
                "subsection": sub,
                "heading":  head,
            })
    return sources


def _build_response(
    query, intents, answer, evidence, confidence, ev_state,
    sources, preferred, retrieved_n, top_score, paper_title,
) -> dict:
    return {
        "query":          query,
        "intent":         intents,
        "answer":         answer,
        "evidence":       evidence,
        "confidence":     confidence,
        "evidence_state": ev_state,
        "sources":        sources,
        "paper_title":    paper_title,
        "debug": {
            "retrieved_count":    retrieved_n,
            "top_score":          round(top_score, 4),
            "intents":            intents,
            "preferred_sections": preferred[:6],
        },
    }


# ════════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS — UTILITIES
# ════════════════════════════════════════════════════════════════════════════

def _derive_paper_id_from_chunks(chunks: List[dict]) -> str:
    if chunks:
        return chunks[0].get("paper_id", "unknown")
    return "unknown"


def _get_paper_title(paper_meta: dict) -> str:
    title = paper_meta.get("basic_info", {}).get("title", {})
    if isinstance(title, dict) and title.get("found"):
        return str(title.get("value", "Untitled"))
    return paper_meta.get("source_file", "Uploaded Paper")


def _topic_to_intent(topic: str) -> str:
    """Map a display topic string to an intent key."""
    t = topic.lower().strip()
    TOPIC_MAP = {
        "dataset":            "dataset",
        "data":               "dataset",
        "data collection":    "data_collection",
        "feature extraction": "feature_extraction",
        "feature_extraction": "feature_extraction",
        "applications":       "applications",
        "experimental setup":"experimental_setup",
        "methodology":        "methodology",
        "methods":            "methodology",
        "approach":           "methodology",
        "preprocessing":      "preprocessing",
        "pre-processing":     "preprocessing",
        "data preprocessing": "preprocessing",
        "algorithms":         "algorithms_models",
        "models":             "algorithms_models",
        "algorithms / models":"algorithms_models",
        "evaluation metrics": "evaluation_metrics",
        "evaluation":         "evaluation_metrics",
        "metrics":            "evaluation_metrics",
        "results":            "results",
        "experimental results":"results",
        "discussion":         "discussion",
        "findings":           "findings",
        "limitations":        "limitations",
        "future work":        "future_work",
        "future research":    "future_work",
        "conclusion":         "conclusion",
        "research gap":       "research_gap",
        "gap":                "research_gap",
        "contributions":      "contributions",
        "research problem":   "research_problem",
        "problem statement":  "research_problem",
        "problem":            "research_problem",
        "research question":  "research_questions",
        "research questions": "research_questions",
        "question":           "research_questions",
        "research_questions": "research_questions",
        "objectives":         "objectives",
        "research objectives":"objectives",
        "goals":              "objectives",
        "literature review":  "literature_review",
        "related work":       "related_work",
        "data_preprocessing": "preprocessing",
        "feature_extraction": "feature_extraction",
    }
    return TOPIC_MAP.get(t, t.replace(" ", "_").replace("/", "_"))


def _topic_to_query(topic: str) -> str:
    """Build a natural-language retrieval query for a given deep-dive topic."""
    QUERY_MAP = {
        "dataset":            "What dataset was used? Where did the data come from? How large is the dataset?",
        "data_collection":    "How was the data collected, where did it come from, and what period or sample does it cover?",
        "feature_extraction":"What feature extraction, feature engineering, or dimensionality reduction methods are described?",
        "applications":      "What application areas or use cases of the methods does the paper discuss?",
        "experimental_setup":"What experimental setup, train-test procedure, baselines, and validation design were used?",
        "methodology":        "What methodology was proposed? What is the research design and approach?",
        "preprocessing":      "What data preprocessing steps were performed? How was the data cleaned and prepared?",
        "algorithms_models":  "What algorithms and models were used? What is the model architecture?",
        "evaluation_metrics": "What evaluation metrics were used to measure performance?",
        "results":            "What were the experimental results? What accuracy or performance was achieved?",
        "findings":           "What are the key findings reported by the authors and what evidence supports them?",
        "discussion":         "What do the results suggest? What are the key findings and interpretations?",
        "limitations":        "What are the limitations of the study? What challenges or constraints were identified?",
        "future_work":        "What future work did the authors suggest? What are the recommended next steps?",
        "conclusion":         "What are the main conclusions of the paper? What did the authors summarise?",
        "research_gap":       "What research gap does the paper address? What problem was identified in existing work?",
        "contributions":      "What are the main contributions of the paper? What is novel about this work?",
        "research_problem":   "What research problem does the paper address? Why is the problem important?",
        "research_questions":"What research questions or hypotheses do the authors explicitly state?",
        "objectives":         "What are the research objectives and goals of the study?",
        "literature_review":  "What does the paper say about prior literature and previous research?",
        "related_work":       "What related work and prior studies does the paper discuss?",
    }
    intent = _topic_to_intent(topic)
    return QUERY_MAP.get(intent, f"What does the paper say about {topic}?")


# ════════════════════════════════════════════════════════════════════════════
# AVAILABILITY CHECK
# ════════════════════════════════════════════════════════════════════════════

def rag_available() -> dict:
    """Return a dict describing what RAG components are available."""
    return {
        "faiss":               _FAISS_OK,
        "sentence_transformers": _ST_OK,
        "model_name":          _MODEL_NAME,
        "embed_dim":           _EMBED_DIM,
        "ready":               _FAISS_OK and _ST_OK,
        "cache_dir":           str(_CACHE_DIR),
    }
