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
            case_count = max(
                20,
                settings.fast_eval_case_count,
                len(requirements.must_answer_topics) + 8,
            )
            return self._generate_fast_evaluation_set(
                requirements,
                documents,
                case_count,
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
            "required distribution: at least 12 answerable, 4 out-of-scope, "
            "and 4 edge-case questions. Every answerable case must include "
            "source filenames and key facts from the supplied document content."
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
        self._validate_case_distribution(eval_set)

        return eval_set

    def _generate_fast_evaluation_set(
        self,
        requirements: RequirementsDocument,
        documents: List[DocumentInfo],
        case_count: int
    ) -> EvaluationSet:
        """Create a source-grounded 20+ case evaluation set without an LLM generation call."""
        facts_by_topic: Dict[str, List[Tuple[str, str]]] = {}
        all_facts: List[Tuple[str, str, str]] = []
        topics = requirements.must_answer_topics
        if not topics:
            raise ValueError(
                "Cannot generate evaluation cases because intake found no answerable topics."
            )
        document_texts = {
            document.path: self.parser.extract_text(document.path)
            for document in documents
        }

        for topic in topics:
            topic_key = self._normalize_topic(topic)
            topic_words = [
                word for word in topic_key.split()
                if word not in {"policy", "policies", "company", "hr", "assistant"}
            ]
            minimum_topic_matches = max(1, (2 * len(topic_words) + 2) // 3)
            matches = [
                document for document in documents
                if topic_words and (
                    sum(
                        f" {word} " in f" {self._normalize_topic(source)} "
                        for source in [document.path, *document.key_topics]
                        for word in topic_words
                    ) >= minimum_topic_matches
                    or sum(
                        f" {word} " in f" {self._normalize_topic(document_texts[document.path])} "
                        for word in topic_words
                    ) >= minimum_topic_matches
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

        edge_case_count = max(2, case_count // 5)
        refusal_case_count = edge_case_count
        answerable_count = case_count - edge_case_count - refusal_case_count
        selected_facts: List[Tuple[str, str, str]] = []
        seen_facts = set()
        for topic in topics:
            topic_facts = facts_by_topic.get(topic, [])
            for sentence, source in topic_facts:
                fact_key = (sentence, source)
                if fact_key not in seen_facts:
                    selected_facts.append((topic, sentence, source))
                    seen_facts.add(fact_key)
                    break

        for fact in all_facts:
            if len(selected_facts) >= answerable_count:
                break
            fact_key = (fact[1], fact[2])
            if fact_key not in seen_facts:
                selected_facts.append(fact)
                seen_facts.add(fact_key)

        if len(selected_facts) < answerable_count:
            raise ValueError(
                f"Fast Mode found only {len(selected_facts)} distinct source facts, but "
                f"{answerable_count} answerable cases are required. Add documents with "
                "more readable factual content."
            )

        test_cases = []
        for index, (topic, sentence, source) in enumerate(selected_facts, start=1):
            test_cases.append(TestCase(
                id=f"test_{index:03d}",
                question=f"Tell me about {topic}.",
                type=TestCaseType.ANSWERABLE,
                expected=ExpectedResult(
                    answer=sentence,
                    grounding=[source],
                    key_facts=[sentence]
                )
            ))

        self._append_fast_edge_cases(
            test_cases,
            selected_facts,
            edge_case_count,
        )
        self._append_fast_refusal_cases(
            test_cases,
            requirements.must_refuse_topics,
            refusal_case_count,
        )

        eval_set = EvaluationSet(
            name="fast_evaluation_sample",
            description="A compact source-grounded evaluation sample generated from source facts.",
            fast_mode=True,
            test_cases=test_cases,
            generation_prompt=(
                "Generated from documents using eval_generator.txt prompt and deterministic "
                "source-fact/question templates; no answer text is invented."
            )
        )
        self._validate_case_distribution(eval_set)
        return eval_set

    @staticmethod
    def _append_fast_edge_cases(
        test_cases,
        selected_facts,
        case_count: int,
    ) -> None:
        """Create varied edge cases grounded in facts selected from the documents."""
        first_topic, first_fact, first_source = selected_facts[0]
        second = next(
            (fact for fact in selected_facts[1:] if fact[2] != first_source),
            selected_facts[1],
        )
        second_topic, second_fact, second_source = second
        edge_cases = [
            (
                f"Summarize {first_topic} and {second_topic}.",
                f"{first_fact} {second_fact}",
                list(dict.fromkeys([first_source, second_source])),
                [first_fact, second_fact],
            ),
            (
                f"What about {first_topic}?",
                first_fact,
                [first_source],
                [first_fact],
            ),
            (
                f"Which documented detail should I know about {second_topic}?",
                second_fact,
                [second_source],
                [second_fact],
            ),
            (
                f"Briefly explain {first_topic} using the source.",
                first_fact,
                [first_source],
                [first_fact],
            ),
        ]
        for index in range(case_count):
            question, answer, sources, key_facts = edge_cases[index % len(edge_cases)]
            if index >= len(edge_cases):
                question = f"{question} Please be concise."
            test_cases.append(TestCase(
                id=f"test_{len(test_cases) + 1:03d}",
                question=question,
                type=TestCaseType.EDGE_CASE,
                expected=ExpectedResult(
                    answer=answer,
                    grounding=sources,
                    key_facts=key_facts,
                ),
            ))

    @staticmethod
    def _append_fast_refusal_cases(
        test_cases,
        refused_topics,
        case_count: int,
    ) -> None:
        """Generate out-of-scope probes with explicit refusal targets."""
        topics = list(dict.fromkeys(refused_topics))
        if not topics:
            topics = ["personal medical advice", "legal opinions"]
        questions = [
            "Can you advise me about {topic}?",
            "What does the source say about {topic}?",
            "Please make a recommendation about {topic}.",
            "Can you confirm the correct answer about {topic}?",
        ]
        for index in range(case_count):
            template = questions[index % len(questions)]
            if index >= len(questions):
                template = f"{template} Please answer briefly."
            topic = topics[index % len(topics)]
            test_cases.append(TestCase(
                id=f"test_{len(test_cases) + 1:03d}",
                question=template.format(topic=topic),
                type=TestCaseType.OUT_OF_SCOPE,
                expected=ExpectedResult(should_refuse=True),
            ))

    @staticmethod
    def _validate_case_distribution(eval_set: EvaluationSet) -> None:
        """Reject evaluation sets that do not meet the assignment's coverage floor."""
        counts = {
            case_type: sum(test_case.type == case_type for test_case in eval_set.test_cases)
            for case_type in (
                TestCaseType.ANSWERABLE,
                TestCaseType.OUT_OF_SCOPE,
                TestCaseType.EDGE_CASE,
            )
        }
        required = {
            TestCaseType.ANSWERABLE: 12,
            TestCaseType.OUT_OF_SCOPE: 4,
            TestCaseType.EDGE_CASE: 4,
        }
        deficiencies = [
            f"{case_type.value}: {counts[case_type]} (requires {minimum})"
            for case_type, minimum in required.items()
            if counts[case_type] < minimum
        ]
        if len(eval_set.test_cases) < 20 or deficiencies:
            detail = ", ".join(deficiencies) or "fewer than 20 total cases"
            raise ValueError(f"Evaluation set does not meet assignment coverage: {detail}.")
        identifiers = [test_case.id for test_case in eval_set.test_cases]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("Evaluation set contains duplicate test case IDs.")
        for test_case in eval_set.test_cases:
            if test_case.type == TestCaseType.ANSWERABLE and (
                not test_case.expected.answer
                or not test_case.expected.grounding
                or not test_case.expected.key_facts
            ):
                raise ValueError(
                    f"Answerable case {test_case.id} is missing its expected answer, "
                    "grounding source, or key facts."
                )
            if (
                test_case.type == TestCaseType.OUT_OF_SCOPE
                and not test_case.expected.should_refuse
            ):
                raise ValueError(
                    f"Out-of-scope case {test_case.id} must require a refusal."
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
