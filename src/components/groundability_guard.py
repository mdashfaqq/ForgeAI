"""
Groundability Guard component for checking if requirements are supported by documents.
"""

import re
from typing import List
from ..core.base import ComponentBase
from ..core.models import RequirementsDocument, DocumentInfo, GroundabilityReport
from ..core.llm_client import get_llm_client
from ..core.document_parser import DocumentParserImpl


class GroundabilityGuard(ComponentBase):
    """Checks if requirements are groundable in documents."""

    def __init__(self):
        super().__init__()
        self.llm = get_llm_client()
        self.parser = DocumentParserImpl()

    def execute(
        self,
        requirements: RequirementsDocument,
        documents: List[DocumentInfo]
    ) -> GroundabilityReport:
        """
        Execute groundability check.

        Args:
            requirements: Requirements document
            documents: List of parsed documents

        Returns:
            GroundabilityReport
        """
        # Generate document coverage analysis
        document_coverage = self._analyze_document_coverage(documents)

        # Map topics to documents
        topic_mapping = self._map_topics_to_documents(requirements, documents)

        # Load prompt
        prompt = self._load_prompt("groundability_guard.txt")
        prompt = prompt.format(
            requirements=requirements.model_dump_json(indent=2),
            document_coverage=document_coverage,
            topic_mapping=topic_mapping
        )

        # Get schema-constrained LLM analysis
        report_data = self.llm.generate_structured(
            prompt,
            GroundabilityReport.model_json_schema()
        )
        report = GroundabilityReport.model_validate(report_data)

        # Validate with heuristics
        report = self._validate_with_heuristics(report, requirements, documents)

        return report

    def _analyze_document_coverage(self, documents: List[DocumentInfo]) -> str:
        """Analyze document coverage."""
        if not documents:
            return "No documents available."

        coverage = "Document Coverage Analysis:\n"
        for doc in documents:
            coverage += f"\n{doc.path}:\n"
            coverage += f"  Type: {doc.type}\n"
            coverage += f"  Size: {doc.size_bytes} bytes\n"
            if doc.page_count:
                coverage += f"  Pages: {doc.page_count}\n"
            if doc.key_topics:
                coverage += f"  Key Topics: {', '.join(doc.key_topics)}\n"

        return coverage

    def _map_topics_to_documents(
        self,
        requirements: RequirementsDocument,
        documents: List[DocumentInfo]
    ) -> str:
        """Map must-answer topics to documents."""
        mapping = "Topic-to-Document Mapping:\n"

        for topic in requirements.must_answer_topics:
            relevant_docs = [
                doc.path for doc in documents
                if self._document_covers_topic(doc, topic)
            ]

            mapping += f"\n{topic}:\n"
            if relevant_docs:
                mapping += f"  Found in: {', '.join(relevant_docs)}\n"
            else:
                mapping += f"  No direct match found\n"

        return mapping

    @staticmethod
    def _normalize_topic(value: str) -> str:
        """Normalize topic labels for matching titles and extracted keywords."""
        words = re.findall(r"[a-z0-9]+", value.lower().replace("_", " "))
        normalized = []
        for word in words:
            if len(word) > 4 and word.endswith("ies"):
                word = word[:-3] + "y"
            elif len(word) > 3 and word.endswith("s"):
                word = word[:-1]
            normalized.append(word)
        return " ".join(normalized)

    @classmethod
    def _document_covers_topic(cls, document: DocumentInfo, topic: str) -> bool:
        """Match a topic against both its document title and extracted key topics."""
        normalized_topic = cls._normalize_topic(topic)
        if not normalized_topic:
            return False

        sources = [document.path, *document.key_topics]
        return any(
            f" {normalized_topic} " in f" {cls._normalize_topic(source)} "
            for source in sources
        )

    def _load_prompt(self, prompt_file: str) -> str:
        """Load prompt from file."""
        from pathlib import Path
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / prompt_file
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _parse_report(self, response: str) -> GroundabilityReport:
        """Parse groundability report from LLM response."""
        import json

        # Extract JSON
        if "```json" in response:
            response = response.split("```json")[1].split("```")[0].strip()
        elif "```" in response:
            response = response.split("```")[1].split("```")[0].strip()

        start = response.find("{")
        end = response.rfind("}") + 1
        json_str = response[start:end]

        data = json.loads(json_str)
        return GroundabilityReport(**data)

    def _validate_with_heuristics(
        self,
        report: GroundabilityReport,
        requirements: RequirementsDocument,
        documents: List[DocumentInfo]
    ) -> GroundabilityReport:
        """Validate LLM analysis with heuristics."""
        # If no documents, definitely not groundable
        if not documents:
            report.is_groundable = False
            report.coverage_score = 0.0
            report.recommendation = "abort - No documents provided"
            return report

        # Reconcile the model's assessment with direct matches from document
        # titles and extracted topics, which also handles pluralized labels.
        covered = {
            topic for topic in requirements.must_answer_topics
            if any(self._document_covers_topic(doc, topic) for doc in documents)
        }
        uncovered = [
            topic for topic in requirements.must_answer_topics
            if topic not in covered
        ]
        report.unsupported_topics = uncovered

        for gap in report.gap_analysis:
            if any(
                self._normalize_topic(gap.get("topic", "")) == self._normalize_topic(topic)
                for topic in covered
            ):
                gap["coverage"] = "100.0%"
                gap["gap"] = ""
                gap["severity"] = "low"

        if covered and requirements.must_answer_topics:
            report.coverage_score = max(
                report.coverage_score,
                len(covered) / len(requirements.must_answer_topics)
            )

        # If many topics unsupported, adjust recommendation
        if len(report.unsupported_topics) > len(requirements.must_answer_topics) / 2:
            report.is_groundable = False
            report.recommendation = f"modify - More than half of topics unsupported: {', '.join(report.unsupported_topics)}"
        elif (
            requirements.must_answer_topics
            and len(covered) == len(requirements.must_answer_topics)
            and report.coverage_score >= 0.7
        ):
            report.is_groundable = True
            report.recommendation = "proceed - All required topics are covered by the provided documents"

        return report
