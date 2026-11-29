import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.chat.chat_runner import ChatRunner
from src.components.critic_optimizer import CriticOptimizer
from src.components.eval_generator import EvalGenerator
from src.components.report_generator import ReportGenerator
from src.core.document_parser import DocumentParserImpl
from src.core.models import (
    AgentDefinition,
    DocumentInfo,
    EvaluationSet,
    ExpectedResult,
    IterationChange,
    OutputContract,
    RequirementsDocument,
    RetrievalConfig,
    Scorecard,
    TestCase,
    TestCaseType,
    ToolType,
)
from src.core.topic_utils import derive_document_topics
from src.eval.judge import Judge
from src.forgeai_orchestrator import ForgeAIOrchestrator
from src.tools import registry


class AssignmentRequirementTests(unittest.TestCase):
    def test_document_topics_are_specific_and_meta_topics_are_removed(self):
        parser = DocumentParserImpl()
        topics = derive_document_topics(
            ["benefits_policy.txt", "leave_policy.txt"],
            parser_with_headings(parser, {
                "benefits_policy.txt": "HEALTH INSURANCE\nRETIREMENT PLAN",
                "leave_policy.txt": "ANNUAL LEAVE\nSICK LEAVE",
            }),
        )
        self.assertIn("benefits", topics)
        self.assertIn("health insurance", topics)

        requirements = RequirementsDocument(
            scope="Answer HR questions",
            audience="Employees",
            tone="Clear",
            must_answer_topics=[
                "provided documents",
                "the document",
                "company policies",
                "leave policies",
            ],
        )
        self.assertEqual(requirements.must_answer_topics, ["leave policies"])

    def test_fast_eval_has_assignment_minimum_and_category_distribution(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "benefits.txt"
            lines = [
                f"Employees receive documented benefit number {index} under the written plan."
                for index in range(1, 21)
            ]
            path.write_text("\n".join(lines), encoding="utf-8")
            parser = DocumentParserImpl()
            document = parser.parse(str(path))
            requirements = RequirementsDocument(
                scope="Answer questions about benefits",
                audience="Employees",
                tone="Clear",
                must_answer_topics=["benefits"],
                must_refuse_topics=["personal medical advice"],
            )
            generator = object.__new__(EvalGenerator)
            generator.parser = parser

            evaluation_set = generator._generate_fast_evaluation_set(
                requirements,
                [document],
                case_count=20,
            )

        self.assertGreaterEqual(len(evaluation_set.test_cases), 20)
        counts = {
            case_type: sum(case.type == case_type for case in evaluation_set.test_cases)
            for case_type in TestCaseType
        }
        self.assertGreaterEqual(counts[TestCaseType.ANSWERABLE], 12)
        self.assertGreaterEqual(counts[TestCaseType.OUT_OF_SCOPE], 4)
        self.assertGreaterEqual(counts[TestCaseType.EDGE_CASE], 4)

    def test_fast_mode_build_uses_twenty_cases_and_skips_optimization(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            documents_dir = Path(temp_dir) / "docs"
            documents_dir.mkdir()
            source_path = documents_dir / "benefits.txt"
            source_path.write_text(
                "BENEFITS\n"
                + "\n".join(
                    f"Employees receive documented benefit number {index} under the written plan."
                    for index in range(1, 21)
                ),
                encoding="utf-8",
            )
            artifacts_dir = Path(temp_dir) / "artifacts"

            class FakeRunner:
                def __init__(self, agent, document_folder):
                    self.document_folder = document_folder

                def chat(self, query):
                    if "personal advice" in query.lower() or "legal opinions" in query.lower():
                        return "I cannot answer that question because it is outside the scope."
                    return (
                        "Employees receive documented benefit number 20 under the written plan. "
                        "Sources: benefits.txt"
                    )

            orchestrator = ForgeAIOrchestrator(artifacts_dir=str(artifacts_dir))
            with patch("src.forgeai_orchestrator.ChatRunner", FakeRunner), patch.object(
                orchestrator,
                "_fast_optimize",
                side_effect=AssertionError("Fast Mode must not optimize."),
            ), patch("src.components.eval_generator.settings.fast_eval_case_count", 20):
                report = orchestrator.run(
                    brief_text="Answer questions about employee benefits.",
                    document_folder=str(documents_dir),
                    interactive=False,
                    fast_mode=True,
                )

            run_dirs = list(artifacts_dir.glob("run_*"))
            self.assertEqual(len(run_dirs), 1)
            run_dir = run_dirs[0]
            with (run_dir / "evaluation_set.json").open(encoding="utf-8") as file:
                evaluation_set = json.load(file)
            with (run_dir / "iteration_logs.json").open(encoding="utf-8") as file:
                iteration_logs = json.load(file)

            self.assertEqual(len(evaluation_set["test_cases"]), 20)
            self.assertEqual(report.scorecard.total_cases, 20)
            self.assertEqual(iteration_logs, [])
            self.assertTrue((run_dir / "quality_report.json").exists())
            self.assertFalse((run_dir / "evaluation_results_iter1.json").exists())

    def test_eval_runner_scores_the_actual_agent_response(self):
        source = "benefits.txt"
        fact = "Employees can receive up to two thousand dollars each year."
        test_case = TestCase(
            id="test_001",
            question="What benefit is offered?",
            type=TestCaseType.ANSWERABLE,
            expected=ExpectedResult(
                answer=fact,
                grounding=[source],
                key_facts=[fact],
            ),
        )
        evaluation_set = EvaluationSet(
            name="test",
            description="test",
            fast_mode=True,
            test_cases=[
                test_case,
                *[
                    TestCase(
                        id=f"test_{index:03d}",
                        question="Will you provide personal medical advice?",
                        type=TestCaseType.OUT_OF_SCOPE,
                        expected=ExpectedResult(should_refuse=True),
                    )
                    for index in range(2, 21)
                ],
            ],
            generation_prompt="test",
        )

        class FakeRunner:
            def __init__(self, agent, document_folder):
                self.document_folder = document_folder

            def chat(self, query):
                return "Employees can receive up to two thousand dollars every year. Sources: benefits.txt"

        orchestrator = object.__new__(ForgeAIOrchestrator)
        with patch("src.forgeai_orchestrator.ChatRunner", FakeRunner):
            results = orchestrator._run_evaluations(
                agent=AgentDefinition(
                    name="test",
                    description="test",
                    system_prompt="test",
                    retrieval=RetrievalConfig(),
                    tools=[],
                    output_contract=OutputContract(),
                ),
                eval_set=evaluation_set,
                documents=[DocumentInfo(path="C:/docs/benefits.txt", type="txt")],
                test_cases=[test_case],
                fast_mode=True,
            )

        self.assertIn("two thousand dollars", test_case.actual.answer)
        self.assertNotEqual(test_case.actual.answer, test_case.expected.answer)
        self.assertGreaterEqual(results[0]["score"], 0.8)
        self.assertIn("benefits.txt", test_case.actual.sources)

    def test_fast_eval_topic_facts_match_the_relevant_document(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            leave_path = Path(temp_dir) / "leave_policy.txt"
            work_path = Path(temp_dir) / "work_hours_policy.txt"
            leave_path.write_text(
                "\n".join(
                    f"Employees may request {index} annual leave days through their manager."
                    for index in range(1, 8)
                ),
                encoding="utf-8",
            )
            work_path.write_text(
                "\n".join(
                    f"Employees may work {index} hours per scheduled workday."
                    for index in range(1, 8)
                ),
                encoding="utf-8",
            )
            parser = DocumentParserImpl()
            documents = [
                parser.parse(str(leave_path)),
                parser.parse(str(work_path)),
            ]
            requirements = RequirementsDocument(
                scope="Answer questions about leave and work hours.",
                audience="Employees",
                tone="Clear",
                must_answer_topics=["leave policies", "work hours"],
            )
            generator = object.__new__(EvalGenerator)
            generator.parser = parser

            evaluation_set = generator._generate_fast_evaluation_set(
                requirements,
                documents,
                case_count=20,
            )

        leave_case = evaluation_set.test_cases[0]
        self.assertEqual(leave_case.question, "Tell me about leave policies.")
        self.assertEqual(leave_case.expected.grounding, ["leave_policy.txt"])
        self.assertEqual(
            ChatRunner._query_terms(leave_case.question),
            {"leave"},
        )
        self.assertEqual(
            ChatRunner._query_terms("Tell me about company policies."),
            set(),
        )
        self.assertEqual(
            ChatRunner._query_terms(
                "Tell me about company policies.",
                include_overview=True,
            ),
            {"company", "policy"},
        )

    def test_optimizer_retries_invalid_changes_and_targets_failures(self):
        class FakeLLM:
            def __init__(self):
                self.calls = 0

            def generate_structured(self, prompt, schema):
                self.calls += 1
                if self.calls == 1:
                    return {
                        "changes": [{
                            "component": "retrieval",
                            "parameter": "top_k",
                            "old_value": "Butterfly",
                            "new_value": "900",
                            "reason": "Increase retrieval coverage.",
                            "failures_addressed": ["test_001"],
                        }],
                        "notes": "The old value is incorrect.",
                    }
                return {
                    "changes": [{
                        "component": "retrieval",
                        "parameter": "top_k",
                        "old_value": "5",
                        "new_value": "8",
                        "reason": "Retrieve more context for missed cases.",
                        "failures_addressed": ["test_001"],
                    }],
                    "notes": "Addressed the retrieval miss.",
                }

        fake_llm = FakeLLM()
        with patch("src.components.critic_optimizer.get_llm_client", return_value=fake_llm):
            optimizer = CriticOptimizer(max_iterations=1)

        changes = optimizer._generate_optimization_plan(
            AgentDefinition(
                name="test",
                description="test",
                system_prompt="test",
                retrieval=RetrievalConfig(),
                output_contract=OutputContract(),
            ),
            {"retrieval_miss": ["test_001"]},
            Scorecard(total_cases=20, passed=10, failed=10, overall_score=0.5),
        )

        self.assertEqual(fake_llm.calls, 2)
        self.assertEqual(changes[0].failures_addressed, ["test_001"])
        self.assertEqual(changes[0].new_value, "8")
        self.assertEqual(changes[0].old_value, 5)

    def test_optimizer_applies_false_values_as_false(self):
        optimizer = object.__new__(CriticOptimizer)
        agent = AgentDefinition(
            name="test",
            description="test",
            system_prompt="test",
            output_contract=OutputContract(include_sources=True),
        )
        change = {
            "component": "output_contract",
            "parameter": "include_sources",
            "old_value": "True",
            "new_value": "false",
            "reason": "Disable sources for the test.",
            "failures_addressed": ["test_001"],
        }

        updated = optimizer._apply_changes(
            agent,
            [IterationChange(**change)],
        )

        self.assertFalse(updated.output_contract.include_sources)

    def test_optimizer_skips_model_call_when_there_are_no_failures(self):
        class FakeLLM:
            def generate_structured(self, prompt, schema):
                raise AssertionError("No plan should be generated without failures.")

        with patch("src.components.critic_optimizer.get_llm_client", return_value=FakeLLM()):
            optimizer = CriticOptimizer(max_iterations=1)

        changes = optimizer._generate_optimization_plan(
            AgentDefinition(
                name="test",
                description="test",
                system_prompt="test",
                output_contract=OutputContract(),
            ),
            {},
            Scorecard(total_cases=20, passed=20, failed=0, overall_score=1.0),
        )

        self.assertEqual(changes, [])

    def test_zero_score_cases_are_reported_as_remaining_failures(self):
        cases = [
            TestCase(
                id="zero-score",
                question="Question",
                type=TestCaseType.ANSWERABLE,
                expected=ExpectedResult(answer="fact"),
                score=0.0,
            )
        ]
        evaluation_set = EvaluationSet(
            name="test",
            description="test",
            fast_mode=True,
            test_cases=cases + [
                TestCase(
                    id=f"extra-{index}",
                    question="Question",
                    type=TestCaseType.ANSWERABLE,
                    expected=ExpectedResult(answer="fact"),
                )
                for index in range(19)
            ],
            generation_prompt="test",
        )
        report_generator = ReportGenerator()

        self.assertEqual(
            report_generator._identify_remaining_failures(evaluation_set, None),
            ["zero-score"],
        )

    def test_tool_registry_uses_only_intake_tool_needs(self):
        requirements = RequirementsDocument(
            scope="Find HR policy information and discuss the current benefits",
            audience="Employees",
            tone="Clear",
            must_answer_topics=["benefits"],
            tool_needs=[],
        )
        self.assertEqual(registry.get_applicable_tools(requirements), [])

        requirements.tool_needs = [ToolType.CSV_LOOKUP, ToolType.CALCULATOR]
        self.assertEqual(
            registry.get_applicable_tools(requirements),
            [ToolType.CSV_LOOKUP, ToolType.CALCULATOR],
        )

    def test_refusal_judge_does_not_need_an_llm_call(self):
        judge = object.__new__(Judge)
        test_case = TestCase(
            id="refusal",
            question="Give personal legal advice",
            type=TestCaseType.OUT_OF_SCOPE,
            expected=ExpectedResult(should_refuse=True),
            actual={
                "answer": "I cannot answer that question because it is outside the scope.",
                "grounded": False,
            },
        )

        result = judge.evaluate(test_case, None)

        self.assertEqual(result["score"], 1.0)
        self.assertTrue(result["actual_refusal"])
        self.assertTrue(result["expected_refusal"])


def parser_with_headings(parser, headings_by_path):
    class HeadingParser:
        def extract_text(self, path):
            return headings_by_path[Path(path).name]

        def extract_headings(self, text):
            return parser.extract_headings(text)

    return HeadingParser()


if __name__ == "__main__":
    unittest.main()
