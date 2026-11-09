"""Focused regression tests for the existing research-paper pipeline."""

import io
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from utils.content_analyzer import enrich_paper_structure
from utils.file_validator import MAX_FILE_SIZE_BYTES, validate_pdf
from utils.metadata_extractor import extract_metadata
from utils.paper_structure import build_paper_structure
from utils.pdf_extractor import extract_text_from_pdf
from utils.rag_chunker import build_chunks
from utils.rag_engine import (
    PaperIndex,
    _INTENT_EXACT_SECTIONS,
    _heading_matches_exact_section,
    _normalize_heading_for_exact_match,
    _topic_to_intent,
    _INDEX_REGISTRY,
    deep_dive_topic,
    get_or_build_index,
)
from utils.section_extractor import extract_section_content
from utils.text_cleaner import build_full_text, clean_document

from werkzeug.datastructures import FileStorage
from app import app


PDF_PATH = PROJECT_DIR / "uploads" / "20260908_000446_MachineLearninginFinance.pdf"


@unittest.skipUnless(PDF_PATH.is_file(), "The existing 81-page project PDF is unavailable.")
class ResearchPipelineRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extraction = extract_text_from_pdf(str(PDF_PATH))
        if cls.extraction.get("status") == "error":
            raise RuntimeError(cls.extraction.get("error", "PDF extraction failed"))
        cls.pages = clean_document(cls.extraction["pages"])
        cls.full_text = build_full_text(cls.pages, use_cleaned=False)
        cls.sections_result = extract_section_content(cls.pages)
        cls.sections = cls.sections_result.get("section_content", [])
        cls.chunks = build_chunks(
            filename=PDF_PATH.name,
            cleaned_pages=cls.pages,
            section_content=cls.sections,
        )

    def test_all_pages_and_raw_text_are_preserved(self):
        self.assertEqual(self.extraction["page_count"], 81)
        self.assertEqual([p["page_number"] for p in self.pages], list(range(1, 82)))
        self.assertTrue(all(p.get("raw_text") for p in self.pages))
        self.assertGreater(len(self.full_text), 100_000)
        for page in self.pages:
            self.assertIn(page["raw_text"].strip(), self.full_text)

    def test_metadata_title_and_authors_are_supported_by_front_matter(self):
        metadata = extract_metadata(self.pages, source_file=PDF_PATH.name)
        self.assertIn("Machine Learning Methods in Finance", metadata["title"]["value"])
        self.assertNotRegex(metadata["title"]["value"], r"[†‡*\u2217]$")
        self.assertIn("Daniel Hoang", metadata["authors"]["value"])
        self.assertIn("Kevin Wiegratz", metadata["authors"]["value"])
        self.assertEqual(metadata["year"]["value"], "2023")
        self.assertEqual(metadata["doi"]["value"], "Not found")

    def test_sections_summaries_and_pages_have_valid_boundaries(self):
        self.assertTrue(self.sections)
        for section in self.sections:
            self.assertTrue(section["content"]["text"].strip())
            self.assertGreaterEqual(section["page_number"], 1)
            self.assertLessEqual(section["page_number"], 81)
            self.assertLessEqual(section["page_number"], section["end_page"])
            self.assertTrue(section["source_pages"])
            self.assertTrue(set(section["source_pages"]).issubset(set(range(1, 82))))
            self.assertEqual(section["end_page"], max(section["source_pages"]))
            self.assertLessEqual(section["page_number"], min(section["source_pages"]))
            normalized_summary = re.sub(r"\s+", " ", section["content"]["summary"]).strip()
            normalized_content = re.sub(r"\s+", " ", section["content"]["text"]).strip()
            self.assertIn(normalized_summary, normalized_content)

        headings = [s["original_heading"].strip().lower() for s in self.sections]
        self.assertNotIn("jel classification", headings)
        heading_categories = {
            _normalize_heading_for_exact_match(section["original_heading"]):
                section["standard_category"]
            for section in self.sections
        }
        self.assertEqual(
            heading_categories.get("unsupervised learning"),
            "Background",
        )
        approach_chunks = [
            chunk for chunk in self.chunks
            if _normalize_heading_for_exact_match(
                chunk.get("actual_heading", "")
            ) == "approaches"
        ]
        self.assertTrue(approach_chunks)
        self.assertTrue(all(chunk["section"] == "Background" for chunk in approach_chunks))
        self.assertNotIn("keywords", headings)
        for section in self.sections:
            if section["standard_category"] == "References":
                self.assertEqual(
                    sum(1 for candidate in self.sections
                        if candidate["standard_category"] == "References"),
                    1,
                )
                break

    def test_chunk_page_and_section_provenance_maps_to_source(self):
        page_by_number = {
            p["page_number"]: re.sub(r"\s+", " ", p["cleaned_text"]).strip()
            for p in self.pages
        }
        self.assertTrue(self.chunks)
        self.assertEqual(len({chunk["chunk_id"] for chunk in self.chunks}), len(self.chunks))
        for chunk in self.chunks:
            self.assertIn(chunk["page_number"], page_by_number)
            normalized_chunk = re.sub(r"\s+", " ", chunk["content"]).strip()
            self.assertIn(normalized_chunk, page_by_number[chunk["page_number"]])
            self.assertTrue(chunk["section"])
            self.assertEqual(chunk["paper_id"], self.chunks[0]["paper_id"])

    def test_structured_fields_do_not_copy_combined_sections_across_topics(self):
        metadata = extract_metadata(self.pages, source_file=PDF_PATH.name)
        paper = build_paper_structure(
            filename=PDF_PATH.name,
            page_count=len(self.pages),
            extraction_status=self.extraction["status"],
            metadata=metadata,
            content_data=self.sections_result,
        )
        paper = enrich_paper_structure(paper, self.sections)
        fields = {}
        for group in (
            "research_info", "technical_info", "results_info",
            "direction_info", "references_info",
        ):
            fields.update(paper.get(group, {}))

        for field in fields.values():
            if not field.get("found"):
                continue
            value = field["value"]
            self.assertTrue(value.strip())
            if field.get("source") == "section":
                matching = [
                    section for section in self.sections
                    if section["original_heading"] == field.get("original_heading")
                ]
                self.assertTrue(matching, field.get("original_heading"))
                self.assertTrue(
                    value.split("\n\n[Also from ", 1)[0].strip()
                    in matching[0]["content"]["text"],
                    field.get("original_heading"),
                )
                self.assertTrue(field.get("source_pages"))
            else:
                self.assertTrue(field.get("evidence"))
                self.assertTrue(field.get("source_section"))

    def test_combined_heading_is_not_copied_to_unrelated_fields(self):
        metadata = extract_metadata(self.pages, source_file=PDF_PATH.name)
        paper = build_paper_structure(
            filename=PDF_PATH.name,
            page_count=len(self.pages),
            extraction_status=self.extraction["status"],
            metadata=metadata,
            content_data={"section_content": []},
        )
        combined_section = {
            "standard_category": "Results and Discussion",
            "original_heading": "Results and Discussion",
            "page_number": 40,
            "content": {
                "text": "Combined section body containing results and interpretation only.",
                "char_count": 64,
                "word_count": 9,
                "line_count": 1,
                "is_empty": False,
            },
        }
        paper = enrich_paper_structure(paper, [combined_section])
        self.assertFalse(paper["results_info"]["results"]["found"])
        self.assertFalse(paper["results_info"]["discussion"]["found"])

    def test_deep_dive_topics_return_relevant_cited_or_insufficient_evidence(self):
        topics = {
            "Methodology": (
                "methodology", {"methodology", "methods", "materials and methods"},
                ("method", "approach", "procedure", "research design",
                 "to obtain the jel codes", "econlit database", "sample of relevant publications"),
            ),
            "Dataset": (
                "dataset", {"dataset"},
                ("dataset", "data set", "training data", "sample"),
            ),
            "Data Collection": (
                "data_collection", {"data collection"},
                ("collected from", "obtained from", "data source", "data provider", "sample period"),
            ),
            "Feature Extraction": (
                "feature_extraction", {"feature extraction", "feature engineering"},
                ("feature extraction", "feature engineering", "dimensionality reduction",
                 "principal component", "pca"),
            ),
            "Applications": (
                "applications", {"applications"},
                ("applications in", "application of", "applied to", "use case"),
            ),
            "Preprocessing": (
                "preprocessing", {"data preprocessing", "appendix"},
                ("missing values", "eliminate observations", "truncate all continuous variables",
                 "outliers and data errors", "natural logarithm of the list price"),
            ),
            "Algorithms / Models": (
                "algorithms_models", {"algorithms", "models"},
                ("machine learning", "algorithm", "model", "regression", "classifier",
                 "pca-based methods", "neural networks", "autoencoder"),
            ),
            "Experimental Setup": (
                "experimental_setup", {"experimental setup"},
                ("experimental setup", "train", "test", "baseline", "validation"),
            ),
            "Evaluation Metrics": (
                "evaluation_metrics", {"evaluation", "evaluation metrics"},
                ("accuracy", "precision", "recall", "f1", "auc", "rmse",
                 "prediction performance", "pricing errors", "mae"),
            ),
            "Results": (
                "results", {"results", "experimental results"},
                ("results", "performance", "achieved", "outperform", "accuracy"),
            ),
            "Findings": (
                "findings", {"findings"},
                ("we find", "findings", "results show", "results indicate", "we observe"),
            ),
            "Discussion": (
                "discussion", {"discussion"},
                ("suggest", "indicate", "demonstrates", "implications",
                 "can be attributed", "consistent with"),
            ),
            "Research Problem": (
                "research_problem", {"problem statement", "research problem"},
                ("fundamental problem of pricing financial or real assets",
                 "adequate market prices", "high-dimensional asset pricing problem",
                 "we study whether and how"),
            ),
            "Objectives": (
                "objectives", {"research objectives", "objectives"},
                ("research objective", "objective of", "we aim", "we seek",
                 "we systematically analyze", "we first establish"),
            ),
            "Research Questions": (
                "research_questions", {"research questions"},
                ("research question", "we ask", "address the following questions", "hypothesis"),
            ),
            "Literature Review": (
                "literature_review", {"literature review"},
                ("literature review", "review the literature", "previous studies",
                 "prior studies", "previous research"),
            ),
            "Related Work": (
                "related_work", {"related work", "related studies"},
                ("related work", "related studies", "prior studies", "previous research",
                 "prior work", "existing studies"),
            ),
            "Limitations": (
                "limitations", {"limitations"},
                ("limitation", "constraint", "drawback", "cannot", "does not"),
            ),
            "Future Work": (
                "future_work", {"future work"},
                ("future work", "future research", "further research", "next step"),
            ),
            "Conclusion": (
                "conclusion", {"conclusion"},
                ("conclusion", "in summary", "we conclude"),
            ),
            "Contributions": (
                "contributions", {"contributions"},
                ("contribution", "novelty", "we contribute", "main contribution",
                 "we survey", "we categorize", "we identify"),
            ),
            "Research Gap": (
                "research_gap", {"research gap"},
                ("our study differs from these studies", "none of the existing reviews",
                 "narrow regions", "review is necessarily selective",
                 "frequently overlooked"),
            ),
        }
        may_be_absent = {
            "Experimental Setup", "Objectives", "Research Questions",
            "Literature Review", "Related Work",
        }
        evidence_signatures = {}
        top_evidence_by_topic = {}
        with tempfile.TemporaryDirectory() as cache_dir:
            with patch("utils.rag_engine._CACHE_DIR", Path(cache_dir)):
                index = get_or_build_index(self.chunks[0]["paper_id"], self.chunks)
                for topic, (expected_intent, valid_sections, terms) in topics.items():
                    result = deep_dive_topic(
                        topic, self.chunks, {"source_file": PDF_PATH.name}, index
                    )
                    evidence = result.get("evidence", [])
                    self.assertEqual(result["debug"]["intent"], expected_intent)
                    if not evidence:
                        self.assertEqual(
                            result["evidence_state"], "NO_RELIABLE_EVIDENCE"
                        )
                        self.assertIn("not provide enough evidence", result["answer"])
                        self.assertIn(topic, may_be_absent, f"{topic} unexpectedly has no evidence")
                        continue

                    top = evidence[0]
                    self.assertIn(top["page_number"], range(1, 82), topic)
                    self.assertTrue(top.get("chunk_id"), topic)
                    self.assertTrue(top.get("section"), topic)
                    self.assertIn(top["chunk_id"], {c["chunk_id"] for c in self.chunks})
                    exact_headings = {
                        heading.lower()
                        for heading in _INTENT_EXACT_SECTIONS.get(expected_intent, [])
                    }
                    for item in evidence:
                        self.assertIn(item["page_number"], range(1, 82), topic)
                        self.assertIn(item["chunk_id"], {c["chunk_id"] for c in self.chunks})
                        self.assertTrue(
                            any(
                                source.get("page") == item["page_number"]
                                and source.get("section") == item["section"]
                                for source in result.get("sources", [])
                            ),
                            f"{topic} evidence has no matching page/section citation",
                        )
                        self.assertEqual(
                            item["evidence_state"] == "EXACT_SECTION",
                            _heading_matches_exact_section(
                                item.get("actual_heading", ""),
                                exact_headings,
                            ),
                            f"{topic} mislabels heading {item.get('actual_heading')!r}",
                        )

                    top_text = (
                        f"{top.get('section', '')} {top.get('actual_heading', '')} "
                        f"{top.get('content', '')}"
                    ).lower()
                    relevant = (
                        top.get("section", "").strip().lower() in valid_sections
                        or top.get("actual_heading", "").strip().lower() in valid_sections
                        or any(term in top_text for term in terms)
                    )
                    self.assertTrue(relevant, f"{topic} has no topic-specific evidence")
                    top_evidence_by_topic[topic] = top
                    expected_display = [
                        item for item in evidence
                        if item["evidence_state"] == "EXACT_SECTION"
                    ] or [
                        item for item in evidence
                        if item["evidence_state"] == "RELATED_CONTENT"
                    ]
                    for item in expected_display[:5]:
                        citation = f'[Page {item["page_number"]} — {item["actual_heading"] or item["section"]}]'
                        self.assertIn(citation, result["answer"], topic)
                        self.assertIn(item["content"].strip(), result["answer"], topic)
                    if topic == "Research Gap":
                        self.assertEqual(
                            result["evidence_interpretation"]["kind"],
                            "inferred_from_cited_statements",
                        )
                        self.assertIn("system-generated interpretation", result["answer"])
                        gap_text = " ".join(item["content"].lower() for item in evidence)
                        self.assertTrue(
                            any(phrase in gap_text for phrase in (
                                "our study differs from these studies",
                                "none of the existing reviews",
                                "narrow regions",
                            )),
                            "Gap inference lacks direct prior-work comparison evidence.",
                        )
                    elif topic == "Research Problem":
                        self.assertIn(
                            result["evidence_interpretation"]["kind"],
                            {"explicit_section", "related_cited_context"},
                        )
                    elif topic == "Preprocessing":
                        prep_text = " ".join(item["content"].lower() for item in evidence)
                        self.assertTrue(
                            "missing values" in prep_text
                            and "truncate all continuous variables" in prep_text,
                            "Preprocessing evidence must include documented sample cleaning.",
                        )
                        self.assertIn("natural logarithm of the list price", prep_text)
                        self.assertTrue(
                            {70, 71}.issubset(
                                {item["page_number"] for item in evidence}
                            ),
                            "Preprocessing evidence should retain both pages of the split passage.",
                        )
                        self.assertEqual(
                            {item["page_number"] for item in evidence},
                            {70, 71},
                            "Preprocessing should not include generic model discussion as dataset preparation.",
                        )
                    evidence_signatures[topic] = tuple(
                        item["content"].strip() for item in evidence
                    )

        overlapping_topics = {}
        for topic, top in top_evidence_by_topic.items():
            overlapping_topics.setdefault(top["chunk_id"], []).append(topic)
        relevance_markers = {
            "Dataset": ("dataset", "sample", "observations", "listings", "corpus"),
            "Data Collection": ("provider", "collected", "portals", "source", "newspapers"),
            "Methodology": ("design", "procedure", "approach", "method", "empirical"),
            "Algorithms / Models": (
                "algorithm", "model", "neural network", "regression", "decision tree",
                "clustering", "dimensionality reduction", "pca",
            ),
        }
        for chunk_id, topics_sharing_chunk in overlapping_topics.items():
            if len(topics_sharing_chunk) < 2:
                continue
            content = next(
                top["content"].lower()
                for top in top_evidence_by_topic.values()
                if top["chunk_id"] == chunk_id
            )
            for topic in topics_sharing_chunk:
                if topic in relevance_markers:
                    self.assertTrue(
                        any(term in content for term in relevance_markers[topic]),
                        f"{chunk_id} is not independently relevant to {topic}",
                    )

        topics_with_evidence = list(evidence_signatures)
        for index, first_topic in enumerate(topics_with_evidence):
            for second_topic in topics_with_evidence[index + 1:]:
                self.assertNotEqual(
                    evidence_signatures[first_topic],
                    evidence_signatures[second_topic],
                    f"{first_topic} and {second_topic} returned identical evidence.",
                )

    def test_deep_dive_topic_aliases_have_distinct_intents(self):
        expected = {
            "Research Gap": "research_gap",
            "Research Problem": "research_problem",
            "Research Questions": "research_questions",
            "Objectives": "objectives",
            "Literature Review": "literature_review",
            "Related Work": "related_work",
            "Data Collection": "data_collection",
            "Feature Extraction": "feature_extraction",
            "Applications": "applications",
            "Findings": "findings",
        }
        for topic, intent in expected.items():
            with self.subTest(topic=topic):
                self.assertEqual(_topic_to_intent(topic), intent)

    def test_content_safe_index_identity_rebuilds_changed_chunks(self):
        chunks_a = [{
            "chunk_id": "same-id", "page_number": 1, "section": "Methodology",
            "content": "A sufficiently long original methodology passage " * 3,
            "content_type": "text",
        }]
        chunks_b = [{
            **chunks_a[0],
            "content": "A sufficiently long changed methodology passage " * 3,
        }]
        with patch.dict(_INDEX_REGISTRY, {}, clear=True), \
             patch.object(PaperIndex, "build", autospec=True) as build_mock, \
             patch.object(PaperIndex, "save", autospec=True), \
             tempfile.TemporaryDirectory() as cache_dir, \
             patch("utils.rag_engine._CACHE_DIR", Path(cache_dir)):
            first = get_or_build_index("same-paper", chunks_a)
            second = get_or_build_index("same-paper", chunks_b)
        self.assertIsNot(first, second)
        self.assertNotEqual(
            first.chunks[0]["content"],
            second.chunks[0]["content"],
        )
        self.assertEqual(build_mock.call_count, 2)


class UploadValidationRegressionTests(unittest.TestCase):
    def test_status_routes_and_file_origin_cors(self):
        app.config["TESTING"] = True
        client = app.test_client()
        origin_headers = {"Origin": "null"}

        status = client.get("/api/status", headers=origin_headers)
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json["api"], "online")
        self.assertEqual(status.json["max_upload_bytes"], MAX_FILE_SIZE_BYTES)
        self.assertEqual(status.headers.get("Access-Control-Allow-Origin"), "null")

        rag_status = client.get("/api/rag/status", headers=origin_headers)
        self.assertEqual(rag_status.status_code, 200)
        self.assertIn("ready", rag_status.json)
        self.assertEqual(rag_status.headers.get("Access-Control-Allow-Origin"), "null")

        preflight = client.options(
            "/api/ask",
            headers={
                **origin_headers,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(preflight.status_code, 200)
        self.assertEqual(preflight.headers.get("Access-Control-Allow-Origin"), "null")

    def test_invalid_empty_and_oversized_uploads_are_rejected(self):
        app.config["TESTING"] = True
        client = app.test_client()
        cases = (
            ("notes.txt", b"not a pdf", "Only PDF files"),
            ("empty.pdf", b"", "empty"),
            ("fake.pdf", b"not a pdf", "magic bytes"),
            ("large.pdf", b"%PDF" + b"x" * MAX_FILE_SIZE_BYTES, "too large"),
        )
        for filename, content, expected_message in cases:
            with self.subTest(filename=filename):
                uploaded = FileStorage(
                    stream=io.BytesIO(content),
                    filename=filename,
                    content_type="application/pdf",
                )
                result = validate_pdf(uploaded)
                self.assertFalse(result["valid"])
                self.assertIn(expected_message.lower(), result["error"].lower())

                response = client.post(
                    "/api/upload",
                    data={"papers": (io.BytesIO(content), filename)},
                    content_type="multipart/form-data",
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["rejected"], 1)
                self.assertEqual(response.json["files"][0]["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
