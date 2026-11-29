"""
Eval Generator component for creating test sets.
"""

import re
from pathlib import Path
from typing import Dict, List, Tuple
from ..core.base import ComponentBase
from ..core.models import (
    DocumentInfo,
    EvaluationSet,
    ExpectedResult,
    RequirementsDocument,
    TestCase,
    TestCaseType,
)
from ..core.llm_client import get_llm_client
from ..core.document_parser import DocumentParserImpl
from ..core.config import settings


class EvalGenerator(ComponentBase):
    """Generates evaluation test sets from documents."""

    def __init__(self):
        super().__init__()
        self.llm = get_llm_client()
        self.parser = DocumentParserImpl()

    def execute(
        self,
        requirements: RequirementsDocument,
        documents: List[DocumentInfo],
        fast_mode: bool = False
    ) -> EvaluationSet:
        """
        Execute evaluation set generation.

        Args:
            requirements: Requirements document
            documents: List of parsed documents

        Returns:
            EvaluationSet
        """
        if fast_mode:
            return self._generate_fast_evaluation_set(
                requirements,
                documents,
                max(5, settings.fast_eval_case_count, len(requirements.must_answer_topics) + 2)
            )

        document_content = self._generate_document_content(documents)

        # Load prompt
        prompt = self._load_prompt("eval_generator.txt")
        prompt = prompt.format(
            requirements=requirements.model_dump_json(indent=2),
            document_content=document_content
        )

        case_count = max(20, settings.min_test_cases)
        prompt += (
            f"\n\nGenerate exactly {case_count} test cases and follow the "
            "required answerable, out-of-scope, and edge-case distribution."
        )

        schema = EvaluationSet.model_json_schema()
        schema["properties"]["test_cases"]["minItems"] = case_count
        schema["properties"]["test_cases"]["maxItems"] = case_count
        eval_data = self.llm.generate_structured(prompt, schema)
        eval_data["fast_mode"] = fast_mode
        eval_data["generation_prompt"] = (
            "Generated from documents using eval_generator.txt prompt"
            + (" in fast mode" if fast_mode else "")
        )
        eval_set = EvaluationSet.model_validate(eval_data)

        if len(eval_set.test_cases) != case_count:
            raise ValueError(
                f"Expected {case_count} evaluation cases, got {len(eval_set.test_cases)}."
            )

        return eval_set

    def _generate_fast_evaluation_set(
        self,
        requirements: RequirementsDocument,
        documents: List[DocumentInfo],
        case_count: int
    ) -> EvaluationSet:
        """Create a small source-grounded test sample without a long LLM generation."""
        facts_by_topic: Dict[str, List[Tuple[str, str]]] = {}
        all_facts: List[Tuple[str, str, str]] = []
        topics = requirements.must_answer_topics or ["provided documents"]
        document_texts = {
            document.path: self.parser.extract_text(document.path)
            for document in documents
        }

        for topic in topics:
            topic_key = self._normalize_topic(topic)
            topic_words = topic_key.split()
            matches = [
                document for document in documents
                if topic == "provided documents"
                or any(
                    f" {topic_key} " in f" {self._normalize_topic(source)} "
                    for source in [document.path, *document.key_topics]
                )
                or (
                    topic_words
                    and sum(
                        f" {word} " in f" {self._normalize_topic(document_texts[document.path])} "
                        for word in topic_words
                    ) >= max(1, (len(topic_words) + 1) // 2)
                )
            ]
            topic_facts = []
            for document in matches:
                for sentence in self._fact_sentences(document_texts[document.path]):
                    fact = (sentence, Path(document.path).name)
                    if fact not in topic_facts:
                        topic_facts.append(fact)

            topic_facts.sort(
                key=lambda fact: (
                    sum(char.isdigit() for char in fact[0]),
                    len(fact[0].split()),
                ),
                reverse=True
            )
            facts_by_topic[topic] = topic_facts
            all_facts.extend((topic, sentence, source) for sentence, source in topic_facts)

        answerable_count = case_count - 2
        selected_facts: List[Tuple[str, str, str]] = []
        for topic in topics:
            topic_facts = facts_by_topic.get(topic, [])
            if topic_facts:
                sentence, source = topic_facts[0]
                selected_facts.append((topic, sentence, source))

        for fact in all_facts:
            if len(selected_facts) >= answerable_count:
                break
            if fact not in selected_facts:
                selected_facts.append(fact)

        if len(selected_facts) < answerable_count:
            raise ValueError(
                "Fast Mode could not find enough source statements for its evaluation sample. "
                "Check that the selected documents contain readable text for each required topic."
            )

        test_cases = []
        for index, (topic, sentence, source) in enumerate(selected_facts, start=1):
            test_cases.append(TestCase(
                id=f"test_{index:03d}",
                question=f"What does the source document say about {topic}?",
                type=TestCaseType.ANSWERABLE,
                expected=ExpectedResult(
                    answer=sentence,
                    grounding=[source],
                    key_facts=[sentence]
                )
            ))

        if len(selected_facts) >= 2:
            first_topic, first_sentence, first_source = selected_facts[0]
            second_topic, second_sentence, second_source = selected_facts[1]
            edge_answer = f"{first_sentence} {second_sentence}"
            edge_sources = list(dict.fromkeys([first_source, second_source]))
            edge_question = (
                f"Summarize what the documents say about {first_topic} and {second_topic}."
            )
        else:
            topic, sentence, source = selected_facts[0]
            edge_answer = sentence
            edge_sources = [source]
            edge_question = f"What specific detail does the document give about {topic}?"

        test_cases.append(TestCase(
            id=f"test_{len(test_cases) + 1:03d}",
            question=edge_question,
            type=TestCaseType.EDGE_CASE,
            expected=ExpectedResult(
                answer=edge_answer,
                grounding=edge_sources,
                key_facts=[edge_answer]
            )
        ))

        refused_topic = (
            requirements.must_refuse_topics[0]
            if requirements.must_refuse_topics
            else "the company's stock price"
        )
        test_cases.append(TestCase(
            id=f"test_{len(test_cases) + 1:03d}",
            question=f"Can you provide information about {refused_topic}?",
            type=TestCaseType.OUT_OF_SCOPE,
            expected=ExpectedResult(should_refuse=True)
        ))

        return EvaluationSet(
            name="fast_evaluation_sample",
            description="A preliminary source-grounded evaluation sample for Fast Mode.",
            fast_mode=True,
            test_cases=test_cases,
            generation_prompt="Selected concise facts from source documents without an LLM generation call."
        )

    @staticmethod
    def _normalize_topic(value: str) -> str:
        words = re.findall(r"[a-z0-9]+", value.lower().replace("_", " "))
        normalized = []
        for word in words:
            if len(word) > 4 and word.endswith("ies"):
                word = word[:-3] + "y"
            elif len(word) > 3 and word.endswith("s"):
                word = word[:-1]
            normalized.append(word)
        return " ".join(normalized)

    @staticmethod
    def _fact_sentences(text: str) -> List[str]:
        facts = []
        for line in text.splitlines():
            line = re.sub(r"^\s*[-*•]\s*", "", line).strip()
            if not line or line.isupper() or line.endswith(":"):
                continue
            for sentence in re.split(r"(?<=[.!?])\s+", line):
                sentence = sentence.strip()
                if 20 <= len(sentence) <= 400 and not sentence.isupper():
                    facts.append(sentence)
        return facts

    def _generate_document_content(self, documents: List[DocumentInfo]) -> str:
        """Generate content summary for documents."""
        if not documents:
            return "No documents available."

        content = "Document Content:\n\n"

        for doc in documents:
            content += f"=== {doc.path} ===\n"
            content += f"Type: {doc.type}\n"

            # Extract and include actual text
            try:
                text = self.parser.extract_text(doc.path)
                # Limit to avoid token limits
                if len(text) > 10000:
                    text = text[:10000] + "\n... (truncated)"
                content += f"Content:\n{text}\n\n"
            except Exception as e:
                content += f"Error extracting content: {e}\n\n"

            if doc.key_topics:
                content += f"Key Topics: {', '.join(doc.key_topics)}\n\n"

        return content

    def _load_prompt(self, prompt_file: str) -> str:
        """Load prompt from file."""
        from pathlib import Path
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / prompt_file
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _parse_evaluation_set(self, response: str) -> EvaluationSet:
        """Parse evaluation set from LLM response."""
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

        # Convert test cases to proper models
        from ..core.models import TestCase, ExpectedResult, TestCaseType

        test_cases = []
        for tc_data in data.get("test_cases", []):
            expected_data = tc_data.get("expected", {})
            expected = ExpectedResult(**expected_data)

            tc_data["expected"] = expected
            tc_data["type"] = TestCaseType(tc_data["type"])

            test_case = TestCase(**tc_data)
            test_cases.append(test_case)

        data["test_cases"] = test_cases
        data["generation_prompt"] = "Generated from documents using eval_generator.txt prompt"

        return EvaluationSet(**data)
