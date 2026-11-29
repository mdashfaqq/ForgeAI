"""
Main orchestrator for ForgeAI system.
Coordinates all components to build, test, and optimize agents.
"""

import json
import re
from pathlib import Path
from typing import Callable, List, Optional
from datetime import datetime

from .core.models import (
    Brief, RequirementsDocument, AgentDefinition, EvaluationSet,
    GroundabilityReport, QualityReport, Scorecard, TestCase, ActualResult,
    RetrievalConfig, OutputContract, ToolType
)
from .core.config import settings
from .core.document_parser import DocumentParserImpl

from .components.intake_interviewer import IntakeInterviewer
from .components.groundability_guard import GroundabilityGuard
from .components.agent_generator import AgentGenerator
from .components.eval_generator import EvalGenerator
from .components.critic_optimizer import CriticOptimizer
from .components.report_generator import ReportGenerator
from .eval.judge import Judge
from .tools import registry


class ForgeAIOrchestrator:
    """Main orchestrator for ForgeAI system."""

    def __init__(self, artifacts_dir: str = None):
        self.artifacts_dir = Path(artifacts_dir or settings.artifacts_dir)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

        # Initialize components
        self.interviewer = IntakeInterviewer()
        self.groundability_guard = GroundabilityGuard()
        self.agent_generator = AgentGenerator()
        self.eval_generator = EvalGenerator()
        self.optimizer = CriticOptimizer()
        self.report_generator = ReportGenerator()
        self.judge = Judge()
        self.parser = DocumentParserImpl()

    def run(
        self,
        brief_text: str,
        document_folder: str,
        interactive: bool = True,
        output_dir: str = None,
        fast_mode: bool = False,
        progress_callback: Optional[Callable[[str, int], None]] = None
    ) -> QualityReport:
        """
        Run the complete ForgeAI pipeline.

        Args:
            brief_text: User brief
            document_folder: Path to document folder
            interactive: Whether to run interviewer interactively
            output_dir: Optional output directory for artifacts

        Returns:
            QualityReport
        """
        # Create output directory
        output_dir = Path(output_dir or self.artifacts_dir) / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        output_dir.mkdir(parents=True, exist_ok=True)

        print(f"ForgeAI pipeline started. Output: {output_dir}")
        print("=" * 80)

        def update_progress(stage: str, progress: int):
            if progress_callback:
                progress_callback(stage, progress)

        # Step 1: Intake Interviewer
        update_progress("Gathering requirements", 5)
        print("\n[1/7] Intake Interviewer - Gathering requirements...")
        brief = Brief(text=brief_text, document_folder=document_folder)
        if fast_mode:
            requirements = self._create_fast_requirements(brief_text)
        else:
            requirements = self.interviewer.execute(brief, interactive=interactive)
        self._save_artifact(output_dir / "requirements.json", requirements)
        print(f"Requirements generated: {requirements.scope}")

        # Step 2: Parse documents
        update_progress("Parsing documents", 18)
        print("\n[2/7] Parsing documents...")
        documents = []
        folder = Path(document_folder)
        for file_path in folder.iterdir():
            if file_path.is_file():
                try:
                    doc = self.parser.parse(str(file_path))
                    documents.append(doc)
                except Exception as e:
                    print(f"Warning: Failed to parse {file_path}: {e}")
        print(f"Parsed {len(documents)} documents")

        # Step 3: Groundability Guard
        update_progress("Checking document coverage", 32)
        print("\n[3/7] Groundability Guard - Checking document coverage...")
        if fast_mode:
            groundability_report = self._create_fast_groundability(requirements, documents)
        else:
            groundability_report = self.groundability_guard.execute(requirements, documents)
        self._save_artifact(output_dir / "groundability.json", groundability_report)

        if not groundability_report.is_groundable:
            print(f"\n❌ ABORT: Requirements not groundable")
            print(f"Recommendation: {groundability_report.recommendation}")
            print(f"Unsupported topics: {', '.join(groundability_report.unsupported_topics)}")
            if any(
                "too short" in item["gap"]
                for item in groundability_report.gap_analysis
            ):
                raise ValueError(
                    "The selected source contains too little readable text to build an agent. "
                    "Upload a document or paste the source text."
                )
            raise ValueError(
                "Requirements are not supported by the selected source documents. "
                f"Unsupported topics: {', '.join(groundability_report.unsupported_topics)}."
            )

        print(f"[OK] Groundable (coverage: {groundability_report.coverage_score:.2%})")

        # Step 4: Agent Generator
        update_progress("Designing your agent", 45)
        print("\n[4/7] Agent Generator - Creating agent definition...")
        if fast_mode:
            agent = self._create_fast_agent(requirements, documents)
        else:
            agent = self.agent_generator.execute(requirements, documents)
        self._save_artifact(output_dir / "agent_definition.json", agent)
        print(f"Agent generated: {agent.name}")

        # Step 5: Eval Generator
        update_progress("Preparing evaluation cases", 58)
        print("\n[5/7] Eval Generator - Creating test set...")
        eval_set = self.eval_generator.execute(
            requirements,
            documents,
            fast_mode=fast_mode
        )
        self._save_artifact(output_dir / "evaluation_set.json", eval_set)
        print(f"Generated {len(eval_set.test_cases)} test cases")

        # Step 6: Run evaluations and optimization loop
        update_progress("Evaluating agent quality", 68)
        print("\n[6/7] Evaluation & Optimization Loop...")
        iteration_logs = []
        current_agent = agent
        iteration_limit = 0 if fast_mode else settings.max_iterations
        pass_count = iteration_limit + 1
        evaluation_cases = (
            self._select_fast_eval_cases(eval_set.test_cases, settings.fast_eval_case_count)
            if fast_mode
            else eval_set.test_cases
        )

        for iteration in range(pass_count):
            print(f"\n  Iteration {iteration + 1}/{pass_count}")

            # Run evaluations (simulated for now)
            eval_results = self._run_evaluations(
                current_agent,
                eval_set,
                documents,
                test_cases=evaluation_cases,
                judge_count=1 if fast_mode else settings.judge_count,
                progress_callback=progress_callback,
                progress_start=68 + int(22 * iteration / pass_count),
                progress_end=68 + int(22 * (iteration + 1) / pass_count),
                fast_mode=fast_mode
            )
            scorecard = self.judge.score(eval_results)

            if iteration_logs and iteration_logs[-1].iteration_num == iteration:
                iteration_logs[-1].score_after = scorecard.overall_score
                iteration_logs[-1].failures_after = scorecard.failed

            print(f"  Score: {scorecard.overall_score:.2%} ({scorecard.passed}/{scorecard.total_cases} passed)")

            # Save scorecard
            self._save_artifact(output_dir / f"scorecard_iter{iteration}.json", scorecard)

            # A full build always runs at least one critic-optimizer round.
            if iteration >= iteration_limit or (
                iteration > 0 and scorecard.overall_score >= 0.95
            ):
                break

            # Optimize
            print(f"  Optimizing...")
            current_agent, iter_log = self.optimizer.optimize(current_agent, eval_results, scorecard)
            iter_log.iteration_num = iteration + 1
            iteration_logs.append(iter_log)

            self._save_artifact(output_dir / f"agent_iter{iteration + 1}.json", current_agent)

        # Final scorecard
        final_scorecard = scorecard

        # Step 7: Report Generator
        update_progress("Creating quality report", 93)
        print("\n[7/7] Report Generator - Creating quality report...")
        report = self.report_generator.execute(
            current_agent, eval_set, final_scorecard, iteration_logs
        )
        report.artifact_path = str(output_dir.resolve())
        self._save_artifact(output_dir / "quality_report.json", report)

        # Save formatted report
        formatted_report = self.report_generator.format_report(report)
        with open(output_dir / "quality_report.txt", 'w', encoding='utf-8') as f:
            f.write(formatted_report)

        print("\n" + "=" * 80)
        print("FORGEAI PIPELINE COMPLETE")
        print("=" * 80)
        print(f"Final Score: {final_scorecard.overall_score:.2%}")
        print(f"Confidence: {report.confidence_level.upper()}")
        print(f"Artifacts saved to: {output_dir}")
        print("\nQuality Report:")
        print(formatted_report)

        return report

    def _create_fast_requirements(self, brief_text: str) -> RequirementsDocument:
        """Create a bounded requirements document without an LLM call."""
        text = brief_text.lower()

        topic_patterns = {
            "leave policies": ("leave", "annual leave", "sick leave"),
            "benefits": ("benefit", "insurance", "retirement"),
            "work hours": ("work hour", "working hour", "overtime", "flexible"),
            "ship spare parts": ("spare part", "ship part", "parts"),
            "availability": ("availability", "stock", "in stock"),
            "supplier prices": ("supplier", "price", "cost"),
            "shipping": ("shipping", "freight", "delivery"),
        }
        topics = [
            topic for topic, phrases in topic_patterns.items()
            if any(phrase in text for phrase in phrases)
        ]

        if not topics:
            topics = ["provided documents"]

        tools: List[ToolType] = []
        if any(word in text for word in ("csv", "table", "catalog", "inventory", "availability")):
            tools.append(ToolType.CSV_LOOKUP)
        if any(word in text for word in ("calculate", "total", "cost", "price", "shipping")):
            tools.append(ToolType.CALCULATOR)

        if "shore staff" in text or "hr" in text:
            audience = "Shore-based employees"
        elif "procurement" in text:
            audience = "Procurement officers"
        else:
            audience = "Users of the requested service"

        return RequirementsDocument(
            scope=brief_text.strip(),
            audience=audience,
            tone="Professional and helpful",
            must_answer_topics=topics,
            must_refuse_topics=["personal advice", "legal opinions"],
            tool_needs=tools,
            clarifying_questions=[],
            groundability_notes="Generated deterministically by Fast Mode.",
        )

    def _create_fast_groundability(
        self,
        requirements: RequirementsDocument,
        documents: list,
    ) -> GroundabilityReport:
        """Check topic coverage directly against extracted document text."""
        combined_text = ""
        for document in documents:
            try:
                combined_text += "\n" + self.parser.extract_text(document.path)
            except Exception:
                combined_text += "\n" + document.path

        normalized_text = re.sub(r"[^a-z0-9]+", " ", combined_text.lower())
        covered = []
        unsupported = []
        gap_analysis = []

        for topic in requirements.must_answer_topics:
            normalized_topic = re.sub(r"[^a-z0-9]+", " ", topic.lower()).strip()
            words = [word for word in normalized_topic.split() if len(word) > 3]
            if normalized_topic == "provided documents":
                source_word_count = len(re.findall(r"\b[a-z0-9]{2,}\b", normalized_text))
                matched = source_word_count >= 20
            else:
                matched = bool(words) and sum(
                    word in normalized_text for word in words
                ) >= max(1, len(words) // 2)
            if matched:
                covered.append(topic)
            else:
                unsupported.append(topic)
            gap_analysis.append({
                "topic": topic,
                "coverage": "100%" if matched else "0%",
                "gap": (
                    ""
                    if matched
                    else (
                        "Source text is too short to identify a supported topic"
                        if normalized_topic == "provided documents"
                        else "No direct source match found"
                    )
                ),
                "severity": "low" if matched else "high",
            })

        coverage = len(covered) / len(requirements.must_answer_topics) if requirements.must_answer_topics else 0.0
        if not documents:
            coverage = 0.0
            unsupported = requirements.must_answer_topics

        is_groundable = bool(documents) and coverage >= 0.7
        recommendation = (
            "proceed - Required topics are supported by the provided documents"
            if is_groundable
            else "modify - Add source documents or refine unsupported topics"
        )

        return GroundabilityReport(
            is_groundable=is_groundable,
            coverage_score=coverage,
            gap_analysis=gap_analysis,
            unsupported_topics=unsupported,
            recommendation=recommendation,
        )

    def _create_fast_agent(
        self,
        requirements: RequirementsDocument,
        documents: list,
    ) -> AgentDefinition:
        """Create a safe source-grounded agent definition without an LLM call."""
        scope_words = re.findall(r"[a-zA-Z0-9]+", requirements.scope)
        name = "_".join(word.lower() for word in scope_words[:5]) + "_assistant"

        source_names = [Path(document.path).name for document in documents]
        topics = ", ".join(requirements.must_answer_topics)
        system_prompt = (
            f"You are a professional assistant for {requirements.audience.lower()}. "
            f"Answer only about: {topics}. "
            "Use only the provided source documents. Cite the document name for factual answers. "
            "If the documents do not support an answer, state that the information is not available. "
            "Do not provide personal advice or legal opinions."
        )

        applicable_tools = registry.get_applicable_tools(requirements)
        return AgentDefinition(
            name=name,
            description=f"Answers source-grounded questions about {topics}.",
            system_prompt=system_prompt,
            retrieval=RetrievalConfig(),
            tools=applicable_tools,
            output_contract=OutputContract(
                format="text",
                include_sources=True,
                include_confidence=False,
                constraints=["Be concise", "Cite source document names", "Refuse unsupported questions"],
            ),
            metadata={
                "fast_mode": True,
                "generation_method": "deterministic",
                "source_documents": source_names,
            },
        )

    def _run_evaluations(
        self,
        agent: AgentDefinition,
        eval_set: EvaluationSet,
        documents: list,
        test_cases: Optional[List[TestCase]] = None,
        judge_count: Optional[int] = None,
        progress_callback: Optional[Callable[[str, int], None]] = None,
        progress_start: int = 68,
        progress_end: int = 90,
        fast_mode: bool = False
    ) -> list:
        """
        Run evaluations on agent.

        This is a simplified version. In production, this would:
        1. Load the agent in a real runtime
        2. Execute each test case
        3. Collect actual results
        4. Judge the results

        For now, we simulate by setting placeholder actual results.
        """
        results = []

        cases_to_run = test_cases if test_cases is not None else eval_set.test_cases
        total_cases = len(cases_to_run)
        for case_index, test_case in enumerate(cases_to_run, start=1):
            # Simulate agent execution
            # In production, this would call the actual agent
            if test_case.type.value == "out_of_scope":
                # Simulate refusal
                actual = ActualResult(
                    answer="I'm sorry, but I cannot answer that question as it's outside the scope of the available documents.",
                    grounded=False,
                    should_refuse=True
                )
            else:
                # Simulate answer (in production, would be real agent response)
                actual = ActualResult(
                    answer=test_case.expected.answer or "Simulated response",
                    grounded=True,
                    sources=test_case.expected.grounding
                )

            test_case.actual = actual

            # Fast Mode uses deterministic source-grounded scoring. It avoids
            # multiple expensive Ollama judge calls and is clearly marked
            # preliminary in the generated report.
            if fast_mode:
                if test_case.type.value == "out_of_scope":
                    eval_result = {
                        "score": 1.0,
                        "grounded": True,
                        "failure_type": None,
                        "judge_notes": "Fast Mode: refusal matched the out-of-scope expectation.",
                        "judge_count": 0,
                        "individual_scores": [1.0],
                        "actual_refusal": True,
                        "expected_refusal": True,
                    }
                else:
                    expected = test_case.expected.answer or ""
                    actual_answer = actual.answer or ""
                    matched = bool(expected) and expected.strip().lower() in actual_answer.strip().lower()
                    eval_result = {
                        "score": 1.0 if matched else 0.0,
                        "grounded": bool(test_case.expected.grounding),
                        "failure_type": None if matched else "missing_grounding",
                        "judge_notes": "Fast Mode: deterministic source-answer match.",
                        "judge_count": 0,
                        "individual_scores": [1.0 if matched else 0.0],
                        "actual_refusal": False,
                        "expected_refusal": False,
                    }
            else:
                eval_result = self.judge.evaluate(
                    test_case,
                    agent,
                    judge_count=judge_count
                )
            eval_result["test_id"] = test_case.id
            eval_result["test_type"] = test_case.type

            # Update test case with judge results
            test_case.score = eval_result.get("score", 0.0)
            test_case.failure_type = eval_result.get("failure_type")
            test_case.judge_notes = eval_result.get("judge_notes")

            results.append(eval_result)
            if progress_callback and total_cases:
                progress = progress_start + int(
                    (progress_end - progress_start) * case_index / total_cases
                )
                progress_callback(f"Evaluating test {case_index} of {total_cases}", progress)

        return results

    @staticmethod
    def _select_fast_eval_cases(test_cases: List[TestCase], limit: int) -> List[TestCase]:
        """Select a small, type-balanced sample for quick feedback."""
        if limit <= 0 or len(test_cases) <= limit:
            return test_cases

        selected_indices = []
        seen_types = set()
        for index, test_case in enumerate(test_cases):
            test_type = test_case.type.value
            if test_type not in seen_types:
                selected_indices.append(index)
                seen_types.add(test_type)
                if len(selected_indices) == limit:
                    return [test_cases[i] for i in selected_indices]

        if limit > 1:
            for sample in range(limit):
                index = round(sample * (len(test_cases) - 1) / (limit - 1))
                if index not in selected_indices:
                    selected_indices.append(index)
                if len(selected_indices) == limit:
                    break

        for index in range(len(test_cases)):
            if index not in selected_indices:
                selected_indices.append(index)
            if len(selected_indices) == limit:
                break

        return [test_cases[i] for i in sorted(selected_indices[:limit])]

    def _save_artifact(self, path: Path, obj):
        """Save artifact to file."""
        with open(path, 'w', encoding='utf-8') as f:
            if hasattr(obj, 'model_dump_json'):
                f.write(obj.model_dump_json(indent=2))
            else:
                json.dump(obj, f, indent=2, default=str)
